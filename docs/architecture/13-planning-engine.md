# 13 — Planning Engine Specification

**Resolves review blocker C2 (P0-2).** The Planning Engine was previously a black
box ("the LLM produces a DAG") whose very approach was an open question (OQ-6).
This document fixes the representation, pipeline, validation, execution lifecycle,
failure handling, and termination — and the strategic decision is recorded in
[ADR-0021](../adr/0021-planning-engine-strategy.md).

---

## 13.1 Strategy (resolves OQ-6)

**Decision: LLM-generated plans constrained to a typed, validated DAG schema,
executed by a deterministic engine, with bounded re-planning.** Planning
*intelligence* is the LLM's; planning *control* (validation, scheduling, retries,
budgets, termination) is deterministic code. The LLM never drives execution
directly; it only proposes a data structure the engine validates and runs.

This "**constrained generative planning**" split is the crux: it captures the
flexibility of LLM planning while making execution legible, testable, bounded, and
recoverable. Rejected alternatives (pure-LLM ReAct loop; fully static workflows)
are analyzed in [ADR-0021](../adr/0021-planning-engine-strategy.md).

---

## 13.2 Plan representation

A **Plan** is a directed acyclic graph of typed steps with explicit data
dependencies. It is a persisted, versioned document (owned by the Workflow Engine;
[Data Flow](02-system-architecture.md#12-data-flow)).

```idl
struct Plan {
  planId:      Id
  goalId:      Id
  version:     int32                 // incremented on each re-plan
  steps:       Step[]                // nodes
  edges:       Edge[]                // data/ordering dependencies (from -> to)
  budget:      PlanBudget            // inherited from goal, partitioned to steps
  status:      enum{ Draft, Validated, Executing, Paused, Completed, Failed, Cancelled }
  createdBy:   enum{ Planner, Replan, Human }
  rationale?:  string               // planner's short justification (audit)
}

struct Step {
  stepId:      Id
  kind:        enum{ AgentTask, ToolCall, Human, SubPlan }
  target:      string               // agentId | toolName | checkpointType
  inputs:      InputBinding[]        // where this step's inputs come from
  outputKey:   string               // name other steps reference
  guard:       StepGuard            // budget/timeout/retry for this step
  optional:    bool                 // if true, failure does not fail the goal (see §13.6)
  status:      StepStatus
  attempt:     int32
}

struct Edge { from: StepId; to: StepId; kind: enum{ DataDep, OrderDep } }

struct InputBinding = OneOf<
    Literal{ value: Json }
  | FromStep{ stepId: Id; path: JsonPath }     // consume a prior step's output
  | FromContext{ path: JsonPath }              // goal inputs / memory
>

struct StepGuard {
  maxTokens:   int32
  maxCost:     Micros
  timeoutMs:   DurationMs
  maxAttempts: int32 = 3
  onFailure:   enum{ Fail, Replan, Skip, Escalate } = Replan
}

struct PlanBudget { maxTokens: int32; maxCost: Micros; deadline: Timestamp; maxSteps: int32; maxDelegationDepth: int32 }
enum StepStatus { Pending, Ready, Running, Succeeded, Failed, Skipped, Cancelled }
```

**DAG rules (enforced at validation, §13.4):** nodes = `steps`, edges =
`edges`; the graph MUST be acyclic; every `FromStep` binding MUST correspond to a
`DataDep` edge; every referenced `stepId`/`outputKey` MUST exist; every step MUST
be reachable from the goal root; no `maxSteps`/depth overrun.

---

## 13.3 Planning pipeline

```mermaid
flowchart TB
    G[Goal + context] --> A[1 · Assemble planning context\ngoal, memory, available agents/tools catalog, budget]
    A --> B[2 · Generate\nLLM emits Plan JSON constrained by Plan schema + tool/agent catalog]
    B --> C[3 · Parse & schema-validate]
    C -->|invalid| R1[Repair pass\nsee §13.5]
    C -->|valid| D[4 · Semantic validation\nDAG acyclic · bindings resolve · targets exist · budget fits]
    D -->|invalid| R1
    R1 -->|repaired| D
    R1 -->|exhausted| F[Fail fast: PLAN_UNRESOLVABLE → escalate]
    D -->|valid| E[5 · Admit\nPlan status=Validated, partition budget to steps]
    E --> X[Execution lifecycle §13.7]
```

- **Step 1 — Context assembly** gives the planner: the goal, relevant memory
  (§14), the **capability catalog** (which agents/tools exist, with their
  `description`/`inputSchema`/`SideEffectClass`), and the `PlanBudget`. The planner
  can only reference targets that exist in the catalog.
- **Step 2 — Generation** uses structured output (`outputSchema = Plan`) so the
  model returns parseable JSON, not prose. `toolChoice`/`jsonMode` per
  [ModelProvider](12-core-contracts.md#12-6-contract-1-modelprovider).
- **Steps 3–4 — Validation** are deterministic (§13.4).
- **Step 5 — Admission** freezes the plan version and partitions the goal budget
  across steps (proportional to declared step guards, with headroom reserved for
  re-planning — default **15% of goal budget reserved**).

---

## 13.4 Validation

Two gates, both deterministic; a plan is `Validated` only if both pass.

**Structural (schema) validation:** the generated JSON conforms to the `Plan`
schema (types, required fields, enum membership). Failure → repair (§13.5).

**Semantic validation** (each a hard check):
1. **Acyclicity** — topological sort succeeds; else reject (`PLAN_CYCLIC`).
2. **Binding integrity** — every `FromStep` references an existing step + output,
   and a matching `DataDep` edge exists; no dangling refs.
3. **Reachability** — every step is reachable; no orphan/dead steps.
4. **Target existence & permissions** — every `target` exists in the catalog and
   the acting principal is permitted to use it (`allowedTools`, capabilities).
5. **Budget fit** — Σ step `maxTokens`/`maxCost` ≤ `PlanBudget` (minus reserve);
   `maxSteps`/`maxDelegationDepth` not exceeded.
6. **Side-effect policy** — any `Dangerous` step has a corresponding `Human`
   checkpoint step gating it, or validation fails (`UNGATED_DANGEROUS_STEP`).

Semantic failure that repair cannot fix → `PLAN_UNRESOLVABLE`, escalate to human
(§13.6, §13.8).

---

## 13.5 Repair

Cheap, bounded correction before giving up on a plan.

- **Deterministic repair first** (no model call): drop unreachable steps; add a
  missing `DataDep` edge implied by a `FromStep`; coerce trivially fixable types;
  reject rather than invent missing targets.
- **Generative repair** (one constrained model call): the planner is re-prompted
  with the invalid plan **and the specific validator errors**, asked to return a
  corrected `Plan`. This is far cheaper and more reliable than regenerating blind.
- **Bounded:** at most **`maxRepairAttempts = 2`** (config). Each repair consumes
  from the re-planning reserve. Exhaustion → `PLAN_UNRESOLVABLE`.

---

## 13.6 Partial-failure handling & re-planning

When a step fails (after its own `maxAttempts` retries, §13.7), the engine acts on
the step's `onFailure` policy — this is the core of resilient execution:

| `onFailure` | Behaviour |
|---|---|
| `Skip` (only if `optional`) | Mark `Skipped`; downstream steps that depended on it get a null/absent input; continue. |
| `Fail` | Fail the goal immediately (fail-fast for critical steps). |
| `Escalate` | Pause the goal; raise a human checkpoint; resume on response. |
| `Replan` (default) | Trigger **incremental re-planning** (below). |

**Incremental re-planning (bounded, the key anti-runaway mechanism):**
1. Preserve all `Succeeded` steps and their outputs (never re-do committed work;
   respects the effect ledger, §15).
2. Re-invoke the planner with: the original goal, the current plan, **what failed
   and why**, completed outputs, and **remaining budget**.
3. The planner returns a new plan **version** covering only the unfinished
   frontier. Validate (§13.4) and continue.
4. **Global re-plan cap:** `maxReplans = 3` per goal (config). Each re-plan must
   make measurable progress (≥1 new step reaches `Succeeded`) or it counts double.
   Exceeding the cap → `GOAL_UNRESOLVABLE`, escalate.
5. Re-planning draws from the reserved budget; if the reserve is exhausted, no
   re-plan — escalate instead. **Re-planning can never itself cause a budget
   overrun** (closes the runaway-planning risk).

---

## 13.7 Execution lifecycle

The engine (deterministic) drives the validated DAG:

```mermaid
stateDiagram-v2
    [*] --> Validated
    Validated --> Executing: admit
    Executing --> Executing: step Ready→Running→Succeeded (schedule next ready)
    Executing --> Replanning: step Failed & onFailure=Replan
    Replanning --> Executing: new version validated
    Executing --> Paused: Human checkpoint / Escalate
    Paused --> Executing: approval / input
    Executing --> Completed: all required steps Succeeded
    Executing --> Failed: onFailure=Fail or caps exceeded
    Executing --> Cancelled: ctx.cancel
    Paused --> Cancelled: timeout / abort
```

- **Scheduling:** a step becomes `Ready` when all its inbound `DataDep`/`OrderDep`
  steps are `Succeeded`/`Skipped`. Ready steps with no mutual dependency run
  **in parallel** on the worker pool (concurrency capped by `PlanBudget` and per-
  tenant limits, [Capacity §16](16-capacity-and-cost-model.md)).
- **Per-step execution:** dispatch to Agent/Tool via the contracts (§12) with a
  `RequestContext` carrying the step's `guard` as deadline/budget; retries on
  `retryable` errors up to `maxAttempts` with backoff+jitter, all inside the step
  timeout.
- **Checkpointing:** after every step transition the engine persists plan+step
  state via the transactional outbox ([ADR-0016](../adr/0016-durable-resumable-workflows.md)),
  so a crash resumes from the last committed state.
- **Every transition emits an event** (`step.started/succeeded/failed`,
  `plan.created`, `replan.triggered`) for observability/cost/replay.

---

## 13.8 Termination conditions

The engine **always** terminates in one of these states — there is no unbounded
loop. Termination is guaranteed by monotonic budget/step consumption + hard caps:

| Terminal state | Trigger |
|---|---|
| **Completed** | All non-optional steps `Succeeded`. |
| **Failed** | A `Fail`-policy step failed, or a cap tripped with no recovery. |
| **Cancelled** | `ctx.cancel` (user abort / parent / policy). |
| **Escalated→(resolved\|abandoned)** | Human checkpoint answered, or checkpoint timeout (default 24 h) → abandoned=Failed. |

**Hard stop caps (any one ends the goal):** `PlanBudget.maxTokens`,
`.maxCost`, `.deadline`, `.maxSteps`, `maxReplans`, `maxDelegationDepth`. These are
enforced by the engine and the Model Router budget, independent of LLM behaviour —
the LLM cannot vote to continue past them. This is what makes "infinite planning /
token exhaustion" structurally impossible rather than prompt-discouraged.

---

## 13.9 Budget constraints (summary)

- Goal budget → partitioned to steps at admission, with a **re-plan reserve**
  (default 15%).
- Step budget enforced via `RequestContext` deadline + `BudgetHandle`; a step that
  would exceed its `maxCost` is stopped with `BUDGET_EXCEEDED`.
- Cross-checked against Cost & Metering ([ADR-0014](../adr/0014-cost-tracking-and-budget-enforcement.md));
  a tenant/goal budget breach halts scheduling of new steps and escalates.

---

## 13.10 Failure recovery (planner-specific)

| Failure | Recovery |
|---|---|
| Planner returns invalid JSON | Repair §13.5 (deterministic → generative) |
| Planner returns semantically invalid plan | Repair, then `PLAN_UNRESOLVABLE` → escalate |
| Planner model unavailable | Router failover to another model (§12.6); if none, retry within deadline, else escalate |
| Plan valid but a step keeps failing | Step retries → `onFailure` → bounded re-plan → cap → escalate |
| Crash mid-execution | Resume from last checkpoint; in-flight step re-run under idempotency rules (§15) |
| Re-plan loop (no progress) | `maxReplans` progress rule → `GOAL_UNRESOLVABLE` → escalate |

Everything that "gives up" gives up **into a human escalation**, never into a
silent hang or an unbounded spend.

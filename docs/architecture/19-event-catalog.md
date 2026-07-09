# 19 — Event Catalog

**Phase 2 / M3.** Closes readiness-review **M3** (event names only, no payloads/
registry). Defines the canonical event envelope, the full catalog with payload
schemas, correlation/causation, ordering/delivery/replay, retention, dead-letter,
schema evolution, and ownership. Recorded in
[ADR-0028](../adr/0028-event-schema-and-evolution.md); builds on
[Event Flow §11](02-system-architecture.md#11-event-flow) and
[ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md).

---

## 19.1 Envelope (every event)

All events share one envelope; the `type`-specific `payload` is versioned
independently. Persisted in `outbox_event` ([§17.3](17-data-architecture.md#173-core-schema-specification-ddl)).

```jsonc
{
  "id": "evt_…",                 // unique; consumers dedupe on this (idempotency)
  "type": "step.succeeded",      // dotted name (§19.2)
  "schema_ver": 1,               // payload schema version for this type (§19.9)
  "tenant_id": "ten_…",
  "occurred_at": "2026-07-09T12:00:00.123Z",
  "correlation_id": "gol_…",     // the goal — groups all events of one goal (§19.4)
  "causation_id": "evt_…",       // the event that directly caused this one (§19.4)
  "trace_id": "…",               // W3C trace, links to spans (§22)
  "actor": { "kind": "Agent", "id": "research" },   // Principal
  "partition_key": "gol_…",      // ordering key (§19.5)
  "payload": { }                 // type-specific, schema below
}
```

Envelope fields are **frozen** ([§27](27-architecture-freeze.md)); only `payload`
evolves per type.

---

## 19.2 Naming convention

`<aggregate>.<past-tense-verb>` (or `<aggregate>.<entity>.<verb>`), lowercase,
dotted. Events are **facts that already happened** — always past tense. Categories
(from [§11](02-system-architecture.md#11-event-flow)):

- **Lifecycle:** `session.created`, `goal.received`, `plan.created`,
  `plan.replanned`, `step.started`, `step.succeeded`, `step.failed`,
  `step.skipped`, `goal.completed`, `goal.failed`, `goal.cancelled`.
- **Capability:** `model.called`, `model.responded`, `tool.called`,
  `tool.returned`, `agent.delegated`, `memory.written`, `memory.conflict`,
  `kb.retrieved`, `effect.intended`, `effect.committed`, `effect.compensated`.
- **Governance:** `cost.recorded`, `budget.exceeded`, `policy.violated`,
  `human.checkpoint.requested`, `human.checkpoint.resolved`, `audit.*`,
  `audit.erasure.completed`.
- **Control:** `workflow.checkpoint`, `retry.scheduled`, `deadletter.produced`.

---

## 19.3 Catalog (payload schemas)

Representative, most-load-bearing events. Each `payload` is a versioned JSON
Schema; `schema_ver` starts at 1.

| Event | Owner | Payload (key fields) | Consumers |
|---|---|---|---|
| `goal.received` | Orchestrator | `{ goal_id, session_id, goal, budget }` | Planner, Cost, Obs |
| `plan.created` | Workflow | `{ goal_id, plan_id, version, step_count }` | Obs, UI |
| `plan.replanned` | Workflow | `{ goal_id, plan_id, from_version, to_version, reason }` | Obs, Cost |
| `step.started` | Workflow | `{ goal_id, step_id, kind, target, attempt }` | Obs, UI |
| `step.succeeded` | Workflow | `{ goal_id, step_id, output_ref, usage, cost }` | Cost, Obs, UI |
| `step.failed` | Workflow | `{ goal_id, step_id, error:{code,category,retryable}, attempt }` | Obs, Alerting |
| `model.called` | Router | `{ goal_id, step_id, provider, model, tokens_in, tokens_out, cost, latency_ms, routed_reason }` | Cost, Obs, Eval |
| `tool.called` | Tool Runtime | `{ goal_id, step_id, name, call_id, side_effect_class }` | Obs, Audit |
| `effect.intended` | Workflow | `{ goal_id, step_id, idem_key, tool_name, class }` | Audit |
| `effect.committed` | Workflow | `{ goal_id, step_id, idem_key, external_ref }` | Audit, Cost |
| `memory.written` | Session | `{ goal_id, key, version, trust }` | Obs |
| `memory.conflict` | Session | `{ goal_id, key, writers:[Principal], policy }` | Orchestrator (reconcile) |
| `kb.retrieved` | Knowledge | `{ goal_id, step_id, query_hash, chunk_ids, scores }` | Eval, Obs |
| `cost.recorded` | Cost | `{ scope, scope_id, amount_micros, tokens, estimated }` | Budgeting, Dashboards |
| `budget.exceeded` | Cost | `{ scope, scope_id, limit_micros, action }` | Router, Alerting, UI |
| `human.checkpoint.requested` | Orchestrator | `{ goal_id, checkpoint_id, kind, context_ref }` | UI, Notifications |
| `human.checkpoint.resolved` | Orchestrator | `{ goal_id, checkpoint_id, decision }` | Workflow |
| `policy.violated` | Policy | `{ goal_id?, rule, principal, action }` | Audit, Alerting |
| `deadletter.produced` | Bus infra | `{ original_event_id, type, reason, delivery_count }` | Ops/Alerting |

The complete machine-readable catalog lives in a **schema registry** (§19.9); this
table is the human index.

---

## 19.4 Correlation & causation IDs

- **`correlation_id` = the `goal_id`.** Every event produced while working a goal
  shares it → one query reconstructs the whole goal timeline (observability,
  replay, audit).
- **`causation_id` = the id of the event that directly triggered this one**, giving
  a **causal DAG** of events (which model call led to which tool call led to which
  effect). Together they let us answer "why did this happen?" precisely — the
  foundation for debugging non-deterministic multi-agent runs (review R3).
- **`trace_id`** links the event stream to distributed traces/spans (§22) so logs,
  metrics, traces, and events all join on the same keys.

---

## 19.5 Ordering guarantees

- **Per-`partition_key` (per-goal) ordering** is guaranteed: the broker partitions
  by `partition_key` and a single consumer processes a partition in order
  ([ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md)). Within a goal,
  `step.started` precedes its `step.succeeded`.
- **No global total order** is assumed or provided (unnecessary and unscalable).
- Consumers that need cross-goal ordering use `occurred_at` + causation, tolerating
  skew.

---

## 19.6 Delivery guarantees

- **At-least-once** with **idempotent consumers** (dedupe on `id`). Exactly-once
  cross-process is not attempted ([ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md)).
- **Transactional outbox:** producers write `outbox_event` in the same DB
  transaction as the state change; a relay publishes to the broker and marks
  `published_at`. No lost or phantom events.
- **Consumer groups** with independent offsets so a slow consumer (e.g., Eval)
  doesn't block a fast one (e.g., UI stream).

---

## 19.7 Replay rules

- The `outbox_event` log (+ archived partitions) is the **replay source**. Replay
  is by `correlation_id` (one goal), `type`, or time range.
- Replay is used for: rebuilding a read model, back-filling a new consumer,
  debugging (full step-level reconstruction), and recovering a downstream store.
- **Replay safety:** because consumers are idempotent and effects are
  ledger-guarded ([§15](15-side-effects-idempotency.md)), replaying lifecycle
  events **does not re-execute side effects** — replay drives read models, never
  re-actuation. This is a normative rule.

---

## 19.8 Retention & dead-letter

- **Retention:** `outbox_event` partitions retained **30 days** after `published_at`
  then dropped ([§17.10](17-data-architecture.md#1710-data-lifecycle--retention-by-classification)); the
  **audit subset** (`audit.*`) is copied to the immutable audit store with 400-day+
  retention.
- **Dead-letter:** an event a consumer `nack`s more than **N=5** times (poison) is
  moved to a **dead-letter queue** with the failure reason and a `deadletter.produced`
  event; DLQ has alerting + a replay tool to re-inject after a fix.

---

## 19.9 Schema evolution & registry

- Every event `type` has a **JSON Schema** in a **schema registry** (the source of
  truth; CI validates producers/consumers against it).
- **Compatible evolution (same `type`, `schema_ver`+1):** add optional fields; add
  enum values consumers may ignore. **Consumers MUST ignore unknown fields**
  (same "ignore-unknown" rule as contracts, [§12.9](12-core-contracts.md#129-versioning-strategy--compatibility-guarantees)).
- **Breaking change:** a **new event type** (e.g., `step.succeeded.v2`) — never a
  silent breaking change to an existing type. Old and new run in parallel through a
  deprecation window; producers dual-emit if needed.
- CI **schema-compatibility check** fails a PR that breaks an event schema (a
  release gate, [§23](23-evaluation-framework.md), [§27](27-architecture-freeze.md)).

---

## 19.10 Event ownership

- **Exactly one service publishes each event `type`** (the aggregate owner in
  [§17.1](17-data-architecture.md#171-domain-model--aggregate-boundaries)). No two
  services emit the same type — prevents schema drift and ambiguous semantics.
- Ownership is registered alongside the schema; a producer emitting a type it does
  not own fails the CI ownership check.
- Consumers are many and decoupled; adding a consumer requires no producer change.

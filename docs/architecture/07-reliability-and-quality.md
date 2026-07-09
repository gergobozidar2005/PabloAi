# 07 — Reliability & Quality

Covers spec sections **29–31**: Failure Recovery Strategy (§29), Testing Strategy
(§30), CI/CD Recommendations (§31). (The Plugin/Agent Marketplace is a Core
Capability covered in [Extensibility](06-extensibility.md), not a numbered
deliverable.)

---

## 29. Failure Recovery Strategy

An agent platform fails in more ways than a CRUD app: providers rate-limit and
error, tools time out, agents loop, and workflows run for minutes to hours across
process restarts. Recovery is designed in, per failure class.

### Failure taxonomy & response

| Failure | Detection | Response |
|---|---|---|
| **Transient provider error / timeout / rate-limit** | Router telemetry, timeouts | Retry with exponential backoff + jitter; **failover** to another model/provider; circuit-breaker to stop hammering a sick provider |
| **Tool failure / timeout** | Tool runtime timeouts | Retry if idempotent; else surface to agent to adapt/replan; sandbox killed & cleaned |
| **Agent loop / runaway cost** | Loop guard, budget caps, deadlines | Hard stop the step/goal; escalate to human; record why |
| **Bad/malformed model output** | Output schema validation | Re-ask with correction, or fall back to a stronger model, or fail the step cleanly |
| **Worker crash mid-step** | Missing heartbeat / lease expiry | Another worker resumes from the last **checkpoint** (idempotent step re-execution) |
| **Whole-service outage** | Health checks, SLO burn | Redundant stateless replicas; queue absorbs backlog; graceful degradation of non-critical features |
| **Datastore outage** | Health checks | HA/replicas; the durable event log + outbox prevent state loss; reads may degrade to cache |
| **Cell/region outage** | Global router health | Isolate blast radius to one cell; route new work elsewhere where possible; residency permitting |
| **Poison event** | Consumer failures | Dead-letter queue + replay after fix |

### Core reliability mechanisms

- **Durable, resumable workflows.** The Workflow Engine persists plan + step
  state and **checkpoints** after each step. A crash resumes from the last
  checkpoint. Re-execution is made safe **not** by assuming steps are idempotent
  (they often aren't — they send email, charge cards, write files) but by the
  **effect ledger**: every external effect is guarded by a deterministic
  idempotency key and a two-phase `Intended`→`Committed` protocol so a resumed
  step either skips an already-committed effect or reconciles an ambiguous one —
  never double-acts. Full model in
  [15 — Side-Effects & Idempotency](15-side-effects-idempotency.md)
  ([ADR-0023](../adr/0023-effect-ledger-and-idempotency.md)). This is how
  long-running goals survive restarts (FR-5).
- **Transactional outbox** so state and its events commit atomically — no lost
  work, no phantom side-effects. (See [Event Flow](02-system-architecture.md#11-event-flow).)
- **Timeouts, retries, and circuit breakers everywhere** an external call
  happens (models, tools, MCP, APIs) — with **budgets on retries** so recovery
  never becomes its own cost bomb.
- **Bulkheads**: per-tenant concurrency caps and isolated worker pools so one
  tenant's or one tool's failure can't exhaust shared capacity.
- **Graceful degradation**: if memory/KB is unavailable, the system still answers
  (with less context) rather than failing hard; if the preferred model is down,
  it uses a fallback; the user is told when running degraded.
- **Human escalation** as a recovery path: when the system can't safely proceed
  (budget hit, ambiguous failure, needs approval), it pauses and asks — a
  feature, not a fault.

### Disaster recovery

- Documented **RPO/RTO per data class** (workflow state RPO≈0; operational data
  higher). Tested backups/restores; cell isolation limits blast radius; runbooks
  for region loss.

See [ADR-0016](../adr/0016-durable-resumable-workflows.md).

---

## 30. Testing Strategy

Testing must cover both **deterministic software** (the platform) and
**non-deterministic AI behavior** (agents/models/RAG). Two different disciplines.

### The pyramid (deterministic core)

| Level | Scope | Notes |
|---|---|---|
| **Unit** | Pure logic: router scoring, policy decisions, chunking, planners' deterministic parts | Fast, majority of tests; **≥80% coverage of core** (NFR) |
| **Contract** | Every implementation of `ModelProvider`/`Tool`/`Agent`/`MemoryStore` satisfies its interface's shared test suite | A single "provider conformance" suite runs against all providers; likewise tools/agents. This is what keeps plugins interchangeable |
| **Integration** | Service + real datastores (ephemeral Postgres/Redis/broker) | Isolation tests: **assert no cross-tenant access** is possible |
| **End-to-end** | Critical journeys (J1–J5) through the API | Run against a stack with **mocked/recorded model providers** for determinism |

### Testing the non-deterministic parts (AI-specific)

- **Model providers are mocked/recorded by default** in CI (record-replay of real
  responses) so tests are deterministic and free; a **nightly "live" suite** runs
  against real providers to catch drift.
- **Eval suites** (treated like tests) for agent/RAG quality:
  - RAG: retrieval recall/precision, answer **faithfulness/groundedness**,
    citation correctness against a curated set.
  - Agents: task-success rate on a benchmark of representative goals; scored by
    programmatic checks and/or an LLM-judge with human-audited samples.
  - **Regression gates**: a change that drops task-success or faithfulness below a
    threshold, or **raises cost** beyond budget, fails CI.
- **Adversarial/red-team tests**: prompt-injection corpora, jailbreak attempts,
  malicious tool outputs — assert guardrails hold (no scope escalation, untrusted
  content stays boundary-tagged).
- **Property/fuzz tests** on parsers, chunkers, and tool schemas.
- **Load/chaos tests**: provider-failure injection, worker kills mid-step (assert
  resume), rate-limit storms.

### Test data & environments

- Ephemeral, seeded test tenants; synthetic PII only. No real user data in tests.
- Golden datasets for eval, versioned alongside code.

See [ADR-0017](../adr/0017-testing-including-ai-evals.md).

---

## CI/CD Recommendations (§31)

### Pipeline stages (every change)

```mermaid
flowchart LR
    PR[PR] --> LINT[Lint · format · typecheck]
    LINT --> SEC[Security: SAST · deps · secret-scan · SBOM]
    SEC --> UNIT[Unit + contract tests]
    UNIT --> INT[Integration tests\nephemeral datastores]
    INT --> EVAL[AI eval gate\nquality + cost thresholds\nrecorded providers]
    EVAL --> BUILD[Build + sign images]
    BUILD --> STAGE[Deploy to staging\nsmoke + E2E + synthetic probes]
    STAGE --> CANARY[Canary → progressive rollout]
    CANARY --> PROD[Production]
    NIGHTLY[Nightly: live-provider evals · load/chaos · full E2E] -.-> EVAL
```

### Principles

- **Trunk-based, small PRs, fast pipeline** (< ~15 min to the eval gate) so the
  team ships continuously; heavier suites run nightly.
- **Everything gated**: no merge without passing security + tests + the AI eval/
  cost gate. Coverage and eval thresholds are enforced, not advisory.
- **Immutable, signed artifacts** with SBOM and provenance; the same image
  promotes staging→prod (build once).
- **Migrations run automatically & safely** (expand→migrate→contract), reversible.
- **Progressive delivery**: canary with automated rollback on SLO/error-budget
  burn; **feature flags** decouple deploy from release.
- **IaC in the same pipeline**: infra changes reviewed and applied through CI, not
  by hand.
- **Preview environments** per PR for meaningful changes (ephemeral cell).
- **Secrets** come from the secrets manager in CI too; never in the repo or logs
  (enforced by secret-scanning as a hard gate).
- **Plugin CI** (V2): the marketplace submission pipeline reuses these stages
  (validate manifest, static analysis, sandbox behavior test, sign).

See [ADR-0018](../adr/0018-cicd-and-progressive-delivery.md).

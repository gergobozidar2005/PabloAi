# 09 — Risks & Technical Debt

Covers spec sections **33–34**: Risks and Mitigation, Technical Debt Strategy.

---

## 33. Risks and Mitigation

Risks are rated by **Impact × Likelihood** and paired with a mitigation that is
already reflected in the architecture (so mitigation is designed-in, not
aspirational).

### Technical risks

| # | Risk | Impact | Likelihood | Mitigation (where in the design) |
|---|---|---|---|---|
| R1 | **Runaway cost** from agent loops / expensive routing | High | High | Per-goal/agent token & $ budgets enforced by Router; loop/depth guards; cost-regression CI gate ([Cost](05-infrastructure.md#25-cost-optimization-strategy), [Agent Comms](02-system-architecture.md#10-agent-communication-model)) |
| R2 | **Prompt injection / tool-scope escalation** | High | High | **Contained, not solved (residual risk accepted & monitored).** Security boundary is capability enforcement outside the model + human gates on side effects + least privilege; boundary-tagging/detection only *reduce likelihood*. See [§18.1](04-apis-and-security.md#181-prompt-injection-threat-model--honest-posture), [ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md) |
| R3 | **Multi-agent non-determinism** makes debugging/quality hard | High | High | Full step-level event trace + replay; eval gates; bounded hierarchical topology ([Observability](05-infrastructure.md#observability), [Testing](07-reliability-and-quality.md)) |
| R4 | **Provider lock-in / model churn** | High | Medium | `ModelProvider` narrow waist + Router; no vendor names in business logic ([Extensibility](06-extensibility.md#28-model-routing-strategy)) |
| R5 | **Over-engineering** delays value; complexity outruns team | High | Medium | Modular monolith first; defer marketplace/graph/dedicated-vector until needed; "build for the quarter" principle ([ADR-0001](../adr/0001-modular-monolith-over-microservices.md)) |
| R6 | **Distributed-monolith trap** (services that share tables) | High | Medium | Single-writer rule; no cross-service FKs; communicate via events/contracts ([Data Flow](02-system-architecture.md#12-data-flow)) |
| R7 | **Cross-tenant data leak** | Critical | Low/Med | Mandatory `tenant_id` + RLS + repository guard + isolation tests as release gate ([Security](04-apis-and-security.md), [Testing](07-reliability-and-quality.md)) |
| R8 | **Sandbox escape** in code/tool execution | Critical | Low | Strong isolation (gVisor/microVM), egress allow-list, least privilege, no host access ([ADR-0011](../adr/0011-sandboxed-untrusted-execution.md)) |
| R9 | **RAG hallucination / wrong citations** erodes trust | High | Medium | Hybrid retrieval + re-rank + citations; faithfulness eval gate ([RAG](03-data-memory-knowledge.md#14-knowledge-architecture--rag)) |
| R10 | **Vector/DB scale wall** (pgvector) | Medium | Medium | Behind `MemoryStore`/KB interface; measured trigger to add a dedicated vector DB ([DB Strategy](03-data-memory-knowledge.md#15-database-strategy)) |
| R11 | **Provider outage / rate-limit storm** | High | High | Failover, circuit breakers, backoff, caching, budgets on retries ([Failure Recovery](07-reliability-and-quality.md#29-failure-recovery-strategy)) |
| R12 | **Lost long-running workflow state** on crash | High | Low | Durable checkpoints + transactional outbox + idempotent steps ([ADR-0016](../adr/0016-durable-resumable-workflows.md)) |
| R13 | **Contract instability** breaks plugins/ecosystem | Medium | Medium | SemVer contracts, conformance test suites, deprecation windows ([Extensibility](06-extensibility.md)) |

### Product / organizational / external risks

| # | Risk | Mitigation |
|---|---|---|
| R14 | **Scope sprawl** (13 agents, 2 marketplaces, everything at once) | Ruthless roadmap phasing; MVP = 3 agents; capabilities gated by real demand ([Roadmap](10-roadmap.md)) |
| R15 | **Fast-moving ecosystem** (frameworks/standards/models change) | Own the core; keep everything behind interfaces; adopt standards (MCP/OTel) not niche frameworks |
| R16 | **Regulatory/privacy exposure** | Local-first + residency + deletion/export + audit designed-in ([Privacy](04-apis-and-security.md#19-privacy-considerations)) |
| R17 | **Key-person / knowledge silos** | ADRs capture the "why"; docs-as-code; contract-first reduces tribal knowledge |
| R18 | **Cost of running evals/live tests** | Recorded providers by default; live/nightly suites bounded; sampling |
| R19 | **Talent/hiring for niche stack** | Mainstream defaults (Python/TS, Postgres, k8s, OTel) chosen partly for hireability |

### Top 5 to watch from day one

**R1 (cost), R2 (injection), R3 (non-determinism/debuggability), R5
(over-engineering), R7 (tenant isolation).** These are the ones most likely to
sink the project if neglected; the architecture front-loads mitigations for each.

---

## 34. Technical Debt Strategy

Debt is inevitable and sometimes correct (deliberate, to ship). The goal is to
make debt **visible, intentional, and paid down on purpose** — not to pretend it
won't exist.

### Taxonomy we track

- **Deliberate/prudent** — a conscious shortcut to hit a milestone (e.g., "shared
  DB, no schema-per-tenant yet"). Acceptable **if recorded**.
- **Deliberate/reckless** — shortcut with no plan to repay. Not allowed.
- **Inadvertent** — discovered later (a leaky abstraction, a wrong model).
  Handled by refactoring.
- **Bit-rot** — dependency/model/standard drift. Handled by upkeep cadence.

### Practices

1. **Debt register.** Every deliberate shortcut is logged (issue tagged
   `tech-debt`) with: what, why, the risk it carries, and the **trigger** that
   should force repayment (a metric, a scale threshold, a date). Debt without a
   trigger is reckless debt.
2. **Architecture is protected by contracts + tests.** The narrow-waist contracts
   and conformance/isolation tests mean most shortcuts stay *inside* a component
   and don't metastasize across the system. This is the single biggest debt
   control.
3. **ADR supersession, not silent drift.** When a decision changes, a new ADR
   supersedes the old one (status `Superseded by`), so the current truth is always
   discoverable and the reasoning is preserved.
4. **Boy-scout + budgeted paydown.** Small cleanups ride along with feature work;
   additionally a **fixed fraction of each cycle (~15–20%)** is reserved for debt
   paydown and upkeep (dependency bumps, migration completion, flaky-test fixes).
5. **Trigger-driven repayment for the known deferrals.** The architecture
   deliberately defers several things; each has an explicit trigger:

   | Deferred item | Repayment trigger |
   |---|---|
   | Modular monolith → extract services | A module's scaling/deploy needs diverge from the whole ([ADR-0001](../adr/0001-modular-monolith-over-microservices.md)) |
   | pgvector → dedicated vector DB | Measured recall/latency/scale limit ([DB](03-data-memory-knowledge.md#15-database-strategy)) |
   | Shared-DB tenancy → schema/db-per-tenant | Enterprise/regulated tenant onboards ([DB](03-data-memory-knowledge.md#multi-tenancy-at-the-data-layer)) |
   | In-proc bus → broker | Second deployable / multi-node ([ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md)) |
   | No marketplace → marketplace | Third-party demand + trust pipeline ready ([ADR-0015](../adr/0015-marketplace-deferred-but-seams-built.md)) |
6. **Quality ratchets.** Coverage, eval, and cost thresholds only move up; a
   regression fails CI. This prevents slow erosion (the most dangerous debt).
7. **Regular architecture review.** A lightweight quarterly review checks the ADRs
   against reality, prunes stale debt, and re-prioritizes triggers.

**Golden rule:** we take on debt *deliberately and visibly to buy speed*, and we
never let debt cross a component boundary. Contracts + tests + the register are
what make that rule enforceable rather than a slogan.

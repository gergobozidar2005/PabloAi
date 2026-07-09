# PabloAI — Architecture Readiness Review v1.0

**Reviewer:** Independent enterprise readiness board (Principal/Staff/Security/
Cloud/SRE/DevSecOps/CTO-advisory).
**Scope:** `README.md`, `docs/architecture/01–11`, `docs/adr/0001–0020`.
**Question:** *Can a professional team begin implementation today without
introducing significant architectural risk?*

> **Status:** the six **P0 blockers** below were subsequently closed by the
> [Architecture Hardening Sprint — Phase 1](../architecture/12-core-contracts.md)
> (docs 12–16, ADRs 0021–0025). Resolution pointers are in the
> [P0 addendum](#p0-resolution-addendum). Major/minor items remain open for the
> pre-MVP phase.

---

## Verdict (v1, before hardening): APPROVED WITH CHANGES

The architecture direction is sound and well-reasoned; nothing requires redesign.
But the corpus, despite claiming to be "detailed enough to implement without major
decisions," was **architecture-level prose with no implementable artifacts** — no
interface signatures, data schemas, API/event contracts, or capacity numbers — and
the hardest AI-specific parts (planning, memory concurrency, side-effect
idempotency, prompt injection, cost) were underspecified or overclaimed. Not
implementation-ready as written; not rejectable either. Path to green = close the
P0 set.

## Scores (v1)

| Dimension | Score |
|---|---|
| Architecture | 68 / 100 |
| Production Readiness | 44 / 100 |
| AI Readiness | 50 / 100 |
| Security | 58 / 100 |
| Scalability | 66 / 100 |
| Maintainability | 80 / 100 |
| Developer Experience | 52 / 100 |

## Critical Issues (P0 — must fix before implementation)

- **C1 — Contracts are prose, not contracts.** The five core interfaces existed
  only as one-line pseudo-signatures: no request/response types, streaming
  semantics, error model, timeout/cancellation, or versioning. Nothing to
  implement or conformance-test against.
- **C2 — Planning Engine is a black box and its approach was undecided (OQ-6).**
  No plan representation, validation, re-planning, or termination — for the
  system's central control component.
- **C3 — Multi-agent working-memory concurrency unaddressed.** Parallel steps +
  shared blackboard with no consistency/conflict model = latent correctness bug.
- **C4 — Idempotency asserted for non-idempotent steps.** Durable-resume rested on
  "steps are idempotent," false for email/payments/files driven by a
  non-deterministic model. Resume-as-specified would double-act.
- **C5 — No numbers.** NFR/capacity/cost targets asserted with no workload model or
  derivation, plus an internal contradiction (≤150 ms orchestration budget vs.
  per-query cross-encoder re-rank).
- **C6 — Prompt injection overclaimed as solved.** "Boundary-tagging" presented as
  a control; it is not. False assurance on a critical risk.

## Major Issues (fix before MVP) — still open

M1 no data model/ERD · M2 no API contract/error taxonomy · M3 no event payload
schemas/registry · M4 RLS-with-pooling landmine · M5 embedding-model migration
unplanned · M6 prompt architecture absent · M7 context/token-budget mechanism
hand-waved · M8 secrets-in-sandbox exfiltration · M9 unrealistic MVP scope, no team
model · M10 SQLite-smallest-profile vs. pgvector contradiction · M11 model
quality-registry circular/undefined · M12 DR/RPO/RTO & eval/cost thresholds
promised-not-provided.

> **Partial credit from the hardening sprint:** M4 (RLS/pooling pattern) and M8
> (egress broker) are now addressed in [§16.6](../architecture/16-capacity-and-cost-model.md#166-storage--database-sizing)
> and [§18.2](../architecture/04-apis-and-security.md#182-secrets-and-the-egress-broker);
> M5 has a quantified trigger in §16.6. M1–M3, M6, M7, M9–M12 remain open.

## Minor Issues — status

N1 §31 numbering defect (CI/CD mislabeled as Marketplace) — **fixed** in the
sprint. N2 premature no-FK rule · N3 Finance-agent liability not risk-flagged · N4
no glossary · N5 no deprecation-window (**now defined**, ADR-0024) · N6 human-in-
the-loop unmodeled · N7 WCAG/i18n unowned — remain open.

## Missing ADRs (v1)

Planning · prompt management · context/token budget · memory concurrency ·
idempotency/side-effects · data model · API error taxonomy · event schema/registry
· embedding versioning · chunking · tenancy isolation level · secrets brokering ·
KMS/encryption · rate-limiting · retention/deletion · threat model · model-quality
scoring · agent-recursion limits · DR RPO/RTO · capacity/cost · observability
retention/PII · A2A/MCP-server interop.

> Sprint closed: planning (0021), memory concurrency (0022), idempotency (0023),
> contract conventions (0024), injection posture (0025). The remainder are the
> pre-MVP backlog.

## Missing Documents (v1)

Interface reference · data-model/ERD · OpenAPI · event catalog · threat model ·
capacity & cost model · SRE runbooks/DR · prompt architecture · NFR test plan with
thresholds · glossary · local-dev guide.

> Sprint delivered: Interface Reference (doc 12), Capacity & Cost Model (doc 16),
> plus planning/memory/effects specs (13–15).

## Hidden Risks

"Implementation-ready" false confidence · hand-rolled core vs. ecosystem velocity ·
pgvector one-way-door migration · cost blowup from quality features · non-
determinism debugging tax · eval-maintenance debt · memory/learning regulatory
exposure.

## Technical Debt Forecast

Highest-leverage debt sites, earliest first: contract layer · planning engine ·
context/token management · memory consolidation & concurrency · RLS/tenancy ·
cost/quality routing · API/event schema churn.

## Recommendation

Complete the six P0 items in a focused 2–4 week hardening sprint (bounded,
spec-level, no redesign), then re-review. Do not begin implementation on prose
contracts.

---

## P0 Resolution Addendum

Recorded after the Architecture Hardening Sprint — Phase 1.

| P0 | Resolution | Artifact |
|---|---|---|
| C1 | Five contracts specified as language-neutral typed interfaces with shared `RequestContext`, streaming, one error taxonomy, deadlines, cancellation, SemVer + conformance suites | [doc 12](../architecture/12-core-contracts.md), [ADR-0024](../adr/0024-core-contract-conventions.md) |
| C2 | Constrained generative planning: LLM-generated, schema-validated DAG; deterministic validate/execute; bounded repair & re-planning; guaranteed termination (OQ-6 resolved) | [doc 13](../architecture/13-planning-engine.md), [ADR-0021](../adr/0021-planning-engine-strategy.md) |
| C3 | Single-owner keys + OCC + typed merge; causal + read-your-writes; fenced leases; provenance/poisoning resistance; recovery | [doc 14](../architecture/14-working-memory-consistency.md), [ADR-0022](../adr/0022-working-memory-consistency.md) |
| C4 | Effect ledger + two-phase Intended→Committed protocol keyed by deterministic idempotency key; per-domain semantics; effectively-once (honestly scoped) | [doc 15](../architecture/15-side-effects-idempotency.md), [ADR-0023](../adr/0023-effect-ledger-and-idempotency.md) |
| C5 | Workload model, sizing arithmetic, reconciled performance budgets (re-rank separated from the 150 ms budget), cost model with numbers | [doc 16](../architecture/16-capacity-and-cost-model.md) |
| C6 | Injection restated as unsolved/contained; capability enforcement is the boundary; residual risk documented; egress broker for secrets | [§18.1–18.2](../architecture/04-apis-and-security.md#181-prompt-injection-threat-model--honest-posture), [ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md) |

See the [Hardening Sprint — Phase 1 self-review](hardening-sprint-phase1.md) for
per-P0 resolution, confidence levels, and residual risk.

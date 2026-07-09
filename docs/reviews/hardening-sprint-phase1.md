# Architecture Hardening Sprint — Phase 1 Completion & Self-Review

Closes the six **P0 blockers** from the
[Architecture Readiness Review v1](architecture-readiness-review-v1.md). Scope was
strictly *harden, do not redesign*: the existing architecture, ADRs, and design
philosophy are preserved; changes were limited to eliminating architectural
uncertainty.

## Deliverables produced

| Type | Artifact |
|---|---|
| Spec | [12 — Core Contracts](../architecture/12-core-contracts.md) |
| Spec | [13 — Planning Engine](../architecture/13-planning-engine.md) |
| Spec | [14 — Working Memory Consistency](../architecture/14-working-memory-consistency.md) |
| Spec | [15 — Side-Effects & Idempotency](../architecture/15-side-effects-idempotency.md) |
| Spec | [16 — Capacity & Cost Model](../architecture/16-capacity-and-cost-model.md) |
| Rewrite | [§18.1 Prompt injection posture](../architecture/04-apis-and-security.md#181-prompt-injection-threat-model--honest-posture) + [§18.2 Egress broker](../architecture/04-apis-and-security.md#182-secrets-and-the-egress-broker) |
| ADRs | [0021](../adr/0021-planning-engine-strategy.md) · [0022](../adr/0022-working-memory-consistency.md) · [0023](../adr/0023-effect-ledger-and-idempotency.md) · [0024](../adr/0024-core-contract-conventions.md) · [0025](../adr/0025-prompt-injection-posture-capability-boundary.md) |
| Consistency | §31 numbering fixed (docs 06/07); OQ-6 marked resolved (doc 11); R2 injection re-rated (doc 09); latency NFR reconciled (doc 01); cross-links added (docs 02/03/07) |

## Per-P0 self-review

### C1 — Core contracts as prose, not implementable
- **Resolution:** five contracts specified as language-neutral typed interfaces
  with a shared `RequestContext` (tenancy/principal/capabilities/deadline/cancel/
  budget/trace), one streaming model, one error taxonomy, deadline/cancellation
  semantics, SemVer + ignore-unknown rule + deprecation window, and normative
  conformance suites. (doc 12, ADR-0024)
- **Remaining risk:** the IDL is language-neutral; the first real implementation
  may surface a type that needs refinement (esp. multi-modal streaming). Mitigated
  by SemVer + conformance suites catching drift.
- **Confidence:** **High.**

### C2 — Planning Engine unspecified & undecided
- **Resolution:** constrained generative planning — LLM emits a schema-validated
  `Plan` DAG; deterministic engine validates (structural + 6 semantic checks),
  bounded-repairs, executes, and re-plans incrementally under hard caps;
  termination is guaranteed. OQ-6 resolved. (doc 13, ADR-0021)
- **Remaining risk:** planner *quality* (do the LLM's plans succeed often enough?)
  is empirical and tuned M3–M4; the *mechanism* is decided, but success-rate
  thresholds still need real eval data.
- **Confidence:** **High** on mechanism; **Medium** on out-of-the-box plan quality.

### C3 — Working-memory concurrency unaddressed
- **Resolution:** single-owner key namespaces (conflict-free by construction) +
  OCC with typed merge policies for shared keys + causal/read-your-writes
  consistency + fenced leases + provenance/poisoning resistance + recovery. (doc
  14, ADR-0022)
- **Remaining risk:** choosing the right merge policy per shared key is a design
  judgment; a wrong choice (e.g., LWW where Escalate was needed) could hide a
  conflict. Mitigated by defaulting factual keys to `Escalate` and by conformance
  tests.
- **Confidence:** **High.**

### C4 — Idempotency assumed for non-idempotent steps
- **Resolution:** effect ledger + two-phase Intended→Committed protocol keyed by a
  deterministic idempotency key, driven by `SideEffectClass`; reconciliation ladder
  (provider-idempotent replay → lookup → compensation → human escalation);
  effectively-once stated honestly. (doc 15, ADR-0023)
- **Remaining risk:** effects on external systems that offer *neither* idempotency
  keys, status lookup, nor compensation degrade to human gates — safe but adds
  friction/latency; some legacy tools will be hard to wrap.
- **Confidence:** **High** on correctness; **Medium** on how many real-world tools
  support clean reconciliation vs. needing gates.

### C5 — No numbers / internal contradiction
- **Resolution:** explicit workload model → derived request rates → compute/DB/
  Redis/sandbox sizing → reconciled performance budgets (re-rank separated into a
  600 ms retrieval budget, excluded from the 150 ms orchestration budget) → cost
  model with per-goal/per-cell $ figures → self-audit table. (doc 16)
- **Remaining risk:** figures use representative (not live) prices and assumed
  ratios; they are sizing estimates to be recalibrated against real telemetry. The
  *method* is sound; the *inputs* will shift.
- **Confidence:** **High** on internal consistency & method; **Medium** on
  absolute values until telemetry exists.

### C6 — Prompt injection overclaimed
- **Resolution:** restated as unsolved/containable; capability enforcement outside
  the model is the boundary; side effects gated; residual risk documented; egress
  broker closes the secrets-in-sandbox gap (M8). (§18.1–18.2, ADR-0025)
- **Remaining risk:** the residual is real and permanent — in-scope, non-gated harm
  remains possible; this is inherent to LLMs, not a spec defect. Bounded by least
  privilege + gating + audit; recommend local-only routing for sensitive tenants.
- **Confidence:** **High** that the posture is correct and honest; the underlying
  threat is intentionally *managed, not eliminated*.

## Scope discipline check

No redesign occurred. No production code was written. All additions are
specifications/ADRs plus cross-reference edits. No contradictions introduced (§31,
latency, injection, idempotency claims reconciled across affected docs).

## Final answer

### APPROVED WITH CHANGES

**Reasoning.** All six **P0 blockers are closed** to High confidence on mechanism;
an engineering team can now implement the core loop — contracts, planning engine,
working memory, side-effect handling — **without making the major architectural
decisions that were previously missing.** The two residual "Medium" confidences
(planner plan-quality, absolute capacity/cost values) are **empirical calibration**
items, not architectural unknowns — they are resolved by telemetry during M1–M4,
not by more design.

It is **APPROVED WITH CHANGES**, not unconditionally APPROVED, because the P0 set
was scoped to *architecture-blocking* items. The **Major (M1–M3, M6, M7, M9–M12)**
issues remain and are genuinely needed before MVP feature-complete — most are now
*mechanical* (data model/ERD, OpenAPI, event catalog, prompt-architecture doc, DR
numbers, thresholds) and can proceed in parallel with early implementation of the
now-specified core, because they extend the frozen contracts rather than change
them.

**Green-light condition:** teams may begin implementing docs 12–16 immediately.
MVP sign-off additionally requires the P1/Major backlog (a "Phase 2" hardening
pass) — but that no longer blocks *starting*.

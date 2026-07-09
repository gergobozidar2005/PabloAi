# 11 — Open Questions & Recommendations

Covers spec sections **39–40**: Open Questions, Recommendations. (Section 38,
Architecture Decision Records, lives in [`docs/adr/`](../adr/README.md).)

---

## 39. Open Questions

These are decisions deliberately **left open** because they depend on inputs not
yet available (team composition, business model, early user feedback) or on
information best gathered during MVP. Each names who should decide and by when, so
none becomes silent, reckless debt.

### Product & business
- **OQ-1 — Business model & hosting posture.** Primarily managed SaaS,
  self-hosted/open-source, or both? This shapes tenancy investment, marketplace
  monetization, and support model. *Decide before V1 GA (founders/PM).*
- **OQ-2 — Open-source strategy.** Is core open-source (community, trust,
  contribution) with a commercial layer, or closed? Affects license, contract
  governance, and marketplace design. *Decide before public launch (founders).*
- **OQ-3 — Target first vertical.** Dev-tools, research, or personal-assistant
  first? MVP proves the loop generically, but V1 focus sharpens agents/evals.
  *Decide during MVP from user signal (PM).*

### Technical
- **OQ-4 — Primary language commitment.** Python (recommended) vs. TypeScript,
  driven by the founding team's actual skills. *Decide at M0 (tech lead)* — see
  [ADR-0019](../adr/0019-primary-language-python.md).
- **OQ-5 — Agent interoperability standard.** How far to invest in exposing/
  consuming agents over an emerging **A2A** protocol and MCP-as-server, vs. our
  internal contract only. *Track through V1; decide at V2 (architect).*
- **OQ-6 — Planning approach.** ✅ **RESOLVED** by the Architecture Hardening
  Sprint: **constrained generative planning** (LLM generates a schema-validated
  DAG; a deterministic engine validates/executes with bounded re-planning). See
  [13 — Planning Engine](13-planning-engine.md) and
  [ADR-0021](../adr/0021-planning-engine-strategy.md). (Quality tuning of the
  planner prompt remains empirical during M3–M4, but the *approach* is decided.)
- **OQ-7 — "Learning from interactions" scope (FR-24).** How much autonomous
  adaptation is acceptable, and with what human oversight? Bounds must be set with
  safety/trust in mind before enabling. *Decide before Future phase (architect +
  safety).*
- **OQ-8 — Memory consolidation policy.** Exact salience/decay/promotion rules and
  privacy defaults (what is remembered by default?). *Tune during V1 from data.*
- **OQ-9 — Multi-tenancy depth for the first enterprise deal.** When to move from
  shared-DB+RLS to schema/db-per-tenant. *Trigger-driven; decide at first
  regulated tenant.*
- **OQ-10 — Eval ground truth & LLM-judge trust.** How much to rely on LLM-as-
  judge vs. human-labeled golden sets for the CI eval gate. *Decide at M4;
  calibrate continuously.*
- **OQ-11 — Cost of live evals & sandbox fleet at scale.** Operational budget for
  nightly live tests and untrusted-execution capacity. *Revisit at V2.*
- **OQ-12 — Compliance scope & timing.** Which certifications (SOC 2, ISO 27001,
  HIPAA?) and when, driven by target customers. *Decide with first enterprise
  pipeline.*

### Deferred-until-measured (already have triggers in
[Tech Debt §34](09-risks-and-technical-debt.md#34-technical-debt-strategy))
- Dedicated vector DB, graph store, service extraction, Kafka, columnar cost
  store — each waits on a measured threshold, not a guess.

---

## 40. Recommendations

The consolidated guidance a delivery team should carry into implementation.

### Build these first, get them right, change them rarely
1. **The three contracts** (`ModelProvider`, `Tool`, `Agent`) plus `MemoryStore`
   and `EventBus`. They are the narrow waist the entire platform balances on.
   Ship them with conformance test suites at M0.
2. **The event spine + transactional outbox.** Observability, cost, audit,
   recovery, and loose coupling all derive from it.
3. **The security invariants** (sandboxing, tenant isolation, capability tokens,
   audit) — from day one, as release gates, never retrofitted.

### Architectural stances to hold the line on
4. **Modular monolith first;** split to services only on measured need. Resist
   microservices-first — it is the most likely way this project drowns in
   complexity ([ADR-0001](../adr/0001-modular-monolith-over-microservices.md)).
5. **No vendor names in business logic.** Every model call goes through the
   Router; every store/tool/provider is behind an interface. This is the entire
   basis of multi-model and future-proofing.
6. **Local-first and cloud-native from one codebase.** Never add a cloud-only hard
   dependency without a local fallback behind the same interface.
7. **Bound the agents.** Budgets, depth limits, timeouts, and loop guards are not
   optional — they are what separate a product from a demo (and a cost bomb).
8. **Treat all model/tool/retrieved content as untrusted.** Boundary-tag it;
   never let it silently escalate scope.

### Process stances
9. **Evals and cost are tests.** Wire quality + cost regression gates into CI
   from M1; a prompt or model change that regresses either fails the build.
10. **Capture decisions as ADRs; repay debt on triggers.** Keep the "why"
    discoverable and debt visible and intentional.
11. **Ship value every phase.** Each roadmap phase stands alone; avoid the
    "18 months to first user" trap. MVP is 3 agents doing something real, not the
    whole vision.
12. **Prefer maintainability over cleverness, consistently.** The team of 2028 is
    the primary customer of these decisions.

### The single most important recommendation
> **Get the contracts and the invariants right, ship the smallest honest vertical
> slice, and let measured need — not ambition — drive every subsequent split,
> store, and service.** The vision is an AI operating system; the way to reach it
> is a disciplined, well-seamed core that earns each new layer of complexity.

---

### Traceability

Every functional requirement (FR-1…FR-31 in
[Overview §3](01-overview.md#3-functional-requirements)) maps to a component in
[System Architecture](02-system-architecture.md), a phase in
[Roadmap](10-roadmap.md), and — where a real choice existed — an
[ADR](../adr/README.md). Non-functional requirements
([Overview §4](01-overview.md#4-non-functional-requirements)) map to the
Infrastructure, Security, and Reliability documents. A separate team can
implement from here without re-deciding architecture; where they must decide, the
Open Questions above tell them exactly what and when.

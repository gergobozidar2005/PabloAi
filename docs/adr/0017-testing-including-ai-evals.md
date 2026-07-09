# ADR-0017 — Testing includes AI eval & cost gates

**Status:** Accepted

## Context
PabloAI is part deterministic software and part non-deterministic AI behavior.
Traditional tests can't tell us whether a prompt/model/retrieval change made
answers worse, cost more, or became injectable. Model providers are also slow,
costly, and non-deterministic to call in CI.

## Decision
Two complementary disciplines:
1. **Deterministic pyramid** — unit, **contract/conformance** (every provider/tool/
   agent implementation passes its interface's shared suite), integration (with
   ephemeral datastores and **cross-tenant isolation assertions**), and E2E
   through the API. Model providers are **mocked/recorded** by default for
   determinism.
2. **AI eval suites as first-class gates** — RAG faithfulness/recall/citation,
   agent task-success benchmarks, **adversarial/red-team** (injection, jailbreak,
   malicious tool output), and a **cost-regression** check. A change that drops
   quality below threshold or inflates cost **fails CI**. A **nightly live-provider
   suite** catches model drift.

## Consequences
- **Positive:** quality and cost regressions are caught before release; plugins
  stay interchangeable via conformance tests; security guardrails are continuously
  verified; CI stays fast and cheap via recorded providers.
- **Negative:** maintaining golden eval sets and calibrating LLM-judge trust
  (OQ-10) is ongoing effort; live/nightly suites cost money (bounded, sampled).

## Alternatives considered
- **Only unit/integration tests:** rejected — blind to AI quality/cost/safety
  regressions (Risks R1/R3/R9).
- **Always call live providers in CI:** rejected — slow, costly, flaky.

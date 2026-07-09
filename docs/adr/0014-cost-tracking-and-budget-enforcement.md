# ADR-0014 — First-class cost tracking & budget enforcement

**Status:** Accepted

## Context
Inference is the dominant variable cost of an LLM platform, and autonomous
multi-agent loops can generate cost bombs (Risk R1). Cost tracking is a P0
requirement (FR-29). If cost is an afterthought, the platform is financially
unviable and unsafe to run for untrusted workloads.

## Decision
Treat cost as a **first-class, enforced signal**:
- Every `model.called`/`tool.called` event carries tokens and computed cost,
  tagged by tenant/user/goal/agent; the **Cost & Metering** service aggregates in
  near-real-time.
- **Budgets** at tenant/user/goal levels are **enforced by the Model Router**
  (throttle, downgrade to a cheaper model, or stop-and-ask when exceeded).
- Cost feeds **routing** decisions (cheapest model meeting the task's needs) and
  **caching** strategy.
- A **cost-regression gate in CI** fails a change that inflates token use beyond
  budget on representative workloads.

## Consequences
- **Positive:** cost is visible, attributable, and controllable; enables budgets,
  chargeback/billing, and cost-aware routing; prevents runaway spend.
- **Negative:** accurate per-provider cost modeling must be maintained as pricing
  changes; enforcement can degrade output quality when a budget is hit (surfaced
  to the user rather than silently failing).

## Alternatives considered
- **Track cost post-hoc from provider invoices:** rejected — too coarse, too late,
  no real-time enforcement, no per-goal attribution.
- **No budget enforcement:** rejected — unacceptable cost-bomb exposure.

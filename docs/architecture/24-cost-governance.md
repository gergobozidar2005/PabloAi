# 24 — Cost Governance

**Phase 2 / M8.** Operationalizes cost as a governed, enforced concern: token/cost
budgets at every scope, alerts, enforcement, forecasting, billing model, and
dashboards. Builds on [Cost Optimization §25](05-infrastructure.md#25-cost-optimization-strategy),
the [Capacity & Cost Model §16](16-capacity-and-cost-model.md), and
[ADR-0014](../adr/0014-cost-tracking-and-budget-enforcement.md). The Cost &
Metering service owns this ([§9](02-system-architecture.md#9-service-responsibilities)).

---

## 24.1 Measurement (the substrate)

Every `model.called`/`tool.called` emits a `cost.recorded` event with tokens and
computed cost, tagged `tenant/user/goal/agent/provider/model`
([§19.3](19-event-catalog.md#193-catalog-payload-schemas)). Cost & Metering
aggregates into `cost_record` + `usage_rollup` ([§17.3](17-data-architecture.md#173-core-schema-specification-ddl))
in near-real-time. Cost is queryable by any tag via `GET /v1/cost`
([§18.3](18-api-specification.md#183-resources--endpoints)).

---

## 24.2 Budgets at every scope

`budget` rows ([§17.3](17-data-architecture.md)) define limits and enforcement
per scope and period:

| Scope | Example | Period | Default action on breach |
|---|---|---|---|
| **Per-goal** | max $/goal | per_goal | `block` (stop + escalate) |
| **Per-user** | daily cap | day | `throttle` |
| **Per-agent** | max $/agent/goal | per_goal | `downgrade` (cheaper model) |
| **Per-tenant** | monthly cap | month | `throttle` → `block` at hard cap |
| **Per-provider** | spend ceiling | day | route away from provider |

Budgets carry into execution via the `BudgetHandle` in `RequestContext`
([§12.1](12-core-contracts.md#121-notation--shared-conventions)); the plan's
`PlanBudget` partitions the per-goal budget to steps with a re-plan reserve
([§13.9](13-planning-engine.md#139-budget-constraints-summary)).

---

## 24.3 Enforcement (by the Model Router)

Enforcement is **inline and structural**, not after-the-fact:
- Before a model call, the Router checks remaining budget; if a call would exceed
  it, it applies the scope's action:
  - **`throttle`** — queue/delay, or reject new goals with `429 QUOTA_EXCEEDED`.
  - **`downgrade`** — route to a cheaper model that still meets task requirements.
  - **`block`** — stop with `BUDGET_EXCEEDED`; the goal pauses and **escalates to a
    human** ([§13.10](13-planning-engine.md#1310-failure-recovery-planner-specific)),
    never silently fails or overspends.
- Per-goal/agent token & step caps + loop guards prevent runaway spend
  ([§10](02-system-architecture.md#10-agent-communication-model)) — enforcement the
  LLM cannot override.
- Retry/failover carries a **retry budget** so recovery is not itself a cost bomb
  ([§29](07-reliability-and-quality.md#29-failure-recovery-strategy)).

---

## 24.4 Alerts

From [Operational Readiness §22.5](22-operational-readiness.md#225-monitoring--alert-thresholds-concrete):
- Tenant hourly cost > 3× 7-day baseline → P2 (runaway/abuse).
- Tenant at 80% / 100% of monthly budget → notify / enforce.
- Goal exceeding its budget → `budget.exceeded` event → UI + escalation.
- Cost-per-benchmark regression in CI → block release
  ([§23.6](23-evaluation-framework.md#236-acceptance-thresholds-concrete)).

---

## 24.5 Forecasting

- **Rollups** (`usage_rollup`) power trend forecasting: projected month-end spend
  per tenant from run-rate; anomaly detection on daily deltas.
- Capacity/cost planning uses the [§16 model](16-capacity-and-cost-model.md) with
  live telemetry replacing estimates — the same formulas, real inputs.
- Forecasts feed proactive budget alerts (predicted overshoot before it happens).

---

## 24.6 Billing model

Cost accounting is the billing substrate (built from V1, monetization later —
[ADR-0015](../adr/0015-marketplace-deferred-but-seams-built.md)):
- **Metered usage** per tenant (tokens, tool calls, sandbox-seconds, storage),
  priced above measured cost with margin.
- **Plans/tiers** with included quotas + overage; enterprise custom contracts.
- **Marketplace revenue share** (V2) reuses per-plugin metering.
- **Chargeback/showback** for internal/enterprise multi-team tenants via per-scope
  cost queries.
- Billing exports are derived from immutable `cost_record` (auditable, reconcilable).

---

## 24.7 Dashboards

- **Tenant cost dashboard:** spend by day/model/agent/goal; budget consumption;
  forecast; top-cost goals.
- **Operator dashboard:** per-cell cost, provider mix, cache hit-rates, cost/goal
  trend, anomaly list.
- **Per-goal cost view:** exact cost breakdown per step/model (from the event
  stream) — transparency to end users (tenet "cost is a feature").
- Dashboards read from rollups (fast) with drill-down to raw `cost_record`.

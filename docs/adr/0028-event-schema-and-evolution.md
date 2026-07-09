# ADR-0028 — Event envelope, schema registry & evolution

**Status:** Accepted — extends [ADR-0003](0003-event-bus-as-the-integration-spine.md)
(which chose the event spine); this fixes the *schema contract*. Closes review M3.

## Context
The event spine had named event *types* but no envelope, payload schemas,
correlation/causation, ordering/replay/retention/DLQ rules, evolution policy, or
ownership. Without these, observability/cost/audit/replay ride on undefined data
and schema drift is inevitable.

## Decision
Adopt [19 — Event Catalog](../architecture/19-event-catalog.md):
- **Frozen envelope** (`id`, `type`, `schema_ver`, `tenant_id`, `occurred_at`,
  `correlation_id`=goalId, `causation_id`, `trace_id`, `partition_key`, `actor`,
  `payload`).
- **Schema registry** as the source of truth; **one publisher per type**
  (ownership enforced in CI).
- **Delivery:** at-least-once + idempotent consumers + transactional outbox;
  **per-`partition_key` ordering**; no global order.
- **Replay** from the outbox log, **safe by construction** (idempotent consumers +
  effect ledger → replay never re-actuates side effects).
- **Retention** 30 d (audit subset 400 d+ immutable); **DLQ** after N=5 nacks with
  alerting + replay tooling.
- **Evolution:** additive `schema_ver`+1 (consumers ignore unknown fields);
  breaking = a **new event type**, never an in-place break; CI compatibility gate.

## Consequences
- **Positive:** stable, evolvable event contract; correlation+causation give a
  causal DAG for debugging non-determinism; audit/replay are well-defined; no
  silent schema drift.
- **Negative:** registry + CI checks to maintain; breaking changes proliferate
  event types (acceptable — explicit over silent).

## Alternatives considered
- **Free-form/loosely-typed events:** rejected — drift, broken consumers, weak
  audit.
- **Global total ordering / exactly-once:** rejected — unscalable and impossible
  cross-process; per-key order + idempotency is correct.
- **In-place breaking payload changes:** rejected — breaks consumers silently.

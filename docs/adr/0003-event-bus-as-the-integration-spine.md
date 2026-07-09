# ADR-0003 — Event bus as the integration spine

**Status:** Accepted

## Context
Observability, cost tracking, audit, notifications, failure recovery, and
multi-agent coordination all need to react to what happens across the system.
Wiring these as direct synchronous calls creates tight coupling and fragile fan-
out; missing an event undermines audit and recovery.

## Decision
Make a **typed, versioned, tenant-stamped event bus** the integration spine.
Components publish lifecycle/capability/governance/control events; consumers
(observability, cost, notifications, workflow) subscribe. Guarantees:
- **At-least-once** delivery with **idempotent consumers** (dedupe by event id).
- **Transactional outbox**: state change + its event commit atomically.
- **Ordered per key** (`goalId`) where needed; dead-letter queue + replay.
- Behind an `EventBus` interface: **in-process** at MVP, **NATS/JetStream** for
  multi-node, Kafka only at high scale.

Direct synchronous calls remain only on the latency-critical interactive hot path.

## Consequences
- **Positive:** loose coupling, near-free observability/audit/replay, resilient
  fan-out, natural async multi-agent coordination.
- **Positive:** local-first works (in-proc bus) with a clean path to a broker.
- **Negative:** eventual consistency and at-least-once duplicates require
  idempotent design discipline; debugging async flows needs good tracing (which
  the event stream itself provides).

## Alternatives considered
- **Exactly-once semantics:** rejected as a cross-process guarantee — impractical;
  idempotency is the correct pattern.
- **Direct RPC everywhere:** rejected — tight coupling, poor auditability.
- **Kafka from day one:** rejected — operational weight unjustified before
  multi-node scale.

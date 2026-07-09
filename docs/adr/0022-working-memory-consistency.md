# ADR-0022 — Working-memory consistency: single-owner keys + OCC, causal reads

**Status:** Accepted — resolves review blocker C3.

## Context
The design runs plan steps in parallel and lets agents read/write a shared
session "blackboard," but specified no concurrency, consistency, or conflict
model. Parallel writers on a shared mutable store is a correctness bug (lost
updates, torn reads, conflicting multi-agent facts) unless designed. Pessimistic
locking across a distributed worker pool risks deadlocks and head-of-line stalls —
the very failure modes the platform must avoid.

## Decision
1. **Conflict-avoidance by construction:** namespace blackboard keys by writer
   (`step/*`, `agent/*` single-writer; `input/*` write-once). The Planner's data
   dependencies serialize producer→consumer access along DAG edges, so most access
   has **no possible conflict**.
2. **Optimistic concurrency (OCC)** for the residual truly-shared `goal/*` keys:
   compare-and-set on version; on conflict, re-read and apply a **typed merge
   policy** (`LWW`/`Immutable`/`SetUnion`/`ListAppend`/`CounterAdd`/`Escalate`).
   Multi-agent factual conflicts default to `Escalate` (surface + reconcile), never
   silent clobber.
3. **Consistency level: causal + read-your-writes** (monotonic reads across a
   scope `VersionVector`), not full linearizability — achievable for a hot store
   and sufficient because the DAG provides serialization where it matters.
4. A **fenced, TTL-bounded, single-key advisory lease** is the escape hatch for
   read-modify-write that must not retry (no nested locks → no deadlock).

Full spec: [14 — Working Memory Consistency](../architecture/14-working-memory-consistency.md).

## Consequences
- **Positive:** the common path is lock-free; parallel steps are safe by
  construction; conflicts are explicit and deterministic; recovery is clean
  (atomic CAS, durable store). Poisoning resistance via provenance tags.
- **Negative:** developers must choose a merge policy per shared key (a small
  design tax, enforced by schema); causal (not linearizable) reads mean shared
  facts must be commutative or escalate — a deliberate constraint.

## Alternatives considered
- **Global pessimistic locking:** rejected — deadlock/stall risk across workers.
- **Last-writer-wins everywhere:** rejected — silently loses concurrent updates and
  hides multi-agent factual conflicts.
- **Full linearizability / single-writer serialization of all steps:** rejected —
  kills the parallelism the plan DAG is designed to exploit.

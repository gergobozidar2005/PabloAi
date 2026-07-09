# 14 — Working Memory Consistency Specification

**Resolves review blocker C3 (P0-3).** The shared "blackboard" was previously
described as a place agents read and write, with parallel steps, but **no
concurrency, consistency, or conflict model**. Parallel steps writing a shared
store is a correctness bug unless specified. This document defines ownership,
concurrency control, consistency, conflict resolution, ordering, recovery, and
isolation. The concurrency model decision is recorded in
[ADR-0022](../adr/0022-working-memory-consistency.md).

Scope: this is the **working-memory blackboard** (session-scoped, hot, mutated
during a goal). Long-term memory tiers (episodic/semantic/procedural) keep their
lifecycle from [ADR-0006](../adr/0006-memory-tiering-and-consolidation.md); their
*writes* go through the consolidation job, which uses the same primitives here.

---

## 14.1 Model: single-owner keys on a versioned, namespaced store

The blackboard is **not** a free-for-all shared mutable map. It is a
**key-namespaced store where every key has a single logical writer**, backed by
**optimistic concurrency control (OCC)** for the rare genuinely-shared keys. This
converts most "concurrent write" problems into "no conflict by construction," and
handles the residue explicitly.

```idl
struct MemoryScopeRef { tenantId: TenantId; goalId: Id; namespace: string }

// Keys are namespaced by writer to eliminate most contention:
//   step/<stepId>/<name>     → written only by that step (single writer, no conflict)
//   goal/<name>              → shared goal facts (OCC-guarded)
//   agent/<agentId>/<name>   → agent-private scratch (single writer)
//   input/<name>             → immutable goal inputs (write-once)
```

- **Blackboard entries are versioned** with a per-key monotonic version plus a
  scope-level `VersionVector` for multi-key reads.
- **The Session Service owns the blackboard** (single owning service, per the
  [single-writer rule](02-system-architecture.md#state-ownership--the-single-writer-rule));
  agents/steps never write the store directly — they write **through** the
  `MemoryStore` contract ([§12.8](12-core-contracts.md#12-8-contract-3-agent-memorystore-eventbus)),
  which the Session Service backs with Postgres (durable) + Redis (hot cache).

---

## 14.2 Ownership & write partitioning (conflict avoidance first)

The primary strategy is to **make conflicts impossible for most writes**:

| Key class | Writer | Concurrency handling |
|---|---|---|
| `step/<stepId>/*` | Exactly the one step that owns it | **No conflict possible** — single writer. Parallel steps write disjoint keyspaces. |
| `agent/<agentId>/*` | One agent instance within the step | Single writer. |
| `input/*` | The Orchestrator, once, at goal start | **Write-once/immutable** — later writes rejected `ALREADY_EXISTS`. |
| `goal/*` (shared facts) | Any step, potentially concurrently | **OCC** (§14.3) + typed conflict resolution (§14.4) |

The Planner's data bindings (`FromStep`) mean a consumer step depends on a
producer step via a `DataDep` edge — so it runs **after** the producer and reads a
committed value. **The DAG's data dependencies already serialize most producer→
consumer access**; only truly shared `goal/*` facts need runtime concurrency
control.

---

## 14.3 Concurrent writes: optimistic concurrency control

For `goal/*` shared keys, writes use **compare-and-set on version** (OCC),
exposed through `MemoryStore.write(ctx, ops, expect: VersionVector)`:

1. A writer reads key `k` at version `v`.
2. It submits `Put/Merge(k, …)` with `expect = {k: v}`.
3. The store commits **iff** `k` is still at `v`, returning a new version;
   otherwise it fails with `FAILED_PRECONDITION` and returns the current version.
4. On conflict the writer **re-reads and applies conflict resolution (§14.4)** —
   it does not blindly overwrite.

Why OCC over locking: contention on shared keys is expected to be **low** (most
writes are single-owner), goal lifetimes are short, and pessimistic locks across a
distributed worker pool invite deadlocks and head-of-line stalls — exactly the
failure modes we must avoid. OCC keeps the common path lock-free. A **short-lived
advisory lock** (§14.5) is available for the rare read-modify-write that must not
retry.

---

## 14.4 Conflict resolution (typed, deterministic)

When OCC detects a conflict on a `goal/*` key, resolution is by the key's declared
**merge policy** (part of the namespace schema), not ad-hoc:

| Merge policy | Semantics | Example |
|---|---|---|
| `LWW` (last-writer-wins by commit order) | Higher version wins; total order from the store | a volatile status flag |
| `Immutable` | First write wins; later writes rejected | goal inputs, decisions |
| `SetUnion` / `ListAppend` | Structurally merge (CRDT-style, commutative) | accumulated findings, citations |
| `CounterAdd` | Additive merge | running token/cost tallies |
| `Escalate` | Cannot auto-merge → raise a `memory.conflict` event; Orchestrator decides (may inject a reconciliation step or human checkpoint) | conflicting factual claims from two research agents |

- **Multi-agent factual conflicts** (two agents assert different values for the
  same fact) resolve to `Escalate` by default for `goal/fact/*` keys: the conflict
  is surfaced, provenance-tagged (§14.8), and reconciled deterministically rather
  than one agent silently clobbering the other. This directly answers the review's
  "multi-agent conflicts" and "memory poisoning" concerns.
- Merge policies are **commutative/associative where marked**, so the *order* of
  concurrent appends doesn't change the result (safe under at-least-once retries).

---

## 14.5 Locking strategy (the escape hatch)

OCC is the default. For a read-modify-write that cannot tolerate retry (e.g., an
external side-effecting decision keyed on shared state), a writer may take a
**short-lived advisory lease**:

```idl
lease = memory.acquireLease(ctx, key, ttlMs)   // Redis-backed, ttl-bounded, fenced
// ... read-modify-write under lease ...
memory.releaseLease(lease)
```

- **TTL-bounded and fenced** (monotonic fence token) so a crashed holder cannot
  wedge the key and a stale holder cannot write after expiry.
- **No nested/multi-key locks** (deadlock avoidance by construction — leases are
  single-key, non-reentrant, ordered by acquisition timeout).
- Leases are an exception path; the conformance suite flags overuse.

---

## 14.6 Read consistency

- **Within a step:** **read-your-writes** — a step always sees its own prior
  writes (session-sticky via the writer's version).
- **Across steps via the DAG:** a consumer reading a producer's `step/*` output
  sees a **committed, immutable** value (the producer `Succeeded` before the
  consumer became `Ready`) — effectively serializable along data edges.
- **Shared `goal/*` reads:** **monotonic reads** (never observe an older version
  after a newer one) via the scope `VersionVector`. Not globally linearizable, and
  it need not be — shared facts use commutative merges or `Escalate`.
- **Context assembly** ([§16](16-capacity-and-cost-model.md)) snapshots the
  blackboard at a `VersionVector` so an agent reasons over a **consistent point-in-
  time view**, not a torn read across many keys.

Chosen consistency level: **causal + read-your-writes**, not full linearizability
— the correct, achievable target for a hot multi-writer store, and sufficient
because the DAG provides serialization where it matters. Recorded in
[ADR-0022](../adr/0022-working-memory-consistency.md).

---

## 14.7 Event ordering & synchronization

- The `MemoryStore.watch` stream ([§12.8](12-core-contracts.md)) delivers
  `MemoryChange` events **in per-scope commit order** (single owning service
  assigns a scope-monotonic sequence), so subscribers observe a consistent order.
- Memory writes and their `memory.written` bus events are committed via the
  **transactional outbox** ([ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md)),
  so there is never a memory state without its event or vice-versa.
- Blackboard change notifications are how a coordinating step can wake on new
  shared data — but agents **do not** poll-spin; they subscribe via `watch`.

---

## 14.8 Provenance & poisoning resistance

Every blackboard value carries provenance (mitigating **memory poisoning**):

```idl
struct MemoryValue { data: Json; writtenBy: Principal; sourceStep: Id; trust: enum{Trusted,Untrusted}; confidence?: float; at: Timestamp }
```

- Values derived from **untrusted content** (tool output, retrieved docs, user
  files) are `trust=Untrusted` and remain boundary-tagged when assembled into a
  model context ([§18](04-apis-and-security.md#18-security-architecture)).
- Consolidation into long-term memory ([ADR-0006](../adr/0006-memory-tiering-and-consolidation.md))
  MUST NOT promote `Untrusted`/low-confidence values without validation — untrusted
  session data cannot silently become durable "fact."
- Conflicting writes preserve **both** provenances for the `Escalate` reconciler.

---

## 14.9 Recovery after failure

- **Durable state:** the blackboard is persisted (Postgres) and checkpointed with
  plan/step state ([ADR-0016](../adr/0016-durable-resumable-workflows.md)). Redis
  is a cache; loss of Redis re-warms from Postgres (no data loss).
- **Crash mid-step:** the failed step's `step/*` writes are either fully committed
  (visible, version advanced) or not (transactional write) — never partial. On
  resume/retry, the re-run step **re-derives** its `step/*` keys; because they are
  single-writer and versioned, the retry overwrites its own prior partial attempt
  deterministically. Side effects are separately guarded by the effect ledger
  ([§15](15-side-effects-idempotency.md)) so retry doesn't double-act.
- **Torn shared writes are impossible:** `goal/*` writes are atomic CAS; a crash
  between read and CAS simply means the CAS never happened (retry-safe).

---

## 14.10 Agent isolation

- An agent sees **only** what its `memoryScope` (`None|Session|Tenant`,
  [§12.8](12-core-contracts.md)) permits and only its own `agent/*` namespace for
  scratch; it cannot read another agent's private scratch.
- **Cross-tenant reads are structurally impossible** — every `MemoryStore` call is
  scoped by `ctx.tenantId` and enforced by RLS at the store
  ([DB Strategy](03-data-memory-knowledge.md#multi-tenancy-at-the-data-layer));
  `goalId` further scopes the blackboard.
- Delegated (agent-as-tool) sub-agents get a **child scope** and cannot mutate the
  parent's `step/*`/`agent/*` keys, only return outputs upward — preserving the
  hierarchical model ([§10](02-system-architecture.md#10-agent-communication-model)).

---

## 14.11 Conformance requirements (memory)

The `MemoryStore` conformance suite ([§12.10](12-core-contracts.md#12-10-conformance-requirements))
additionally verifies:
1. Single-writer keys reject writes from a non-owner principal.
2. OCC: a stale-version write fails `FAILED_PRECONDITION` and returns current
   version; a current-version write succeeds and advances version.
3. Merge policies apply correctly, incl. commutativity for `SetUnion`/`ListAppend`/
   `CounterAdd` under reordered concurrent writes.
4. `Immutable`/`input/*` reject second writes with `ALREADY_EXISTS`.
5. Read-your-writes within a writer; monotonic reads across the scope vector.
6. `watch` delivers changes in per-scope commit order with no gaps.
7. Leases are TTL-bounded and fenced (a write with a stale fence token is rejected).
8. Tenant isolation: a scoped call cannot observe another tenant's/goal's keys.

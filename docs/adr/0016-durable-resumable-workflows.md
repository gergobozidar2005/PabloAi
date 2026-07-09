# ADR-0016 — Durable, resumable, idempotent workflows

**Status:** Accepted

## Context
Goals can run for minutes to hours across many steps, agents, and external calls,
and must survive process restarts, worker crashes, and provider outages (FR-5).
Losing acknowledged workflow state is unacceptable (NFR durability, Risk R12).
Naive re-execution after a crash can double side-effects.

## Decision
The **Workflow Engine** persists plan + step state and **checkpoints after each
step**. On a worker crash, another worker **resumes from the last checkpoint**.
**Steps are idempotent** (or guarded by idempotency keys) so re-execution is safe.
State changes and their events commit atomically via the **transactional outbox**.
External calls carry **timeouts, retries with backoff+jitter, and circuit
breakers**, with **retry budgets** so recovery isn't itself a cost bomb. When the
system cannot safely proceed, it **pauses and escalates to a human** rather than
guessing.

## Consequences
- **Positive:** long-running goals survive crashes/restarts; no lost or duplicated
  work; graceful handling of provider failures; supports human-in-the-loop.
- **Negative:** designing every step to be idempotent and checkpointable is real
  engineering discipline; durable state adds write overhead and storage.

## Alternatives considered
- **In-memory workflows:** rejected — lost on any restart; can't support long-
  running goals.
- **Exactly-once execution guarantees:** rejected as impractical across process/
  provider boundaries; idempotency + at-least-once is the correct pattern.
- **Best-effort retry without checkpoints:** rejected — risks duplicate side-
  effects and wasted cost.

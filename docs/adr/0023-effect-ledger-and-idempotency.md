# ADR-0023 — Effect ledger for effectively-once side effects

**Status:** Accepted — resolves review blocker C4.

## Context
Durable, resumable workflows ([ADR-0016](0016-durable-resumable-workflows.md))
assumed "steps are idempotent." But agent steps perform **non-idempotent side
effects** (send email, POST a charge, write a file) chosen by a **non-deterministic
model**. A crash/retry between *deciding* and *performing*, or between *performing*
and *recording*, can double-act. The resume guarantee was built on an unproven
assumption (Review C4). True exactly-once across independent systems is impossible.

## Decision
Route every external effect through a durable **effect ledger** keyed by a
deterministic **idempotency key**, using a **two-phase protocol** (`Intended` →
perform → `Committed`) written transactionally with step state via the outbox.
Handling is driven by each tool's declared `SideEffectClass`
(`Pure`/`ReadOnly`/`Idempotent`/`Effectful`/`Dangerous`):
- `Pure`/`ReadOnly` retry freely; others are ledger-guarded.
- On retry, a `Committed` key **skips** (returns stored result); an `Intended`
  key **reconciles** (provider-idempotent replay → status lookup → compensation →
  human escalation, in that order).
- `Dangerous` effects additionally require a human gate before executing.
- Guarantee stated honestly: **effectively-once** where providers support
  idempotency/lookup; **at-most-once-with-escalation** for inherently
  unrecoverable effects; exactly-once for internal state. No blanket exactly-once
  claim.

Full spec: [15 — Side-Effects & Idempotency](../architecture/15-side-effects-idempotency.md).

## Consequences
- **Positive:** resume-after-crash no longer double-sends; the durability guarantee
  is now sound; irreversible actions degrade safely to human confirmation rather
  than silent double-execution or silent drop.
- **Positive:** unifies email/payments/files/browser/API under one recovery model.
- **Negative:** every effectful tool must declare its class and (ideally)
  lookup/compensation support; `Effectful` tools with no recovery capability are
  forced to human-gate — a deliberate friction that reflects real risk. Ledger adds
  a write on the effect path.

## Alternatives considered
- **Assume/require idempotent steps:** rejected — false for real side effects
  (the original flaw).
- **Claim exactly-once:** rejected — physically impossible across systems;
  overclaiming is itself a defect.
- **No retries for effectful steps:** rejected — would make transient failures
  fatal; the ledger lets us retry *safely* instead.

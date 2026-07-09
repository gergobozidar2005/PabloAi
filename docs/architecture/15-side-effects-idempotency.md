# 15 — Side-Effects & Idempotency Specification

**Resolves review blocker C4 (P0-4).** The durability guarantee previously rested
on the claim "steps are idempotent," but agent steps routinely perform
**non-idempotent side effects** (send email, POST a charge, write a file) driven
by a **non-deterministic** model. Nothing defined how a crashed/retried step
avoids double-acting. This document defines the **effect ledger**, replay
protection, per-effect-class execution semantics, and crash recovery, so that
"resume-after-crash" never double-sends. Decision recorded in
[ADR-0023](../adr/0023-effect-ledger-and-idempotency.md).

---

## 15.1 The core problem & the core idea

A step is: *(reason with a model) → (decide to act) → (perform effect) → (record
result)*. A crash or retry can occur **between deciding and performing**, or
**between performing and recording** — the classic dual-write hazard. Since the
model is non-deterministic, a naive re-run may act **differently or twice**.

**The idea:** separate *deciding* from *performing*, and route every external
effect through a durable **effect ledger** keyed by a deterministic
**idempotency key**. Before performing an effect, we record an *intent*; the
external action carries the key; afterwards we record the *outcome*. On any
retry we consult the ledger and either **skip** (already done) or **resume**
(intent recorded, outcome unknown → reconcile). This gives **effectively-once**
external effects on top of at-least-once execution.

---

## 15.2 SideEffectClass drives everything

Every `Tool` declares a `SideEffectClass` ([§12.7](12-core-contracts.md#12-7-contract-2-tool)).
The engine's handling is a function of that class:

| Class | Retry policy | Ledger | Human gate | Examples |
|---|---|---|---|---|
| `Pure` | Free retry | No | No | calculator, format |
| `ReadOnly` | Free retry | No | No | web search, GET, vector query |
| `Idempotent` | Retry with **same key** | Yes (dedupe) | No | PUT/upsert, S3 put by key, DB upsert |
| `Effectful` | **Never blind-retry**; ledger-guarded | Yes (mandatory) | No (policy-configurable) | send email, POST create, enqueue |
| `Dangerous` | Ledger-guarded + human approval | Yes (mandatory) | **Yes** | payment/charge, deploy, delete-prod, external funds transfer |

Only `Pure`/`ReadOnly` are freely retryable. Everything else is mediated by the
ledger. `Dangerous` additionally requires an approved human-checkpoint capability
in `RequestContext` before the effect executes.

---

## 15.3 The idempotency key

Deterministic so the **same logical action** yields the **same key** across
retries, but distinct across genuinely different actions:

```
idemKey = H( tenantId, goalId, stepId, attemptClass, toolName, canonical(arguments) )
```

- `attemptClass` is **stable across retries of the same step attempt-intent** but
  changes when the plan/inputs legitimately change (new plan version producing a
  genuinely new action). Retries of the *same* decision reuse the key; a re-plan
  that decides a *different* action gets a new key.
- `canonical(arguments)` is a canonical serialization (sorted keys, normalized
  numbers) so semantically-equal args hash equal.
- Callers MAY also pass an explicit `ToolCall.idempotencyKey`; if present it takes
  precedence (lets a tool align with an external provider's own idempotency key,
  e.g. a payment processor's).

---

## 15.4 The effect ledger

A durable, append-only table owned by the Workflow Engine (system of record for
effects), written **transactionally with plan/step state**.

```idl
struct EffectRecord {
  idemKey:     string          // PRIMARY KEY (unique)
  tenantId:    TenantId
  goalId:      Id
  stepId:      Id
  toolName:    string
  class:       SideEffectClass
  phase:       enum{ Intended, Committed, Failed, Compensated }
  request:     Json            // canonical args (redacted of secrets)
  externalRef?:string          // provider-side id (message id, charge id, etc.)
  result?:     Json            // outcome, once known
  createdAt:   Timestamp
  updatedAt:   Timestamp
}
```

**Two-phase effect protocol (for `Idempotent`/`Effectful`/`Dangerous`):**

```mermaid
sequenceDiagram
    participant E as Engine (step)
    participant L as Effect Ledger (Postgres)
    participant T as Tool / External system
    E->>L: INSERT idemKey phase=Intended (unique)
    alt idemKey already exists
        L-->>E: conflict → read existing record
        Note over E: If Committed → SKIP (return stored result)<br/>If Intended/Failed → RECONCILE (§15.6)
    else new
        L-->>E: ok
        E->>T: invoke(call, idempotencyKey)
        T-->>E: outcome (+ externalRef)
        E->>L: UPDATE phase=Committed, result, externalRef
        E-->>E: continue
    end
```

- The **`INSERT … Intended` is the guard**: it is a unique-key insert, so two
  concurrent/duplicate attempts race and exactly one wins the right to perform the
  effect; the loser reads the record and skips/reconciles.
- Ledger writes ride the **transactional outbox**, so effect state and step state
  and events commit atomically ([ADR-0016](../adr/0016-durable-resumable-workflows.md)).

---

## 15.5 Replay / duplicate protection

- **Before any `Idempotent`/`Effectful`/`Dangerous` invoke**, the engine looks up
  `idemKey`:
  - `Committed` → **do not call the tool**; return the stored `result` (dedupe).
  - absent → proceed with the two-phase protocol (§15.4).
  - `Intended`/`Failed` → **reconcile** (§15.6), do not blindly retry.
- **At-least-once bus delivery** and **step retries** are therefore safe: the
  first committed effect is authoritative; all replays observe `Committed` and
  no-op. This is how at-least-once execution yields **effectively-once** effects.

---

## 15.6 Reconciliation (the "Intended but outcome unknown" case)

The genuinely hard case: intent was recorded, the tool was (maybe) called, then a
crash lost the outcome. Resolution is **per side-effect capability**, in priority
order:

1. **Provider-idempotent replay (best):** if the tool/provider honors the
   idempotency key (e.g., payment APIs, S3 puts), **re-invoke with the same key** —
   the provider dedupes, returning the original outcome. Ledger → `Committed`.
2. **Query-by-externalRef / natural key:** if the tool exposes a `lookup(idemKey|
   externalRef)` (part of an extended `Tool` capability for `Effectful` tools),
   the engine asks the external system "did this happen?" and records the answer.
3. **Compensation (Saga):** if neither is possible and the effect is not safely
   repeatable, the engine invokes the tool's declared **compensating action**
   (e.g., cancel/refund/delete) if defined, marks `Compensated`, and re-plans.
4. **Escalate:** if none of the above is available, the step is marked
   `phase=Failed, needs-review` and **escalated to a human** — the system never
   guesses about a possibly-committed real-world effect.

Tools declare which of {provider-idempotent, lookup, compensation} they support in
their `ToolSpec`; the conformance suite verifies the claim. **`Effectful` tools
with none of these capabilities are second-class**: the engine will require a
human gate (treat as `Dangerous`) because they cannot be safely recovered.

---

## 15.7 Per-domain execution semantics

| Effect | Class | Recovery mechanism |
|---|---|---|
| **External API — writes** | `Idempotent` if the API supports idempotency keys, else `Effectful` | Prefer provider idempotency key; else lookup-by-ref; else compensate/escalate |
| **Email / messaging** | `Effectful` | Provider message-id + idempotency key (most providers dedupe on a supplied key); ledger stores message-id; reconcile via provider "get message status" |
| **File system (workspace)** | `Idempotent` | Content-addressed / write-to-temp-then-atomic-rename keyed by idemKey; re-run re-produces the same file deterministically; the workspace is transactional per step |
| **Browser automation** | `Effectful` (often `Dangerous`) | Browser actions are frequently non-recoverable (a click that submits a form). Default: **human gate for state-changing flows**; record screenshots/DOM evidence to `externalRef`; reconcile by re-reading page state; else escalate |
| **Payments / funds** | `Dangerous` | **Mandatory human gate** + provider idempotency key (all serious payment APIs require one) + reconcile via provider charge lookup. Never auto-retried without provider-confirmed dedupe |
| **Code execution with effects** | `Effectful`/`Dangerous` | Run in ephemeral sandbox; effects that escape the sandbox (network writes) go through tools (and thus the ledger); purely in-sandbox effects vanish on retry (safe) |
| **DB writes (platform)** | `Idempotent` | Upsert by natural/idem key inside the step transaction |

**Principle:** the ledger makes retry *safe*; where an effect is inherently
unrecoverable (a physical, irreversible external action), we **degrade to a human
gate before acting** rather than pretend idempotency exists.

---

## 15.8 Exactly-once — honestly scoped

True exactly-once across independent systems is impossible (a crash can always
occur after the external act, before we learn of it). What we guarantee:

- **Effectively-once** for effects whose provider supports idempotency keys or
  status lookup (the majority of serious APIs, email, payments, object storage) —
  the external system dedupes, we reconcile deterministically.
- **At-most-once-with-escalation** for inherently unrecoverable effects: we never
  perform the second attempt automatically; ambiguity routes to a human.
- **Exactly-once** for internal state (blackboard, DB, ledger) via transactional
  writes + outbox.

This is the strongest honest guarantee; the spec does **not** claim blanket
exactly-once (the review flagged that overclaim in the opposite direction — here
we state the real boundary).

---

## 15.9 Crash-recovery walkthrough (ties it together)

1. Step decides to `send_email` → engine `INSERT idemKey=K phase=Intended`.
2. **Crash** before the email is sent (or before recording the outcome).
3. Worker resumes step from checkpoint ([ADR-0016](../adr/0016-durable-resumable-workflows.md)).
4. Engine looks up `K`: finds `Intended` → **reconcile** (§15.6): asks the email
   provider (with key `K`) "did this send?"
   - Provider says sent → record `Committed`, continue (no duplicate).
   - Provider says not sent → re-invoke with key `K` (provider dedupes if a race);
     record `Committed`.
   - Provider can't tell and no compensation → **escalate** ("email may or may not
     have gone; human confirm").
5. Downstream steps run only after `K` is `Committed`. **No double email.**

---

## 15.10 Conformance requirements (effects)

The `Tool` conformance suite ([§12.10](12-core-contracts.md#12-10-conformance-requirements))
additionally verifies, per declared class:
1. `Effectful`/`Idempotent` tool declaring `idempotencyKeySupport=true` **de-dupes
   on double-invoke with the same key** (the two-phase test): second call performs
   no new external effect and returns the first outcome.
2. `Dangerous` refuses to execute without an approved human-gate capability.
3. A tool declaring `lookup`/`compensation` support actually implements it against
   its `externalRef`.
4. `Pure`/`ReadOnly` tools declare no effects and are safe to call repeatedly.
5. The engine-level test: kill-mid-effect (between `Intended` and `Committed`)
   resumes with **exactly one** external effect or a human escalation — never two.

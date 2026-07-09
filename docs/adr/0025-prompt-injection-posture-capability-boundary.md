# ADR-0025 — Prompt injection is unsolved; capability enforcement is the boundary

**Status:** Accepted — resolves review blocker C6.

## Context
The security design implied that "boundary-tagging untrusted content" mitigates
prompt injection. It does not: current LLMs cannot reliably separate instructions
from data, and delimiter/system-prompt defenses are bypassable. Presenting
injection as controlled creates **false assurance** for a critical, cross-cutting
risk (RAG content, tool output, browsed pages, user files, cross-tenant corpora,
stored/persistent injection). This overclaim was Review blocker C6.

## Decision
State the posture honestly and move the security boundary out of the prompt:
1. **Assume injection can succeed at the model layer.** Design so that success
   there does not translate into harm.
2. **Capability enforcement is the true boundary.** An agent can only invoke
   `allowedTools`, and every call is checked against **capability tokens**
   ([ADR-0009](0009-authz-rbac-plus-capability-tokens.md)) by the runtime,
   **independent of the prompt**. A model talked into exfiltrating data holds no
   capability to reach an unapproved destination.
3. **All external side effects are gated** — `Dangerous` actions require a human
   checkpoint ([ADR-0023](0023-effect-ledger-and-idempotency.md)); least privilege
   bounds blast radius per action.
4. **Layered likelihood-reducers** (trust tagging, least-context, output-schema
   validation, injection tripwires, stored-injection promotion controls, audit/
   anomaly detection) — explicitly *reducers*, not a wall.
5. **Residual risk is documented, not hidden:** in-scope, non-gated harm remains
   possible; recommend local-only routing for sensitive tenants and keeping
   `Dangerous` tools human-gated.

Full text: [§18.1](../architecture/04-apis-and-security.md#181-prompt-injection-threat-model--honest-posture).

## Consequences
- **Positive:** teams design with correct assumptions; the platform's safety does
  not depend on unreliable model refusal; blast radius is structurally bounded.
- **Negative:** we cannot promise injection immunity (correct, but a harder
  security story to sell); some capable-but-open agent behaviours must be
  constrained or human-gated, reducing autonomy for sensitive operations.

## Alternatives considered
- **Claim injection is mitigated by prompt hardening/tagging:** rejected — false,
  and dangerous to believe.
- **Block all untrusted content from model context:** rejected — defeats RAG/
  browsing/tools, the product's core; instead we contain, gate, and monitor.

# ADR-0029 — Prompts are versioned, tested, governed assets

**Status:** Accepted — closes review M6.

## Context
Prompts carry a large share of agent behaviour, yet the spec had no prompt
architecture. Prompts-as-scattered-strings means unversioned, untested, unauditable
behaviour changes; it also leaves the injection boundary undefined. Prompt changes
can silently regress quality, cost, and safety.

## Decision
Treat prompts as first-class engineering assets ([20 — Prompt Architecture](../architecture/20-prompt-architecture.md)):
- **Layered composition** by trust (system/agent/developer/policy → memory →
  untrusted retrieved/tool/user), assembled by a deterministic **Prompt Assembler**,
  not string-concatenated in business code.
- **SemVer'd templates** in the repo; every `model.called` names
  `promptTemplateId@version` (reproducible, auditable).
- **Tested & evaluated:** each template has unit tests (assembly/budget/fencing) and
  an eval suite gating release ([§23](../architecture/23-evaluation-framework.md));
  cost footprint gated; adversarial/injection tests for untrusted-layer templates.
- **Governed:** reviewed like code; platform-system-prompt changes need elevated
  approval; registry of versions + eval scores + cost.
- **Rollback = repin** (prompts are data), instant.
- Prompt fencing **reduces** injection likelihood but is **not** the security
  boundary ([ADR-0025](0025-prompt-injection-posture-capability-boundary.md)).

## Consequences
- **Positive:** prompt changes are safe, reversible, attributable, and quality/cost-
  gated; behaviour is reproducible; injection boundary is explicit and honest.
- **Negative:** assembler + registry + per-template eval sets to build and maintain;
  more ceremony than editing a string (intended).

## Alternatives considered
- **Prompts inline in code:** rejected — unversioned, untestable, unauditable.
- **Prompts hot-edited in a console without gates:** rejected — unsafe, no eval/
  rollback trail.

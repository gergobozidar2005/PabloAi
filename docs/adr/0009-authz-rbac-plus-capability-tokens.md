# ADR-0009 — RBAC + capability tokens for authorization

**Status:** Accepted

## Context
Users need familiar role-based access, but agents and tools execute actions on the
user's behalf and must **not** run with the user's full ambient authority — a
compromised or injected tool could otherwise do anything the user can. We need
least privilege *per action*, not just per user.

## Decision
Combine **RBAC** (tenant roles: owner/admin/member/viewer + platform roles) for
coarse user permissions with **capability tokens** for delegated execution: when
an agent invokes a tool, it passes a short-lived token granting **exactly** the
scopes that action needs (e.g., "read KB collection X", "write workspace path Y").
Authorization is **deny-by-default**, decisions run through a **central policy
engine** (embedded rules now, OPA/Cedar-capable later) so policy is testable and
auditable, and **high-impact actions can require human approval** as an authz
gate.

## Consequences
- **Positive:** blast radius of a malicious/injected tool is bounded to granted
  scopes; policy is centralized, testable, auditable; supports human-in-the-loop.
- **Positive:** directly mitigates prompt-injection scope-escalation (Risk R2).
- **Negative:** minting/threading capability tokens through the agent→tool path
  adds plumbing; policy engine is another component to maintain (kept simple
  initially).

## Alternatives considered
- **RBAC only:** rejected — tools would inherit full user authority (unsafe).
- **ACL-only / per-resource lists:** rejected as the sole model — doesn't express
  per-action delegation cleanly.
- **Ambient trust for first-party tools:** rejected — even first-party tools
  process untrusted content.

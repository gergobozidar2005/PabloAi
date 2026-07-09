# ADR-0011 — Sandbox all untrusted execution

**Status:** Accepted

## Context
The platform runs code it did not write: LLM-generated code, third-party tools/
plugins, browser automation, and MCP servers. Any of these can be malicious,
buggy, or hijacked via prompt injection. Running them with host access risks
data theft, cross-tenant leakage, and sandbox escape (Risks R8, R2) — a critical
security exposure.

## Decision
**All untrusted execution runs in a sandbox** with: filesystem jail, network
**egress allow-list**, CPU/memory/time limits, no host access, and no persistent
state beyond a scoped workspace. Isolation strength scales with risk:
in-process/WASM for constrained trusted plugins; **container-per-job** as the
default; **gVisor/Kata/microVM (Firecracker)** for untrusted code execution at
scale. Browser automation runs Playwright in a locked-down container. Sandboxes
receive only **capability-token-scoped** permissions and secrets just-in-time
(never raw env). This is a **non-negotiable invariant**.

## Consequences
- **Positive:** malicious/buggy code is contained; enables safe code execution and
  a third-party marketplace; strong tenant isolation.
- **Negative:** sandboxing adds latency (cold starts), operational complexity, and
  cost (a sandbox fleet at scale — OQ-11); some legitimate tool needs (broad
  network) require explicit, reviewed allow-listing.

## Alternatives considered
- **Trust first-party code, sandbox only third-party:** rejected — first-party
  code still executes untrusted *content*; injection makes the distinction unsafe.
- **Shared long-lived execution environment:** rejected — cross-job/tenant
  contamination risk.
- **No code execution:** rejected — it's a core capability (Coding/Testing agents).

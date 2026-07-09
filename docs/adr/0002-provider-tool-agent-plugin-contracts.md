# ADR-0002 — Provider / Tool / Agent as the plugin contracts (narrow waist)

**Status:** Accepted

## Context
The platform must be multi-model, multi-agent, tool-rich, and extensible by third
parties — while the LLM ecosystem changes monthly. If provider-, tool-, or
agent-specific logic leaks into business code, every new vendor or capability
becomes a cross-cutting change, and the "modular/extensible" goals fail.

## Decision
Define a small set of **stable, SemVer'd contracts** as the platform's narrow
waist, owned by the core:
- **`ModelProvider`** — normalizes every LLM vendor to one streaming, tool-aware,
  capability-describing shape.
- **`Tool`** — one shape for native tools, MCP tools, code exec, browser, and
  agent-as-tool, with a JSON schema and declared scopes.
- **`Agent`** — a reasoning unit composed of a model policy + tools + prompt.
- (internal) **`MemoryStore`** and **`EventBus`** similarly abstracted.

No business logic may reference a concrete provider/tool/agent; it depends only on
these interfaces. Each contract ships a **conformance test suite** every
implementation must pass.

## Consequences
- **Positive:** new providers/tools/agents are plugins, not core changes;
  multi-model routing and the marketplace become possible; testing is uniform.
- **Positive:** MCP integrates as just another `Tool` source.
- **Negative:** upfront design cost and the burden of keeping contracts stable
  (breaking changes need a major version + deprecation window).
- **Negative:** the lowest-common-denominator risk — a provider's unique feature
  may not fit the abstraction; handled via capability flags and optional
  extensions rather than leaking vendor code upward.

## Alternatives considered
- **Adopt a third-party agent framework's abstractions:** rejected as the primary
  contract — frameworks churn and would couple our core to their release cycle
  (see [ADR-0020](0020-own-orchestration-borrow-libraries.md)).
- **No abstraction / call SDKs directly:** rejected — defeats multi-model and
  extensibility outright.

# ADR-0008 — API-first: REST + SSE (+WS) transports

**Status:** Accepted

## Context
The platform is API-first (the UI is just a client), must stream long-running
agent output, sometimes needs mid-run client signals (interrupt, approve), and
must be easy for third parties to integrate. Different interactions have different
shapes; one transport does not fit all.

## Decision
Public API is **REST/JSON** for control/CRUD, **Server-Sent Events / streaming
HTTP** for token/progress streaming, and **WebSocket** for truly bidirectional
interactive sessions (interrupts, human-in-the-loop). **Webhooks** for outbound
async notifications; **MCP** for tool/agent interoperability; **gRPC** reserved
for internal service-to-service once split. The API is **versioned, contract-first
(OpenAPI as source of truth), async-first for long work** (submit → handle →
stream/poll), with idempotency keys and correlation IDs. GraphQL is deferred.

## Consequences
- **Positive:** ubiquitous, proxy-friendly, easy to secure/document/generate SDKs;
  streaming fits the agent UX; long workflows don't hold requests open.
- **Negative:** multiple transports to support and document; SSE vs. WS choice per
  endpoint adds a little complexity (clear guidance: SSE for one-way streams, WS
  only when the client must send mid-run).

## Alternatives considered
- **GraphQL-first:** rejected for now — added schema/complexity without a current
  need; revisit if clients demand flexible reads.
- **REST-only (poll for progress):** rejected — poor streaming UX.
- **gRPC public API:** rejected — weaker browser/third-party ergonomics.

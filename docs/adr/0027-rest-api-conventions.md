# ADR-0027 — REST API conventions, error taxonomy & compatibility

**Status:** Accepted — extends [ADR-0008](0008-api-first-transport-strategy.md)
(which chose REST+SSE); this fixes the *conventions*. Closes review M2.

## Context
The API strategy named transports but defined no resources, error model, status
codes, pagination, idempotency, or compatibility rules — teams could not implement
the gateway or generate SDKs, and "consistent error envelope" was promised but
undefined.

## Decision
Adopt [18 — API Specification](../architecture/18-api-specification.md):
- **`/v1` base**, async-first (submit goal → `202` + handle), **SSE** for streaming
  (resumable via `Last-Event-ID`), WS for bidirectional.
- **One error taxonomy end-to-end:** RFC 9457 problem docs whose `code` is the Core
  Contracts `ErrorCode` ([§12.3](../architecture/12-core-contracts.md#123-error-model-shared)),
  with a fixed `ErrorCode`→HTTP mapping; secret-free messages.
- **Cursor pagination**, allow-listed filter/sort, standard status codes.
- **`Idempotency-Key`** on mutating POSTs (24 h dedupe), wired to the effect ledger
  for goal submission ([§15](../architecture/15-side-effects-idempotency.md)).
- **Rate-limit headers**; distinct `429` codes for rate/quota/budget.
- **Compatibility:** additive-only within `/v1`; breaking → `/v2` + ≥6-mo sunset;
  clients ignore unknown fields. Frozen in [§27](../architecture/27-architecture-freeze.md).

## Consequences
- **Positive:** OpenAPI is generatable and authoritative; one error model from
  contract to wire; safe client retries; stable public surface.
- **Negative:** multiple transports + idempotency plumbing to maintain; strict
  compatibility discipline constrains `/v1` changes (intended).

## Alternatives considered
- **GraphQL-first / ad-hoc errors:** rejected — deferred GraphQL
  ([ADR-0008](0008-api-first-transport-strategy.md)); ad-hoc errors defeat uniform
  handling.
- **Sync long-held requests for goals:** rejected — async handle + stream fits
  long-running work.

# ADR-0024 — Core contract conventions (context, streaming, errors, versioning)

**Status:** Accepted — resolves review blocker C1. Extends
[ADR-0002](0002-provider-tool-agent-plugin-contracts.md) (which decided *that* the
contracts exist; this decides *how* they behave).

## Context
The five core contracts existed only as prose pseudo-signatures. Independent teams
cannot implement against prose: request/response shapes, streaming semantics, the
error model, timeout/cancellation behaviour, and versioning rules were undefined
(Review C1). Without shared conventions, every implementation would diverge and
the conformance-suite strategy would have nothing concrete to test.

## Decision
Adopt one set of cross-contract conventions, fully specified in
[12 — Core Contracts](../architecture/12-core-contracts.md):
- **`RequestContext` on every call** carrying tenancy, principal, capabilities,
  absolute `deadline`, `cancel` token, budget, and trace — making isolation,
  timeouts, cancellation, and cost enforcement **structural**.
- **Streaming:** ordered, at-most-once, back-pressured; exactly one terminal event
  (`Done`|`Error`); mandatory heartbeats; partial results are committed.
- **One error taxonomy** (`ErrorCode` × `ErrorCategory` × `retryable`), secret-free
  messages; `retryable` is authoritative.
- **Deadlines not durations**, propagated and non-extendable by the callee;
  **cooperative hierarchical cancellation**.
- **SemVer per contract** with the **ignore-unknown rule** (tolerate unknown
  fields/enum values) and a **≥2-MINOR-or-6-month deprecation window**; load-time
  capability negotiation on declared version range.
- **Conformance suites are normative** — an implementation is registrable only
  after passing, and the registry records the versions it passed against.

## Consequences
- **Positive:** independent teams can implement `ModelProvider`/`Tool`/`Agent`/
  `MemoryStore`/`EventBus` in isolation and interoperate; forward/backward
  compatibility is a rule, not a hope; timeouts/cancellation/cost are impossible to
  forget because they're in the signature.
- **Negative:** more ceremony per call (context threading) and upfront conformance-
  suite investment; contract changes now carry SemVer discipline overhead — an
  acceptable cost for a 10-year public backbone.

## Alternatives considered
- **Leave contracts as prose / per-team convention:** rejected — guarantees
  divergence; the original defect.
- **Durations + relative timeouts:** rejected — don't compose across a call chain;
  absolute deadlines propagate correctly.
- **Ad-hoc per-contract error handling:** rejected — a single taxonomy is what makes
  Router failover, retries, and conformance uniform.

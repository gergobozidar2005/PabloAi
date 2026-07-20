# contracts

The 5 core contracts (`ModelProvider`, `Tool`, `Agent`, `MemoryStore`, `EventBus`) as typed interfaces + JSON schemas — the platform's narrow waist. Freely importable by every other module.

See [`docs/architecture/12-core-contracts.md`](../docs/architecture/12-core-contracts.md) for the full specification.

## Current status (EP-02.1 + EP-02.2)

This package currently implements:

- **EP-02.1 — shared contract types**: the primitives shared by every core
  contract, per [§12.1–12.5](../docs/architecture/12-core-contracts.md) and
  [ADR-0024](../docs/adr/0024-core-contract-conventions.md).
- **EP-02.2 — `ModelProvider` interface plus Generate/Embed types**: the
  first of the five core contracts, per
  [§12.6](../docs/architecture/12-core-contracts.md#126-contract-1--modelprovider)
  and [ADR-0002](../docs/adr/0002-provider-tool-agent-plugin-contracts.md).

`Tool`, `Agent`, `MemoryStore`, and `EventBus` themselves land in later
EP-02.x issues and are not yet implemented. **No provider adapter exists** —
`StubModelProvider` (below) is a deterministic, in-memory canned
implementation for interface conformance and reuse by later
conformance-suite work; it makes no HTTP calls and integrates no vendor SDK.

All public types are re-exported from the package root — import from
`contracts`, not from the internal `contracts._shared` /
`contracts._model_provider` implementation modules:

```python
from contracts import Id, RequestContext, ErrorCode, StreamEvent
from contracts import ModelProvider, GenerateRequest, StubModelProvider
```

### Public surface — EP-02.1 (§12.1–12.5)

| §    | Type(s) |
|------|---------|
| 12.1 | `Id`, `TenantId`, `TraceId`, `Json`, `DurationMs` (+ `duration_ms()`), `Micros` (+ `micros()`), `TokenUsage`, `Cost` |
| 12.1 | `RequestContext`, `Principal`, `PrincipalKind` |
| 12.1 | `parse_timestamp()` / `format_timestamp()` — RFC3339 UTC millisecond-precision `Timestamp` wire conversion for the aware `datetime.datetime` values used internally |
| 12.2 | `StreamEvent` (`Item`, `Heartbeat`, `Done`, `Error` — the `OneOf` variants) |
| 12.3 | `ErrorInfo`, `ErrorCategory`, `ErrorCode`, `default_retryable()`, `parse_error_code()` |
| 12.5 | `CancelToken` (behavioural interface only — no production implementation ships here), `CancelReason` |

### Public surface — EP-02.2 (§12.6)

| Type(s) | Notes |
|---|---|
| `ModelProvider` | Behavioural interface (ABC), no default production behaviour. `capabilities()`, `embed()`, `health()` are coroutine methods; `generate()` is an async-generator method — call it and consume the result with `async for` (pull-based, back-pressured, per §12.2). |
| `ModelProviderError` | Exception carrying a §12.3 `ErrorInfo`, raised by non-streaming operations (`embed()`) that cannot return a result — e.g. `CAPABILITY_MISSING` for a provider without embeddings. `generate()` never raises this; it surfaces errors as a terminal `GenerateError` stream event instead. |
| `ModelCapabilities`, `ModelDescriptor`, `Modality`, `LatencyClass`, `QualityTier` | `capabilities()`'s return shape. |
| `GenerateRequest`, `Message`, `MessageRole`, `MessageTrust`, `ToolChoice` | `generate()`'s request shape. |
| `ContentPart` (`TextPart`, `ImagePart`, `AudioPart` — the `OneOf` variants) | `Message.content` element type. |
| `GenerateEvent` (`GenerateTextDelta`, `GenerateToolCall`, `GenerateReasoning`, `GenerateHeartbeat`, `GenerateDone`, `GenerateError` — the `OneOf` variants), `FinishReason` | `generate()`'s streamed event shape — a **distinct** `OneOf` from §12.2's generic `StreamEvent` (e.g. this `Done` requires `usage`/`cost`, where the generic one makes them optional), hence the `Generate*` name prefix rather than reusing the EP-02.1 `Heartbeat`/`Done`/`Error` names. The wire `kind` discriminator is still the exact §12.6 tag (`"Done"`, not `"GenerateDone"`). |
| `EmbedRequest`, `EmbedResponse` | `embed()`'s request/response shapes. |
| `HealthStatus` | `health()`'s return shape. |
| `StubModelProvider` | Deterministic canned `ModelProvider` implementation — EP-02.2 acceptance criterion 2 ("a stub provider implements the interface and streams a canned response"), reusable by later conformance-suite work (EP-02.5 depends on EP-02.2 and runs its suite "against the stubs"). |
| `BlobRef`, `ToolSpec`, `JsonSchema` | Forward-referenced types named by §12.6 field types (`ContentPart.Image/Audio.ref`, `GenerateRequest.tools`, `GenerateRequest.outputSchema`) but not owned by EP-02.2. `JsonSchema` is the `Json` alias (a JSON Schema document is itself an arbitrary JSON value). `BlobRef`/`ToolSpec` are zero-field opaque nominal stubs — real and importable, no invented shape — mirroring EP-02.1's `BudgetHandle`/`Capability` treatment. `ToolSpec`'s full definition is owned by EP-02.3 (§12.7 `Tool`, out of scope here); no issue yet owns `BlobRef`. |

**Async/streaming semantics:** per §12.1's general IDL notation, every
`ModelProvider` operation is async. `generate()` is mapped to a Python
async-generator method rather than a coroutine returning a container —
calling it returns an async iterator immediately (no `await` on the call
itself), and the caller pulls events with `async for`, matching §12.2's
ordered, back-pressured, pull-based `Stream<T>` semantics. A stream ends
after exactly one terminal event (`GenerateDone` or `GenerateError`), never
followed by further events.

Wire serialization (name-based fields, string enums, ADR-0024 unknown-field/
unknown-enum tolerance) is available where it currently applies:

- **Full round-trip (`to_wire()` + `from_wire()`):** `TokenUsage`, `Cost`,
  `Principal`, `ErrorInfo` (EP-02.1); `ModelDescriptor`, `ModelCapabilities`,
  `TextPart`, `GenerateDone`, `GenerateError`, `EmbedRequest`,
  `EmbedResponse`, `HealthStatus` (EP-02.2).
- **One-way diagnostic projection (`to_wire()` only, no `from_wire()`):**
  `RequestContext` — its projection omits `cancel`/`budget`/`capabilities`
  (a `CancelToken` instance, an opaque `BudgetHandle`, and opaque
  `Capability` values are not wire DTOs).
- **No wire helpers yet:** the `StreamEvent` variants (`Item`, `Heartbeat`,
  `Done`, `Error`) — each carries a `kind` discriminator, but general wire
  serialization for the streaming envelope is not yet implemented.
  `GenerateTextDelta`, `GenerateToolCall`, `GenerateReasoning`,
  `GenerateHeartbeat` (trivial scalar-only shapes; not yet given wire
  helpers — added incrementally, need-driven, not merely for symmetry, per
  ADR-0024). `Message`, `GenerateRequest` — a `Message`'s `content` may hold `ImagePart`/
  `AudioPart` (no wire shape, see below), and `GenerateRequest.tools` holds
  opaque `ToolSpec` values, so neither type is a full wire DTO yet.
- **Not wire DTOs:** `CancelToken` (a behavioural interface) and the
  `BudgetHandle`/`Capability` opaque stubs (EP-02.1); `ImagePart`/`AudioPart`
  (their `ref: BlobRef` field has no defined wire shape) and the
  `BlobRef`/`ToolSpec` opaque stubs (EP-02.2) — see below.

### Unknown-enum-value tolerance (ADR-0024)

`ErrorInfo.from_wire()` tolerates an unrecognized `code` or `category`
string (a value from a future SemVer-compatible version) rather than
raising: both fall back to their respective catch-all member —
`ErrorCode.INTERNAL` and `ErrorCategory.Internal`. A non-string `code` or
`category` is a malformed field, not a forward-compatible unknown value,
and still raises `ValueError` deterministically.

### Unknown-enum-value tolerance — EP-02.2 enums

Unlike `ErrorCode`/`ErrorCategory` (§12.3), which define an explicit
catch-all member (`INTERNAL`/`Internal`) specifically for forward-compatible
tolerance, none of EP-02.2's enums (`FinishReason`, `Modality`,
`LatencyClass`, `QualityTier`, `ToolChoice`, `MessageRole`, `MessageTrust`)
have a designated catch-all in §12.6. `from_wire()` on the types that use
them therefore **raises `ValueError` deterministically** for an
unrecognized value rather than inventing a silent fallback mapping — e.g.
`GenerateDone.from_wire({"finishReason": "SomeFutureReason", ...})` raises,
it does not silently coerce to `FinishReason.Stop`.

### Enforced scalar invariants

`Cost.amount` (`Micros`), `ErrorInfo.retryAfter` (`DurationMs`), and
`TokenUsage`'s `input`/`output`/`cachedInput` fields validate on
construction (`__post_init__`, so direct construction and `from_wire()`
enforce identical rules):

- always rejected: `float`, `bool` (Python's `bool` is an `int` subclass).
- `ErrorInfo.retryAfter` is additionally rejected if negative — §12.1
  states `DurationMs` is explicitly "non-negative milliseconds".
- `Cost.amount` and `TokenUsage` counts accept negative values: §12.1
  states `Micros` "avoids float" but, unlike `DurationMs`, does not state a
  sign constraint, and the same is true for the `int32` token-count
  fields — no such constraint is invented here.

The same `float`/`bool` rejection applies to EP-02.2's `int32` fields —
`ModelDescriptor.contextTokens`/`maxOutputTokens`/`priceInput`/
`priceOutput`, `GenerateRequest.maxTokens`, `EmbedResponse.dims`,
`HealthStatus.latencyMsP50` — for the same reason: preserving the declared
wire type, not an invented limit. §12.6 states no numeric *range* limits
(temperature, token counts, price) anywhere, and none are invented here —
e.g. `GenerateRequest.temperature` accepts any `float`.

### `BudgetHandle` and `Capability` — interface stubs (EP-02.1)

`RequestContext.budget: BudgetHandle` and `RequestContext.capabilities:
Capability[]` are named by §12.1 but have no field-level definition
anywhere in the frozen architecture; their real shape is owned by later
issues (`EP-07.6` and `EP-05.4` respectively). EP-02.1 ships them as
zero-field opaque nominal types — real, strongly-typed, importable — with
no invented internal fields or behaviour, per the Solo + AI Delivery
Profile's "accept working behind an interface stub" allowance. See the
docstrings on `contracts._shared.BudgetHandle` / `.Capability`.

### `BlobRef` and `ToolSpec` — interface stubs (EP-02.2)

`ContentPart`'s `Image`/`Audio` variants (`ref: BlobRef`) and
`GenerateRequest.tools: ToolSpec[]` are named by §12.6 but, like
`BudgetHandle`/`Capability` above, have no field-level definition in the
frozen architecture. `ToolSpec`'s real shape is owned by EP-02.3 (§12.7
`Tool`), explicitly out of scope for this issue; no issue yet owns
`BlobRef`'s. Same treatment: zero-field opaque nominal types, real and
importable, no invented shape. See the docstrings on
`contracts._model_provider.BlobRef` / `.ToolSpec`.

### Tests

`tools/test_contracts_shared.py` (EP-02.1) and
`tools/test_model_provider_contract.py` (EP-02.2) — both stdlib runners, no
dependencies:

```bash
python3 tools/test_contracts_shared.py
python3 tools/test_model_provider_contract.py
```

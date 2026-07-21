# contracts

The 5 core contracts (`ModelProvider`, `Tool`, `Agent`, `MemoryStore`, `EventBus`) as typed interfaces + JSON schemas — the platform's narrow waist. Freely importable by every other module.

See [`docs/architecture/12-core-contracts.md`](../docs/architecture/12-core-contracts.md) for the full specification.

## Current status (EP-02.1 + EP-02.2 + EP-02.3)

This package currently implements:

- **EP-02.1 — shared contract types**: the primitives shared by every core
  contract, per [§12.1–12.5](../docs/architecture/12-core-contracts.md) and
  [ADR-0024](../docs/adr/0024-core-contract-conventions.md).
- **EP-02.2 — `ModelProvider` interface plus Generate/Embed types**: the
  first of the five core contracts, per
  [§12.6](../docs/architecture/12-core-contracts.md#126-contract-1--modelprovider)
  and [ADR-0002](../docs/adr/0002-provider-tool-agent-plugin-contracts.md).
- **EP-02.3 — `Tool` interface plus ToolSpec and SideEffectClass**: the
  second of the five core contracts, per
  [§12.7](../docs/architecture/12-core-contracts.md#127-contract-2--tool),
  [ADR-0002](../docs/adr/0002-provider-tool-agent-plugin-contracts.md), and
  [ADR-0009](../docs/adr/0009-authz-rbac-plus-capability-tokens.md).

`Agent`, `MemoryStore`, and `EventBus` themselves land in later EP-02.x
issues and are not yet implemented. **No provider adapter and no real tool
adapter exist** — `StubModelProvider` and `StubTool` (below) are
deterministic, in-memory canned implementations for interface conformance
and reuse by later conformance-suite work; neither makes network calls,
touches the filesystem, spawns a subprocess, or integrates any vendor
SDK/MCP transport. **No tool runtime exists either**: there is no dispatcher,
registry, effect ledger, or capability-token enforcement anywhere in this
package — see "Deferred runtime behaviour" below.

All public types are re-exported from the package root — import from
`contracts`, not from the internal `contracts._shared` /
`contracts._model_provider` / `contracts._tool` implementation modules:

```python
from contracts import Id, RequestContext, ErrorCode, StreamEvent
from contracts import ModelProvider, GenerateRequest, StubModelProvider
from contracts import Tool, ToolSpec, ToolCall, ToolResult, StubTool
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
| `BlobRef`, `JsonSchema` | Forward-referenced types named by §12.6 field types (`ContentPart.Image/Audio.ref`, `GenerateRequest.outputSchema`) but not owned by EP-02.2. `JsonSchema` is the `Json` alias (a JSON Schema document is itself an arbitrary JSON value). `BlobRef` is a zero-field opaque nominal stub — real and importable, no invented shape — mirroring EP-02.1's `BudgetHandle`/`Capability` treatment; no issue yet owns its real shape. |

`GenerateRequest.tools: ToolSpec[]` (§12.6) is typed with the **canonical**
`ToolSpec` — see the EP-02.3 table below; it is no longer a local opaque
stub in this module. See "`ToolSpec` — EP-02.2/EP-02.3 compatibility" below.

**Async/streaming semantics:** per §12.1's general IDL notation, every
`ModelProvider` operation is async. `generate()` is mapped to a Python
async-generator method rather than a coroutine returning a container —
calling it returns an async iterator immediately (no `await` on the call
itself), and the caller pulls events with `async for`, matching §12.2's
ordered, back-pressured, pull-based `Stream<T>` semantics. A stream ends
after exactly one terminal event (`GenerateDone` or `GenerateError`), never
followed by further events.

### Public surface — EP-02.3 (§12.7)

| Type(s) | Notes |
|---|---|
| `Tool` | Behavioural interface (ABC), no default production behaviour. `spec()` and `invoke()` are both coroutine methods (same "every operation is async" convention `ModelProvider` already established). |
| `ToolSpec` | The **canonical** definition of the type EP-02.2 named in `GenerateRequest.tools: ToolSpec[]` — see "`ToolSpec` — EP-02.2/EP-02.3 compatibility" below. Fields: `name`, `version` (`SemVer`), `description`, `inputSchema`/`outputSchema` (`JsonSchema`), `requiredScopes` (`Capability[]`), `sideEffects` (`SideEffectClass`), `idempotencyKeySupport`, `timeoutMsMax` (`DurationMs`), `cost?` (`Cost`). `__post_init__` validates every declared scalar/enum/nested field and canonicalizes `version`/`requiredScopes` — see "`ToolSpec` — validation and canonicalization" below. |
| `SemVer` | Validating `str` subclass for `ToolSpec.version` — the full **SemVer 2.0.0** grammar (semver.org), ASCII-only, MAJOR.MINOR.PATCH[-prerelease][+build]: core and numeric-prerelease identifiers reject a leading zero unless the identifier is exactly `0`; alphanumeric prerelease identifiers (containing at least one non-digit) are unrestricted; build identifiers may contain leading zeroes (no such rule applies to build metadata); empty prerelease/build identifiers are rejected. No canonical `SemVer` wire type exists elsewhere in the frozen architecture (§12.9 only versions *contracts themselves*, e.g. `ModelProvider@1.4`, with no grammar), so this is a minimal, standard-grammar representation, not an invented one. Syntax validation only — no precedence/ordering behaviour. |
| `SideEffectClass` | Complete, closed 5-member enum: `Pure`, `ReadOnly`, `Idempotent`, `Effectful`, `Dangerous` — "declares what a tool does to the world" (§12.7); drives the retry/ledger/human-gate handling table in [§15.2](../docs/architecture/15-side-effects-idempotency.md#152-sideeffectclass-drives-everything) (not implemented here — see "Deferred runtime behaviour"). |
| `ToolCall`, `ToolCallTrust` | `invoke()`'s call shape. `trust` defaults to `ToolCallTrust.Untrusted` — "args derived from model output are untrusted" (§12.7) — the opposite default from `Message.trust` (`MessageTrust.Trusted`, §12.6). |
| `ToolResult` | `invoke()`'s immediate-result shape: `callId`, `output` (untrusted `Json`, never marked trusted here), `cost?`, `effects?` (`EffectRecord[]`). |
| `ToolEvent` | `= StreamEvent[Json]` (§12.7 verbatim) — reuses the exact EP-02.1 `Item`/`Heartbeat`/`Done`/`Error` classes; not a second, competing streaming envelope. |
| `EffectRecord`, `EffectPhase` | Minimal canonical **data shape** for [§15.4](../docs/architecture/15-side-effects-idempotency.md#154-the-effect-ledger)'s `EffectRecord`, needed only because `ToolResult.effects` is typed `EffectRecord[]`. The effect **ledger** (two-phase guard, reconciliation, persistence) is owned by `EP-12.4`, not this issue, and is not implemented anywhere in this module. The frozen field name `class` is a Python reserved word — the field is `class_` (wire key is still `"class"`). |
| `ToolError` | Exception carrying a §12.3 `ErrorInfo`, raised by the immediate-`ToolResult` branch of `invoke()` when it cannot return a result (mirrors `ModelProviderError`'s role for `embed()`) — e.g. `SCHEMA_VALIDATION_FAILED` from `StubTool`. |
| `StubTool` | Deterministic, in-memory "echo" `Tool` implementation — EP-02.3 acceptance criterion 2 ("a stub tool implements the interface with schema-validated args"). No network, filesystem, subprocess, or other external side effect; declares `SideEffectClass.Pure`. See "`StubTool` — schema-validation scope" below. |

**Async/streaming semantics — `Tool`:** `spec()` and `invoke()` are both
coroutine methods. `invoke()`'s return type maps §12.7's
`OneOf<ToolResult | Stream<ToolEvent>>` to
`Union[ToolResult, AsyncIterator[ToolEvent]]`: unlike `ModelProvider.generate()`
(always a stream), a tool call may resolve to *either* an immediate
`ToolResult` value *or* an async-iterable `Stream<ToolEvent>` for
long-running/streaming tools — the caller distinguishes the two by
`isinstance`/duck-typing (a plain value vs. an object with `__anext__`), no
wire-style `kind` tag is needed because the two members aren't structurally
similar dataclasses the way e.g. `ContentPart`'s variants are.

Wire serialization (name-based fields, string enums, ADR-0024 unknown-field/
unknown-enum tolerance) is available where it currently applies:

- **Full round-trip (`to_wire()` + `from_wire()`):** `TokenUsage`, `Cost`,
  `Principal`, `ErrorInfo` (EP-02.1); `ModelDescriptor`, `ModelCapabilities`,
  `TextPart`, `GenerateDone`, `GenerateError`, `EmbedRequest`,
  `EmbedResponse`, `HealthStatus` (EP-02.2); `ToolCall`, `ToolResult`,
  `EffectRecord` (EP-02.3) — none of these three hold an opaque, wire-shapeless
  nested type, so all three are full wire DTOs.
- **One-way diagnostic/model-facing projection (`to_wire()` only, no
  `from_wire()`):** `RequestContext` — its projection omits
  `cancel`/`budget`/`capabilities` (a `CancelToken` instance, an opaque
  `BudgetHandle`, and opaque `Capability` values are not wire DTOs).
  `ToolSpec` (EP-02.3) — its projection omits `requiredScopes` for the same
  reason (`Capability[]` has no defined wire shape); there is no
  `from_wire()` because an opaque `Capability` cannot be reconstructed from
  the wire.
- **No wire helpers yet:** the `StreamEvent` variants (`Item`, `Heartbeat`,
  `Done`, `Error`) — each carries a `kind` discriminator, but general wire
  serialization for the streaming envelope is not yet implemented.
  `GenerateTextDelta`, `GenerateToolCall`, `GenerateReasoning`,
  `GenerateHeartbeat` (trivial scalar-only shapes; not yet given wire
  helpers — added incrementally, need-driven, not merely for symmetry, per
  ADR-0024). `Message`, `GenerateRequest` — a `Message`'s `content` may hold `ImagePart`/
  `AudioPart` (no wire shape, see below), and `GenerateRequest.tools` holds
  `ToolSpec` values whose own `to_wire()` is itself only a one-way
  projection, so neither type is a full wire DTO yet.
- **Not wire DTOs:** `CancelToken` (a behavioural interface) and the
  `BudgetHandle`/`Capability` opaque stubs (EP-02.1); `ImagePart`/`AudioPart`
  (their `ref: BlobRef` field has no defined wire shape) and the `BlobRef`
  opaque stub (EP-02.2); `Tool` (a behavioural interface, EP-02.3).

### Unknown-enum-value tolerance (ADR-0024)

`ErrorInfo.from_wire()` tolerates an unrecognized `code` or `category`
string (a value from a future SemVer-compatible version) rather than
raising: both fall back to their respective catch-all member —
`ErrorCode.INTERNAL` and `ErrorCategory.Internal`. A non-string `code` or
`category` is a malformed field, not a forward-compatible unknown value,
and still raises `ValueError` deterministically.

### Unknown-enum-value tolerance — EP-02.2 / EP-02.3 enums

Unlike `ErrorCode`/`ErrorCategory` (§12.3), which define an explicit
catch-all member (`INTERNAL`/`Internal`) specifically for forward-compatible
tolerance, none of EP-02.2's enums (`FinishReason`, `Modality`,
`LatencyClass`, `QualityTier`, `ToolChoice`, `MessageRole`, `MessageTrust`)
or EP-02.3's enums (`SideEffectClass`, `ToolCallTrust`, `EffectPhase`) have a
designated catch-all in §12.6/§12.7/§15.4. Parsing an unrecognized value
therefore **raises `ValueError` deterministically** rather than inventing a
silent fallback mapping — e.g. `GenerateDone.from_wire({"finishReason":
"SomeFutureReason", ...})` raises, it does not silently coerce to
`FinishReason.Stop`; likewise `SideEffectClass("SomeFutureClass")` raises
rather than being mapped to any existing member.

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

EP-02.3's `ToolSpec.timeoutMsMax` (`DurationMs`) is validated the same way
`ErrorInfo.retryAfter` is: rejects `bool`/`float` and rejects negative
values — §12.1 states `DurationMs` is explicitly "non-negative
milliseconds".

`Cost.estimated` (`bool`), `Cost.currency` (`str`), and `Cost.usage`
(`Optional[TokenUsage]`) also validate on construction — a nested `Cost` is
embedded in `ToolSpec.cost`/`ToolResult.cost`, so a malformed `Cost` would
otherwise silently bypass those EP-02.3 boundaries too.

### `ToolSpec` — validation and canonicalization (EP-02.3)

`ToolSpec.__post_init__` enforces every declared scalar/enum/nested field,
not just `timeoutMsMax` and `requiredScopes` membership:

- `name`, `description` must be `str`.
- `version` must be a `SemVer` or a syntactically valid plain `str`; a valid
  plain string is **canonicalized in place** to `SemVer` (via
  `object.__setattr__`, the standard frozen-dataclass canonicalization
  technique, applied once inside `__post_init__` before the instance is ever
  observed by calling code) — so `isinstance(spec.version, SemVer)` is
  always true after successful construction. An invalid string, or any
  non-`str`/`SemVer` value, raises `ValueError` deterministically;
  `ToolSpec(version="not-semver", ...)` cannot construct.
- `requiredScopes` accepts any `list`/`tuple` of `Capability` at
  construction (strings, mappings, sets, and other iterables are rejected
  outright, not just validated member-by-member) and is **copied into a
  fresh `tuple`** — never the caller's original list/tuple object — so the
  stored value is always a `tuple` and post-construction mutation of the
  caller's collection cannot change the spec's effective scopes.
- `sideEffects` must be a `SideEffectClass` member (not its wire string).
- `idempotencyKeySupport` must be a real `bool` — `1`/`0` (plain `int`) are
  rejected, not silently accepted and serialized as an integer on `to_wire()`.
- `cost` must be `Cost` or `None`.

`ToolCall.__post_init__` applies the same posture at both direct
construction and `from_wire()` (a single choke point): a plain `str`
`callId` is canonicalized to `Id`; `name` must be `str` (a wire `number`/
`bool`/`null` name is rejected, not silently accepted); `idempotencyKey`
must be `str` or `None`; `trust` must already be a `ToolCallTrust` member (a
malformed wire `trust` string is rejected earlier, inside `from_wire()`'s
enum lookup). `ToolResult.__post_init__` and `EffectRecord.__post_init__`
apply the equivalent scalar/enum checks for their own fields (`callId`
canonicalizes the same way; `effects` copies into a fresh `tuple` of
`EffectRecord` the same way `requiredScopes` does; `class_`/`phase` must be
their respective enum types).

### `BudgetHandle` and `Capability` — interface stubs (EP-02.1)

`RequestContext.budget: BudgetHandle` and `RequestContext.capabilities:
Capability[]` are named by §12.1 but have no field-level definition
anywhere in the frozen architecture; their real shape is owned by later
issues (`EP-07.6` and `EP-05.4` respectively). EP-02.1 ships them as
zero-field opaque nominal types — real, strongly-typed, importable — with
no invented internal fields or behaviour, per the Solo + AI Delivery
Profile's "accept working behind an interface stub" allowance. See the
docstrings on `contracts._shared.BudgetHandle` / `.Capability`.
`ToolSpec.requiredScopes: Capability[]` (EP-02.3) reuses this exact same
opaque stub — see "wire serialization" above for why that makes
`ToolSpec.to_wire()` a one-way projection.

### `BlobRef` — interface stub (EP-02.2)

`ContentPart`'s `Image`/`Audio` variants (`ref: BlobRef`) are named by
§12.6 but, like `BudgetHandle`/`Capability` above, have no field-level
definition in the frozen architecture, and no issue yet owns it. Same
treatment: a zero-field opaque nominal type, real and importable, no
invented shape. See the docstring on `contracts._model_provider.BlobRef`.

### `ToolSpec` — EP-02.2 / EP-02.3 compatibility

EP-02.2 shipped `contracts.ToolSpec` as a zero-field opaque forward-reference
stub — §12.6 names it (`GenerateRequest.tools: ToolSpec[]`) before its owning
issue (EP-02.3, §12.7) had landed. EP-02.3 replaces that stub with the
canonical definition **in place**: `ToolSpec` is now defined once, in
`contracts._tool` (imported by `contracts._model_provider`, never the other
way around — no import cycle), and `from contracts import ToolSpec` always
resolves to that single class. `GenerateRequest.tools` references the exact
same class identity; there is no second, competing `ToolSpec` anywhere in
the repository. `tools/test_tool_contract.py` carries the regression
coverage for this: class-identity checks across `contracts`,
`contracts._model_provider`, and `contracts._tool`; a `GenerateRequest.tools`
construction/compatibility test; and a check that exactly one `ToolSpec`
class is reachable from the public package.

### `StubTool` — schema-validation scope (EP-02.3)

§12.7 assigns `arguments`-vs-`inputSchema` validation to "the runtime",
performed "before dispatch" — no such runtime/dispatcher exists yet in this
repository (explicitly out of scope for EP-02.3: no registry, no
dispatcher, no MCP transport, no effect ledger). `StubTool.invoke()`
performs that validation itself, only so EP-02.3 acceptance criterion 2 ("A
stub tool implements the interface with schema-validated args") is
satisfiable now. Its validator (`contracts._tool._stub_schema_errors`)
checks only the stub's own fixed schema shape — a flat JSON object, required
string properties, no additional properties — **not** general JSON Schema
compliance; the platform has neither built nor adopted a general-purpose
JSON Schema validation runtime, and this module does not claim to. Rejected
input raises `ToolError` carrying `ErrorCode.SCHEMA_VALIDATION_FAILED`
(§12.3's frozen taxonomy).

Diagnostics are **deterministic regardless of the input mapping's key
insertion order**: required-property checks iterate the schema's own fixed
`required` order (schema-defined, never insertion-order-dependent to begin
with), and unexpected-property / wrong-type-property diagnostics are sorted
by property name before being appended to the error list. Two
semantically-identical invalid mappings that differ only in key order
therefore always produce a byte-identical joined error message. This is
diagnostic-ordering determinism for the stub's own fixed shape only — not a
claim of general JSON Schema diagnostic ordering.

### Deferred runtime behaviour (EP-02.3)

Not implemented anywhere in this package — owned by later issues:

- **Runtime dispatch**: pre-dispatch `inputSchema`/`requiredScopes`
  validation against a real registry (§12.7's "the runtime validates ...
  before dispatch") — no dispatcher exists yet.
- **Effect ledger**: the two-phase Intended/Committed guard, race handling,
  and reconciliation ladder ([§15](../docs/architecture/15-side-effects-idempotency.md))
  — owned by `EP-12.4`. `EffectRecord` here is a data shape only.
  `SideEffectClass` is declared and typed but nothing in this package acts
  on it (no retry policy, no ledger routing, no human-gate enforcement).
  `Dangerous` tools are not actually blocked from executing by anything in
  this module — that gate is runtime behaviour.
  `Effectful`/`Idempotent` de-dupe-by-key (§15.10 conformance obligation 1)
  is not implemented — `StubTool` declares `idempotencyKeySupport=False`.
- **Capability enforcement**: `ToolSpec.requiredScopes` is declared and
  typed but not checked against `ctx.capabilities` anywhere in this
  package — that is `EP-05.4`/`EP-05.6`.
- **MCP adapters, native tools (filesystem/browser/code-exec), agent-as-tool**:
  none exist; `Tool` is a behavioural interface only, `StubTool` is a
  deterministic in-memory test double, not an adapter of any kind.
- **Cross-contract / per-contract conformance suites** (`EP-02.5`/`EP-02.6`):
  not built here; this issue's own test file
  (`tools/test_tool_contract.py`) is a self-test suite for this module's
  types, not the reusable conformance kit those later issues own.

### Tests

`tools/test_contracts_shared.py` (EP-02.1),
`tools/test_model_provider_contract.py` (EP-02.2), and
`tools/test_tool_contract.py` (EP-02.3) — all stdlib runners, no
dependencies:

```bash
python3 tools/test_contracts_shared.py
python3 tools/test_model_provider_contract.py
python3 tools/test_tool_contract.py
```

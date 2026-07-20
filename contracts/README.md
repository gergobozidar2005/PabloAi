# contracts

The 5 core contracts (`ModelProvider`, `Tool`, `Agent`, `MemoryStore`, `EventBus`) as typed interfaces + JSON schemas — the platform's narrow waist. Freely importable by every other module.

See [`docs/architecture/12-core-contracts.md`](../docs/architecture/12-core-contracts.md) for the full specification.

## Current status (EP-02.1)

This package currently implements **EP-02.1 — shared contract types**: the
primitives shared by every core contract, per
[§12.1–12.5](../docs/architecture/12-core-contracts.md) and
[ADR-0024](../docs/adr/0024-core-contract-conventions.md). `ModelProvider`,
`Tool`, `Agent`, `MemoryStore`, and `EventBus` themselves land in later
EP-02.x issues and are not yet implemented.

All public types are re-exported from the package root — import from
`contracts`, not from `contracts._shared` (an internal implementation
module):

```python
from contracts import Id, RequestContext, ErrorCode, StreamEvent
```

### Public surface

| §    | Type(s) |
|------|---------|
| 12.1 | `Id`, `TenantId`, `TraceId`, `Json`, `DurationMs` (+ `duration_ms()`), `Micros` (+ `micros()`), `TokenUsage`, `Cost` |
| 12.1 | `RequestContext`, `Principal`, `PrincipalKind` |
| 12.1 | `parse_timestamp()` / `format_timestamp()` — RFC3339 UTC millisecond-precision `Timestamp` wire conversion for the aware `datetime.datetime` values used internally |
| 12.2 | `StreamEvent` (`Item`, `Heartbeat`, `Done`, `Error` — the `OneOf` variants) |
| 12.3 | `ErrorInfo`, `ErrorCategory`, `ErrorCode`, `default_retryable()`, `parse_error_code()` |
| 12.5 | `CancelToken` (behavioural interface only — no production implementation ships here), `CancelReason` |

Wire serialization (name-based fields, string enums, ADR-0024 unknown-field/
unknown-enum tolerance) is available where it currently applies:

- **Full round-trip (`to_wire()` + `from_wire()`):** `TokenUsage`, `Cost`,
  `Principal`, `ErrorInfo`.
- **One-way diagnostic projection (`to_wire()` only, no `from_wire()`):**
  `RequestContext` — its projection omits `cancel`/`budget`/`capabilities`
  (a `CancelToken` instance, an opaque `BudgetHandle`, and opaque
  `Capability` values are not wire DTOs).
- **No wire helpers yet:** the `StreamEvent` variants (`Item`, `Heartbeat`,
  `Done`, `Error`) — each carries a `kind` discriminator, but general wire
  serialization for the streaming envelope is not yet implemented.
- **Not wire DTOs:** `CancelToken` (a behavioural interface) and the
  `BudgetHandle`/`Capability` opaque stubs (see below).

### Unknown-enum-value tolerance (ADR-0024)

`ErrorInfo.from_wire()` tolerates an unrecognized `code` or `category`
string (a value from a future SemVer-compatible version) rather than
raising: both fall back to their respective catch-all member —
`ErrorCode.INTERNAL` and `ErrorCategory.Internal`. A non-string `code` or
`category` is a malformed field, not a forward-compatible unknown value,
and still raises `ValueError` deterministically.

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

### `BudgetHandle` and `Capability` — interface stubs

`RequestContext.budget: BudgetHandle` and `RequestContext.capabilities:
Capability[]` are named by §12.1 but have no field-level definition
anywhere in the frozen architecture; their real shape is owned by later
issues (`EP-07.6` and `EP-05.4` respectively). EP-02.1 ships them as
zero-field opaque nominal types — real, strongly-typed, importable — with
no invented internal fields or behaviour, per the Solo + AI Delivery
Profile's "accept working behind an interface stub" allowance. See the
docstrings on `contracts._shared.BudgetHandle` / `.Capability`.

### Tests

`tools/test_contracts_shared.py` (stdlib runner, no dependencies):

```bash
python3 tools/test_contracts_shared.py
```

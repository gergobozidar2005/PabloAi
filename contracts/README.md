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

Every `struct` type exposes `to_wire()` / `from_wire()` for the wire rules
(name-based fields, string enums, ADR-0024 unknown-field/unknown-enum
tolerance).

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

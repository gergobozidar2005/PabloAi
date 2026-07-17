"""EP-02.1 — shared contract primitives (implementation).

Types shared by every core contract (ModelProvider, Tool, Agent, MemoryStore,
EventBus), per docs/architecture/12-core-contracts.md §12.1-12.5 and
ADR-0024. This module is internal; the public surface is re-exported by
contracts/__init__.py.

Wire rules (ADR-0024 "ignore-unknown rule"): `from_wire` tolerates unknown
dict keys and falls back to ErrorCode.INTERNAL for unrecognized error-code
strings. Enums serialize by member name.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Generic, Mapping, Optional, Tuple, TypeVar, Union

# ─────────────────────────── §12.1 shared scalar types ──────────────────────

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+_[A-Za-z0-9_-]+$")


class Id(str):
    """Opaque, URL-safe identifier, <=128 chars, prefixed by kind (e.g. "gol_...").

    §12.1: `type Id = string // opaque, URL-safe, <=128 chars, prefixed by
    kind e.g. "gol_", "stp_"`.
    """

    __slots__ = ()

    def __new__(cls, value: str) -> "Id":
        if not isinstance(value, str) or not value:
            raise ValueError("Id must be a non-empty string")
        if len(value) > 128:
            raise ValueError(f"Id exceeds 128 chars: {len(value)}")
        if not _ID_RE.match(value):
            raise ValueError(
                f"Id must be URL-safe and prefixed by kind (e.g. 'gol_x'): {value!r}"
            )
        return super().__new__(cls, value)


# TenantId = Id (§12.1: `type TenantId = Id`).
TenantId = Id


_TRACEPARENT_RE = re.compile(
    r"^(?!ff)[0-9a-f]{2}-(?!0{32})[0-9a-f]{32}-(?!0{16})[0-9a-f]{16}-[0-9a-f]{2}$"
)


class TraceId(str):
    """W3C traceparent-compatible trace identifier.

    §12.1: `type TraceId = string // W3C traceparent-compatible`. Format:
    version-traceid-parentid-flags, per the W3C Trace Context specification.
    """

    __slots__ = ()

    def __new__(cls, value: str) -> "TraceId":
        if not isinstance(value, str) or not _TRACEPARENT_RE.match(value.lower()):
            raise ValueError(f"TraceId must be a valid W3C traceparent: {value!r}")
        return super().__new__(cls, value.lower())


# Json = arbitrary JSON value (§12.1: `type Json = value`).
Json = Any

# DurationMs = non-negative milliseconds (§12.1: `type DurationMs = int64`).
DurationMs = int


def duration_ms(value: int) -> DurationMs:
    """Validating constructor for DurationMs (non-negative milliseconds)."""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"DurationMs must be a non-negative int: {value!r}")
    return value


# Micros = money in micro-units of USD, never float (§12.1: `type Micros = int64`).
Micros = int


def micros(value: int) -> Micros:
    """Validating constructor for Micros (integer, avoids float money)."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Micros must be an int, got {type(value).__name__}")
    return value


_TIMESTAMP_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})$"
)


def parse_timestamp(wire: str) -> datetime:
    """Parse an RFC3339 UTC millisecond-precision Timestamp (§12.1) into an
    aware datetime.datetime (UTC)."""
    if not isinstance(wire, str) or not _TIMESTAMP_RE.match(wire):
        raise ValueError(f"Timestamp must be RFC3339 UTC: {wire!r}")
    normalized = wire[:-1] + "+00:00" if wire.endswith("Z") else wire
    dt = datetime.fromisoformat(normalized)
    return dt.astimezone(timezone.utc)


def format_timestamp(dt: datetime) -> str:
    """Format an aware datetime.datetime as an RFC3339 UTC millisecond-
    precision Timestamp (§12.1). Rejects naive datetimes (no local-time
    assumptions)."""
    if dt.tzinfo is None:
        raise ValueError("Timestamp datetime must be timezone-aware")
    dt_utc = dt.astimezone(timezone.utc)
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt_utc.microsecond // 1000:03d}Z"


# ─────────────────────────── §12.1 TokenUsage / Cost ────────────────────────


@dataclass(frozen=True)
class TokenUsage:
    """§12.1: `struct TokenUsage { input: int32; output: int32; cachedInput?: int32 }`."""

    input: int
    output: int
    cachedInput: Optional[int] = None

    def to_wire(self) -> dict:
        out = {"input": self.input, "output": self.output}
        if self.cachedInput is not None:
            out["cachedInput"] = self.cachedInput
        return out

    @staticmethod
    def from_wire(d: Mapping[str, Any]) -> "TokenUsage":
        return TokenUsage(
            input=d["input"],
            output=d["output"],
            cachedInput=d.get("cachedInput"),
        )


@dataclass(frozen=True)
class Cost:
    """§12.1: `struct Cost { amount: Micros; currency: string = "USD";
    usage?: TokenUsage; estimated: bool }`."""

    amount: Micros
    estimated: bool
    currency: str = "USD"
    usage: Optional[TokenUsage] = None

    def to_wire(self) -> dict:
        out: dict = {
            "amount": self.amount,
            "currency": self.currency,
            "estimated": self.estimated,
        }
        if self.usage is not None:
            out["usage"] = self.usage.to_wire()
        return out

    @staticmethod
    def from_wire(d: Mapping[str, Any]) -> "Cost":
        usage = d.get("usage")
        return Cost(
            amount=d["amount"],
            currency=d.get("currency", "USD"),
            usage=TokenUsage.from_wire(usage) if usage is not None else None,
            estimated=d["estimated"],
        )


# ─────────────────────────── §12.1 Principal / RequestContext ──────────────


class PrincipalKind(Enum):
    """§12.1: `enum{ User, Agent, Service }` (inline in Principal)."""

    User = "User"
    Agent = "Agent"
    Service = "Service"


@dataclass(frozen=True)
class Principal:
    """§12.1: `struct Principal { kind: enum{...}; id: Id; onBehalfOf?: Id }`."""

    kind: PrincipalKind
    id: Id
    onBehalfOf: Optional[Id] = None

    def to_wire(self) -> dict:
        out = {"kind": self.kind.value, "id": str(self.id)}
        if self.onBehalfOf is not None:
            out["onBehalfOf"] = str(self.onBehalfOf)
        return out

    @staticmethod
    def from_wire(d: Mapping[str, Any]) -> "Principal":
        on_behalf = d.get("onBehalfOf")
        return Principal(
            kind=PrincipalKind(d["kind"]),
            id=Id(d["id"]),
            onBehalfOf=Id(on_behalf) if on_behalf is not None else None,
        )


class BudgetHandle:
    """Opaque forward-reference placeholder for §12.1 RequestContext.budget.

    The frozen architecture names this type (`RequestContext.budget:
    BudgetHandle // remaining token/$ budget, see Cost & Metering`) but never
    gives it field-level definition anywhere in docs/architecture or
    docs/adr. Its real shape and mint/verify/consume behaviour are owned by
    EP-07.6 ("Budget enforcement hook (BudgetHandle) in the router").

    Per the Solo + AI Delivery Profile Definition of Ready item 5 ("the
    owner accepts working behind an interface stub"), EP-02.1 implements
    this as a zero-field opaque nominal type: real, importable, and strongly
    typed, but with no invented internal semantics. Do not add fields here
    without an architecture decision — see EP-07.6.
    """

    __slots__ = ()


class Capability:
    """Opaque forward-reference placeholder for §12.1 RequestContext.capabilities.

    The frozen architecture names this type (`RequestContext.capabilities:
    Capability[] // scoped grants for this call (see AuthZ / ADR-0009)`) but
    never gives it field-level definition anywhere in docs/architecture or
    docs/adr. Its real shape and mint/verify behaviour are owned by EP-05.4
    ("Capability-token library (mint/verify primitives)").

    Per the Solo + AI Delivery Profile Definition of Ready item 5 ("the
    owner accepts working behind an interface stub"), EP-02.1 implements
    this as a zero-field opaque nominal type: real, importable, and strongly
    typed, but with no invented internal semantics. Do not add fields here
    without an architecture decision — see EP-05.4.
    """

    __slots__ = ()


class CancelReason(Enum):
    """§12.5: `reason() -> enum{ UserAbort, DeadlineExceeded, BudgetExceeded,
    ParentCancelled, PolicyStop }?`."""

    UserAbort = "UserAbort"
    DeadlineExceeded = "DeadlineExceeded"
    BudgetExceeded = "BudgetExceeded"
    ParentCancelled = "ParentCancelled"
    PolicyStop = "PolicyStop"


class CancelToken(ABC):
    """§12.5: `interface CancelToken { isCancelled() -> bool; reason() ->
    enum{...}?; onCancel(handler) }`.

    Behavioural interface only — no production implementation ships in
    contracts/; runtime cancellation propagation is later-EP behaviour.
    """

    @abstractmethod
    def isCancelled(self) -> bool:
        ...

    @abstractmethod
    def reason(self) -> Optional[CancelReason]:
        ...

    @abstractmethod
    def onCancel(self, handler) -> None:
        ...


@dataclass(frozen=True)
class RequestContext:
    """§12.1: threaded through every contract call. See `struct
    RequestContext { ... }`."""

    tenantId: TenantId
    principal: Principal
    traceId: TraceId
    deadline: datetime
    cancel: CancelToken
    budget: BudgetHandle
    capabilities: Tuple[Capability, ...]
    attributes: Mapping[str, str]
    goalId: Optional[Id] = None
    stepId: Optional[Id] = None

    def __post_init__(self) -> None:
        if self.deadline.tzinfo is None:
            raise ValueError("RequestContext.deadline must be timezone-aware")
        for cap in self.capabilities:
            if not isinstance(cap, Capability):
                raise ValueError("RequestContext.capabilities must contain Capability values")

    def to_wire(self) -> dict:
        out = {
            "tenantId": str(self.tenantId),
            "principal": self.principal.to_wire(),
            "traceId": str(self.traceId),
            "deadline": format_timestamp(self.deadline),
            "attributes": dict(self.attributes),
        }
        if self.goalId is not None:
            out["goalId"] = str(self.goalId)
        if self.stepId is not None:
            out["stepId"] = str(self.stepId)
        return out


# ─────────────────────────── §12.2 StreamEvent<T> ────────────────────────────

T = TypeVar("T")


@dataclass(frozen=True)
class Item(Generic[T]):
    """§12.2: `Item<T>` — a payload chunk."""

    value: T
    kind: str = field(default="Item", init=False)


@dataclass(frozen=True)
class Heartbeat:
    """§12.2: `Heartbeat{ at: Timestamp }`."""

    at: datetime
    kind: str = field(default="Heartbeat", init=False)

    def __post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("Heartbeat.at must be timezone-aware")


@dataclass(frozen=True)
class Done:
    """§12.2: `Done{ at: Timestamp; usage?: TokenUsage; cost?: Cost }`."""

    at: datetime
    usage: Optional[TokenUsage] = None
    cost: Optional[Cost] = None
    kind: str = field(default="Done", init=False)

    def __post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("Done.at must be timezone-aware")


@dataclass(frozen=True)
class Error:
    """§12.2 terminal stream event: `Error{ error: ErrorInfo }`. See §12.3."""

    error: "ErrorInfo"
    kind: str = field(default="Error", init=False)


# §12.2: `struct StreamEvent<T> = OneOf<Item<T> | Heartbeat{...} | Done{...} | Error{...}>`.
# Parameterizable tagged union: StreamEvent[SomeT] == Union[Item[SomeT], Heartbeat, Done, Error].
StreamEvent = Union[Item[T], Heartbeat, Done, Error]


# ─────────────────────────── §12.3 Error model ───────────────────────────────


class ErrorCategory(Enum):
    """§12.3: `enum ErrorCategory { Client, Auth, Policy, Resource, Provider,
    Timeout, Cancelled, Internal }`."""

    Client = "Client"
    Auth = "Auth"
    Policy = "Policy"
    Resource = "Resource"
    Provider = "Provider"
    Timeout = "Timeout"
    Cancelled = "Cancelled"
    Internal = "Internal"


class ErrorCode(Enum):
    """§12.3: `enum ErrorCode { ... }` — full closed set."""

    INVALID_ARGUMENT = "INVALID_ARGUMENT"
    SCHEMA_VALIDATION_FAILED = "SCHEMA_VALIDATION_FAILED"
    NOT_FOUND = "NOT_FOUND"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    FAILED_PRECONDITION = "FAILED_PRECONDITION"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    CAPABILITY_MISSING = "CAPABILITY_MISSING"
    POLICY_VIOLATION = "POLICY_VIOLATION"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    RATE_LIMITED = "RATE_LIMITED"
    RESOURCE_EXHAUSTED = "RESOURCE_EXHAUSTED"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    BAD_PROVIDER_OUTPUT = "BAD_PROVIDER_OUTPUT"
    DEADLINE_EXCEEDED = "DEADLINE_EXCEEDED"
    CANCELLED = "CANCELLED"
    INTERNAL = "INTERNAL"


# §12.3 normative rule: "RATE_LIMITED, PROVIDER_UNAVAILABLE, RESOURCE_EXHAUSTED,
# INTERNAL are the only default-retryable codes."
_DEFAULT_RETRYABLE = frozenset(
    {
        ErrorCode.RATE_LIMITED,
        ErrorCode.PROVIDER_UNAVAILABLE,
        ErrorCode.RESOURCE_EXHAUSTED,
        ErrorCode.INTERNAL,
    }
)


def default_retryable(code: ErrorCode) -> bool:
    """§12.3 normative default-retryable rule for a given ErrorCode."""
    return code in _DEFAULT_RETRYABLE


def parse_error_code(wire: str) -> ErrorCode:
    """Parse a wire ErrorCode string, falling back to INTERNAL for any
    unrecognized value (ADR-0024 ignore-unknown rule)."""
    try:
        return ErrorCode(wire)
    except ValueError:
        return ErrorCode.INTERNAL


@dataclass(frozen=True)
class ErrorInfo:
    """§12.3: `struct ErrorInfo { code; category; retryable; message;
    retryAfter?; details?; cause?; traceId }`."""

    code: ErrorCode
    category: ErrorCategory
    retryable: bool
    message: str
    traceId: TraceId
    retryAfter: Optional[DurationMs] = None
    details: Optional[Mapping[str, Any]] = None
    cause: Optional["ErrorInfo"] = None

    def to_wire(self) -> dict:
        out: dict = {
            "code": self.code.value,
            "category": self.category.value,
            "retryable": self.retryable,
            "message": self.message,
            "traceId": str(self.traceId),
        }
        if self.retryAfter is not None:
            out["retryAfter"] = self.retryAfter
        if self.details is not None:
            out["details"] = dict(self.details)
        if self.cause is not None:
            out["cause"] = self.cause.to_wire()
        return out

    @staticmethod
    def from_wire(d: Mapping[str, Any]) -> "ErrorInfo":
        cause = d.get("cause")
        return ErrorInfo(
            code=parse_error_code(d["code"]),
            category=ErrorCategory(d["category"]),
            retryable=d["retryable"],
            message=d["message"],
            traceId=TraceId(d["traceId"]),
            retryAfter=d.get("retryAfter"),
            details=d.get("details"),
            cause=ErrorInfo.from_wire(cause) if cause is not None else None,
        )

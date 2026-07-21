"""EP-02.3 — Tool interface plus ToolSpec and SideEffectClass (implementation).

The `Tool` contract and its directly owned request/result/event/spec types,
per docs/architecture/12-core-contracts.md §12.7 and
docs/adr/0002-provider-tool-agent-plugin-contracts.md,
docs/adr/0009-authz-rbac-plus-capability-tokens.md. This module is internal;
the public surface is re-exported by contracts/__init__.py.

Per §12.1's general IDL notation ("`interface I { m(args) -> R }` ... `m` is
an async operation returning `R` (or a `Stream`)") — the same convention
`contracts._model_provider` already applies to every `ModelProvider`
operation — both `Tool` methods are `async`: `spec()` is a coroutine method,
and `invoke()` is a coroutine whose *resolved value* is the frozen
`OneOf<ToolResult | Stream<ToolEvent>>` union. Unlike `ModelProvider.generate()`
(always a stream — "the ONLY generation entry point"), §12.7's `invoke()` may
resolve to *either* an immediate `ToolResult` value *or* an async-iterable
`Stream<ToolEvent>`, so it is typed `Union[ToolResult, AsyncIterator[ToolEvent]]`
rather than forcing every tool through the streaming path. The two members
are structurally distinguishable at the call site by `isinstance`/duck-typing
(a plain dataclass value vs. an async iterator), so — unlike the tagged
`OneOf`s elsewhere in the contracts (`ContentPart`, `GenerateEvent`, ...)
that need an explicit `kind` discriminator to disambiguate structurally
similar dataclasses — no wire-style tag is needed here.

`ToolEvent` reuses `contracts._shared.StreamEvent` (§12.2) parameterized with
`Json` rather than defining a second, competing streaming envelope: §12.7
states `ToolEvent = StreamEvent<Json>` verbatim, so `Item`/`Heartbeat`/`Done`/
`Error` are the exact same EP-02.1 classes used by every other stream in the
platform.

ToolSpec compatibility with EP-02.2 (see also contracts/README.md): EP-02.2
shipped `contracts.ToolSpec` as a zero-field opaque forward-reference stub
(named by §12.6's `GenerateRequest.tools: ToolSpec[]`, owned by this issue)
so `GenerateRequest` could be typed before this issue landed. This module is
the single canonical definition; `contracts._model_provider` now imports
`ToolSpec` from here (not the other way around — `_tool` has no dependency
on `_model_provider`, so there is no import cycle) and `GenerateRequest.tools`
references this exact class. There is exactly one `ToolSpec` class in the
repository; `from contracts import ToolSpec` always resolves to it.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import AsyncIterator, Mapping, Optional, Tuple, Union

from ._shared import (
    Capability,
    Cost,
    DurationMs,
    ErrorCategory,
    ErrorCode,
    ErrorInfo,
    Id,
    Json,
    RequestContext,
    StreamEvent,
    TenantId,
    _require_strict_int,
    format_timestamp,
    parse_timestamp,
)

# §12.7: `inputSchema: JsonSchema; outputSchema: JsonSchema`. Same trivial
# alias as contracts._model_provider.JsonSchema (a JSON Schema document is
# itself an arbitrary JSON value, §12.1's `Json`) — defined again locally
# rather than imported from `_model_provider` to avoid a circular import
# (`_model_provider` depends on `_tool` for the canonical `ToolSpec`, so
# `_tool` must not depend back on `_model_provider`). Both aliases resolve
# to the exact same `Json`/`Any` object, so there is no identity split.
JsonSchema = Json


# ─────────────────────────── §12.7 SemVer ────────────────────────────────────
#
# Explicit ASCII character classes (`[0-9]`, `[A-Za-z]`) throughout, never
# `\d`/`\w`: Python's `\d` matches any Unicode decimal-digit codepoint (e.g.
# U+0662 ARABIC-INDIC DIGIT TWO) unless `re.ASCII` is passed, which would
# silently admit non-ASCII "digits" into a grammar that must be ASCII-only.
# Literal `[0-9]`/`[A-Za-z]` ranges are exact codepoint ranges regardless of
# any flag, so this is ASCII-safe without relying on a mode flag.
#
# Grammar is the official semver.org 2.0.0 BNF, transcribed identifier-by-
# identifier (not "any `[0-9A-Za-z-]+` run") so each dot-separated prerelease
# identifier is independently classified as numeric (`0` or `[1-9][0-9]*` —
# no leading zero unless exactly zero) or alphanumeric (`[0-9]*[A-Za-z-][0-9A-Za-z-]*`
# — must contain at least one non-digit, digits alone fall through to the
# numeric alternative and are rejected there if they have a leading zero).
# Build identifiers reuse the plain `[0-9A-Za-z-]+` run: §12.7/semver.org
# impose no leading-zero rule on build metadata.
_SEMVER_CORE_IDENT = r"(?:0|[1-9][0-9]*)"
_SEMVER_PRERELEASE_IDENT = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
_SEMVER_BUILD_IDENT = r"[0-9A-Za-z-]+"

_SEMVER_RE = re.compile(
    rf"^{_SEMVER_CORE_IDENT}\.{_SEMVER_CORE_IDENT}\.{_SEMVER_CORE_IDENT}"
    rf"(?:-{_SEMVER_PRERELEASE_IDENT}(?:\.{_SEMVER_PRERELEASE_IDENT})*)?"
    rf"(?:\+{_SEMVER_BUILD_IDENT}(?:\.{_SEMVER_BUILD_IDENT})*)?$"
)


class SemVer(str):
    """Validating string type for §12.7 `ToolSpec.version: SemVer`.

    No canonical `SemVer` wire type exists anywhere in the frozen
    architecture or in an already-landed contract: §12.9 cites *contract*-
    level versioning examples ("`ModelProvider@1.4`") but that versions a
    contract itself, not this per-tool field, and gives no grammar. Rather
    than invent a bespoke grammar or add an external dependency, this
    implements exactly the standard MAJOR.MINOR.PATCH[-prerelease][+build]
    grammar the name refers to (semver.org 2.0.0) as a validating `str`
    subclass — the same pattern already used for `Id`/`TraceId` in
    `contracts._shared`. Validates syntax only; no precedence/ordering
    behaviour is implemented (not required by §12.7).
    """

    __slots__ = ()

    def __new__(cls, value: str) -> "SemVer":
        if not isinstance(value, str) or not _SEMVER_RE.match(value):
            raise ValueError(
                "SemVer must satisfy MAJOR.MINOR.PATCH[-prerelease][+build] "
                f"per semver.org 2.0.0: {value!r}"
            )
        return super().__new__(cls, value)


# ─────────────────────────── §12.7 SideEffectClass ──────────────────────────


class SideEffectClass(Enum):
    """§12.7: "Central to P0-4. Declares what a tool does to the world."
    Complete, closed five-member enum — see §15.2's per-class retry/ledger/
    human-gate table. No catch-all member is defined for this enum (unlike
    `ErrorCode`/`ErrorCategory`'s `INTERNAL`/`Internal`), so an unrecognized
    wire value is rejected deterministically (`SideEffectClass(wire)` raises
    `ValueError`) rather than silently mapped — the same posture EP-02.2
    documented for its own catch-all-free enums (`FinishReason`, `Modality`,
    ...); see contracts/README.md.
    """

    Pure = "Pure"
    ReadOnly = "ReadOnly"
    Idempotent = "Idempotent"
    Effectful = "Effectful"
    Dangerous = "Dangerous"


# ─────────────────────────── §12.7 ToolSpec ──────────────────────────────────


@dataclass(frozen=True)
class ToolSpec:
    """§12.7: `struct ToolSpec { name; version; description; inputSchema;
    outputSchema; requiredScopes; sideEffects; idempotencyKeySupport;
    timeoutMsMax; cost? }`. The canonical definition — see module docstring
    for the EP-02.2 compatibility note.

    No `from_wire()`: `requiredScopes: Capability[]` holds the opaque,
    zero-field `Capability` stub (contracts._shared.Capability), which has
    no defined wire shape (its real shape is owned by EP-05.4) — the same
    reason `RequestContext.to_wire()` is a one-way projection. `to_wire()`
    is still provided as a one-way projection for the model-facing fields
    (`ToolSpec.description` is explicitly "model-facing; used for tool
    selection" per §12.7) and simply omits `requiredScopes`, exactly as
    `RequestContext.to_wire()` omits its own opaque fields — see
    contracts/README.md.

    `__post_init__` enforces every declared scalar/enum/nested type (not
    just `timeoutMsMax`/`requiredScopes` membership, the two checks EP-02.3
    originally shipped): a plain `str` `version` is canonicalized to `SemVer`
    in place (via `object.__setattr__`, the standard frozen-dataclass
    canonicalization technique — safe here because it runs once, inside
    `__post_init__`, before the instance is ever observed by calling code);
    an invalid string or any non-`str`/`SemVer` value raises deterministically
    instead of silently retaining an un-validated `version`. `requiredScopes`
    is copied into a fresh `tuple` the same way, so a caller-owned `list`
    passed at construction can never be mutated afterward to change the
    spec's effective scopes.
    """

    name: str
    version: SemVer
    description: str
    inputSchema: JsonSchema
    outputSchema: JsonSchema
    requiredScopes: Tuple[Capability, ...]
    sideEffects: SideEffectClass
    idempotencyKeySupport: bool
    timeoutMsMax: DurationMs
    cost: Optional[Cost] = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise ValueError(
                f"ToolSpec.name must be a str, got {type(self.name).__name__}: {self.name!r}"
            )
        if not isinstance(self.description, str):
            raise ValueError(
                "ToolSpec.description must be a str, got "
                f"{type(self.description).__name__}: {self.description!r}"
            )

        if isinstance(self.version, SemVer):
            pass
        elif isinstance(self.version, str):
            # Canonicalize a plain, syntactically valid version string to the
            # validating SemVer type; SemVer() itself raises deterministically
            # for anything malformed (see SemVer above).
            object.__setattr__(self, "version", SemVer(self.version))
        else:
            raise ValueError(
                "ToolSpec.version must be a str or SemVer, got "
                f"{type(self.version).__name__}: {self.version!r}"
            )

        if not isinstance(self.sideEffects, SideEffectClass):
            raise ValueError(
                "ToolSpec.sideEffects must be a SideEffectClass, got "
                f"{type(self.sideEffects).__name__}: {self.sideEffects!r}"
            )

        # bool is an int subclass; `isinstance(x, bool)` (not `type(x) is
        # bool`) is still correct here because it's an *inclusion* check
        # (accept exactly True/False) rather than the int-exclusion pattern
        # `_require_strict_int` uses (reject bool while accepting int).
        if not isinstance(self.idempotencyKeySupport, bool):
            raise ValueError(
                "ToolSpec.idempotencyKeySupport must be a bool, got "
                f"{type(self.idempotencyKeySupport).__name__}: {self.idempotencyKeySupport!r}"
            )

        _require_strict_int(self.timeoutMsMax, "ToolSpec.timeoutMsMax")
        if self.timeoutMsMax < 0:
            raise ValueError(
                f"ToolSpec.timeoutMsMax must be non-negative: {self.timeoutMsMax!r}"
            )

        if self.cost is not None and not isinstance(self.cost, Cost):
            raise ValueError(
                f"ToolSpec.cost must be a Cost or None, got {type(self.cost).__name__}: {self.cost!r}"
            )

        # Accept only a finite list/tuple as the scope collection — this
        # single isinstance check already rejects strings, mappings, sets,
        # and generators (none of which are `list`/`tuple`), not just
        # validates membership of an already-assumed-good sequence.
        if not isinstance(self.requiredScopes, (list, tuple)):
            raise ValueError(
                "ToolSpec.requiredScopes must be a list or tuple of Capability, got "
                f"{type(self.requiredScopes).__name__}: {self.requiredScopes!r}"
            )
        scopes = tuple(self.requiredScopes)
        for cap in scopes:
            if not isinstance(cap, Capability):
                raise ValueError(
                    "ToolSpec.requiredScopes must contain Capability values"
                )
        # Copy into a fresh tuple (never the caller's original list/tuple
        # object) so post-construction mutation of the caller's collection
        # cannot change this spec's effective requiredScopes.
        object.__setattr__(self, "requiredScopes", scopes)

    def to_wire(self) -> dict:
        out: dict = {
            "name": self.name,
            "version": str(self.version),
            "description": self.description,
            "inputSchema": self.inputSchema,
            "outputSchema": self.outputSchema,
            "sideEffects": self.sideEffects.value,
            "idempotencyKeySupport": self.idempotencyKeySupport,
            "timeoutMsMax": self.timeoutMsMax,
        }
        if self.cost is not None:
            out["cost"] = self.cost.to_wire()
        return out


# ─────────────────────────── §12.7 ToolCall ──────────────────────────────────


class ToolCallTrust(Enum):
    """§12.7: `trust: enum{ Trusted, Untrusted } = Untrusted` (inline in
    ToolCall). Default is `Untrusted` — "args derived from model output are
    untrusted" — the opposite default from §12.6 `Message.trust` (`Trusted`
    by default); the two enums are kept distinct (`ToolCallTrust` vs.
    `MessageTrust`) because their defaults and frozen owners differ."""

    Trusted = "Trusted"
    Untrusted = "Untrusted"


@dataclass(frozen=True)
class ToolCall:
    """§12.7: `struct ToolCall { callId; name; arguments; idempotencyKey?;
    trust=Untrusted }`.

    `arguments` remains typed `Json` (§12.1) — no silent conversion.
    Per §12.7's behavioural requirements, validating `arguments` against
    `ToolSpec.inputSchema` is the *runtime's* job, performed **before**
    dispatch; this value object does not perform or invoke that validation
    itself (see `contracts._tool.StubTool` for the one place in this module
    a concrete `Tool` *does* validate, filling in for the not-yet-built
    dispatcher per EP-02.3 acceptance criterion 2).

    `__post_init__` enforces every other declared scalar/enum type at both
    direct-construction and `from_wire()` call sites (a single choke point,
    same technique as `ToolSpec.version`): a plain `str` `callId` is
    canonicalized to `Id`; `name` must be `str` (a JSON `number`/`bool`/`null`
    name is a malformed wire value, not a forward-compatible one, and is
    rejected rather than silently accepted); `idempotencyKey` must be `str`
    or `None`; `trust` must already be a `ToolCallTrust` member (a malformed
    wire `trust` string is rejected earlier, inside `from_wire()`'s
    `ToolCallTrust(...)` lookup, before this constructor ever sees it).
    """

    callId: Id
    name: str
    arguments: Json
    idempotencyKey: Optional[str] = None
    trust: ToolCallTrust = ToolCallTrust.Untrusted

    def __post_init__(self) -> None:
        if isinstance(self.callId, Id):
            pass
        elif isinstance(self.callId, str):
            object.__setattr__(self, "callId", Id(self.callId))
        else:
            raise ValueError(
                f"ToolCall.callId must be a str or Id, got {type(self.callId).__name__}: {self.callId!r}"
            )

        if not isinstance(self.name, str):
            raise ValueError(
                f"ToolCall.name must be a str, got {type(self.name).__name__}: {self.name!r}"
            )

        if self.idempotencyKey is not None and not isinstance(self.idempotencyKey, str):
            raise ValueError(
                "ToolCall.idempotencyKey must be a str or None, got "
                f"{type(self.idempotencyKey).__name__}: {self.idempotencyKey!r}"
            )

        if not isinstance(self.trust, ToolCallTrust):
            raise ValueError(
                f"ToolCall.trust must be a ToolCallTrust, got {type(self.trust).__name__}: {self.trust!r}"
            )

    def to_wire(self) -> dict:
        out: dict = {
            "callId": str(self.callId),
            "name": self.name,
            "arguments": self.arguments,
            "trust": self.trust.value,
        }
        if self.idempotencyKey is not None:
            out["idempotencyKey"] = self.idempotencyKey
        return out

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "ToolCall":
        return ToolCall(
            callId=Id(d["callId"]),
            name=d["name"],
            arguments=d["arguments"],
            idempotencyKey=d.get("idempotencyKey"),
            trust=ToolCallTrust(d["trust"]) if "trust" in d else ToolCallTrust.Untrusted,
        )


# ─────────────────────────── §15.4 EffectRecord ──────────────────────────────


class EffectPhase(Enum):
    """§15.4: `phase: enum{ Intended, Committed, Failed, Compensated }`
    (inline in EffectRecord)."""

    Intended = "Intended"
    Committed = "Committed"
    Failed = "Failed"
    Compensated = "Compensated"


@dataclass(frozen=True)
class EffectRecord:
    """§15.4: `struct EffectRecord { idemKey; tenantId; goalId; stepId;
    toolName; class; phase; request; externalRef?; result?; createdAt;
    updatedAt }`.

    This is the minimal canonical **data shape** only, transcribed
    field-for-field from the already-fully-specified §15.4 struct because
    `ToolResult.effects` (§12.7, owned by this issue) is typed
    `EffectRecord[]`. The effect **ledger** itself — the two-phase
    Intended/Committed guard, unique-insert race semantics, reconciliation
    ladder, and persistence — is owned by `EP-12.4` ("Effect ledger minimal:
    two-phase guard for Effectful"), not by EP-02.3, and is not implemented
    here or anywhere in this module.

    The frozen field name `class` is a Python reserved word; the field is
    named `class_` here (the wire key is still the exact `"class"` string).
    """

    idemKey: str
    tenantId: TenantId
    goalId: Id
    stepId: Id
    toolName: str
    class_: SideEffectClass
    phase: EffectPhase
    request: Json
    createdAt: datetime
    updatedAt: datetime
    externalRef: Optional[str] = None
    result: Optional[Json] = None

    def __post_init__(self) -> None:
        if not isinstance(self.idemKey, str):
            raise ValueError(
                f"EffectRecord.idemKey must be a str, got {type(self.idemKey).__name__}: {self.idemKey!r}"
            )
        if not isinstance(self.tenantId, str):
            raise ValueError(
                f"EffectRecord.tenantId must be a str, got {type(self.tenantId).__name__}: {self.tenantId!r}"
            )
        if not isinstance(self.goalId, str):
            raise ValueError(
                f"EffectRecord.goalId must be a str, got {type(self.goalId).__name__}: {self.goalId!r}"
            )
        if not isinstance(self.stepId, str):
            raise ValueError(
                f"EffectRecord.stepId must be a str, got {type(self.stepId).__name__}: {self.stepId!r}"
            )
        if not isinstance(self.toolName, str):
            raise ValueError(
                f"EffectRecord.toolName must be a str, got {type(self.toolName).__name__}: {self.toolName!r}"
            )
        if not isinstance(self.class_, SideEffectClass):
            raise ValueError(
                f"EffectRecord.class_ must be a SideEffectClass, got {type(self.class_).__name__}: {self.class_!r}"
            )
        if not isinstance(self.phase, EffectPhase):
            raise ValueError(
                f"EffectRecord.phase must be an EffectPhase, got {type(self.phase).__name__}: {self.phase!r}"
            )
        if self.externalRef is not None and not isinstance(self.externalRef, str):
            raise ValueError(
                "EffectRecord.externalRef must be a str or None, got "
                f"{type(self.externalRef).__name__}: {self.externalRef!r}"
            )
        if self.createdAt.tzinfo is None:
            raise ValueError("EffectRecord.createdAt must be timezone-aware")
        if self.updatedAt.tzinfo is None:
            raise ValueError("EffectRecord.updatedAt must be timezone-aware")

    def to_wire(self) -> dict:
        out: dict = {
            "idemKey": self.idemKey,
            "tenantId": str(self.tenantId),
            "goalId": str(self.goalId),
            "stepId": str(self.stepId),
            "toolName": self.toolName,
            "class": self.class_.value,
            "phase": self.phase.value,
            "request": self.request,
            "createdAt": format_timestamp(self.createdAt),
            "updatedAt": format_timestamp(self.updatedAt),
        }
        if self.externalRef is not None:
            out["externalRef"] = self.externalRef
        if self.result is not None:
            out["result"] = self.result
        return out

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "EffectRecord":
        return EffectRecord(
            idemKey=d["idemKey"],
            tenantId=TenantId(d["tenantId"]),
            goalId=Id(d["goalId"]),
            stepId=Id(d["stepId"]),
            toolName=d["toolName"],
            class_=SideEffectClass(d["class"]),
            phase=EffectPhase(d["phase"]),
            request=d["request"],
            createdAt=parse_timestamp(d["createdAt"]),
            updatedAt=parse_timestamp(d["updatedAt"]),
            externalRef=d.get("externalRef"),
            result=d.get("result"),
        )


# ─────────────────────────── §12.7 ToolResult / ToolEvent ───────────────────


@dataclass(frozen=True)
class ToolResult:
    """§12.7: `struct ToolResult { callId; output; cost?; effects? }`.

    `output` remains typed `Json` (§12.1). Per §12.7: "Tool output is
    **untrusted data** and is boundary-tagged before re-entering any model
    context" ([§18](../docs/architecture/04-apis-and-security.md#18-security-architecture))
    — this contract layer does not mark `output` as trusted; boundary-
    tagging is later-EP runtime behaviour, not invented here.
    """

    callId: Id
    output: Json
    cost: Optional[Cost] = None
    effects: Optional[Tuple[EffectRecord, ...]] = None

    def __post_init__(self) -> None:
        if isinstance(self.callId, Id):
            pass
        elif isinstance(self.callId, str):
            object.__setattr__(self, "callId", Id(self.callId))
        else:
            raise ValueError(
                f"ToolResult.callId must be a str or Id, got {type(self.callId).__name__}: {self.callId!r}"
            )

        if self.cost is not None and not isinstance(self.cost, Cost):
            raise ValueError(
                f"ToolResult.cost must be a Cost or None, got {type(self.cost).__name__}: {self.cost!r}"
            )

        if self.effects is not None:
            if not isinstance(self.effects, (list, tuple)):
                raise ValueError(
                    "ToolResult.effects must be a list or tuple of EffectRecord or None, got "
                    f"{type(self.effects).__name__}: {self.effects!r}"
                )
            effects = tuple(self.effects)
            for effect in effects:
                if not isinstance(effect, EffectRecord):
                    raise ValueError(
                        "ToolResult.effects must contain only EffectRecord values, got "
                        f"{type(effect).__name__}: {effect!r}"
                    )
            object.__setattr__(self, "effects", effects)

    def to_wire(self) -> dict:
        out: dict = {"callId": str(self.callId), "output": self.output}
        if self.cost is not None:
            out["cost"] = self.cost.to_wire()
        if self.effects is not None:
            out["effects"] = [e.to_wire() for e in self.effects]
        return out

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "ToolResult":
        cost = d.get("cost")
        effects = d.get("effects")
        return ToolResult(
            callId=Id(d["callId"]),
            output=d["output"],
            cost=Cost.from_wire(cost) if cost is not None else None,
            effects=(
                tuple(EffectRecord.from_wire(e) for e in effects)
                if effects is not None
                else None
            ),
        )


# §12.7: `struct ToolEvent = StreamEvent<Json>` — reuses the generic §12.2
# envelope verbatim (Item/Heartbeat/Done/Error from contracts._shared), not
# a second competing streaming envelope. See module docstring.
ToolEvent = StreamEvent[Json]


# ─────────────────────────── §12.7 Tool interface ────────────────────────────


class Tool(ABC):
    """§12.7: `interface Tool { spec(); invoke(ctx, call) }`.

    Behavioural interface only — no default production behaviour (see
    `StubTool` for a minimal deterministic implementation). Per §12.1's
    general IDL notation, both operations are `async` (see module
    docstring for `invoke()`'s `OneOf<ToolResult | Stream<ToolEvent>>`
    Python mapping).
    """

    @abstractmethod
    async def spec(self) -> ToolSpec:
        """§12.7: `spec() -> ToolSpec`."""
        ...

    @abstractmethod
    async def invoke(
        self, ctx: RequestContext, call: ToolCall
    ) -> Union[ToolResult, AsyncIterator[ToolEvent]]:
        """§12.7: `invoke(ctx: RequestContext, call: ToolCall) ->
        OneOf<ToolResult | Stream<ToolEvent>>`."""
        ...


class ToolError(Exception):
    """Carries a §12.3 `ErrorInfo` out of the immediate-`ToolResult` branch
    of `Tool.invoke()`. Mirrors `contracts._model_provider.ModelProviderError`'s
    role for `ModelProvider.embed()`: the streaming branch of `invoke()` can
    surface an `Error` stream event per §12.2, but the immediate-result
    branch returns a bare `ToolResult` with no event channel to carry an
    `ErrorInfo` — this exception is the necessary Python binding for that
    delivery path, not an invented error mechanism.
    """

    def __init__(self, error: ErrorInfo) -> None:
        super().__init__(error.message)
        self.error = error


# ─────────────────────────── stub tool (EP-02.3 deliverable) ────────────────
#
# docs/program/mvp-issues.yaml EP-02.3 acceptance criterion 2: "A stub tool
# implements the interface with schema-validated args." This is the minimal
# test double the criterion calls for — not a real tool adapter: no network,
# filesystem, subprocess, or other external side effect. §12.7 assigns
# argument-vs-inputSchema validation to "the runtime", "before dispatch"; no
# such runtime/dispatcher exists yet in this repository (explicitly out of
# scope for EP-02.3), so `StubTool.invoke()` performs that validation itself
# so the acceptance criterion and its "unit: stub tool invoke round-trip"
# testing requirement are satisfiable now. Validation is deliberately narrow:
# it checks only the stub's own fixed schema shape (a flat object, required
# string properties, no additional properties) — a stub-validation mechanism,
# not a claim of general JSON Schema runtime compliance (the platform has
# neither built nor adopted one).

_STUB_INPUT_SCHEMA: Json = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}

_STUB_OUTPUT_SCHEMA: Json = {
    "type": "object",
    "properties": {"echo": {"type": "string"}},
    "required": ["echo"],
    "additionalProperties": False,
}


def _stub_schema_errors(schema: Mapping[str, object], arguments: object) -> list:
    """Deterministic validation against the stub's own fixed schema shape
    only — see module comment above. Not a general JSON Schema validator.

    Diagnostics are ordered canonically (required-property checks in the
    schema's own fixed `required` order, then unexpected/wrong-type property
    names sorted ascending) rather than by `arguments`' incidental dict
    insertion order — two semantically-identical-but-differently-ordered
    invalid mappings therefore always produce byte-identical error messages.
    """
    if not isinstance(arguments, Mapping):
        return ["arguments must be a JSON object"]
    errors: list = []
    properties = schema.get("properties", {})
    for required_name in schema.get("required", ()):
        if required_name not in arguments:
            errors.append(f"missing required property: {required_name}")
    if schema.get("additionalProperties") is False:
        for key in sorted(key for key in arguments if key not in properties):
            errors.append(f"unexpected property: {key}")
    for name in sorted(arguments):
        prop_schema = properties.get(name)
        if prop_schema is None:
            continue
        if prop_schema.get("type") == "string" and not isinstance(arguments[name], str):
            errors.append(f"property {name} must be a string")
    return errors


class StubTool(Tool):
    """Deterministic, in-memory "echo" `Tool` for EP-02.3 acceptance
    criterion 2 and its "unit: stub tool invoke round-trip" testing
    requirement, reusable by later conformance-suite work the same way
    `StubModelProvider` (EP-02.2) is. Declares `SideEffectClass.Pure` and
    performs no network, filesystem, subprocess, or other external side
    effect — never a real tool adapter.
    """

    def __init__(self) -> None:
        self._spec = ToolSpec(
            name="stub_echo",
            version=SemVer("1.0.0"),
            description="Deterministic stub tool: echoes its 'text' argument.",
            inputSchema=_STUB_INPUT_SCHEMA,
            outputSchema=_STUB_OUTPUT_SCHEMA,
            requiredScopes=(),
            sideEffects=SideEffectClass.Pure,
            idempotencyKeySupport=False,
            timeoutMsMax=5_000,
        )

    async def spec(self) -> ToolSpec:
        return self._spec

    async def invoke(
        self, ctx: RequestContext, call: ToolCall
    ) -> Union[ToolResult, AsyncIterator[ToolEvent]]:
        if ctx.deadline <= datetime.now(timezone.utc):
            raise ToolError(
                ErrorInfo(
                    code=ErrorCode.DEADLINE_EXCEEDED,
                    category=ErrorCategory.Timeout,
                    retryable=False,
                    message="deadline already passed",
                    traceId=ctx.traceId,
                )
            )
        if ctx.cancel.isCancelled():
            raise ToolError(
                ErrorInfo(
                    code=ErrorCode.CANCELLED,
                    category=ErrorCategory.Cancelled,
                    retryable=False,
                    message="cancelled",
                    traceId=ctx.traceId,
                )
            )
        errors = _stub_schema_errors(self._spec.inputSchema, call.arguments)
        if errors:
            raise ToolError(
                ErrorInfo(
                    code=ErrorCode.SCHEMA_VALIDATION_FAILED,
                    category=ErrorCategory.Client,
                    retryable=False,
                    message="; ".join(errors),
                    traceId=ctx.traceId,
                )
            )
        return ToolResult(
            callId=call.callId,
            output={"echo": call.arguments["text"]},
            cost=Cost(amount=0, estimated=False),
        )

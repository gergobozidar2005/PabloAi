"""EP-02.2 — ModelProvider interface plus Generate/Embed types (implementation).

The `ModelProvider` contract and its directly owned request/response,
streaming, and embedding types, per
docs/architecture/12-core-contracts.md §12.6 and
docs/adr/0002-provider-tool-agent-plugin-contracts.md. This module is
internal; the public surface is re-exported by contracts/__init__.py.

§12.1's general IDL notation ("`interface I { m(args) -> R }` ... `m` is an
async operation returning `R` (or a `Stream`)") applies to every
`ModelProvider` operation, including `capabilities()` and `health()` — all
four methods are `async`. `generate()` returns `Stream<GenerateEvent>`
(§12.2/§12.6), mapped to an async generator: the abstract method is a plain
`def` returning `AsyncIterator[GenerateEvent]` because calling a Python
async-generator function does not itself need to be awaited — the caller
pulls with `async for`, which is exactly the ordered, back-pressured,
pull-based semantics §12.2 requires.

Non-streaming calls (`embed()`) that cannot return a result surface the
same §12.3 `ErrorInfo` taxonomy via the `ModelProviderError` exception
(there is no stream to carry an `Error` event for a non-streaming
operation) — the payload shape is per spec; the raised-exception delivery
mechanism is the necessary Python binding for a call that returns a bare
value rather than a stream.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import AsyncIterator, Mapping, Optional, Tuple, Union

from ._shared import (
    Cost,
    ErrorCategory,
    ErrorCode,
    ErrorInfo,
    Id,
    Json,
    Micros,
    RequestContext,
    TokenUsage,
    _require_strict_int,
)

# ─────────────────────────── §12.6 forward-referenced opaque types ──────────
#
# §12.6 names these types but gives none of them field-level definition
# anywhere in the frozen architecture or ADRs — the same situation §12.1's
# RequestContext.budget/capabilities were in for EP-02.1 (see
# contracts._shared.BudgetHandle / .Capability). Same treatment here:
# zero-field opaque nominal types, real and importable, with no invented
# internal shape. Do not add fields without an architecture decision.


class BlobRef:
    """Opaque forward-reference placeholder for §12.6 `ContentPart`'s
    `Image{ref:BlobRef}` / `Audio{ref:BlobRef}` variants.

    No issue in docs/program/mvp-issues.yaml yet owns BlobRef's field-level
    definition (object-storage referencing is named in passing by
    docs/architecture/03-data-memory-knowledge.md and
    docs/architecture/17-data-architecture.md but not specified as a wire
    type). EP-02.2 ships it as a zero-field opaque nominal type so
    `ContentPart`'s `Image`/`Audio` variants are real and importable per
    §12.6, without inventing a shape. `ImagePart`/`AudioPart` therefore have
    no wire helpers yet — see contracts/README.md.
    """

    __slots__ = ()


class ToolSpec:
    """Opaque forward-reference placeholder for §12.6
    `GenerateRequest.tools: ToolSpec[]`.

    `ToolSpec`'s full definition (schema, scope) is owned by EP-02.3 (§12.7
    `Tool` contract), explicitly out of scope for EP-02.2. Shipped here as a
    zero-field opaque nominal type — only so `GenerateRequest.tools` can be
    typed per §12.6 — with no Tool-contract semantics invented. Do not add
    fields without EP-02.3 landing first.
    """

    __slots__ = ()


# §12.6: `outputSchema?: JsonSchema`. A JSON Schema document is itself an
# arbitrary JSON value; no additional shape is specified anywhere in the
# frozen architecture, so this is the same `Json` alias as §12.1, not a new
# invented type.
JsonSchema = Json


# ─────────────────────────── §12.6 ModelCapabilities ────────────────────────


class Modality(Enum):
    """§12.6: `modalities: enum{ Text, Image, Audio }[]` (inline in
    ModelDescriptor)."""

    Text = "Text"
    Image = "Image"
    Audio = "Audio"


class LatencyClass(Enum):
    """§12.6: `latencyClass: enum{ Fast, Medium, Slow }` (inline in
    ModelDescriptor)."""

    Fast = "Fast"
    Medium = "Medium"
    Slow = "Slow"


class QualityTier(Enum):
    """§12.6: `qualityTier: enum{ Basic, Standard, Advanced }` (inline in
    ModelDescriptor)."""

    Basic = "Basic"
    Standard = "Standard"
    Advanced = "Advanced"


@dataclass(frozen=True)
class ModelDescriptor:
    """§12.6: `struct ModelDescriptor { modelId; contextTokens;
    maxOutputTokens; modalities; toolCalling; jsonMode; priceInput;
    priceOutput; latencyClass; qualityTier }`. All fields required."""

    modelId: str
    contextTokens: int
    maxOutputTokens: int
    modalities: Tuple[Modality, ...]
    toolCalling: bool
    jsonMode: bool
    priceInput: Micros
    priceOutput: Micros
    latencyClass: LatencyClass
    qualityTier: QualityTier

    def __post_init__(self) -> None:
        _require_strict_int(self.contextTokens, "ModelDescriptor.contextTokens")
        _require_strict_int(self.maxOutputTokens, "ModelDescriptor.maxOutputTokens")
        _require_strict_int(self.priceInput, "ModelDescriptor.priceInput")
        _require_strict_int(self.priceOutput, "ModelDescriptor.priceOutput")

    def to_wire(self) -> dict:
        return {
            "modelId": self.modelId,
            "contextTokens": self.contextTokens,
            "maxOutputTokens": self.maxOutputTokens,
            "modalities": [m.value for m in self.modalities],
            "toolCalling": self.toolCalling,
            "jsonMode": self.jsonMode,
            "priceInput": self.priceInput,
            "priceOutput": self.priceOutput,
            "latencyClass": self.latencyClass.value,
            "qualityTier": self.qualityTier.value,
        }

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "ModelDescriptor":
        return ModelDescriptor(
            modelId=d["modelId"],
            contextTokens=d["contextTokens"],
            maxOutputTokens=d["maxOutputTokens"],
            modalities=tuple(Modality(m) for m in d["modalities"]),
            toolCalling=d["toolCalling"],
            jsonMode=d["jsonMode"],
            priceInput=d["priceInput"],
            priceOutput=d["priceOutput"],
            latencyClass=LatencyClass(d["latencyClass"]),
            qualityTier=QualityTier(d["qualityTier"]),
        )


@dataclass(frozen=True)
class ModelCapabilities:
    """§12.6: `struct ModelCapabilities { providerId: Id; models:
    ModelDescriptor[] }`."""

    providerId: Id
    models: Tuple[ModelDescriptor, ...]

    def to_wire(self) -> dict:
        return {
            "providerId": str(self.providerId),
            "models": [m.to_wire() for m in self.models],
        }

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "ModelCapabilities":
        return ModelCapabilities(
            providerId=Id(d["providerId"]),
            models=tuple(ModelDescriptor.from_wire(m) for m in d["models"]),
        )


# ─────────────────────────── §12.6 GenerateRequest / Message ────────────────


class MessageRole(Enum):
    """§12.6: `role: enum{ System, User, Assistant, Tool }` (inline in
    Message)."""

    System = "System"
    User = "User"
    Assistant = "Assistant"
    Tool = "Tool"


class MessageTrust(Enum):
    """§12.6: `trust: enum{ Trusted, Untrusted } = Trusted` (inline in
    Message)."""

    Trusted = "Trusted"
    Untrusted = "Untrusted"


@dataclass(frozen=True)
class TextPart:
    """§12.6 `ContentPart` OneOf variant: `Text{text:string}`."""

    text: str
    kind: str = field(default="Text", init=False)

    def to_wire(self) -> dict:
        return {"kind": self.kind, "text": self.text}

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "TextPart":
        return TextPart(text=d["text"])


@dataclass(frozen=True)
class ImagePart:
    """§12.6 `ContentPart` OneOf variant: `Image{ref:BlobRef}`.

    No wire helpers: `BlobRef` has no defined wire shape (see `BlobRef`
    docstring above) — see contracts/README.md.
    """

    ref: BlobRef
    kind: str = field(default="Image", init=False)


@dataclass(frozen=True)
class AudioPart:
    """§12.6 `ContentPart` OneOf variant: `Audio{ref:BlobRef}`.

    No wire helpers: `BlobRef` has no defined wire shape (see `BlobRef`
    docstring above) — see contracts/README.md.
    """

    ref: BlobRef
    kind: str = field(default="Audio", init=False)


# §12.6: `struct ContentPart = OneOf< Text{...} | Image{...} | Audio{...} >`.
ContentPart = Union[TextPart, ImagePart, AudioPart]


@dataclass(frozen=True)
class Message:
    """§12.6: `struct Message { role; content; toolCallId?; trust=Trusted }`.

    No wire helpers: `content` may hold `ImagePart`/`AudioPart`, which have
    no wire shape (see `BlobRef`) — see contracts/README.md.
    """

    role: MessageRole
    content: Tuple[ContentPart, ...]
    toolCallId: Optional[Id] = None
    trust: MessageTrust = MessageTrust.Trusted


class ToolChoice(Enum):
    """§12.6: `toolChoice?: enum{ Auto, None, Required }` (inline in
    GenerateRequest).

    The spec's second member is literally named `None`, which is a Python
    keyword and cannot be used as an identifier; `None_` is the member
    name (standard trailing-underscore convention for a keyword clash)
    while `.value` is the exact wire string `"None"`, matching the "enums
    serialize by member name" convention (§12.1 notation / ADR-0024) using
    the *spec's* member name rather than the Python identifier.
    """

    Auto = "Auto"
    None_ = "None"
    Required = "Required"


@dataclass(frozen=True)
class GenerateRequest:
    """§12.6: `struct GenerateRequest { modelId; messages; tools?;
    toolChoice?; outputSchema?; maxTokens?; temperature?; stop?; metadata }`.

    No wire helpers: `tools` (when present) holds opaque `ToolSpec` values
    (see `ToolSpec` docstring above) with no defined wire shape, and
    `messages` may hold `Message` values that are themselves not wire-safe
    (see `Message`) — see contracts/README.md.
    """

    modelId: str
    messages: Tuple[Message, ...]
    metadata: Mapping[str, str]
    tools: Optional[Tuple[ToolSpec, ...]] = None
    toolChoice: Optional[ToolChoice] = None
    outputSchema: Optional[JsonSchema] = None
    maxTokens: Optional[int] = None
    temperature: Optional[float] = None
    stop: Optional[Tuple[str, ...]] = None

    def __post_init__(self) -> None:
        if self.maxTokens is not None:
            _require_strict_int(self.maxTokens, "GenerateRequest.maxTokens")


# ─────────────────────────── §12.6 GenerateEvent ─────────────────────────────
#
# "Streamed generation events (specialization of StreamEvent)" — §12.6 gives
# GenerateEvent its own six-member OneOf with shapes that differ from the
# generic §12.2 StreamEvent envelope (e.g. this Done requires finishReason/
# usage/cost; the generic Done makes usage/cost optional and has no
# finishReason at all), so these are distinct Python types from
# contracts._shared's Item/Heartbeat/Done/Error — reusing those names here
# would collide with the already-public EP-02.1 StreamEvent variant exports.
# Each class is prefixed `Generate*`; the wire `kind` discriminator is the
# exact §12.6 OneOf tag (e.g. "Done", not "GenerateDone").


class FinishReason(Enum):
    """§12.6: `finishReason: enum{ Stop, Length, ToolCalls, ContentFilter }`
    (inline in GenerateEvent's Done variant)."""

    Stop = "Stop"
    Length = "Length"
    ToolCalls = "ToolCalls"
    ContentFilter = "ContentFilter"


@dataclass(frozen=True)
class GenerateTextDelta:
    """§12.6 `GenerateEvent` OneOf variant: `TextDelta{ text: string }`."""

    text: str
    kind: str = field(default="TextDelta", init=False)


@dataclass(frozen=True)
class GenerateToolCall:
    """§12.6 `GenerateEvent` OneOf variant: `ToolCall{ id: Id; name: string;
    arguments: Json }`."""

    id: Id
    name: str
    arguments: Json
    kind: str = field(default="ToolCall", init=False)


@dataclass(frozen=True)
class GenerateReasoning:
    """§12.6 `GenerateEvent` OneOf variant: `Reasoning{ text: string }`."""

    text: str
    kind: str = field(default="Reasoning", init=False)


@dataclass(frozen=True)
class GenerateHeartbeat:
    """§12.6 `GenerateEvent` OneOf variant: `Heartbeat{ at: Timestamp }`."""

    at: datetime
    kind: str = field(default="Heartbeat", init=False)

    def __post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("GenerateHeartbeat.at must be timezone-aware")


@dataclass(frozen=True)
class GenerateDone:
    """§12.6 `GenerateEvent` OneOf variant: `Done{ at: Timestamp;
    finishReason: enum{...}; usage: TokenUsage; cost: Cost }`.

    Unlike the generic §12.2 `StreamEvent`'s `Done`, `usage` and `cost` are
    both required here (not optional), and `finishReason` has no §12.2
    counterpart at all.
    """

    at: datetime
    finishReason: FinishReason
    usage: TokenUsage
    cost: Cost
    kind: str = field(default="Done", init=False)

    def __post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("GenerateDone.at must be timezone-aware")

    def to_wire(self) -> dict:
        from ._shared import format_timestamp

        return {
            "kind": self.kind,
            "at": format_timestamp(self.at),
            "finishReason": self.finishReason.value,
            "usage": self.usage.to_wire(),
            "cost": self.cost.to_wire(),
        }

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "GenerateDone":
        from ._shared import parse_timestamp

        return GenerateDone(
            at=parse_timestamp(d["at"]),
            finishReason=FinishReason(d["finishReason"]),
            usage=TokenUsage.from_wire(d["usage"]),
            cost=Cost.from_wire(d["cost"]),
        )


@dataclass(frozen=True)
class GenerateError:
    """§12.6 `GenerateEvent` OneOf variant: `Error{ error: ErrorInfo }`. See
    §12.3."""

    error: ErrorInfo
    kind: str = field(default="Error", init=False)

    def to_wire(self) -> dict:
        return {"kind": self.kind, "error": self.error.to_wire()}

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "GenerateError":
        return GenerateError(error=ErrorInfo.from_wire(d["error"]))


# §12.6: `struct GenerateEvent = OneOf<TextDelta|ToolCall|Reasoning|Heartbeat|Done|Error>`.
GenerateEvent = Union[
    GenerateTextDelta,
    GenerateToolCall,
    GenerateReasoning,
    GenerateHeartbeat,
    GenerateDone,
    GenerateError,
]


# ─────────────────────────── §12.6 EmbedRequest / EmbedResponse ─────────────


@dataclass(frozen=True)
class EmbedRequest:
    """§12.6: `struct EmbedRequest { modelId: string; inputs: string[] }`."""

    modelId: str
    inputs: Tuple[str, ...]

    def to_wire(self) -> dict:
        return {"modelId": self.modelId, "inputs": list(self.inputs)}

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "EmbedRequest":
        return EmbedRequest(modelId=d["modelId"], inputs=tuple(d["inputs"]))


@dataclass(frozen=True)
class EmbedResponse:
    """§12.6: `struct EmbedResponse { vectors: float[][]; dims: int32;
    usage: TokenUsage; cost: Cost; modelId: string }`."""

    vectors: Tuple[Tuple[float, ...], ...]
    dims: int
    usage: TokenUsage
    cost: Cost
    modelId: str

    def __post_init__(self) -> None:
        _require_strict_int(self.dims, "EmbedResponse.dims")

    def to_wire(self) -> dict:
        return {
            "vectors": [list(v) for v in self.vectors],
            "dims": self.dims,
            "usage": self.usage.to_wire(),
            "cost": self.cost.to_wire(),
            "modelId": self.modelId,
        }

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "EmbedResponse":
        return EmbedResponse(
            vectors=tuple(tuple(v) for v in d["vectors"]),
            dims=d["dims"],
            usage=TokenUsage.from_wire(d["usage"]),
            cost=Cost.from_wire(d["cost"]),
            modelId=d["modelId"],
        )


# ─────────────────────────── §12.6 HealthStatus ──────────────────────────────


@dataclass(frozen=True)
class HealthStatus:
    """§12.6: `struct HealthStatus { healthy: bool; latencyMsP50?: int32;
    note?: string }`."""

    healthy: bool
    latencyMsP50: Optional[int] = None
    note: Optional[str] = None

    def __post_init__(self) -> None:
        if self.latencyMsP50 is not None:
            _require_strict_int(self.latencyMsP50, "HealthStatus.latencyMsP50")

    def to_wire(self) -> dict:
        out: dict = {"healthy": self.healthy}
        if self.latencyMsP50 is not None:
            out["latencyMsP50"] = self.latencyMsP50
        if self.note is not None:
            out["note"] = self.note
        return out

    @staticmethod
    def from_wire(d: Mapping[str, object]) -> "HealthStatus":
        return HealthStatus(
            healthy=d["healthy"],
            latencyMsP50=d.get("latencyMsP50"),
            note=d.get("note"),
        )


# ─────────────────────────── §12.6 ModelProvider interface ──────────────────


class ModelProviderError(Exception):
    """Carries a §12.3 `ErrorInfo` out of a non-streaming `ModelProvider`
    operation (`embed()`).

    Streaming (`generate()`) surfaces errors as a terminal `GenerateError`
    stream event per §12.2/§12.6; a non-streaming call that returns a bare
    value (not a stream) has no event channel to carry that same
    `ErrorInfo`, so it is raised instead. The `ErrorInfo` payload is exactly
    per spec; the exception is the Python binding for the delivery
    mechanism a non-streaming return type requires.
    """

    def __init__(self, error: ErrorInfo) -> None:
        super().__init__(error.message)
        self.error = error


class ModelProvider(ABC):
    """§12.6: `interface ModelProvider { capabilities(); generate(ctx,
    req); embed(ctx, req); health() }`.

    Behavioural interface only — no default production behaviour (see
    `StubModelProvider` for a minimal canned implementation). Per §12.1's
    general IDL notation, every operation is async; `generate()` returns
    `Stream<GenerateEvent>`, mapped here to an async generator (`async for`
    over the return value is the pull-based, back-pressured consumption
    §12.2 requires).
    """

    @abstractmethod
    async def capabilities(self) -> ModelCapabilities:
        """§12.6: "Static, cacheable capability description ... MUST be
        pure and cache-safe (no per-call variation)."."""
        ...

    @abstractmethod
    def generate(
        self, ctx: RequestContext, req: GenerateRequest
    ) -> AsyncIterator[GenerateEvent]:
        """§12.6: "The ONLY generation entry point; non-streaming callers
        consume the stream to completion."."""
        ...

    @abstractmethod
    async def embed(self, ctx: RequestContext, req: EmbedRequest) -> EmbedResponse:
        """§12.6: "Optional: embeddings. Providers without embeddings
        return CAPABILITY_MISSING" — via `ModelProviderError`."""
        ...

    @abstractmethod
    async def health(self) -> HealthStatus:
        """§12.6: "Liveness/health for the Router's circuit breaker; cheap,
        no model call."."""
        ...


# ─────────────────────────── stub provider (EP-02.2 deliverable) ────────────
#
# docs/program/mvp-issues.yaml EP-02.2 acceptance criterion 2: "A stub
# provider implements the interface and streams a canned response." This is
# the minimal test double called for by that criterion and by Phase 13's
# "a complete minimal test double can implement the interface" — not a
# vendor integration: no HTTP, no SDK, no retries, no real model call.


class StubModelProvider(ModelProvider):
    """Minimal canned `ModelProvider` implementation for EP-02.2's
    acceptance criterion 2 and for reuse by later conformance-suite work
    (EP-02.5 depends on EP-02.2 and runs "against the stubs").

    Deterministic, in-memory only. Honors the two normative MUSTs that
    apply to any implementation regardless of vendor: rejecting an
    already-past deadline (§12.1) and checking cooperative cancellation
    (§12.5) before emitting each event. Does not implement retries, rate
    limiting, or timeout scheduling — those remain explicitly out of scope.
    """

    _CANNED_TEXT = ("Hello ", "from ", "the ", "PabloAI ", "stub ", "provider.")

    def __init__(self, provider_id: Id, model_id: str = "stub_model") -> None:
        self._provider_id = provider_id
        self._model_id = model_id

    async def capabilities(self) -> ModelCapabilities:
        return ModelCapabilities(
            providerId=self._provider_id,
            models=(
                ModelDescriptor(
                    modelId=self._model_id,
                    contextTokens=8192,
                    maxOutputTokens=2048,
                    modalities=(Modality.Text,),
                    toolCalling=False,
                    jsonMode=False,
                    priceInput=0,
                    priceOutput=0,
                    latencyClass=LatencyClass.Fast,
                    qualityTier=QualityTier.Basic,
                ),
            ),
        )

    async def generate(
        self, ctx: RequestContext, req: GenerateRequest
    ) -> AsyncIterator[GenerateEvent]:
        if ctx.deadline <= datetime.now(timezone.utc):
            yield GenerateError(
                error=ErrorInfo(
                    code=ErrorCode.DEADLINE_EXCEEDED,
                    category=ErrorCategory.Timeout,
                    retryable=False,
                    message="deadline already passed",
                    traceId=ctx.traceId,
                )
            )
            return

        output_tokens = 0
        for chunk in self._CANNED_TEXT:
            if ctx.cancel.isCancelled():
                yield GenerateError(
                    error=ErrorInfo(
                        code=ErrorCode.CANCELLED,
                        category=ErrorCategory.Cancelled,
                        retryable=False,
                        message="cancelled",
                        traceId=ctx.traceId,
                    )
                )
                return
            yield GenerateTextDelta(text=chunk)
            output_tokens += 1

        yield GenerateDone(
            at=datetime.now(timezone.utc),
            finishReason=FinishReason.Stop,
            usage=TokenUsage(input=len(req.messages), output=output_tokens),
            cost=Cost(amount=0, estimated=False),
        )

    async def embed(self, ctx: RequestContext, req: EmbedRequest) -> EmbedResponse:
        if ctx.deadline <= datetime.now(timezone.utc):
            raise ModelProviderError(
                ErrorInfo(
                    code=ErrorCode.DEADLINE_EXCEEDED,
                    category=ErrorCategory.Timeout,
                    retryable=False,
                    message="deadline already passed",
                    traceId=ctx.traceId,
                )
            )
        dims = 4
        vectors = tuple(
            tuple(float((hash((text, i)) % 1000)) / 1000.0 for i in range(dims))
            for text in req.inputs
        )
        return EmbedResponse(
            vectors=vectors,
            dims=dims,
            usage=TokenUsage(input=len(req.inputs), output=0),
            cost=Cost(amount=0, estimated=False),
            modelId=self._model_id,
        )

    async def health(self) -> HealthStatus:
        return HealthStatus(healthy=True, latencyMsP50=0, note="stub provider")

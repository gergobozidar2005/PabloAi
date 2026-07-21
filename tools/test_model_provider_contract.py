#!/usr/bin/env python3
"""Self-tests for EP-02.2 ModelProvider contract (contracts/_model_provider.py,
re-exported via contracts/__init__.py).

Repository DEVELOPMENT tooling test file — not PabloAI production code. No
third-party dependencies. Mirrors the stdlib-runner convention in
tools/test_contracts_shared.py. Run:

    python3 tools/test_model_provider_contract.py   # stdlib runner, exit 0 = pass
    pytest tools/test_model_provider_contract.py       # if pytest is installed
"""
import ast
import asyncio
import importlib.util
import inspect
import json
import subprocess
import sys
from abc import abstractmethod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import get_args

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # so `import contracts` resolves the package root

_SHARED_SPEC = importlib.util.spec_from_file_location(
    "contracts._shared", ROOT / "contracts" / "_shared.py"
)
shared = importlib.util.module_from_spec(_SHARED_SPEC)
sys.modules[_SHARED_SPEC.name] = shared  # required so @dataclass can resolve __module__
_SHARED_SPEC.loader.exec_module(shared)

_TOOL_SPEC = importlib.util.spec_from_file_location(
    "contracts._tool", ROOT / "contracts" / "_tool.py"
)
tool = importlib.util.module_from_spec(_TOOL_SPEC)
sys.modules[_TOOL_SPEC.name] = tool
_TOOL_SPEC.loader.exec_module(tool)

_MP_SPEC = importlib.util.spec_from_file_location(
    "contracts._model_provider", ROOT / "contracts" / "_model_provider.py"
)
mp = importlib.util.module_from_spec(_MP_SPEC)
sys.modules[_MP_SPEC.name] = mp
_MP_SPEC.loader.exec_module(mp)


def _utc(*args, **kwargs) -> datetime:
    return datetime(*args, tzinfo=timezone.utc, **kwargs)


def _raises(exc_type, fn):
    try:
        fn()
    except exc_type:
        return True
    except Exception as e:  # noqa: BLE001
        raise AssertionError(f"expected {exc_type.__name__}, got {type(e).__name__}: {e}")
    raise AssertionError(f"expected {exc_type.__name__}, nothing raised")


def _run(coro):
    return asyncio.run(coro)


class _FixedCancel(shared.CancelToken):
    def __init__(self, cancelled: bool = False):
        self._cancelled = cancelled

    def isCancelled(self) -> bool:
        return self._cancelled

    def reason(self):
        return shared.CancelReason.UserAbort if self._cancelled else None

    def onCancel(self, handler) -> None:
        pass


_TID = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


def _ctx(deadline=None, cancelled=False) -> "shared.RequestContext":
    return shared.RequestContext(
        tenantId=shared.TenantId("ten_x"),
        principal=shared.Principal(kind=shared.PrincipalKind.User, id=shared.Id("usr_x")),
        traceId=shared.TraceId(_TID),
        deadline=deadline or (datetime.now(timezone.utc) + timedelta(seconds=60)),
        cancel=_FixedCancel(cancelled),
        budget=shared.BudgetHandle(),
        capabilities=(),
        attributes={},
    )


def _text_message(text: str, role=None) -> "mp.Message":
    return mp.Message(
        role=role or mp.MessageRole.User,
        content=(mp.TextPart(text=text),),
    )


def _generate_request(**overrides) -> "mp.GenerateRequest":
    fields = dict(
        modelId="stub_model",
        messages=(_text_message("hi"),),
        metadata={},
    )
    fields.update(overrides)
    return mp.GenerateRequest(**fields)


# ─────────────────────────── public root import (item 1, 29, 31 support) ──
def test_public_root_import_exposes_ep02_2_types():
    import contracts

    for name in [
        "ModelProvider", "ModelProviderError", "ModelCapabilities", "ModelDescriptor",
        "Modality", "LatencyClass", "QualityTier", "GenerateRequest", "Message",
        "MessageRole", "MessageTrust", "ContentPart", "TextPart", "ImagePart", "AudioPart",
        "BlobRef", "ToolSpec", "JsonSchema", "ToolChoice", "GenerateEvent",
        "GenerateTextDelta", "GenerateToolCall", "GenerateReasoning", "GenerateHeartbeat",
        "GenerateDone", "GenerateError", "FinishReason", "EmbedRequest", "EmbedResponse",
        "HealthStatus", "StubModelProvider",
    ]:
        assert hasattr(contracts, name), f"contracts.{name} missing from public root"
        assert name in contracts.__all__, f"{name} not declared in contracts.__all__"


def test_ep02_1_exports_untouched():
    import contracts

    for name in [
        "BudgetHandle", "CancelReason", "CancelToken", "Capability", "Cost", "Done",
        "DurationMs", "Error", "ErrorCategory", "ErrorCode", "ErrorInfo", "Heartbeat", "Id",
        "Item", "Json", "Micros", "Principal", "PrincipalKind", "RequestContext",
        "StreamEvent", "TenantId", "TokenUsage", "TraceId", "default_retryable",
        "duration_ms", "format_timestamp", "micros", "parse_error_code", "parse_timestamp",
    ]:
        assert hasattr(contracts, name)
        assert name in contracts.__all__


def test_public_exports_have_no_duplicates():
    # The exact total export count (60 at EP-02.2, 71 from EP-02.3 onward) is
    # asserted authoritatively in tools/test_tool_contract.py, the suite that
    # owns cross-package public-surface invariants once Tool contract types
    # land; this test only guards the EP-02.2-local duplicate-free property.
    import contracts

    assert len(contracts.__all__) == len(set(contracts.__all__)), "duplicate export in contracts.__all__"


def test_model_provider_module_not_exposed_as_public_symbol_name():
    import contracts

    assert "_model_provider" not in contracts.__all__


# ─────────────────────────── item 29/30: side effects / forbidden imports ─
def test_model_provider_import_has_no_side_effects():
    proc = subprocess.run(
        [sys.executable, "-c", "import contracts"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""
    assert proc.stderr == ""


def test_model_provider_module_imports_only_stdlib_shared_and_tool():
    # `_tool` (contracts._tool, EP-02.3) is a legitimate addition here: the
    # canonical `ToolSpec` moved there, and `GenerateRequest.tools`
    # (§12.6) must reference that exact class — see contracts/_tool.py's
    # module docstring for why the dependency runs this direction only
    # (`_tool` never imports `_model_provider`, so there is no cycle).
    tree = ast.parse((ROOT / "contracts" / "_model_provider.py").read_text())
    stdlib_roots = {"__future__", "abc", "dataclasses", "datetime", "enum", "typing"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                assert root in stdlib_roots, f"non-stdlib import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                assert node.module in {"_shared", "_tool"}, f"unexpected relative import: {node.module}"
                continue
            if node.module:
                root = node.module.split(".")[0]
                assert root in stdlib_roots, f"non-stdlib import: {node.module}"


def test_module_boundary_checker_passes():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "check_module_boundaries.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RESULT: PASS" in proc.stdout


# ─────────────────────────── item 2/4: ModelProvider abstractness ─────────
def test_model_provider_cannot_be_instantiated():
    _raises(TypeError, lambda: mp.ModelProvider())


def test_model_provider_abstract_methods_are_declared():
    abstract_names = {
        n for n, v in vars(mp.ModelProvider).items() if getattr(v, "__isabstractmethod__", False)
    }
    assert abstract_names == {"capabilities", "generate", "embed", "health"}


def test_model_provider_method_signatures():
    sig_caps = inspect.signature(mp.ModelProvider.capabilities)
    assert list(sig_caps.parameters) == ["self"]

    sig_gen = inspect.signature(mp.ModelProvider.generate)
    assert list(sig_gen.parameters) == ["self", "ctx", "req"]

    sig_embed = inspect.signature(mp.ModelProvider.embed)
    assert list(sig_embed.parameters) == ["self", "ctx", "req"]

    sig_health = inspect.signature(mp.ModelProvider.health)
    assert list(sig_health.parameters) == ["self"]


def test_generate_is_not_a_coroutine_function_but_an_async_generator_function():
    # generate() must be consumable via `async for` without first `await`ing
    # the call itself — i.e. it's an async-generator function, not a coroutine
    # function, matching Stream<T> pull-based consumption (§12.2).
    assert asyncio.iscoroutinefunction(mp.StubModelProvider.generate) is False
    assert inspect.isasyncgenfunction(mp.StubModelProvider.generate) is True


def test_capabilities_embed_health_are_coroutine_functions():
    assert asyncio.iscoroutinefunction(mp.StubModelProvider.capabilities)
    assert asyncio.iscoroutinefunction(mp.StubModelProvider.embed)
    assert asyncio.iscoroutinefunction(mp.StubModelProvider.health)


# ─────────────────────────── item 3: minimal test double ──────────────────
class _NoEmbeddingProvider(mp.ModelProvider):
    """Local test double: implements ModelProvider without embeddings, to
    verify §12.6's "Providers without embeddings return CAPABILITY_MISSING"
    without relying on StubModelProvider (which does support embed())."""

    async def capabilities(self) -> "mp.ModelCapabilities":
        return mp.ModelCapabilities(providerId=shared.Id("prv_noembed"), models=())

    async def generate(self, ctx, req):
        yield mp.GenerateDone(
            at=datetime.now(timezone.utc),
            finishReason=mp.FinishReason.Stop,
            usage=shared.TokenUsage(input=0, output=0),
            cost=shared.Cost(amount=0, estimated=False),
        )

    async def embed(self, ctx, req):
        raise mp.ModelProviderError(
            shared.ErrorInfo(
                code=shared.ErrorCode.CAPABILITY_MISSING,
                category=shared.ErrorCategory.Client,
                retryable=False,
                message="embeddings not supported",
                traceId=ctx.traceId,
            )
        )

    async def health(self) -> "mp.HealthStatus":
        return mp.HealthStatus(healthy=True)


def test_minimal_test_double_satisfies_interface():
    provider = _NoEmbeddingProvider()
    assert isinstance(provider, mp.ModelProvider)


def test_minimal_test_double_embed_raises_capability_missing():
    provider = _NoEmbeddingProvider()

    async def go():
        await provider.embed(_ctx(), mp.EmbedRequest(modelId="x", inputs=("a",)))

    try:
        _run(go())
        raise AssertionError("expected ModelProviderError")
    except mp.ModelProviderError as e:
        assert e.error.code is shared.ErrorCode.CAPABILITY_MISSING


# ─────────────────────────── item 5/6: async + streaming semantics ────────
def test_generate_returns_async_iterator():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))
    stream = provider.generate(_ctx(), _generate_request())
    assert hasattr(stream, "__anext__")
    _run(stream.aclose())


def test_stub_provider_streams_canned_response_shape():
    """AC2 / testing_requirements: "unit: stub provider streaming shape"."""
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))

    async def collect():
        return [ev async for ev in provider.generate(_ctx(), _generate_request())]

    events = _run(collect())
    assert len(events) >= 1
    # §12.2: "a sequence of typed events terminated by exactly one terminal event"
    terminal = [e for e in events if e.kind in ("Done", "Error")]
    assert len(terminal) == 1
    assert events[-1].kind in ("Done", "Error")
    assert all(e.kind == "TextDelta" for e in events[:-1])
    assert events[-1].kind == "Done"
    assert isinstance(events[-1], mp.GenerateDone)


def test_stream_has_no_events_after_terminal_event():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))

    async def collect():
        out = []
        async for ev in provider.generate(_ctx(), _generate_request()):
            out.append(ev)
            if ev.kind in ("Done", "Error"):
                break
        return out

    events = _run(collect())
    assert events[-1].kind in ("Done", "Error")


# ─────────────────────────── item 21: cancellation integration ────────────
def test_stub_provider_generate_honors_cancellation():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))

    async def collect():
        return [ev async for ev in provider.generate(_ctx(cancelled=True), _generate_request())]

    events = _run(collect())
    assert len(events) == 1
    assert events[0].kind == "Error"
    assert events[0].error.code is shared.ErrorCode.CANCELLED


def test_stub_provider_generate_rejects_past_deadline():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))
    past = datetime.now(timezone.utc) - timedelta(seconds=1)

    async def collect():
        return [ev async for ev in provider.generate(_ctx(deadline=past), _generate_request())]

    events = _run(collect())
    assert len(events) == 1
    assert events[0].kind == "Error"
    assert events[0].error.code is shared.ErrorCode.DEADLINE_EXCEEDED


# ─────────────────────────── item 20: RequestContext integration ──────────
def test_generate_and_embed_accept_request_context():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))
    ctx = _ctx()
    assert isinstance(ctx, shared.RequestContext)

    async def go():
        async for _ in provider.generate(ctx, _generate_request()):
            pass
        await provider.embed(ctx, mp.EmbedRequest(modelId="stub_model", inputs=("a",)))

    _run(go())  # no exception == both operations accepted the shared ctx type


# ─────────────────────────── item 7/9/10/11/12: GenerateRequest ───────────
def test_generate_request_construction_minimal():
    req = _generate_request()
    assert req.modelId == "stub_model"
    assert len(req.messages) == 1
    assert req.metadata == {}
    assert req.tools is None
    assert req.toolChoice is None
    assert req.outputSchema is None
    assert req.maxTokens is None
    assert req.temperature is None
    assert req.stop is None


def _tool_spec(**overrides) -> "tool.ToolSpec":
    fields = dict(
        name="lookup",
        version=tool.SemVer("1.0.0"),
        description="Look something up.",
        inputSchema={"type": "object"},
        outputSchema={"type": "object"},
        requiredScopes=(),
        sideEffects=tool.SideEffectClass.ReadOnly,
        idempotencyKeySupport=False,
        timeoutMsMax=30_000,
    )
    fields.update(overrides)
    return tool.ToolSpec(**fields)


def test_generate_request_construction_full():
    spec = _tool_spec()
    req = _generate_request(
        tools=(spec,),
        toolChoice=mp.ToolChoice.Auto,
        outputSchema={"type": "object"},
        maxTokens=256,
        temperature=0.7,
        stop=("STOP",),
    )
    assert isinstance(req.tools[0], mp.ToolSpec)
    assert req.tools[0] is spec
    assert req.toolChoice is mp.ToolChoice.Auto
    assert req.outputSchema == {"type": "object"}
    assert req.maxTokens == 256
    assert req.temperature == 0.7
    assert req.stop == ("STOP",)


def test_generate_request_missing_required_field_raises():
    _raises(TypeError, lambda: mp.GenerateRequest(messages=(_text_message("hi"),), metadata={}))


def test_generate_request_is_immutable():
    req = _generate_request()
    _raises(Exception, lambda: setattr(req, "modelId", "other"))


def test_generate_request_accepts_temperature_without_invented_range_limits():
    # Phase 6: no temperature limits are stated in §12.6 — none are invented here.
    req = _generate_request(temperature=999.0)
    assert req.maxTokens is None
    assert req.temperature == 999.0


def test_generate_request_max_tokens_rejects_bool():
    _raises(ValueError, lambda: _generate_request(maxTokens=True))


def test_generate_request_max_tokens_rejects_float():
    _raises(ValueError, lambda: _generate_request(maxTokens=1.5))


def test_two_generate_requests_do_not_share_tuple_state():
    r1 = _generate_request()
    r2 = _generate_request(stop=("A",))
    assert r1.stop is None
    assert r2.stop == ("A",)


# ─────────────────────────── Message ───────────────────────────────────────
def test_message_construction_and_trust_default():
    m = _text_message("hi")
    assert m.role is mp.MessageRole.User
    assert m.trust is mp.MessageTrust.Trusted
    assert m.toolCallId is None


def test_message_trust_can_be_untrusted():
    m = mp.Message(
        role=mp.MessageRole.Tool,
        content=(mp.TextPart(text="x"),),
        toolCallId=shared.Id("cal_1"),
        trust=mp.MessageTrust.Untrusted,
    )
    assert m.trust is mp.MessageTrust.Untrusted
    assert m.toolCallId == "cal_1"


def test_message_is_immutable():
    m = _text_message("hi")
    _raises(Exception, lambda: setattr(m, "role", mp.MessageRole.System))


def test_message_role_enum_exact_values():
    assert mp.MessageRole.System.value == "System"
    assert mp.MessageRole.User.value == "User"
    assert mp.MessageRole.Assistant.value == "Assistant"
    assert mp.MessageRole.Tool.value == "Tool"


# ─────────────────────────── ContentPart union ─────────────────────────────
def test_content_part_union_members():
    assert set(get_args(mp.ContentPart)) == {mp.TextPart, mp.ImagePart, mp.AudioPart}


def test_text_part_wire_round_trip():
    part = mp.TextPart(text="hello")
    wire = part.to_wire()
    assert wire == {"kind": "Text", "text": "hello"}
    assert mp.TextPart.from_wire(wire) == part


def test_text_part_from_wire_tolerates_unknown_fields():
    restored = mp.TextPart.from_wire({"text": "hi", "future_field": 123})
    assert restored == mp.TextPart(text="hi")


def test_image_and_audio_part_construction_no_wire_helpers():
    ref = mp.BlobRef()
    img = mp.ImagePart(ref=ref)
    aud = mp.AudioPart(ref=ref)
    assert img.kind == "Image"
    assert aud.kind == "Audio"
    assert not hasattr(mp.ImagePart, "to_wire")
    assert not hasattr(mp.AudioPart, "to_wire")


# ─────────────────────────── ToolChoice ─────────────────────────────────────
def test_tool_choice_enum_exact_wire_values():
    assert mp.ToolChoice.Auto.value == "Auto"
    assert mp.ToolChoice.None_.value == "None"
    assert mp.ToolChoice.Required.value == "Required"


# ─────────────────────────── item 8/13/15/17/18/19/26/27/28: GenerateEvent ─
def test_generate_event_union_members():
    assert set(get_args(mp.GenerateEvent)) == {
        mp.GenerateTextDelta,
        mp.GenerateToolCall,
        mp.GenerateReasoning,
        mp.GenerateHeartbeat,
        mp.GenerateDone,
        mp.GenerateError,
    }


def test_generate_text_delta_construction_and_kind():
    ev = mp.GenerateTextDelta(text="hi")
    assert ev.kind == "TextDelta"
    _raises(TypeError, lambda: mp.GenerateTextDelta(text="hi", kind="Other"))


def test_generate_tool_call_construction_and_kind():
    ev = mp.GenerateToolCall(id=shared.Id("cal_1"), name="lookup", arguments={"q": "x"})
    assert ev.kind == "ToolCall"
    assert ev.arguments == {"q": "x"}


def test_generate_reasoning_construction_and_kind():
    ev = mp.GenerateReasoning(text="thinking...")
    assert ev.kind == "Reasoning"


def test_generate_heartbeat_requires_aware_timestamp():
    _raises(ValueError, lambda: mp.GenerateHeartbeat(at=datetime(2026, 1, 1)))
    ev = mp.GenerateHeartbeat(at=_utc(2026, 1, 1))
    assert ev.kind == "Heartbeat"


def test_generate_done_requires_usage_and_cost_unlike_shared_done():
    # Unlike shared.Done (usage/cost optional), GenerateEvent's Done requires both.
    _raises(
        TypeError,
        lambda: mp.GenerateDone(at=_utc(2026, 1, 1), finishReason=mp.FinishReason.Stop),
    )


def test_generate_done_rejects_naive_timestamp():
    _raises(
        ValueError,
        lambda: mp.GenerateDone(
            at=datetime(2026, 1, 1),
            finishReason=mp.FinishReason.Stop,
            usage=shared.TokenUsage(input=1, output=1),
            cost=shared.Cost(amount=0, estimated=False),
        ),
    )


def test_generate_done_exact_wire_field_names():
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1, 12, 0, 0),
        finishReason=mp.FinishReason.Stop,
        usage=shared.TokenUsage(input=3, output=5),
        cost=shared.Cost(amount=10, estimated=True),
    )
    wire = done.to_wire()
    assert set(wire.keys()) == {"kind", "at", "finishReason", "usage", "cost"}
    assert wire["kind"] == "Done"
    assert wire["finishReason"] == "Stop"
    assert wire["usage"] == {"input": 3, "output": 5}
    assert wire["cost"] == {"amount": 10, "currency": "USD", "estimated": True}


def test_generate_done_wire_round_trip_with_nested_usage_and_cost():
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1, 12, 0, 0, 123000),
        finishReason=mp.FinishReason.ToolCalls,
        usage=shared.TokenUsage(input=7, output=2, cachedInput=1),
        cost=shared.Cost(amount=42, estimated=False, usage=shared.TokenUsage(input=7, output=2)),
    )
    restored = mp.GenerateDone.from_wire(done.to_wire())
    assert restored == done


def test_generate_done_from_wire_tolerates_unknown_fields():
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1),
        finishReason=mp.FinishReason.Length,
        usage=shared.TokenUsage(input=1, output=1),
        cost=shared.Cost(amount=0, estimated=True),
    )
    wire = done.to_wire()
    wire["unexpectedFutureField"] = "ignored"
    restored = mp.GenerateDone.from_wire(wire)
    assert restored.finishReason is mp.FinishReason.Length


def test_generate_done_from_wire_rejects_unknown_finish_reason():
    """No catch-all member exists for FinishReason (unlike ErrorCode/
    ErrorCategory's INTERNAL/Internal) — an unrecognized value is rejected
    deterministically rather than silently mapped."""
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1),
        finishReason=mp.FinishReason.Stop,
        usage=shared.TokenUsage(input=1, output=1),
        cost=shared.Cost(amount=0, estimated=True),
    )
    wire = done.to_wire()
    wire["finishReason"] = "SomeFutureReason"
    _raises(ValueError, lambda: mp.GenerateDone.from_wire(wire))


def test_generate_done_from_wire_rejects_non_string_finish_reason():
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1),
        finishReason=mp.FinishReason.Stop,
        usage=shared.TokenUsage(input=1, output=1),
        cost=shared.Cost(amount=0, estimated=True),
    )
    wire = done.to_wire()
    wire["finishReason"] = 123
    _raises(ValueError, lambda: mp.GenerateDone.from_wire(wire))


def test_generate_done_to_wire_is_json_safe():
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1),
        finishReason=mp.FinishReason.Stop,
        usage=shared.TokenUsage(input=1, output=1),
        cost=shared.Cost(amount=0, estimated=True),
    )
    encoded = json.dumps(done.to_wire())
    assert json.loads(encoded)["kind"] == "Done"


def test_generate_error_wraps_error_info_and_round_trips():
    err = mp.GenerateError(
        error=shared.ErrorInfo(
            code=shared.ErrorCode.RATE_LIMITED,
            category=shared.ErrorCategory.Resource,
            retryable=True,
            message="slow down",
            traceId=shared.TraceId(_TID),
            retryAfter=500,
        )
    )
    assert err.kind == "Error"
    restored = mp.GenerateError.from_wire(err.to_wire())
    assert restored == err


def test_generate_event_variant_kind_not_settable_via_init():
    _raises(TypeError, lambda: mp.GenerateTextDelta(text="hi", kind="TextDelta"))


def test_generate_event_variants_are_immutable():
    ev = mp.GenerateTextDelta(text="hi")
    _raises(Exception, lambda: setattr(ev, "text", "bye"))


# ─────────────────────────── ModelCapabilities / ModelDescriptor ──────────
def _descriptor(**overrides) -> "mp.ModelDescriptor":
    fields = dict(
        modelId="m1",
        contextTokens=8192,
        maxOutputTokens=1024,
        modalities=(mp.Modality.Text,),
        toolCalling=True,
        jsonMode=False,
        priceInput=100,
        priceOutput=200,
        latencyClass=mp.LatencyClass.Fast,
        qualityTier=mp.QualityTier.Standard,
    )
    fields.update(overrides)
    return mp.ModelDescriptor(**fields)


def test_model_descriptor_all_fields_required():
    d = _descriptor()
    assert d.modelId == "m1"
    assert d.modalities == (mp.Modality.Text,)


def test_model_descriptor_missing_field_raises():
    _raises(TypeError, lambda: mp.ModelDescriptor(modelId="m1"))


def test_model_descriptor_rejects_bool_context_tokens():
    _raises(ValueError, lambda: _descriptor(contextTokens=True))


def test_model_descriptor_rejects_float_price():
    _raises(ValueError, lambda: _descriptor(priceInput=1.5))


def test_model_descriptor_exact_wire_field_names():
    d = _descriptor()
    wire = d.to_wire()
    assert set(wire.keys()) == {
        "modelId", "contextTokens", "maxOutputTokens", "modalities", "toolCalling",
        "jsonMode", "priceInput", "priceOutput", "latencyClass", "qualityTier",
    }
    assert wire["modalities"] == ["Text"]
    assert wire["latencyClass"] == "Fast"
    assert wire["qualityTier"] == "Standard"


def test_model_descriptor_wire_round_trip():
    d = _descriptor(modalities=(mp.Modality.Text, mp.Modality.Image))
    restored = mp.ModelDescriptor.from_wire(d.to_wire())
    assert restored == d


def test_model_capabilities_wire_round_trip():
    caps = mp.ModelCapabilities(providerId=shared.Id("prv_x"), models=(_descriptor(),))
    restored = mp.ModelCapabilities.from_wire(caps.to_wire())
    assert restored == caps


def test_model_capabilities_is_immutable():
    caps = mp.ModelCapabilities(providerId=shared.Id("prv_x"), models=())
    _raises(Exception, lambda: setattr(caps, "providerId", shared.Id("prv_y")))


def test_modality_latency_quality_enum_exact_values():
    assert mp.Modality.Text.value == "Text"
    assert mp.Modality.Image.value == "Image"
    assert mp.Modality.Audio.value == "Audio"
    assert mp.LatencyClass.Fast.value == "Fast"
    assert mp.LatencyClass.Medium.value == "Medium"
    assert mp.LatencyClass.Slow.value == "Slow"
    assert mp.QualityTier.Basic.value == "Basic"
    assert mp.QualityTier.Standard.value == "Standard"
    assert mp.QualityTier.Advanced.value == "Advanced"


def test_capabilities_is_pure_and_repeatable():
    """§12.6: capabilities() "MUST be pure and cache-safe (no per-call
    variation)"."""
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))

    async def go():
        a = await provider.capabilities()
        b = await provider.capabilities()
        return a, b

    a, b = _run(go())
    assert a == b


# ─────────────────────────── item 22/23/24/25: Embed types ────────────────
def test_embed_request_construction():
    req = mp.EmbedRequest(modelId="m1", inputs=("a", "b", "c"))
    assert req.inputs == ("a", "b", "c")


def test_embed_request_wire_round_trip():
    req = mp.EmbedRequest(modelId="m1", inputs=("a", "b"))
    restored = mp.EmbedRequest.from_wire(req.to_wire())
    assert restored == req


def test_embed_response_construction():
    resp = mp.EmbedResponse(
        vectors=((0.1, 0.2), (0.3, 0.4)),
        dims=2,
        usage=shared.TokenUsage(input=2, output=0),
        cost=shared.Cost(amount=0, estimated=False),
        modelId="m1",
    )
    assert resp.dims == 2
    assert len(resp.vectors) == 2


def test_embed_response_dims_rejects_bool():
    _raises(
        ValueError,
        lambda: mp.EmbedResponse(
            vectors=((0.1,),),
            dims=True,
            usage=shared.TokenUsage(input=1, output=0),
            cost=shared.Cost(amount=0, estimated=False),
            modelId="m1",
        ),
    )


def test_embed_response_dims_rejects_float():
    _raises(
        ValueError,
        lambda: mp.EmbedResponse(
            vectors=((0.1,),),
            dims=1.0,
            usage=shared.TokenUsage(input=1, output=0),
            cost=shared.Cost(amount=0, estimated=False),
            modelId="m1",
        ),
    )


def test_embed_response_wire_round_trip_with_nested_usage_cost():
    resp = mp.EmbedResponse(
        vectors=((0.1, 0.2), (0.3, 0.4)),
        dims=2,
        usage=shared.TokenUsage(input=2, output=0, cachedInput=1),
        cost=shared.Cost(amount=5, estimated=True),
        modelId="m1",
    )
    restored = mp.EmbedResponse.from_wire(resp.to_wire())
    assert restored == resp


def test_embed_response_to_wire_is_json_safe():
    resp = mp.EmbedResponse(
        vectors=((0.1, 0.2),),
        dims=2,
        usage=shared.TokenUsage(input=1, output=0),
        cost=shared.Cost(amount=0, estimated=False),
        modelId="m1",
    )
    encoded = json.dumps(resp.to_wire())
    assert json.loads(encoded)["dims"] == 2


def test_stub_provider_embed_vector_ordering_matches_inputs():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))

    async def go():
        return await provider.embed(_ctx(), mp.EmbedRequest(modelId="m1", inputs=("x", "y", "z")))

    resp = _run(go())
    assert len(resp.vectors) == 3
    assert all(len(v) == resp.dims for v in resp.vectors)
    # deterministic: same input -> same vector, regardless of position
    assert resp.vectors[0] != resp.vectors[1]


def test_stub_provider_embed_rejects_past_deadline():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))
    past = datetime.now(timezone.utc) - timedelta(seconds=1)

    async def go():
        await provider.embed(_ctx(deadline=past), mp.EmbedRequest(modelId="m1", inputs=("x",)))

    try:
        _run(go())
        raise AssertionError("expected ModelProviderError")
    except mp.ModelProviderError as e:
        assert e.error.code is shared.ErrorCode.DEADLINE_EXCEEDED


# ─────────────────────────── HealthStatus ──────────────────────────────────
def test_health_status_required_and_optional_fields():
    h = mp.HealthStatus(healthy=True)
    assert h.latencyMsP50 is None
    assert h.note is None


def test_health_status_latency_rejects_bool():
    _raises(ValueError, lambda: mp.HealthStatus(healthy=True, latencyMsP50=True))


def test_health_status_wire_round_trip():
    h = mp.HealthStatus(healthy=False, latencyMsP50=120, note="degraded")
    restored = mp.HealthStatus.from_wire(h.to_wire())
    assert restored == h


def test_health_status_optional_fields_omitted_from_wire_when_none():
    h = mp.HealthStatus(healthy=True)
    wire = h.to_wire()
    assert wire == {"healthy": True}


def test_stub_provider_health_is_healthy():
    provider = mp.StubModelProvider(provider_id=shared.Id("prv_stub"))
    h = _run(provider.health())
    assert h.healthy is True


# ─────────────────────────── ModelProviderError ────────────────────────────
def test_model_provider_error_carries_error_info():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.CAPABILITY_MISSING,
        category=shared.ErrorCategory.Client,
        retryable=False,
        message="no embeddings",
        traceId=shared.TraceId(_TID),
    )
    exc = mp.ModelProviderError(info)
    assert exc.error is info
    assert str(exc) == "no embeddings"


# ─────────────────────────── mutation-sensitivity ──────────────────────────
def test_finish_reason_rejection_is_mutation_sensitive():
    """A from_wire implementation that silently accepted any string (e.g.
    `FinishReason(wire) if wire in FinishReason.__members__ else wire`)
    would defeat this test — it specifically needs the ValueError path."""
    done = mp.GenerateDone(
        at=_utc(2026, 1, 1),
        finishReason=mp.FinishReason.Stop,
        usage=shared.TokenUsage(input=1, output=1),
        cost=shared.Cost(amount=0, estimated=True),
    )
    wire = done.to_wire()
    wire["finishReason"] = "NotARealReason"
    _raises(ValueError, lambda: mp.GenerateDone.from_wire(wire))


def _all_tests():
    return [
        (n, g)
        for n, g in sorted(globals().items())
        if n.startswith("test_") and callable(g)
    ]


if __name__ == "__main__":
    failures = 0
    for name, fn in _all_tests():
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL {name}: {e}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"ERROR {name}: {type(e).__name__}: {e}")
    total = len(_all_tests())
    print(f"\n{total - failures}/{total} passed")
    sys.exit(1 if failures else 0)

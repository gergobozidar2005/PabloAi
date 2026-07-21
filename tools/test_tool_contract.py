#!/usr/bin/env python3
"""Self-tests for EP-02.3 Tool contract (contracts/_tool.py, re-exported via
contracts/__init__.py).

Repository DEVELOPMENT tooling test file — not PabloAI production code. No
third-party dependencies. Mirrors the stdlib-runner convention in
tools/test_contracts_shared.py / tools/test_model_provider_contract.py. Run:

    python3 tools/test_tool_contract.py   # stdlib runner, exit 0 = pass
    pytest tools/test_tool_contract.py      # if pytest is installed
"""
import ast
import asyncio
import importlib.util
import inspect
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator, Optional, Tuple, Union, get_args, get_type_hints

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


def _tool_spec(**overrides) -> "tool.ToolSpec":
    fields = dict(
        name="lookup",
        version=tool.SemVer("1.2.3"),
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


def _tool_call(**overrides) -> "tool.ToolCall":
    fields = dict(
        callId=shared.Id("cal_1"),
        name="lookup",
        arguments={"q": "x"},
    )
    fields.update(overrides)
    return tool.ToolCall(**fields)


def _effect_record(**overrides) -> "tool.EffectRecord":
    fields = dict(
        idemKey="idem_1",
        tenantId=shared.TenantId("ten_x"),
        goalId=shared.Id("gol_1"),
        stepId=shared.Id("stp_1"),
        toolName="lookup",
        class_=tool.SideEffectClass.Effectful,
        phase=tool.EffectPhase.Committed,
        request={"q": "x"},
        createdAt=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updatedAt=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    fields.update(overrides)
    return tool.EffectRecord(**fields)


# ─────────────────────────── item 1/31: public root import ────────────────
def test_public_root_import_exposes_ep02_3_types():
    import contracts

    for name in [
        "Tool", "ToolSpec", "ToolCall", "ToolCallTrust", "ToolResult", "ToolEvent",
        "ToolError", "SideEffectClass", "SemVer", "EffectRecord", "EffectPhase",
        "StubTool",
    ]:
        assert hasattr(contracts, name), f"contracts.{name} missing from public root"
        assert name in contracts.__all__, f"{name} not declared in contracts.__all__"


def test_ep02_1_and_ep02_2_exports_untouched():
    import contracts

    for name in [
        "BudgetHandle", "CancelReason", "CancelToken", "Capability", "Cost", "Done",
        "DurationMs", "Error", "ErrorCategory", "ErrorCode", "ErrorInfo", "Heartbeat", "Id",
        "Item", "Json", "Micros", "Principal", "PrincipalKind", "RequestContext",
        "StreamEvent", "TenantId", "TokenUsage", "TraceId", "default_retryable",
        "duration_ms", "format_timestamp", "micros", "parse_error_code", "parse_timestamp",
        "ModelProvider", "ModelProviderError", "ModelCapabilities", "ModelDescriptor",
        "Modality", "LatencyClass", "QualityTier", "GenerateRequest", "Message",
        "MessageRole", "MessageTrust", "ContentPart", "TextPart", "ImagePart", "AudioPart",
        "BlobRef", "JsonSchema", "ToolChoice", "GenerateEvent", "GenerateTextDelta",
        "GenerateToolCall", "GenerateReasoning", "GenerateHeartbeat", "GenerateDone",
        "GenerateError", "FinishReason", "EmbedRequest", "EmbedResponse", "HealthStatus",
        "StubModelProvider",
    ]:
        assert hasattr(contracts, name)
        assert name in contracts.__all__


def test_public_export_count_and_resolution():
    import contracts

    assert len(contracts.__all__) == 71
    assert len(set(contracts.__all__)) == 71, "duplicate export in contracts.__all__"
    for name in contracts.__all__:
        assert hasattr(contracts, name), f"{name} declared in __all__ but does not resolve"


def test_tool_module_not_exposed_as_public_symbol_name():
    import contracts

    assert "_tool" not in contracts.__all__


# ─────────────────────────── item 29/32: side effects / forbidden imports ─
def test_tool_module_import_has_no_side_effects():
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


def test_tool_module_imports_only_stdlib_and_shared():
    # Unlike _model_provider.py (which legitimately depends on _tool for the
    # canonical ToolSpec), _tool.py itself must depend only on _shared —
    # confirms the dependency direction is one-way (no cycle).
    tree = ast.parse((ROOT / "contracts" / "_tool.py").read_text())
    stdlib_roots = {"__future__", "re", "abc", "dataclasses", "datetime", "enum", "typing"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                assert root in stdlib_roots, f"non-stdlib import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                assert node.module == "_shared", f"unexpected relative import: {node.module}"
                continue
            if node.module:
                root = node.module.split(".")[0]
                assert root in stdlib_roots, f"non-stdlib import: {node.module}"


# ─────────────────────────── item 33: module boundary checker ─────────────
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


# ─────────────────────────── item 2/3: Tool abstractness/signatures ───────
def test_tool_cannot_be_instantiated():
    _raises(TypeError, lambda: tool.Tool())


def test_tool_abstract_methods_are_declared():
    abstract_names = {
        n for n, v in vars(tool.Tool).items() if getattr(v, "__isabstractmethod__", False)
    }
    assert abstract_names == {"spec", "invoke"}


def test_tool_method_signatures():
    sig_spec = inspect.signature(tool.Tool.spec)
    assert list(sig_spec.parameters) == ["self"]

    sig_invoke = inspect.signature(tool.Tool.invoke)
    assert list(sig_invoke.parameters) == ["self", "ctx", "call"]


# ─────────────────────────── item 4: async semantics ──────────────────────
def test_spec_and_invoke_are_coroutine_functions():
    assert asyncio.iscoroutinefunction(tool.StubTool.spec)
    assert asyncio.iscoroutinefunction(tool.StubTool.invoke)


def test_stub_tool_invoke_resolves_to_a_tool_result_not_a_stream():
    stub = tool.StubTool()

    async def go():
        return await stub.invoke(_ctx(), _tool_call(name="stub_echo", arguments={"text": "hi"}))

    result = _run(go())
    assert isinstance(result, tool.ToolResult)


# ─────────────────────────── item 5: minimal local test double ────────────
class _StreamingTool(tool.Tool):
    """Local test double exercising the *other* branch of `OneOf<ToolResult |
    Stream<ToolEvent>>` — a Tool whose invoke() resolves to an async
    iterator of ToolEvent, not an immediate ToolResult."""

    async def spec(self) -> "tool.ToolSpec":
        return _tool_spec(name="streamer", sideEffects=tool.SideEffectClass.Pure)

    async def invoke(self, ctx, call):
        return self._events(ctx, call)

    async def _events(self, ctx, call):
        yield shared.Item(value={"chunk": 1})
        yield shared.Item(value={"chunk": 2})
        yield shared.Done(at=datetime.now(timezone.utc))


def test_minimal_test_double_satisfies_interface():
    streamer = _StreamingTool()
    assert isinstance(streamer, tool.Tool)


def test_minimal_test_double_invoke_returns_async_iterator_stream():
    streamer = _StreamingTool()

    async def collect():
        stream = await streamer.invoke(_ctx(), _tool_call())
        assert hasattr(stream, "__anext__")
        return [ev async for ev in stream]

    events = _run(collect())
    assert len(events) == 3
    assert isinstance(events[0], shared.Item)
    assert isinstance(events[-1], shared.Done)


# ─────────────────────────── item 6/7/8/15/16/22: ToolSpec ────────────────
def test_tool_spec_construction():
    spec = _tool_spec()
    assert spec.name == "lookup"
    assert spec.version == "1.2.3"
    assert spec.sideEffects is tool.SideEffectClass.ReadOnly


def test_tool_spec_exact_fields():
    spec = _tool_spec()
    field_names = {f.name for f in __import__("dataclasses").fields(spec)}
    assert field_names == {
        "name", "version", "description", "inputSchema", "outputSchema",
        "requiredScopes", "sideEffects", "idempotencyKeySupport", "timeoutMsMax", "cost",
    }


def test_tool_spec_missing_required_field_raises():
    _raises(TypeError, lambda: tool.ToolSpec(name="x"))


def test_tool_spec_cost_optional_default_none():
    spec = _tool_spec()
    assert spec.cost is None
    spec_with_cost = _tool_spec(cost=shared.Cost(amount=100, estimated=True))
    assert spec_with_cost.cost.amount == 100


def test_tool_spec_is_immutable():
    spec = _tool_spec()
    _raises(Exception, lambda: setattr(spec, "name", "other"))


def test_tool_spec_timeout_ms_max_rejects_bool():
    _raises(ValueError, lambda: _tool_spec(timeoutMsMax=True))


def test_tool_spec_timeout_ms_max_rejects_float():
    _raises(ValueError, lambda: _tool_spec(timeoutMsMax=1.5))


def test_tool_spec_timeout_ms_max_rejects_negative():
    _raises(ValueError, lambda: _tool_spec(timeoutMsMax=-1))


def test_tool_spec_required_scopes_must_be_capability_values():
    _raises(ValueError, lambda: _tool_spec(requiredScopes=("not-a-capability",)))
    spec = _tool_spec(requiredScopes=(shared.Capability(),))
    assert len(spec.requiredScopes) == 1


def test_two_tool_specs_do_not_share_required_scopes_state():
    s1 = _tool_spec()
    s2 = _tool_spec(requiredScopes=(shared.Capability(),))
    assert s1.requiredScopes == ()
    assert len(s2.requiredScopes) == 1


def test_tool_spec_to_wire_projection_omits_required_scopes():
    spec = _tool_spec(cost=shared.Cost(amount=5, estimated=False))
    wire = spec.to_wire()
    assert "requiredScopes" not in wire
    assert wire["name"] == "lookup"
    assert wire["version"] == "1.2.3"
    assert wire["sideEffects"] == "ReadOnly"
    assert wire["cost"] == {"amount": 5, "currency": "USD", "estimated": False}
    assert not hasattr(tool.ToolSpec, "from_wire")


def test_tool_spec_to_wire_is_json_safe():
    spec = _tool_spec()
    encoded = json.dumps(spec.to_wire())
    assert json.loads(encoded)["name"] == "lookup"


# ─────────────────────────── item 9/10/20: SideEffectClass ────────────────
def test_side_effect_class_exact_members():
    assert {m.name for m in tool.SideEffectClass} == {
        "Pure", "ReadOnly", "Idempotent", "Effectful", "Dangerous",
    }


def test_side_effect_class_wire_values():
    assert tool.SideEffectClass.Pure.value == "Pure"
    assert tool.SideEffectClass.ReadOnly.value == "ReadOnly"
    assert tool.SideEffectClass.Idempotent.value == "Idempotent"
    assert tool.SideEffectClass.Effectful.value == "Effectful"
    assert tool.SideEffectClass.Dangerous.value == "Dangerous"


def test_side_effect_class_rejects_unknown_value():
    """No catch-all member exists (unlike ErrorCode/ErrorCategory's
    INTERNAL/Internal) — an unrecognized value is rejected deterministically."""
    _raises(ValueError, lambda: tool.SideEffectClass("SomeFutureClass"))


def test_side_effect_class_rejects_non_string_value():
    _raises(ValueError, lambda: tool.SideEffectClass(123))


# ─────────────────────────── item 11/12/17/18/19/20/21: ToolCall ──────────
def test_tool_call_default_trust_is_untrusted():
    call = _tool_call()
    assert call.trust is tool.ToolCallTrust.Untrusted


def test_tool_call_construction():
    call = _tool_call(idempotencyKey="idem-1", trust=tool.ToolCallTrust.Trusted)
    assert call.callId == "cal_1"
    assert call.arguments == {"q": "x"}
    assert call.idempotencyKey == "idem-1"
    assert call.trust is tool.ToolCallTrust.Trusted


def test_tool_call_missing_required_field_raises():
    _raises(TypeError, lambda: tool.ToolCall(callId=shared.Id("cal_1")))


def test_tool_call_is_immutable():
    call = _tool_call()
    _raises(Exception, lambda: setattr(call, "name", "other"))


def test_tool_call_exact_wire_field_names():
    call = _tool_call(idempotencyKey="idem-1")
    wire = call.to_wire()
    assert set(wire.keys()) == {"callId", "name", "arguments", "trust", "idempotencyKey"}
    assert wire["trust"] == "Untrusted"


def test_tool_call_wire_round_trip():
    call = _tool_call(idempotencyKey="idem-1", trust=tool.ToolCallTrust.Trusted)
    restored = tool.ToolCall.from_wire(call.to_wire())
    assert restored == call


def test_tool_call_wire_round_trip_without_idempotency_key():
    call = _tool_call()
    wire = call.to_wire()
    assert "idempotencyKey" not in wire
    restored = tool.ToolCall.from_wire(wire)
    assert restored == call
    assert restored.trust is tool.ToolCallTrust.Untrusted


def test_tool_call_from_wire_tolerates_unknown_fields():
    call = _tool_call()
    wire = call.to_wire()
    wire["futureField"] = "ignored"
    restored = tool.ToolCall.from_wire(wire)
    assert restored == call


def test_tool_call_from_wire_defaults_missing_trust_to_untrusted():
    call = _tool_call()
    wire = call.to_wire()
    del wire["trust"]
    restored = tool.ToolCall.from_wire(wire)
    assert restored.trust is tool.ToolCallTrust.Untrusted


def test_tool_call_from_wire_rejects_unknown_trust():
    call = _tool_call()
    wire = call.to_wire()
    wire["trust"] = "SemiTrusted"
    _raises(ValueError, lambda: tool.ToolCall.from_wire(wire))


def test_tool_call_from_wire_does_not_mutate_input_mapping():
    call = _tool_call(idempotencyKey="idem-1")
    wire = call.to_wire()
    frozen_copy = dict(wire)
    tool.ToolCall.from_wire(wire)
    assert wire == frozen_copy


def test_tool_call_arguments_no_silent_conversion():
    call = _tool_call(arguments={"nested": {"a": [1, 2, 3]}})
    assert call.arguments == {"nested": {"a": [1, 2, 3]}}


def test_two_tool_calls_do_not_share_arguments_state():
    c1 = _tool_call(arguments={"q": "x"})
    c2 = _tool_call(arguments={"q": "y"})
    assert c1.arguments == {"q": "x"}
    assert c2.arguments == {"q": "y"}


# ─────────────────────────── item 13/17/18/22: ToolResult ─────────────────
def test_tool_result_construction():
    result = tool.ToolResult(callId=shared.Id("cal_1"), output={"ok": True})
    assert result.callId == "cal_1"
    assert result.output == {"ok": True}
    assert result.cost is None
    assert result.effects is None


def test_tool_result_missing_required_field_raises():
    _raises(TypeError, lambda: tool.ToolResult(output={"ok": True}))


def test_tool_result_is_immutable():
    result = tool.ToolResult(callId=shared.Id("cal_1"), output={})
    _raises(Exception, lambda: setattr(result, "output", {}))


def test_tool_result_exact_wire_field_names_minimal():
    result = tool.ToolResult(callId=shared.Id("cal_1"), output={"ok": True})
    wire = result.to_wire()
    assert set(wire.keys()) == {"callId", "output"}


def test_tool_result_wire_round_trip_with_nested_cost_and_effects():
    effect = _effect_record()
    result = tool.ToolResult(
        callId=shared.Id("cal_1"),
        output={"ok": True},
        cost=shared.Cost(amount=10, estimated=True, usage=shared.TokenUsage(input=1, output=2)),
        effects=(effect,),
    )
    restored = tool.ToolResult.from_wire(result.to_wire())
    assert restored == result


def test_tool_result_to_wire_is_json_safe():
    result = tool.ToolResult(
        callId=shared.Id("cal_1"),
        output={"ok": True},
        cost=shared.Cost(amount=0, estimated=False),
    )
    encoded = json.dumps(result.to_wire())
    assert json.loads(encoded)["output"] == {"ok": True}


def test_tool_result_output_not_marked_trusted():
    # §12.7: tool output is untrusted data; the contract layer invents no
    # "trusted" flag or field on ToolResult.
    result = tool.ToolResult(callId=shared.Id("cal_1"), output={"ok": True})
    assert not hasattr(result, "trust")
    assert not hasattr(result, "trusted")


# ─────────────────────────── item 14: ToolEvent / StreamEvent<Json> ───────
def test_tool_event_is_stream_event_of_json():
    assert tool.ToolEvent == shared.StreamEvent[shared.Json]


def test_tool_event_reuses_shared_stream_variants_not_duplicates():
    # Every runtime instance constructible for ToolEvent must be one of the
    # exact EP-02.1 classes — not a second, competing set of definitions.
    variant_bases = {shared.Item, shared.Heartbeat, shared.Done, shared.Error}
    item = shared.Item(value={"x": 1})
    heartbeat = shared.Heartbeat(at=datetime.now(timezone.utc))
    done = shared.Done(at=datetime.now(timezone.utc))
    error = shared.Error(
        error=shared.ErrorInfo(
            code=shared.ErrorCode.INTERNAL,
            category=shared.ErrorCategory.Internal,
            retryable=True,
            message="x",
            traceId=shared.TraceId(_TID),
        )
    )
    for ev in (item, heartbeat, done, error):
        assert type(ev) in variant_bases


# ─────────────────────────── item 15/17/18/22: EffectRecord ───────────────
def test_effect_record_construction():
    rec = _effect_record()
    assert rec.class_ is tool.SideEffectClass.Effectful
    assert rec.phase is tool.EffectPhase.Committed


def test_effect_record_is_immutable():
    rec = _effect_record()
    _raises(Exception, lambda: setattr(rec, "phase", tool.EffectPhase.Failed))


def test_effect_record_requires_aware_timestamps():
    _raises(
        ValueError,
        lambda: _effect_record(createdAt=datetime(2026, 1, 1)),
    )
    _raises(
        ValueError,
        lambda: _effect_record(updatedAt=datetime(2026, 1, 1)),
    )


def test_effect_record_exact_wire_field_names():
    rec = _effect_record()
    wire = rec.to_wire()
    assert set(wire.keys()) == {
        "idemKey", "tenantId", "goalId", "stepId", "toolName", "class", "phase",
        "request", "createdAt", "updatedAt",
    }
    assert wire["class"] == "Effectful"
    assert wire["phase"] == "Committed"


def test_effect_record_wire_round_trip_with_optional_fields():
    rec = _effect_record(externalRef="ext_1", result={"status": "sent"})
    restored = tool.EffectRecord.from_wire(rec.to_wire())
    assert restored == rec


def test_effect_phase_exact_members():
    assert {m.name for m in tool.EffectPhase} == {
        "Intended", "Committed", "Failed", "Compensated",
    }


# ─────────────────────────── item 23/24/25: ToolSpec compatibility ────────
def test_tool_spec_class_identity_across_modules():
    import contracts

    assert contracts.ToolSpec is tool.ToolSpec
    assert mp.ToolSpec is tool.ToolSpec
    assert contracts.ToolSpec is mp.ToolSpec


def test_only_one_tool_spec_class_exists():
    import contracts

    tool_spec_classes = {
        obj
        for name, obj in vars(contracts).items()
        if isinstance(obj, type) and obj.__name__ == "ToolSpec"
    }
    assert tool_spec_classes == {contracts.ToolSpec}


def test_generate_request_tools_accepts_canonical_tool_spec():
    spec = _tool_spec()
    req = mp.GenerateRequest(
        modelId="m1",
        messages=(),
        metadata={},
        tools=(spec,),
    )
    assert isinstance(req.tools[0], tool.ToolSpec)
    assert req.tools[0] is spec
    assert type(req.tools[0]) is mp.ToolSpec


def test_generate_request_tools_field_type_is_canonical_tool_spec():
    import contracts

    hints = __import__("typing").get_type_hints(contracts.GenerateRequest)
    tools_type = hints["tools"]
    # Optional[Tuple[ToolSpec, ...]] -> unwrap to find ToolSpec in args
    found = False
    for arg in get_args(tools_type):
        for inner in get_args(arg) or (arg,):
            if inner is contracts.ToolSpec:
                found = True
    assert found, f"GenerateRequest.tools does not reference the canonical ToolSpec: {tools_type}"


# ─────────────────────────── item 26/27/28/30: StubTool ───────────────────
def test_stub_tool_spec_is_stable():
    stub = tool.StubTool()

    async def go():
        a = await stub.spec()
        b = await stub.spec()
        return a, b

    a, b = _run(go())
    assert a == b
    assert a.sideEffects is tool.SideEffectClass.Pure


def test_stub_tool_valid_invocation_round_trip():
    """AC2 / testing_requirements: "unit: stub tool invoke round-trip"."""
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": "hello"})

    async def go():
        return await stub.invoke(_ctx(), call)

    result = _run(go())
    assert isinstance(result, tool.ToolResult)
    assert result.callId == call.callId
    assert result.output == {"echo": "hello"}


def test_stub_tool_invalid_arguments_rejected_missing_required():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={})

    async def go():
        await stub.invoke(_ctx(), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.code is shared.ErrorCode.SCHEMA_VALIDATION_FAILED


def test_stub_tool_invalid_arguments_rejected_wrong_type():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": 123})

    async def go():
        await stub.invoke(_ctx(), call)

    _raises(tool.ToolError, lambda: _run(go()))


def test_stub_tool_invalid_arguments_rejected_additional_property():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": "hi", "extra": 1})

    async def go():
        await stub.invoke(_ctx(), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.code is shared.ErrorCode.SCHEMA_VALIDATION_FAILED


def test_stub_tool_schema_failure_uses_taxonomy_error_code():
    """AC2 + Phase 13: "reject invalid input with the frozen
    SCHEMA_VALIDATION_FAILED error taxonomy"."""
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": None})

    async def go():
        await stub.invoke(_ctx(), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.code is shared.ErrorCode.SCHEMA_VALIDATION_FAILED
        assert e.error.category is shared.ErrorCategory.Client
        assert e.error.retryable is False


def test_stub_tool_rejects_past_deadline():
    stub = tool.StubTool()
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    call = _tool_call(name="stub_echo", arguments={"text": "hi"})

    async def go():
        await stub.invoke(_ctx(deadline=past), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.code is shared.ErrorCode.DEADLINE_EXCEEDED


def test_stub_tool_honors_cancellation():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": "hi"})

    async def go():
        await stub.invoke(_ctx(cancelled=True), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.code is shared.ErrorCode.CANCELLED


def test_stub_tool_has_no_network_filesystem_or_subprocess_imports():
    tree = ast.parse((ROOT / "contracts" / "_tool.py").read_text())
    forbidden = {"socket", "http", "urllib", "requests", "subprocess", "os", "pathlib", "shutil"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in forbidden


def test_stub_tool_output_is_json_safe():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": "hi"})

    async def go():
        return await stub.invoke(_ctx(), call)

    result = _run(go())
    encoded = json.dumps(result.to_wire())
    assert json.loads(encoded)["output"] == {"echo": "hi"}


def test_tool_error_carries_error_info():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.SCHEMA_VALIDATION_FAILED,
        category=shared.ErrorCategory.Client,
        retryable=False,
        message="bad args",
        traceId=shared.TraceId(_TID),
    )
    exc = tool.ToolError(info)
    assert exc.error is info
    assert str(exc) == "bad args"


# ─────────────────────────── SemVer ────────────────────────────────────────
def test_semver_valid_construction():
    v = tool.SemVer("1.2.3")
    assert v == "1.2.3"
    assert isinstance(v, str)


def test_semver_valid_with_prerelease_and_build():
    v = tool.SemVer("1.2.3-alpha.1+build.5")
    assert v == "1.2.3-alpha.1+build.5"


def test_semver_rejects_malformed():
    _raises(ValueError, lambda: tool.SemVer("1.2"))
    _raises(ValueError, lambda: tool.SemVer("v1.2.3"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3.4"))
    _raises(ValueError, lambda: tool.SemVer(""))


# ─────────────────────────── mutation-sensitivity ──────────────────────────
def test_side_effect_class_rejection_is_mutation_sensitive():
    """A parser that silently accepted any string would defeat this test."""
    _raises(ValueError, lambda: tool.SideEffectClass("NotARealClass"))


def test_stub_tool_bypass_would_be_caught_by_valid_output_shape():
    """A StubTool.invoke() that skipped validation and echoed raw args would
    still pass round-trip on valid input but this asserts the *validated*
    shape ({"echo": ...}), not a pass-through of arbitrary input keys."""
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": "hi"})

    async def go():
        return await stub.invoke(_ctx(), call)

    result = _run(go())
    assert set(result.output.keys()) == {"echo"}


# ─────────────────────────── review follow-up: exact Tool interface (MAJ-03) ─
# The independent review found no test protected the *exact* resolved
# `Tool.invoke` return annotation, so a mutation narrowing it from
# `Union[ToolResult, AsyncIterator[ToolEvent]]` to plain `ToolResult` (or
# any other change) passed the full existing suite silently. These tests
# resolve annotations with `typing.get_type_hints` (not `inspect.signature`,
# which only sees the raw string under `from __future__ import annotations`)
# so a change to the annotation itself — not just runtime behaviour — fails.
def test_tool_spec_method_resolved_return_annotation():
    hints = get_type_hints(tool.Tool.spec)
    assert hints["return"] is tool.ToolSpec


def test_tool_invoke_resolved_parameter_annotations():
    hints = get_type_hints(tool.Tool.invoke)
    assert hints["ctx"] is shared.RequestContext
    assert hints["call"] is tool.ToolCall


def test_tool_invoke_resolved_return_annotation_is_exact_union():
    """Load-bearing: a mutation that narrows invoke()'s return annotation to
    just `ToolResult` (dropping the streaming member) must fail this test —
    every other existing test in this module passes under that mutation."""
    hints = get_type_hints(tool.Tool.invoke)
    expected = Union[tool.ToolResult, AsyncIterator[tool.ToolEvent]]
    assert hints["return"] == expected


def test_tool_abstract_methods_are_coroutine_functions_on_the_interface():
    # Distinct from test_spec_and_invoke_are_coroutine_functions (which only
    # checks the StubTool override) — this checks the ABC's own declared
    # methods are coroutine functions, independent of any implementation.
    assert asyncio.iscoroutinefunction(tool.Tool.spec)
    assert asyncio.iscoroutinefunction(tool.Tool.invoke)


def test_tool_invoke_is_not_an_async_generator_function():
    # invoke() *resolves to* an async iterator on the streaming branch, but
    # invoke() itself is a coroutine method, not an async-generator method
    # (unlike ModelProvider.generate()) — calling it must be awaited once to
    # get either a ToolResult or a Stream[ToolEvent], not iterated directly.
    assert not inspect.isasyncgenfunction(tool.Tool.invoke)
    assert not inspect.isasyncgenfunction(tool.StubTool.invoke)
    assert not inspect.isasyncgenfunction(_StreamingTool.invoke)


def test_partial_tool_implementation_remains_abstract():
    class _SpecOnlyTool(tool.Tool):
        async def spec(self) -> "tool.ToolSpec":
            return _tool_spec()
        # invoke() intentionally not implemented

    _raises(TypeError, lambda: _SpecOnlyTool())

    class _InvokeOnlyTool(tool.Tool):
        async def invoke(self, ctx, call):
            return tool.ToolResult(callId=call.callId, output={})
        # spec() intentionally not implemented

    _raises(TypeError, lambda: _InvokeOnlyTool())


def test_complete_immediate_result_implementation_is_constructible():
    class _ImmediateTool(tool.Tool):
        async def spec(self) -> "tool.ToolSpec":
            return _tool_spec(name="immediate")

        async def invoke(self, ctx, call):
            return tool.ToolResult(callId=call.callId, output={"ok": True})

    impl = _ImmediateTool()
    assert isinstance(impl, tool.Tool)

    async def go():
        return await impl.invoke(_ctx(), _tool_call())

    result = _run(go())
    assert isinstance(result, tool.ToolResult)


def test_complete_streaming_result_implementation_is_constructible():
    streamer = _StreamingTool()
    assert isinstance(streamer, tool.Tool)

    async def go():
        stream = await streamer.invoke(_ctx(), _tool_call())
        return [ev async for ev in stream]

    events = _run(go())
    assert len(events) == 3


# ─────────────────────────── review follow-up: ToolSpec annotations (MAJ-02/03) ─
def test_tool_spec_resolved_field_annotations():
    hints = get_type_hints(tool.ToolSpec)
    assert hints["name"] is str
    assert hints["version"] is tool.SemVer
    assert hints["description"] is str
    assert hints["requiredScopes"] == Tuple[shared.Capability, ...]
    assert hints["sideEffects"] is tool.SideEffectClass
    assert hints["idempotencyKeySupport"] is bool
    assert hints["timeoutMsMax"] is int
    assert hints["cost"] == Optional[shared.Cost]


def test_tool_spec_version_plain_string_canonicalizes_to_semver():
    spec = _tool_spec(version="2.5.0")
    assert isinstance(spec.version, tool.SemVer)
    assert spec.version == "2.5.0"


def test_tool_spec_version_semver_instance_passthrough():
    v = tool.SemVer("3.0.0")
    spec = _tool_spec(version=v)
    assert spec.version is v


def test_tool_spec_rejects_invalid_semver_string():
    _raises(ValueError, lambda: _tool_spec(version="not-semver"))


def test_tool_spec_rejects_non_str_non_semver_version():
    _raises(ValueError, lambda: _tool_spec(version=123))
    _raises(ValueError, lambda: _tool_spec(version=None))


def test_tool_spec_rejects_unicode_digit_semver():
    _raises(ValueError, lambda: _tool_spec(version="1٢2.0.0"))


def test_tool_spec_required_scopes_list_converted_to_tuple():
    """Load-bearing: a mutation reverting the tuple-copy canonicalization
    (storing the caller's list as-is) must fail this test."""
    spec = _tool_spec(requiredScopes=[shared.Capability()])
    assert type(spec.requiredScopes) is tuple


def test_tool_spec_required_scopes_caller_mutation_isolation():
    source = [shared.Capability()]
    spec = _tool_spec(requiredScopes=source)
    source.append(shared.Capability())
    assert len(spec.requiredScopes) == 1
    assert len(source) == 2


def test_tool_spec_rejects_string_as_scope_collection():
    _raises(ValueError, lambda: _tool_spec(requiredScopes="abc"))


def test_tool_spec_rejects_mapping_as_scope_collection():
    _raises(ValueError, lambda: _tool_spec(requiredScopes={"a": shared.Capability()}))


def test_tool_spec_rejects_set_as_scope_collection():
    _raises(ValueError, lambda: _tool_spec(requiredScopes={shared.Capability()}))


def test_tool_spec_idempotency_key_support_rejects_int():
    """Load-bearing: idempotencyKeySupport=1 (int, not bool) must raise —
    bool is an int subclass in Python so a naive `isinstance(x, int)` check
    would wrongly accept this."""
    _raises(ValueError, lambda: _tool_spec(idempotencyKeySupport=1))
    _raises(ValueError, lambda: _tool_spec(idempotencyKeySupport=0))


def test_tool_spec_idempotency_key_support_accepts_real_bool():
    spec = _tool_spec(idempotencyKeySupport=True)
    assert spec.idempotencyKeySupport is True


def test_tool_spec_rejects_non_str_name():
    _raises(ValueError, lambda: _tool_spec(name=123))
    _raises(ValueError, lambda: _tool_spec(name=True))


def test_tool_spec_rejects_non_str_description():
    _raises(ValueError, lambda: _tool_spec(description=123))


def test_tool_spec_rejects_non_enum_side_effects():
    _raises(ValueError, lambda: _tool_spec(sideEffects="Pure"))


def test_tool_spec_rejects_malformed_cost():
    _raises(ValueError, lambda: _tool_spec(cost="not-a-cost"))
    _raises(ValueError, lambda: _tool_spec(cost=123))


def test_tool_spec_to_wire_scalar_types_are_json_primitives():
    spec = _tool_spec(
        idempotencyKeySupport=True,
        cost=shared.Cost(amount=5, estimated=False),
    )
    wire = spec.to_wire()
    assert type(wire["name"]) is str
    assert type(wire["version"]) is str
    assert type(wire["description"]) is str
    assert type(wire["sideEffects"]) is str
    assert wire["idempotencyKeySupport"] is True
    assert type(wire["timeoutMsMax"]) is int
    assert wire["timeoutMsMax"] == spec.timeoutMsMax
    assert wire["cost"]["amount"] == 5


# ─────────────────────────── review follow-up: full SemVer matrix (MAJ-01/03) ─
# Every vector from the review's required matrix, tested against both
# SemVer(value) directly and ToolSpec(version=value, ...) where applicable —
# not just "the regex exists" but each individual grammar rule.
_SEMVER_VALID = [
    "0.0.0",
    "1.0.0",
    "1.2.3-alpha",
    "1.2.3-alpha.1",
    "1.2.3-0.3.7",
    "1.2.3-x.7.z.92",
    "1.2.3+build.1",
    "1.2.3-alpha+build.1",
]

_SEMVER_INVALID = [
    "01.0.0",
    "1.01.0",
    "1.0.01",
    "1.0",
    "1",
    "v1.2.3",
    "1.2.3-",
    "1.2.3+",
    "1.2.3-01",
    "1.2.3-alpha.01",
    "1.2.3-alpha..1",
    "1.2.3-_",
    "1.2.3+build..1",
    "1٢0.0.0",  # ARABIC-INDIC DIGIT TWO in the major core component
]


def test_semver_full_valid_matrix():
    for v in _SEMVER_VALID:
        sv = tool.SemVer(v)
        assert sv == v, v


def test_semver_full_invalid_matrix():
    for v in _SEMVER_INVALID:
        _raises(ValueError, lambda v=v: tool.SemVer(v))


def test_tool_spec_version_full_valid_matrix():
    for v in _SEMVER_VALID:
        spec = _tool_spec(version=v)
        assert isinstance(spec.version, tool.SemVer)
        assert spec.version == v, v


def test_tool_spec_version_full_invalid_matrix():
    for v in _SEMVER_INVALID:
        _raises(ValueError, lambda v=v: _tool_spec(version=v))


def test_semver_rejects_leading_zero_numeric_prerelease_specifically():
    """Load-bearing: this is the exact bug the review found — a numeric
    prerelease identifier with a leading zero must be rejected, not silently
    accepted as "any alphanumeric-and-hyphen run"."""
    _raises(ValueError, lambda: tool.SemVer("1.2.3-01"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3-alpha.01"))
    # a single "0" identifier (no leading zero, since it IS zero) is valid
    tool.SemVer("1.2.3-0")
    tool.SemVer("1.2.3-alpha.0")


def test_semver_rejects_unicode_core_digits_specifically():
    """Load-bearing: Python's \\d (without re.ASCII) matches Unicode decimal
    digits — the pre-fix regex used \\d and silently accepted this."""
    _raises(ValueError, lambda: tool.SemVer("1٢0.0.0"))
    _raises(ValueError, lambda: tool.SemVer("1.2٢0.0"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3٢"))


def test_semver_rejects_empty_prerelease_identifier():
    _raises(ValueError, lambda: tool.SemVer("1.2.3-"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3-alpha..1"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3-.alpha"))


def test_semver_rejects_empty_build_identifier():
    _raises(ValueError, lambda: tool.SemVer("1.2.3+"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3+build..1"))
    _raises(ValueError, lambda: tool.SemVer("1.2.3+.build"))


def test_semver_build_metadata_allows_leading_zeroes():
    """Build identifiers, unlike prerelease identifiers, have no leading-zero
    rule per semver.org 2.0.0 — only prerelease numeric identifiers do."""
    v = tool.SemVer("1.2.3+01.02.build")
    assert v == "1.2.3+01.02.build"


def test_semver_alphanumeric_prerelease_still_allowed():
    assert tool.SemVer("1.2.3-alpha") == "1.2.3-alpha"
    assert tool.SemVer("1.2.3-x-y-z") == "1.2.3-x-y-z"


# ─────────────────────────── review follow-up: ToolCall strict types (MAJ-02) ─
def test_tool_call_resolved_field_annotations():
    hints = get_type_hints(tool.ToolCall)
    assert hints["callId"] is shared.Id
    assert hints["name"] is str
    assert hints["idempotencyKey"] == Optional[str]
    assert hints["trust"] is tool.ToolCallTrust


def test_tool_call_callid_plain_string_canonicalizes_to_id():
    call = tool.ToolCall(callId="cal_x", name="n", arguments={})
    assert isinstance(call.callId, shared.Id)


def test_tool_call_from_wire_rejects_numeric_name():
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": 123, "arguments": {}}
    ))


def test_tool_call_from_wire_rejects_boolean_name():
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": True, "arguments": {}}
    ))


def test_tool_call_from_wire_rejects_null_name():
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": None, "arguments": {}}
    ))


def test_tool_call_from_wire_rejects_numeric_idempotency_key():
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": "n", "arguments": {}, "idempotencyKey": 123}
    ))


def test_tool_call_from_wire_rejects_boolean_idempotency_key():
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": "n", "arguments": {}, "idempotencyKey": True}
    ))


def test_tool_call_from_wire_rejects_list_and_mapping_idempotency_key():
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": "n", "arguments": {}, "idempotencyKey": [1]}
    ))
    _raises(ValueError, lambda: tool.ToolCall.from_wire(
        {"callId": "cal_1", "name": "n", "arguments": {}, "idempotencyKey": {"a": 1}}
    ))


def test_tool_call_direct_construction_rejects_malformed_trust():
    _raises(ValueError, lambda: tool.ToolCall(callId="cal_1", name="n", arguments={}, trust=123))


def test_tool_call_direct_construction_rejects_numeric_name():
    _raises(ValueError, lambda: tool.ToolCall(callId="cal_1", name=123, arguments={}))


def test_tool_call_direct_construction_rejects_malformed_idempotency_key():
    _raises(ValueError, lambda: tool.ToolCall(callId="cal_1", name="n", arguments={}, idempotencyKey=1))


def test_tool_call_known_valid_wire_data_still_round_trips():
    # Regression guard for the strict-type additions: previously-valid wire
    # payloads must still construct and round-trip unchanged.
    wire = {
        "callId": "cal_9",
        "name": "lookup",
        "arguments": {"q": "x"},
        "idempotencyKey": "idem-9",
        "trust": "Trusted",
        "futureField": "ignored",
    }
    call = tool.ToolCall.from_wire(wire)
    assert call.callId == "cal_9"
    assert call.name == "lookup"
    assert call.idempotencyKey == "idem-9"
    assert call.trust is tool.ToolCallTrust.Trusted


# ─────────────────────────── review follow-up: ToolResult / EffectRecord ─────
def test_tool_result_callid_plain_string_canonicalizes_to_id():
    result = tool.ToolResult(callId="cal_x", output={})
    assert isinstance(result.callId, shared.Id)


def test_tool_result_rejects_malformed_cost():
    _raises(ValueError, lambda: tool.ToolResult(callId="cal_1", output={}, cost="nope"))


def test_tool_result_rejects_non_sequence_effects():
    _raises(ValueError, lambda: tool.ToolResult(callId="cal_1", output={}, effects="nope"))


def test_tool_result_rejects_wrong_element_type_in_effects():
    _raises(ValueError, lambda: tool.ToolResult(callId="cal_1", output={}, effects=("not-a-record",)))


def test_tool_result_effects_list_converted_to_tuple():
    rec = _effect_record()
    result = tool.ToolResult(callId="cal_1", output={}, effects=[rec])
    assert type(result.effects) is tuple


def test_effect_record_rejects_malformed_idem_key():
    _raises(ValueError, lambda: _effect_record(idemKey=123))


def test_effect_record_rejects_malformed_tool_name():
    _raises(ValueError, lambda: _effect_record(toolName=123))


def test_effect_record_rejects_non_enum_class():
    _raises(ValueError, lambda: _effect_record(class_="Effectful"))


def test_effect_record_rejects_non_enum_phase():
    _raises(ValueError, lambda: _effect_record(phase="Committed"))


def test_effect_record_rejects_malformed_external_ref():
    _raises(ValueError, lambda: _effect_record(externalRef=123))


# ─────────────────────────── review follow-up: StubTool determinism (MIN-01/02) ─
def test_stub_tool_diagnostic_ordering_independent_of_insertion_order():
    """Load-bearing: two semantically-identical invalid mappings that differ
    only in key insertion order must produce byte-identical diagnostics."""
    stub = tool.StubTool()
    call_a = _tool_call(name="stub_echo", arguments={"zeta": 1, "alpha": 2})
    call_b = _tool_call(name="stub_echo", arguments={"alpha": 2, "zeta": 1})

    async def go(call):
        await stub.invoke(_ctx(), call)

    def _capture(call):
        try:
            _run(go(call))
            raise AssertionError("expected ToolError")
        except tool.ToolError as e:
            return e.error.message

    msg_a = _capture(call_a)
    msg_b = _capture(call_b)
    assert msg_a == msg_b
    assert msg_a.index("alpha") < msg_a.index("zeta")


def test_stub_tool_reports_missing_and_unexpected_simultaneously():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"extra": 1})

    async def go():
        await stub.invoke(_ctx(), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert "missing required property: text" in e.error.message
        assert "unexpected property: extra" in e.error.message


def test_stub_tool_rejects_non_object_arguments():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments="not-an-object")

    async def go():
        await stub.invoke(_ctx(), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.code is shared.ErrorCode.SCHEMA_VALIDATION_FAILED
        assert "arguments must be a JSON object" in e.error.message


def test_stub_tool_error_carries_trace_id_from_context():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={})

    async def go():
        await stub.invoke(_ctx(), call)

    try:
        _run(go())
        raise AssertionError("expected ToolError")
    except tool.ToolError as e:
        assert e.error.traceId == _TID


def test_stub_tool_does_not_mutate_source_arguments_mapping():
    stub = tool.StubTool()
    args = {"text": "hi"}
    call = _tool_call(name="stub_echo", arguments=args)

    async def go():
        return await stub.invoke(_ctx(), call)

    _run(go())
    assert args == {"text": "hi"}


def test_stub_tool_result_preserves_call_id():
    stub = tool.StubTool()
    call = _tool_call(callId=shared.Id("cal_specific"), name="stub_echo", arguments={"text": "hi"})

    async def go():
        return await stub.invoke(_ctx(), call)

    result = _run(go())
    assert result.callId == "cal_specific"


def test_stub_tool_output_compatible_with_declared_output_schema():
    stub = tool.StubTool()
    call = _tool_call(name="stub_echo", arguments={"text": "hi"})

    async def go():
        spec = await stub.spec()
        result = await stub.invoke(_ctx(), call)
        return spec, result

    spec, result = _run(go())
    required = set(spec.outputSchema.get("required", ()))
    properties = set(spec.outputSchema.get("properties", {}))
    assert required <= set(result.output.keys()) <= properties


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

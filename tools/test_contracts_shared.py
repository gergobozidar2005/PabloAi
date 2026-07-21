#!/usr/bin/env python3
"""Self-tests for EP-02.1 shared contract primitives (contracts/_shared.py,
re-exported via contracts/__init__.py).

Repository DEVELOPMENT tooling test file — not PabloAI production code. No
third-party dependencies. Mirrors the stdlib-runner convention in
tools/test_check_module_boundaries.py. Run:

    python3 tools/test_contracts_shared.py     # stdlib runner, exit 0 = pass
    pytest tools/test_contracts_shared.py        # if pytest is installed
"""
import dataclasses
import importlib.util
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # so `import contracts` resolves the package root

SPEC = importlib.util.spec_from_file_location(
    "contracts._shared", ROOT / "contracts" / "_shared.py"
)
shared = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = shared  # required so @dataclass can resolve __module__
SPEC.loader.exec_module(shared)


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


# ─────────────────────────── Id ──────────────────────────────────────────
def test_id_valid_construction():
    i = shared.Id("gol_abc123")
    assert i == "gol_abc123"
    assert isinstance(i, str)


def test_id_rejects_empty_string():
    _raises(ValueError, lambda: shared.Id(""))


def test_id_rejects_missing_prefix():
    _raises(ValueError, lambda: shared.Id("nounderscore"))


def test_id_rejects_too_long():
    _raises(ValueError, lambda: shared.Id("p_" + "x" * 128))


def test_id_rejects_non_url_safe_chars():
    _raises(ValueError, lambda: shared.Id("gol_has space"))


def test_id_equality_and_hash():
    assert shared.Id("gol_x") == shared.Id("gol_x")
    assert hash(shared.Id("gol_x")) == hash("gol_x")


def test_tenant_id_is_id_alias():
    assert shared.TenantId is shared.Id
    t = shared.TenantId("ten_abc")
    assert isinstance(t, shared.Id)


# ─────────────────────────── TraceId ─────────────────────────────────────
def test_trace_id_valid_traceparent():
    t = shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")
    assert t == "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


def test_trace_id_rejects_malformed():
    _raises(ValueError, lambda: shared.TraceId("not-a-traceparent"))


def test_trace_id_rejects_all_zero_trace_id():
    _raises(
        ValueError,
        lambda: shared.TraceId("00-00000000000000000000000000000000-00f067aa0ba902b7-01"),
    )


def test_trace_id_rejects_all_zero_parent_id():
    _raises(
        ValueError,
        lambda: shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-0000000000000000-01"),
    )


def test_trace_id_case_normalized_lowercase():
    t = shared.TraceId("00-4BF92F3577B34DA6A3CE929D0E0E4736-00F067AA0BA902B7-01")
    assert t == "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


# ─────────────────────────── DurationMs / Micros ─────────────────────────
def test_duration_ms_accepts_non_negative():
    assert shared.duration_ms(0) == 0
    assert shared.duration_ms(60000) == 60000


def test_duration_ms_rejects_negative():
    _raises(ValueError, lambda: shared.duration_ms(-1))


def test_duration_ms_rejects_non_int():
    _raises(ValueError, lambda: shared.duration_ms(1.5))


def test_micros_accepts_int_including_negative_and_zero():
    assert shared.micros(1_000_000) == 1_000_000
    assert shared.micros(0) == 0
    assert shared.micros(-5) == -5


def test_micros_rejects_float():
    _raises(ValueError, lambda: shared.micros(1.5))


# ─────────────────────────── Timestamp helpers ───────────────────────────
def test_parse_timestamp_returns_aware_utc_datetime():
    dt = shared.parse_timestamp("2026-07-17T22:19:18.466Z")
    assert dt.tzinfo is not None
    assert dt.utcoffset() == timedelta(0)
    assert dt.year == 2026 and dt.microsecond == 466000


def test_parse_timestamp_rejects_malformed():
    _raises(ValueError, lambda: shared.parse_timestamp("not-a-timestamp"))


def test_parse_timestamp_rejects_missing_timezone():
    _raises(ValueError, lambda: shared.parse_timestamp("2026-07-17T22:19:18.466"))


def test_format_timestamp_round_trip_millisecond_precision():
    dt = _utc(2026, 7, 17, 22, 19, 18, 466000)
    wire = shared.format_timestamp(dt)
    assert wire == "2026-07-17T22:19:18.466Z"
    round_tripped = shared.parse_timestamp(wire)
    assert round_tripped == dt


def test_format_timestamp_rejects_naive_datetime():
    _raises(ValueError, lambda: shared.format_timestamp(datetime(2026, 7, 17)))


def test_format_timestamp_converts_non_utc_to_utc():
    tz = timezone(timedelta(hours=5))
    dt = datetime(2026, 7, 17, 3, 0, 0, tzinfo=tz)
    wire = shared.format_timestamp(dt)
    assert wire.endswith("Z")
    assert wire.startswith("2026-07-16T22:00:00")


# ─────────────────────────── TokenUsage / Cost ───────────────────────────
def test_token_usage_required_fields():
    u = shared.TokenUsage(input=10, output=20)
    assert u.input == 10 and u.output == 20 and u.cachedInput is None


def test_token_usage_optional_default_omitted_from_wire():
    u = shared.TokenUsage(input=1, output=2)
    assert "cachedInput" not in u.to_wire()


def test_token_usage_wire_round_trip():
    u = shared.TokenUsage(input=1, output=2, cachedInput=3)
    assert shared.TokenUsage.from_wire(u.to_wire()) == u


def test_token_usage_from_wire_tolerates_unknown_fields():
    d = {"input": 1, "output": 2, "totallyUnknownField": "x"}
    u = shared.TokenUsage.from_wire(d)
    assert u.input == 1 and u.output == 2


def test_token_usage_is_immutable():
    u = shared.TokenUsage(input=1, output=2)
    _raises(dataclasses.FrozenInstanceError, lambda: setattr(u, "input", 99))


def test_token_usage_equality_by_value():
    assert shared.TokenUsage(input=1, output=2) == shared.TokenUsage(input=1, output=2)
    assert shared.TokenUsage(input=1, output=2) != shared.TokenUsage(input=1, output=3)


def test_cost_required_and_default_currency():
    c = shared.Cost(amount=1_000_000, estimated=True)
    assert c.currency == "USD"
    assert c.usage is None


def test_cost_exact_field_names_on_wire():
    c = shared.Cost(amount=500, estimated=False, usage=shared.TokenUsage(input=1, output=1))
    wire = c.to_wire()
    assert set(wire.keys()) == {"amount", "currency", "estimated", "usage"}


def test_cost_nested_token_usage_round_trip():
    c = shared.Cost(amount=500, estimated=False, usage=shared.TokenUsage(input=1, output=1))
    assert shared.Cost.from_wire(c.to_wire()) == c


def test_cost_is_immutable():
    c = shared.Cost(amount=1, estimated=True)
    _raises(dataclasses.FrozenInstanceError, lambda: setattr(c, "amount", 2))


# ─────────────────────────── Principal ───────────────────────────────────
def test_principal_construction_and_wire():
    p = shared.Principal(kind=shared.PrincipalKind.User, id=shared.Id("usr_1"))
    assert p.to_wire() == {"kind": "User", "id": "usr_1"}


def test_principal_on_behalf_of_optional_omitted_when_none():
    p = shared.Principal(kind=shared.PrincipalKind.Agent, id=shared.Id("agt_1"))
    assert "onBehalfOf" not in p.to_wire()


def test_principal_on_behalf_of_present_when_set():
    p = shared.Principal(
        kind=shared.PrincipalKind.Service, id=shared.Id("svc_1"), onBehalfOf=shared.Id("usr_2")
    )
    assert p.to_wire()["onBehalfOf"] == "usr_2"


def test_principal_wire_round_trip():
    p = shared.Principal(
        kind=shared.PrincipalKind.Service, id=shared.Id("svc_1"), onBehalfOf=shared.Id("usr_2")
    )
    assert shared.Principal.from_wire(p.to_wire()) == p


def test_principal_kind_enum_stable_string_values():
    assert shared.PrincipalKind.User.value == "User"
    assert shared.PrincipalKind.Agent.value == "Agent"
    assert shared.PrincipalKind.Service.value == "Service"


def test_principal_from_wire_rejects_invalid_kind():
    _raises(ValueError, lambda: shared.Principal.from_wire({"kind": "Bogus", "id": "usr_1"}))


# ─────────────────────────── BudgetHandle / Capability (stub types) ──────
def test_budget_handle_is_opaque_zero_field_type():
    b = shared.BudgetHandle()
    assert dataclasses.fields(b) == () if dataclasses.is_dataclass(b) else True
    assert not vars(b) if hasattr(b, "__dict__") else True


def test_capability_is_opaque_zero_field_type():
    c = shared.Capability()
    assert not vars(c) if hasattr(c, "__dict__") else True


def test_budget_handle_and_capability_are_distinct_nominal_types():
    assert shared.BudgetHandle is not shared.Capability
    assert not isinstance(shared.BudgetHandle(), shared.Capability)


# ─────────────────────────── CancelToken (behavioural interface) ─────────
def test_cancel_token_cannot_be_instantiated_directly():
    _raises(TypeError, lambda: shared.CancelToken())


def test_cancel_token_concrete_subclass_satisfies_interface():
    class _FixedCancelToken(shared.CancelToken):
        def isCancelled(self) -> bool:
            return True

        def reason(self):
            return shared.CancelReason.UserAbort

        def onCancel(self, handler) -> None:
            handler()

    tok = _FixedCancelToken()
    assert tok.isCancelled() is True
    assert tok.reason() is shared.CancelReason.UserAbort


def test_cancel_reason_enum_stable_values():
    assert shared.CancelReason.UserAbort.value == "UserAbort"
    assert shared.CancelReason.DeadlineExceeded.value == "DeadlineExceeded"
    assert shared.CancelReason.BudgetExceeded.value == "BudgetExceeded"
    assert shared.CancelReason.ParentCancelled.value == "ParentCancelled"
    assert shared.CancelReason.PolicyStop.value == "PolicyStop"


# ─────────────────────────── RequestContext ──────────────────────────────
class _AlwaysLiveCancelToken(shared.CancelToken):
    def isCancelled(self) -> bool:
        return False

    def reason(self):
        return None

    def onCancel(self, handler) -> None:
        pass


def _make_ctx(**overrides):
    defaults = dict(
        tenantId=shared.TenantId("ten_1"),
        principal=shared.Principal(kind=shared.PrincipalKind.User, id=shared.Id("usr_1")),
        traceId=shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
        deadline=_utc(2026, 7, 17, 23, 0, 0),
        cancel=_AlwaysLiveCancelToken(),
        budget=shared.BudgetHandle(),
        capabilities=(),
        attributes={},
    )
    defaults.update(overrides)
    return shared.RequestContext(**defaults)


def test_request_context_construction_required_fields():
    ctx = _make_ctx()
    assert ctx.goalId is None and ctx.stepId is None


def test_request_context_optional_goal_and_step_ids():
    ctx = _make_ctx(goalId=shared.Id("gol_1"), stepId=shared.Id("stp_1"))
    assert ctx.goalId == "gol_1" and ctx.stepId == "stp_1"


def test_request_context_rejects_naive_deadline():
    _raises(ValueError, lambda: _make_ctx(deadline=datetime(2026, 7, 17)))


def test_request_context_rejects_non_capability_in_capabilities():
    _raises(ValueError, lambda: _make_ctx(capabilities=("not-a-capability",)))


def test_request_context_accepts_capability_tuple():
    ctx = _make_ctx(capabilities=(shared.Capability(), shared.Capability()))
    assert len(ctx.capabilities) == 2


def test_request_context_is_immutable():
    ctx = _make_ctx()
    _raises(dataclasses.FrozenInstanceError, lambda: setattr(ctx, "tenantId", "ten_2"))


def test_request_context_exact_wire_field_names():
    ctx = _make_ctx(goalId=shared.Id("gol_1"))
    wire = ctx.to_wire()
    assert set(wire.keys()) == {
        "tenantId",
        "principal",
        "traceId",
        "deadline",
        "attributes",
        "goalId",
    }


def test_request_context_step_id_omitted_when_none():
    ctx = _make_ctx()
    assert "stepId" not in ctx.to_wire()
    assert "goalId" not in ctx.to_wire()


# ─────────────────────────── StreamEvent variants ────────────────────────
def test_item_holds_typed_value_and_kind_discriminator():
    it = shared.Item(value=42)
    assert it.value == 42 and it.kind == "Item"


def test_item_kind_is_not_settable_via_init():
    _raises(TypeError, lambda: shared.Item(value=1, kind="Bogus"))


def test_heartbeat_requires_aware_timestamp():
    hb = shared.Heartbeat(at=_utc(2026, 1, 1))
    assert hb.kind == "Heartbeat"
    _raises(ValueError, lambda: shared.Heartbeat(at=datetime(2026, 1, 1)))


def test_done_optional_usage_and_cost_default_none():
    d = shared.Done(at=_utc(2026, 1, 1))
    assert d.usage is None and d.cost is None and d.kind == "Done"


def test_done_carries_usage_and_cost_when_present():
    u = shared.TokenUsage(input=1, output=2)
    c = shared.Cost(amount=1, estimated=True)
    d = shared.Done(at=_utc(2026, 1, 1), usage=u, cost=c)
    assert d.usage == u and d.cost == c


def test_error_event_wraps_error_info():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.INTERNAL,
        category=shared.ErrorCategory.Internal,
        retryable=True,
        message="boom",
        traceId=shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
    )
    ev = shared.Error(error=info)
    assert ev.kind == "Error" and ev.error is info


def test_stream_event_variants_are_distinct_types():
    assert shared.Item is not shared.Heartbeat
    assert shared.Heartbeat is not shared.Done
    assert shared.Done is not shared.Error


# ─────────────────────────── ErrorCode / ErrorCategory ───────────────────
_EXPECTED_ERROR_CODES = {
    "INVALID_ARGUMENT", "SCHEMA_VALIDATION_FAILED", "NOT_FOUND", "ALREADY_EXISTS",
    "FAILED_PRECONDITION", "UNAUTHENTICATED", "PERMISSION_DENIED", "CAPABILITY_MISSING",
    "POLICY_VIOLATION", "BUDGET_EXCEEDED", "QUOTA_EXCEEDED", "RATE_LIMITED",
    "RESOURCE_EXHAUSTED", "PROVIDER_ERROR", "PROVIDER_UNAVAILABLE", "BAD_PROVIDER_OUTPUT",
    "DEADLINE_EXCEEDED", "CANCELLED", "INTERNAL",
}

_EXPECTED_DEFAULT_RETRYABLE = {"RATE_LIMITED", "PROVIDER_UNAVAILABLE", "RESOURCE_EXHAUSTED", "INTERNAL"}


def test_error_code_set_is_complete():
    actual = {c.value for c in shared.ErrorCode}
    assert actual == _EXPECTED_ERROR_CODES, actual


def test_error_code_default_retryable_matches_spec_exactly():
    for code in shared.ErrorCode:
        expected = code.value in _EXPECTED_DEFAULT_RETRYABLE
        assert shared.default_retryable(code) == expected, code


def test_error_category_set_is_complete():
    actual = {c.value for c in shared.ErrorCategory}
    assert actual == {
        "Client", "Auth", "Policy", "Resource", "Provider", "Timeout", "Cancelled", "Internal",
    }


def test_parse_error_code_recognizes_known_values():
    assert shared.parse_error_code("NOT_FOUND") is shared.ErrorCode.NOT_FOUND


def test_parse_error_code_falls_back_to_internal_for_unknown():
    assert shared.parse_error_code("SOME_FUTURE_CODE_NOT_YET_DEFINED") is shared.ErrorCode.INTERNAL


# ─────────── malformed non-string ErrorCode rejection (review MINOR-2: the
# README claimed malformed non-string codes raised ValueError, but
# parse_error_code silently mapped them to INTERNAL instead) ──────────────
def test_parse_error_code_every_known_value_parses_unchanged():
    for code in shared.ErrorCode:
        assert shared.parse_error_code(code.value) is code


def test_parse_error_code_rejects_int():
    _raises(ValueError, lambda: shared.parse_error_code(123))


def test_parse_error_code_rejects_bool():
    _raises(ValueError, lambda: shared.parse_error_code(True))


def test_parse_error_code_rejects_none():
    _raises(ValueError, lambda: shared.parse_error_code(None))


def test_parse_error_code_rejects_list():
    _raises(ValueError, lambda: shared.parse_error_code([1]))


def test_parse_error_code_rejects_dict():
    _raises(ValueError, lambda: shared.parse_error_code({"code": "INTERNAL"}))


def test_error_info_from_wire_rejects_each_malformed_non_string_code():
    for bad in (123, True, None, [1], {"code": "INTERNAL"}):
        d = {"code": bad, "category": "Internal", "retryable": True, "message": "x",
             "traceId": _TID}
        _raises(ValueError, lambda d=d: shared.ErrorInfo.from_wire(d))


def test_nested_error_info_cause_rejects_malformed_non_string_code():
    d = {
        "code": "INTERNAL", "category": "Internal", "retryable": True,
        "message": "wrapper", "traceId": _TID,
        "cause": {"code": 123, "category": "Internal", "retryable": False,
                   "message": "upstream", "traceId": _TID},
    }
    _raises(ValueError, lambda: shared.ErrorInfo.from_wire(d))


def test_unknown_string_code_tolerated_together_with_unknown_fields():
    d = {"code": "SOME_FUTURE_CODE", "category": "Internal", "retryable": True,
         "message": "x", "traceId": _TID, "notPartOfContractYet": {"nested": "junk"}}
    info = shared.ErrorInfo.from_wire(d)
    assert info.code is shared.ErrorCode.INTERNAL
    assert info.message == "x"


def test_malformed_code_rejection_does_not_mutate_source_mapping():
    src = {"code": 123, "category": "Internal", "retryable": True, "message": "x",
           "traceId": _TID}
    before = dict(src)
    _raises(ValueError, lambda: shared.ErrorInfo.from_wire(src))
    assert src == before


def test_error_category_behaviour_unaffected_by_error_code_fix():
    d = {"code": "INTERNAL", "category": "SOME_FUTURE_CATEGORY", "retryable": True,
         "message": "x", "traceId": _TID}
    assert shared.ErrorInfo.from_wire(d).category is shared.ErrorCategory.Internal


def test_parse_error_code_remains_publicly_importable():
    import contracts
    assert "parse_error_code" in contracts.__all__
    assert contracts.parse_error_code("NOT_FOUND") is contracts.ErrorCode.NOT_FOUND


def test_known_error_info_serialization_round_trip_unchanged_by_fix():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.RATE_LIMITED,
        category=shared.ErrorCategory.Resource,
        retryable=True,
        message="slow down",
        traceId=shared.TraceId(_TID),
        retryAfter=1000,
    )
    assert shared.ErrorInfo.from_wire(info.to_wire()) == info


def test_malformed_error_code_rejection_is_mutation_sensitive():
    """Fails if the non-string guard in parse_error_code is removed."""
    try:
        shared.parse_error_code(123)
    except ValueError:
        return
    raise AssertionError(
        "parse_error_code(123) did not raise — the malformed-code guard "
        "appears to have been removed"
    )


def test_error_info_required_and_optional_fields():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.NOT_FOUND,
        category=shared.ErrorCategory.Client,
        retryable=False,
        message="missing",
        traceId=shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
    )
    assert info.retryAfter is None and info.details is None and info.cause is None


def test_error_info_wire_round_trip_with_nested_cause():
    cause = shared.ErrorInfo(
        code=shared.ErrorCode.PROVIDER_ERROR,
        category=shared.ErrorCategory.Provider,
        retryable=False,
        message="upstream failed",
        traceId=shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
    )
    info = shared.ErrorInfo(
        code=shared.ErrorCode.INTERNAL,
        category=shared.ErrorCategory.Internal,
        retryable=True,
        message="wrapped",
        traceId=shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
        retryAfter=1500,
        details={"k": "v"},
        cause=cause,
    )
    round_tripped = shared.ErrorInfo.from_wire(info.to_wire())
    assert round_tripped == info


def test_error_info_from_wire_unknown_code_falls_back_and_tolerates_unknown_fields():
    d = {
        "code": "NOT_A_REAL_CODE",
        "category": "Internal",
        "retryable": True,
        "message": "x",
        "traceId": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
        "somethingFromTheFuture": 123,
    }
    info = shared.ErrorInfo.from_wire(d)
    assert info.code is shared.ErrorCode.INTERNAL


def test_error_info_is_immutable():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.INTERNAL,
        category=shared.ErrorCategory.Internal,
        retryable=True,
        message="x",
        traceId=shared.TraceId("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"),
    )
    _raises(dataclasses.FrozenInstanceError, lambda: setattr(info, "message", "y"))


# ─────────── unknown ErrorCategory tolerance (ADR-0024 ignore-unknown rule,
# review MAJOR-1: was previously an uncaught ValueError, inconsistent with
# the existing tolerant ErrorCode parsing) ────────────────────────────────
_TID = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


def test_known_error_categories_round_trip_unchanged():
    for category in shared.ErrorCategory:
        info = shared.ErrorInfo(
            code=shared.ErrorCode.INTERNAL,
            category=category,
            retryable=True,
            message="x",
            traceId=shared.TraceId(_TID),
        )
        round_tripped = shared.ErrorInfo.from_wire(info.to_wire())
        assert round_tripped.category is category
        assert info.to_wire()["category"] == category.value


def test_unknown_error_category_falls_back_to_internal():
    d = {
        "code": "INTERNAL",
        "category": "SOME_FUTURE_CATEGORY_NOT_YET_DEFINED",
        "retryable": True,
        "message": "x",
        "traceId": _TID,
    }
    info = shared.ErrorInfo.from_wire(d)
    assert info.category is shared.ErrorCategory.Internal


def test_unknown_error_category_tolerated_in_nested_cause():
    d = {
        "code": "INTERNAL",
        "category": "Internal",
        "retryable": True,
        "message": "wrapper",
        "traceId": _TID,
        "cause": {
            "code": "PROVIDER_ERROR",
            "category": "SOME_FUTURE_CATEGORY",
            "retryable": False,
            "message": "upstream",
            "traceId": _TID,
        },
    }
    info = shared.ErrorInfo.from_wire(d)
    assert info.cause.category is shared.ErrorCategory.Internal
    assert info.cause.code is shared.ErrorCode.PROVIDER_ERROR


def test_unknown_error_category_alongside_unknown_fields_both_tolerated():
    d = {
        "code": "INTERNAL",
        "category": "SOME_FUTURE_CATEGORY",
        "retryable": True,
        "message": "x",
        "traceId": _TID,
        "notPartOfTheContractYet": {"nested": "junk"},
    }
    info = shared.ErrorInfo.from_wire(d)
    assert info.category is shared.ErrorCategory.Internal
    assert info.message == "x"


def test_known_error_code_and_category_behaviour_unchanged_by_category_fallback():
    d = {
        "code": "NOT_FOUND",
        "category": "Client",
        "retryable": False,
        "message": "missing",
        "traceId": _TID,
    }
    info = shared.ErrorInfo.from_wire(d)
    assert info.code is shared.ErrorCode.NOT_FOUND
    assert info.category is shared.ErrorCategory.Client


def test_error_category_non_string_wire_value_fails_deterministically():
    """A malformed (non-string) category is a corrupt field, not a
    forward-compatible unknown value, and must not be silently swallowed
    into the Internal fallback."""
    d = {"code": "INTERNAL", "category": 123, "retryable": True, "message": "x", "traceId": _TID}
    _raises(ValueError, lambda: shared.ErrorInfo.from_wire(d))


def test_unknown_error_category_tolerance_is_mutation_sensitive():
    """Fails if the tolerant category parser is removed / replaced with a
    direct ErrorCategory(...) call."""
    d = {"code": "INTERNAL", "category": "NOT_A_REAL_CATEGORY", "retryable": True,
         "message": "x", "traceId": _TID}
    try:
        info = shared.ErrorInfo.from_wire(d)
    except ValueError:
        raise AssertionError(
            "ErrorInfo.from_wire raised on an unknown ErrorCategory — "
            "the ADR-0024 ignore-unknown fallback appears to have been removed"
        )
    assert info.category is shared.ErrorCategory.Internal


# ─────────────────────────── scalar invariant enforcement (review MINOR-1:
# Cost.amount / ErrorInfo.retryAfter / TokenUsage fields previously accepted
# float, bool, and (for retryAfter) negative values) ───────────────────────
def test_cost_amount_accepts_valid_int():
    assert shared.Cost(amount=1_000_000, estimated=True).amount == 1_000_000
    assert shared.Cost(amount=0, estimated=True).amount == 0


def test_cost_amount_rejects_float():
    _raises(ValueError, lambda: shared.Cost(amount=1.5, estimated=False))


def test_cost_amount_rejects_bool():
    _raises(ValueError, lambda: shared.Cost(amount=True, estimated=False))


def test_cost_amount_negative_is_accepted_no_spec_sign_constraint():
    """§12.1 states Micros 'avoids float' but does not state 'non-negative'
    (unlike DurationMs) — sign is intentionally unconstrained."""
    assert shared.Cost(amount=-5, estimated=True).amount == -5


def test_cost_from_wire_enforces_same_invariants_as_direct_construction():
    _raises(ValueError, lambda: shared.Cost.from_wire({"amount": 1.5, "estimated": True}))


def test_cost_to_wire_never_emits_float_for_amount():
    c = shared.Cost(amount=42, estimated=True)
    assert isinstance(c.to_wire()["amount"], int)
    assert not isinstance(c.to_wire()["amount"], bool)


# ─────────────────────────── EP-02.3 review follow-up (MAJ-02): Cost.estimated
# / Cost.currency / Cost.usage previously bypassed __post_init__ entirely —
# ToolSpec.cost / ToolResult.cost embed Cost, so a malformed nested Cost was
# a silent bypass of those EP-02.3 boundaries too ─────────────────────────
def test_cost_estimated_rejects_non_bool():
    _raises(ValueError, lambda: shared.Cost(amount=1, estimated="yes"))
    _raises(ValueError, lambda: shared.Cost(amount=1, estimated=1))


def test_cost_currency_rejects_non_str():
    _raises(ValueError, lambda: shared.Cost(amount=1, estimated=True, currency=123))


def test_cost_usage_rejects_non_token_usage():
    _raises(ValueError, lambda: shared.Cost(amount=1, estimated=True, usage="not-usage"))


def test_cost_usage_accepts_none_and_valid_token_usage():
    assert shared.Cost(amount=1, estimated=True, usage=None).usage is None
    usage = shared.TokenUsage(input=1, output=2)
    assert shared.Cost(amount=1, estimated=True, usage=usage).usage is usage


def test_error_info_retry_after_accepts_valid_non_negative_int():
    info = shared.ErrorInfo(
        code=shared.ErrorCode.RATE_LIMITED, category=shared.ErrorCategory.Resource,
        retryable=True, message="x", traceId=shared.TraceId(_TID), retryAfter=0,
    )
    assert info.retryAfter == 0


def test_error_info_retry_after_rejects_negative():
    _raises(
        ValueError,
        lambda: shared.ErrorInfo(
            code=shared.ErrorCode.INTERNAL, category=shared.ErrorCategory.Internal,
            retryable=True, message="x", traceId=shared.TraceId(_TID), retryAfter=-500,
        ),
    )


def test_error_info_retry_after_rejects_float():
    _raises(
        ValueError,
        lambda: shared.ErrorInfo(
            code=shared.ErrorCode.INTERNAL, category=shared.ErrorCategory.Internal,
            retryable=True, message="x", traceId=shared.TraceId(_TID), retryAfter=12.5,
        ),
    )


def test_error_info_retry_after_rejects_bool():
    _raises(
        ValueError,
        lambda: shared.ErrorInfo(
            code=shared.ErrorCode.INTERNAL, category=shared.ErrorCategory.Internal,
            retryable=True, message="x", traceId=shared.TraceId(_TID), retryAfter=True,
        ),
    )


def test_error_info_from_wire_enforces_retry_after_invariant():
    d = {"code": "INTERNAL", "category": "Internal", "retryable": True, "message": "x",
         "traceId": _TID, "retryAfter": -1}
    _raises(ValueError, lambda: shared.ErrorInfo.from_wire(d))


def test_nested_error_info_cause_enforces_retry_after_invariant():
    d = {"code": "INTERNAL", "category": "Internal", "retryable": True, "message": "wrapper",
         "traceId": _TID,
         "cause": {"code": "PROVIDER_ERROR", "category": "Provider", "retryable": False,
                    "message": "upstream", "traceId": _TID, "retryAfter": -10}}
    _raises(ValueError, lambda: shared.ErrorInfo.from_wire(d))


def test_token_usage_accepts_valid_int_counts():
    u = shared.TokenUsage(input=10, output=20, cachedInput=5)
    assert (u.input, u.output, u.cachedInput) == (10, 20, 5)


def test_token_usage_negative_counts_accepted_no_spec_sign_constraint():
    """§12.1 types these int32 without a stated non-negative constraint
    (unlike DurationMs) — sign is intentionally unconstrained."""
    u = shared.TokenUsage(input=-3, output=-9)
    assert (u.input, u.output) == (-3, -9)


def test_token_usage_rejects_float_input():
    _raises(ValueError, lambda: shared.TokenUsage(input=1.5, output=2))


def test_token_usage_rejects_float_output():
    _raises(ValueError, lambda: shared.TokenUsage(input=1, output=2.5))


def test_token_usage_rejects_float_cached_input():
    _raises(ValueError, lambda: shared.TokenUsage(input=1, output=2, cachedInput=3.5))


def test_token_usage_rejects_bool_input():
    _raises(ValueError, lambda: shared.TokenUsage(input=True, output=2))


def test_token_usage_rejects_bool_output():
    _raises(ValueError, lambda: shared.TokenUsage(input=1, output=False))


def test_token_usage_from_wire_enforces_same_invariants_as_direct_construction():
    _raises(ValueError, lambda: shared.TokenUsage.from_wire({"input": 1.5, "output": 2}))


def test_token_usage_to_wire_never_emits_float_or_bool_for_counts():
    u = shared.TokenUsage(input=1, output=2, cachedInput=3)
    wire = u.to_wire()
    for key in ("input", "output", "cachedInput"):
        assert isinstance(wire[key], int) and not isinstance(wire[key], bool)


def test_scalar_invariant_enforcement_is_mutation_sensitive():
    """Fails if Cost/TokenUsage/ErrorInfo stop validating their scalar
    fields (i.e. if __post_init__ enforcement is removed)."""
    for label, fn in [
        ("Cost float amount", lambda: shared.Cost(amount=1.1, estimated=True)),
        ("TokenUsage float input", lambda: shared.TokenUsage(input=1.1, output=2)),
        ("ErrorInfo negative retryAfter", lambda: shared.ErrorInfo(
            code=shared.ErrorCode.INTERNAL, category=shared.ErrorCategory.Internal,
            retryable=True, message="x", traceId=shared.TraceId(_TID), retryAfter=-1)),
    ]:
        try:
            fn()
        except ValueError:
            continue
        raise AssertionError(f"{label}: expected ValueError, scalar validation appears removed")


# ─────────────────────────── Json / Micros / DurationMs type aliases ─────
def test_json_alias_accepts_arbitrary_json_values():
    values = [None, True, 1, 1.5, "s", [1, 2], {"a": 1}]
    for v in values:
        holder: shared.Json = v  # no runtime constraint; alias is typing-only
        assert holder == v


# ─────────────────────────── public root import (package-level) ──────────
def test_public_root_import_exposes_all_documented_types():
    import contracts

    for name in [
        "Id", "TenantId", "TraceId", "Json", "DurationMs", "Micros", "TokenUsage", "Cost",
        "Principal", "PrincipalKind", "RequestContext", "BudgetHandle", "Capability",
        "CancelToken", "CancelReason", "Item", "Heartbeat", "Done", "Error", "StreamEvent",
        "ErrorInfo", "ErrorCategory", "ErrorCode", "default_retryable", "parse_error_code",
        "parse_timestamp", "format_timestamp", "duration_ms", "micros",
    ]:
        assert hasattr(contracts, name), f"contracts.{name} missing from public root"
        assert name in contracts.__all__, f"{name} not declared in contracts.__all__"


def test_contracts_shared_is_not_exposed_as_public_symbol_name():
    import contracts

    assert "_shared" not in contracts.__all__


# ─────────────────────────── no import-time side effects ─────────────────
def test_contracts_import_has_no_side_effects():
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


# ─────────────────────────── no cross-product-module imports ─────────────
def test_shared_module_imports_only_stdlib():
    import ast

    tree = ast.parse((ROOT / "contracts" / "_shared.py").read_text())
    stdlib_roots = {
        "__future__", "re", "abc", "dataclasses", "datetime", "enum", "typing",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                assert root in stdlib_roots, f"non-stdlib import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                assert root in stdlib_roots, f"non-stdlib import: {node.module}"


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

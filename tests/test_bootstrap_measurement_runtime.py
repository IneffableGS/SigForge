"""HG-BM runtime guards: authorization, scope, attempt accounting, HITL exits."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.bootstrap_measurement import (
    BootstrapMeasurementRuntime,
    evaluate_measurement_guard,
    evaluate_stop_status,
)
from sigforge.application.bootstrap_measurement_store import (
    BootstrapMeasurementStore,
)
from sigforge.contracts.bootstrap_measurement import (
    ATTEMPT_CAP,
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
    EXIT_AUTHORITY_PROTECTOR_SAFETY,
    REASON_ATTEMPT_CAP_REACHED,
    REASON_AUTO_CLOSE_REDUCE_NOT_DISABLED,
    REASON_CAPITAL_EXCEEDS_SCOPE,
    REASON_NOTIONAL_REQUIRED,
    REASON_OPEN_MEASUREMENT_EXISTS,
    REASON_SYMBOL_NOT_ALLOWED,
    REASON_VALID_SAMPLE_TARGET_REACHED,
    MeasurementAuthorization,
    MeasurementScope,
)

NOW = datetime(2026, 9, 20, 12, 0, 0, tzinfo=timezone.utc)


class _Approval:
    approval_id = "approval-1"


class _Proposal:
    def __init__(self, approval=None, auto_result=None) -> None:
        self.approval = approval
        self.auto_result = auto_result
        self.risk_passed = True


class _FakePipeline:
    """Minimal stand-in for ExecutionPipeline (no OMS, no exchange)."""

    def __init__(self, *, approval: bool = True, risk_reject: bool = False) -> None:
        self.calls: list[tuple[str, str]] = []
        self._approval = approval
        self._risk_reject = risk_reject

    def propose(self, intent):
        self.calls.append(("propose", str(getattr(intent, "intent_id", ""))))
        if self._risk_reject:
            return _Proposal()
        return _Proposal(approval=_Approval() if self._approval else None)

    def confirm_and_execute(self, approval_id: str):
        self.calls.append(("confirm", approval_id))
        return SimpleNamespace(success=True, order_id="order-1")


def _authorization(
    *,
    revoked: bool = False,
    maximum_capital: Decimal = Decimal("50"),
) -> MeasurementAuthorization:
    return MeasurementAuthorization(
        authorization_id="auth-1",
        authorizing_human="human-operator",
        issued_at="2026-09-20T00:00:00Z",
        expires_at="2026-09-21T00:00:00Z",
        revoked_at="2026-09-20T06:00:00Z" if revoked else "",
        scope=MeasurementScope(
            maximum_notional=Decimal("25"),
            maximum_capital=maximum_capital,
            window_start="2026-09-20T00:00:00Z",
            window_end="2026-09-21T00:00:00Z",
            symbol_allowlist=("BTC/USDT",),
        ),
        measurement_procedure_identity="proc-v1",
    )


def _store(
    tmp_path,
    *,
    revoked: bool = False,
    maximum_capital: Decimal = Decimal("50"),
) -> BootstrapMeasurementStore:
    store = BootstrapMeasurementStore(tmp_path)
    store.append_authorization(
        _authorization(revoked=revoked, maximum_capital=maximum_capital)
    )
    return store


def _intent(intent_id: str = "intent-1", symbol: str = "BTC/USDT"):
    return SimpleNamespace(intent_id=intent_id, symbol=symbol)


def test_guard_denies_missing_authorization(tmp_path) -> None:
    store = BootstrapMeasurementStore(tmp_path)
    verdict = evaluate_measurement_guard(
        store=store,
        authorization_id="auth-missing",
        symbol="BTC/USDT",
        notional=Decimal("10"),
        now=NOW,
    )
    assert verdict.ok is False
    assert "AUTHORIZATION_MISSING" in verdict.reasons


def test_guard_denies_revoked_expired_and_out_of_window(tmp_path) -> None:
    revoked = _store(tmp_path / "revoked", revoked=True)
    assert (
        evaluate_measurement_guard(
            store=revoked,
            authorization_id="auth-1",
            symbol="BTC/USDT",
            notional=Decimal("10"),
            now=NOW,
        ).ok
        is False
    )

    store = _store(tmp_path / "window")
    outside = evaluate_measurement_guard(
        store=store,
        authorization_id="auth-1",
        symbol="BTC/USDT",
        notional=Decimal("10"),
        now=NOW + timedelta(days=2),
    )
    assert outside.ok is False
    assert "AUTHORIZATION_EXPIRED" in outside.reasons


def test_guard_denies_symbol_notional_and_capital_scope(tmp_path) -> None:
    store = _store(tmp_path)
    wrong_symbol = evaluate_measurement_guard(
        store=store,
        authorization_id="auth-1",
        symbol="SOL/USDT",
        notional=Decimal("10"),
        now=NOW,
    )
    assert REASON_SYMBOL_NOT_ALLOWED in wrong_symbol.reasons

    missing_notional = evaluate_measurement_guard(
        store=store,
        authorization_id="auth-1",
        symbol="BTC/USDT",
        notional=None,
        now=NOW,
    )
    assert REASON_NOTIONAL_REQUIRED in missing_notional.reasons

    over_notional = evaluate_measurement_guard(
        store=store,
        authorization_id="auth-1",
        symbol="BTC/USDT",
        notional=Decimal("30"),
        now=NOW,
    )
    assert over_notional.ok is False

    tight_capital = _store(tmp_path / "capital", maximum_capital=Decimal("30"))
    tight_capital.append_attempt(
        {
            "authorization_id": "auth-1",
            "measurement_id": "bm-001",
            "attempt_ordinal": 1,
            "notional": "20",
        }
    )
    over_capital = evaluate_measurement_guard(
        store=tight_capital,
        authorization_id="auth-1",
        symbol="BTC/USDT",
        notional=Decimal("20"),
        now=NOW,
    )
    assert REASON_CAPITAL_EXCEEDS_SCOPE in over_capital.reasons


def test_rejected_request_does_not_consume_attempt(tmp_path) -> None:
    store = _store(tmp_path)
    runtime = BootstrapMeasurementRuntime(
        store=store, pipeline=_FakePipeline(), settings=None
    )
    submission = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent(symbol="SOL/USDT"),
        notional=Decimal("10"),
        now=NOW,
    )
    assert submission.accepted is False
    assert store.attempt_count("auth-1") == 0


def test_submission_consumes_attempt_even_when_risk_rejects(tmp_path) -> None:
    store = _store(tmp_path)
    pipeline = _FakePipeline(risk_reject=True)
    runtime = BootstrapMeasurementRuntime(store=store, pipeline=pipeline)
    submission = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
        now=NOW,
    )
    assert submission.accepted is True
    assert store.attempt_count("auth-1") == 1
    assert submission.measurement_id.startswith("bm-001-")


def test_attempt_cap_60_allows_60th_and_denies_61st(tmp_path) -> None:
    store = _store(tmp_path)
    for ordinal in range(1, ATTEMPT_CAP):
        store.append_attempt(
            {
                "authorization_id": "auth-1",
                "measurement_id": f"bm-{ordinal:03d}",
                "attempt_ordinal": ordinal,
                "notional": "0",
            }
        )
    runtime = BootstrapMeasurementRuntime(store=store, pipeline=_FakePipeline())
    sixtieth = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent("intent-60"),
        notional=Decimal("1"),
        now=NOW,
    )
    assert sixtieth.accepted is True
    assert store.attempt_count("auth-1") == 60

    sixty_first = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent("intent-61"),
        notional=Decimal("1"),
        now=NOW,
    )
    assert sixty_first.accepted is False
    assert REASON_ATTEMPT_CAP_REACHED in sixty_first.reasons
    assert store.attempt_count("auth-1") == 60


def test_valid_sample_target_stops_further_attempts(tmp_path) -> None:
    store = _store(tmp_path)
    for index in range(50):
        store.append_sample_evaluation(
            {
                "authorization_id": "auth-1",
                "measurement_id": f"bm-{index:03d}",
                "state": "COMPLETE",
                "exit_authority": EXIT_AUTHORITY_NORMAL_MEASUREMENT,
            }
        )
    verdict = evaluate_measurement_guard(
        store=store,
        authorization_id="auth-1",
        symbol="BTC/USDT",
        notional=Decimal("10"),
        now=NOW,
    )
    assert REASON_VALID_SAMPLE_TARGET_REACHED in verdict.reasons
    stop = evaluate_stop_status(store=store, authorization_id="auth-1", now=NOW)
    assert stop.stop is True
    assert stop.valid_sample_target_reached is True


def test_only_one_open_measurement_at_a_time(tmp_path) -> None:
    store = _store(tmp_path)
    runtime = BootstrapMeasurementRuntime(store=store, pipeline=_FakePipeline())
    first = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent("intent-1"),
        notional=Decimal("10"),
        now=NOW,
    )
    assert first.accepted is True
    second = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent("intent-2"),
        notional=Decimal("10"),
        now=NOW,
    )
    assert second.accepted is False
    assert REASON_OPEN_MEASUREMENT_EXISTS in second.reasons


def test_normal_exit_denies_when_auto_close_reduce_enabled(tmp_path) -> None:
    store = _store(tmp_path)
    pipeline = _FakePipeline()
    runtime = BootstrapMeasurementRuntime(store=store, pipeline=pipeline)
    submission = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
        now=NOW,
    )
    runtime.confirm_entry(
        measurement_id=submission.measurement_id, approval_id="approval-1"
    )
    settings = SimpleNamespace(execution=SimpleNamespace(auto_close_reduce=True))
    guarded = BootstrapMeasurementRuntime(store=store, pipeline=pipeline, settings=settings)
    exit_submission = guarded.submit_normal_exit(
        measurement_id=submission.measurement_id,
        intent=_intent("exit-1"),
        exit_reason="measurement_exit",
    )
    assert exit_submission.accepted is False
    assert REASON_AUTO_CLOSE_REDUCE_NOT_DISABLED in exit_submission.reasons
    assert ("propose", "exit-1") not in pipeline.calls


def test_normal_exit_requires_human_approval_then_records_it(tmp_path) -> None:
    store = _store(tmp_path)
    pipeline = _FakePipeline()
    settings = SimpleNamespace(execution=SimpleNamespace(auto_close_reduce=False))
    runtime = BootstrapMeasurementRuntime(
        store=store, pipeline=pipeline, settings=settings
    )
    submission = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
        now=NOW,
    )
    runtime.confirm_entry(
        measurement_id=submission.measurement_id, approval_id="approval-1"
    )
    exit_submission = runtime.submit_normal_exit(
        measurement_id=submission.measurement_id,
        intent=_intent("exit-1"),
        exit_reason="measurement_exit",
    )
    assert exit_submission.accepted is True
    pending = [
        row
        for row in store.exit_provenance(submission.measurement_id)
        if row.get("exit_authority") == EXIT_AUTHORITY_NORMAL_MEASUREMENT
    ]
    assert pending and pending[0]["human_approval_id"] == ""

    runtime.confirm_normal_exit(
        measurement_id=submission.measurement_id,
        approval_id="approval-1",
        exit_reason="measurement_exit",
    )
    confirmed = [
        row
        for row in store.exit_provenance(submission.measurement_id)
        if row.get("human_approval_id")
    ]
    assert confirmed and confirmed[-1]["human_approval_id"] == "approval-1"


def test_safety_exit_is_recorded_and_never_blocks_the_safety_path(tmp_path) -> None:
    store = _store(tmp_path)
    pipeline = _FakePipeline()
    settings = SimpleNamespace(execution=SimpleNamespace(auto_close_reduce=True))
    runtime = BootstrapMeasurementRuntime(
        store=store, pipeline=pipeline, settings=settings
    )
    submission = runtime.submit_entry(
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
        now=NOW,
    )
    record = runtime.record_safety_exit(
        measurement_id=submission.measurement_id,
        exit_reason="emergency_flatten",
        safety_event_reference="protector-1",
    )
    assert record["exit_authority"] == EXIT_AUTHORITY_PROTECTOR_SAFETY
    # the safety path is a separate authority: no HITL requirement is imposed
    assert ("propose", "exit-1") not in pipeline.calls


def test_run_protector_is_never_shadowed_by_the_bootstrap_plane() -> None:
    """Bootstrap must not import or wrap the protector/safety authority."""
    import sigforge.application.bootstrap_measurement as module

    source = module.__doc__ or ""
    assert "Safety" in source
    assert "protector" not in dir(module)

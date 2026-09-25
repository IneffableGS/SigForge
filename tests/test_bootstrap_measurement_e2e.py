"""Phase-2 end-to-end verification (A-G) for the Bootstrap capability surface."""

from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from sigforge.application.bootstrap_fill_adapter import (
    BootstrapFillAdapterError,
    load_bound_measurement_fills,
)
from sigforge.application.bootstrap_measurement import (
    BootstrapMeasurementRuntime,
    assert_no_automatic_loop,
)
from sigforge.application.bootstrap_measurement_service import (
    REAL_MEASUREMENT_AUTHORIZED,
    BootstrapMeasurementService,
    BootstrapMeasurementServiceError,
    fill_reader_from_mapping,
)
from sigforge.application.bootstrap_measurement_store import (
    BootstrapMeasurementStore,
)
from sigforge.application.economic_lifecycle import SampleBinding
from sigforge.contracts.bootstrap_measurement import (
    EXIT_AUTHORITY_PROTECTOR_SAFETY,
    REASON_ATTEMPT_CAP_REACHED,
)

_HEX64 = "b" * 64


class _Approval:
    approval_id = "approval-1"


class _Proposal:
    def __init__(self, approval=None, auto_result=None) -> None:
        self.approval = approval
        self.auto_result = auto_result
        self.risk_passed = True


class _FakePipeline:
    def __init__(self, *, risk_reject: bool = False, order_ok: bool = True) -> None:
        self.calls: list[tuple[str, str]] = []
        self._risk_reject = risk_reject
        self._order_ok = order_ok

    def propose(self, intent):
        self.calls.append(("propose", str(getattr(intent, "intent_id", ""))))
        if self._risk_reject:
            return _Proposal()
        return _Proposal(approval=_Approval())

    def confirm_and_execute(self, approval_id: str):
        self.calls.append(("confirm", approval_id))
        return SimpleNamespace(success=self._order_ok, order_id="order-1")


def _intent(intent_id: str = "intent-1", symbol: str = "BTC/USDT"):
    return SimpleNamespace(intent_id=intent_id, symbol=symbol)


def _service(tmp_path: Path, *, pipeline=None, settings=None) -> BootstrapMeasurementService:
    service = BootstrapMeasurementService.for_data_dir(tmp_path)
    if pipeline is not None:
        service.bind_runtime(
            BootstrapMeasurementRuntime(
                store=service.store, pipeline=pipeline, settings=settings
            )
        )
    return service


def _authorize(service: BootstrapMeasurementService, **overrides):
    base = dict(
        authorization_id="auth-1",
        authorizing_human="human-operator",
        issued_at="2026-01-01T00:00:00Z",
        expires_at="2027-01-01T00:00:00Z",
        measurement_procedure_identity="proc-v1",
        maximum_notional=Decimal("25"),
        maximum_capital=Decimal("50"),
        window_start="2026-01-01T00:00:00Z",
        window_end="2027-01-01T00:00:00Z",
        symbol_allowlist=("BTC/USDT",),
    )
    base.update(overrides)
    return service.create_authorization(**base)


def _fill_rows() -> dict[str, dict]:
    return {
        "f1": {
            "fill_id": "f1",
            "symbol": "BTC/USDT",
            "side": "buy",
            "amount": "0.01",
            "price": "66000",
            "filled_at": "2026-09-20T01:00:00+00:00",
            "fee_usdt": "1",
            "fee_source": "EXECUTION_TRUTH",
        },
        "f2": {
            "fill_id": "f2",
            "symbol": "BTC/USDT",
            "side": "sell",
            "amount": "0.01",
            "price": "66500",
            "filled_at": "2026-09-20T05:00:00+00:00",
            "fee_usdt": "1",
            "fee_source": "EXECUTION_TRUTH",
        },
    }


def _binding() -> SampleBinding:
    return SampleBinding(
        research_unit_ref="RU-BOOTSTRAP-1",
        lock_sha256=_HEX64,
        dataset_identity_fingerprint=_HEX64,
        hypothesis_identity_fingerprint=_HEX64,
    )


# -- Test A: authorization ----------------------------------------------------


def test_a_authorization_scope_is_required(tmp_path: Path) -> None:
    service = _service(tmp_path)
    with pytest.raises(ValidationError):
        _authorize(service, symbol_allowlist=())
    with pytest.raises(ValidationError):
        _authorize(service, maximum_capital=None)
    with pytest.raises(ValidationError):
        _authorize(service, maximum_notional=None)
    authorization = _authorize(service)
    assert authorization.valid_sample_target == 50
    assert authorization.attempt_cap == 60
    assert service.list_authorizations() == ("auth-1",)


def test_a_authorization_rejects_raised_governance_constants(tmp_path: Path) -> None:
    from sigforge.contracts.bootstrap_measurement import MeasurementAuthorization

    with pytest.raises(ValidationError):
        MeasurementAuthorization(
            authorization_id="auth-x",
            authorizing_human="human",
            issued_at="2026-09-20T00:00:00Z",
            expires_at="2026-09-21T00:00:00Z",
            scope={
                "maximum_notional": Decimal("10"),
                "maximum_capital": Decimal("10"),
                "window_start": "2026-09-20T00:00:00Z",
                "window_end": "2026-09-21T00:00:00Z",
                "symbol_allowlist": ("BTC/USDT",),
            },
            measurement_procedure_identity="proc-v1",
            attempt_cap=1000,
        )


# -- Test B: attempt accounting ----------------------------------------------


def test_b_attempt_accounting_across_rejections(tmp_path: Path) -> None:
    pipeline = _FakePipeline(risk_reject=True)
    service = _service(tmp_path, pipeline=pipeline)
    _authorize(service)

    rejected = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent(symbol="SOL/USDT"),
        notional=Decimal("10"),
    )
    assert rejected.ok is False
    assert service.store.attempt_count("auth-1") == 0

    admitted = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
    )
    assert admitted.ok is True
    assert service.store.attempt_count("auth-1") == 1  # risk reject never refunds

    # HITL reject / order failure: the attempt stays consumed
    failing = _FakePipeline(order_ok=False)
    service.bind_runtime(
        BootstrapMeasurementRuntime(
            store=service.store, pipeline=failing, settings=None
        )
    )
    service.confirm_entry(
        profile="paper",
        measurement_id=admitted.payload["measurement_id"],
        approval_id="approval-1",
    )
    assert service.store.attempt_count("auth-1") == 1


def test_b_sixtieth_allowed_sixty_first_denied(tmp_path: Path) -> None:
    service = _service(tmp_path, pipeline=_FakePipeline())
    _authorize(service)
    for ordinal in range(1, 60):
        service.store.append_attempt(
            {
                "authorization_id": "auth-1",
                "measurement_id": f"bm-{ordinal:03d}",
                "attempt_ordinal": ordinal,
                "notional": "0",
            }
        )
    allowed = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent("intent-60"),
        notional=Decimal("1"),
    )
    assert allowed.ok is True
    denied = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent("intent-61"),
        notional=Decimal("1"),
    )
    assert denied.ok is False
    assert REASON_ATTEMPT_CAP_REACHED in denied.payload["reasons"]
    assert service.store.attempt_count("auth-1") == 60


# -- Test C: valid sample stop ------------------------------------------------


def test_c_valid_sample_49_allows_and_50_stops(tmp_path: Path) -> None:
    service = _service(tmp_path, pipeline=_FakePipeline())
    _authorize(service)
    for index in range(49):
        service.store.append_sample_evaluation(
            {
                "authorization_id": "auth-1",
                "measurement_id": f"bm-{index:03d}",
                "state": "COMPLETE",
                "exit_authority": "NORMAL_MEASUREMENT",
            }
        )
    allowed = service.guards(
        authorization_id="auth-1", symbol="BTC/USDT", notional=Decimal("10")
    )
    assert allowed.ok is True
    service.store.append_sample_evaluation(
        {
            "authorization_id": "auth-1",
            "measurement_id": "bm-050",
            "state": "COMPLETE",
            "exit_authority": "NORMAL_MEASUREMENT",
        }
    )
    stopped = service.guards(
        authorization_id="auth-1", symbol="BTC/USDT", notional=Decimal("10")
    )
    assert stopped.ok is False
    assert "VALID_SAMPLE_TARGET_REACHED" in stopped.reasons


# -- Test D: safety exit ------------------------------------------------------


def test_d_safety_exit_records_and_excludes(tmp_path: Path) -> None:
    service = _service(tmp_path, pipeline=_FakePipeline())
    _authorize(service)
    submitted = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
    )
    measurement_id = submitted.payload["measurement_id"]
    service.bind_fills(
        measurement_id=measurement_id,
        entry_fill_ids=("f1",),
        exit_fill_ids=("f2",),
    )
    service.record_safety_exit(
        measurement_id=measurement_id,
        exit_reason="emergency_flatten",
        safety_event_reference="protector-1",
    )
    verdict = service.evaluate_sample(
        measurement_id=measurement_id,
        fill_reader=fill_reader_from_mapping(_fill_rows()),
        binding=_binding(),
        exit_authority=EXIT_AUTHORITY_PROTECTOR_SAFETY,
    )
    assert verdict.state == "EXCLUDE"
    assert verdict.counts_toward_valid_n is False
    service.store.append_sample_evaluation(
        {
            "authorization_id": "auth-1",
            "measurement_id": measurement_id,
            "state": verdict.state,
            "exit_authority": verdict.exit_authority,
            "reasons": list(verdict.reasons),
        }
    )
    assert service.store.valid_complete_sample_count("auth-1") == 0
    assert service.store.excluded_sample_count("auth-1") == 1


# -- Test E: pilot isolation --------------------------------------------------


def test_e_historical_fills_are_not_auto_upgraded(tmp_path: Path) -> None:
    service = _service(tmp_path)
    historical = {
        "23271204159:1": {
            "fill_id": "23271204159:1",
            "symbol": "BTC/USDT",
            "side": "buy",
            "amount": "0.0011",
            "price": "66183.1",
            "filled_at": "2026-07-22T03:14:20+00:00",
        }
    }
    with pytest.raises(BootstrapFillAdapterError):
        service.bind_fills(
            measurement_id="bm-001-does-not-exist",
            entry_fill_ids=("23271204159:1",),
        )
    with pytest.raises(BootstrapFillAdapterError):
        load_bound_measurement_fills(
            store=service.store,
            fill_reader=fill_reader_from_mapping(historical),
            measurement_id="bm-001-does-not-exist",
        )


def test_e_fill_cannot_be_bound_to_two_measurements(tmp_path: Path) -> None:
    service = _service(tmp_path, pipeline=_FakePipeline())
    _authorize(service)
    first = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent("intent-1"),
        notional=Decimal("10"),
    ).payload["measurement_id"]
    service.bind_fills(measurement_id=first, entry_fill_ids=("f1",), exit_fill_ids=("f2",))
    service.store.append_sample_evaluation(
        {
            "authorization_id": "auth-1",
            "measurement_id": first,
            "state": "EXCLUDE",
            "exit_authority": "PROTECTOR_SAFETY",
        }
    )
    second = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent("intent-2"),
        notional=Decimal("10"),
    ).payload["measurement_id"]
    with pytest.raises(BootstrapFillAdapterError):
        service.bind_fills(
            measurement_id=second, entry_fill_ids=("f1",), exit_fill_ids=("f2",)
        )


# -- Test F: candidate / certification / strategy isolation --------------------


def test_f_bootstrap_path_never_touches_candidate_or_strategy_planes(tmp_path: Path) -> None:
    registry_before = json.loads(
        Path("config/production/strategy_registry.json").read_text(encoding="utf-8")
    )
    service = _service(tmp_path, pipeline=_FakePipeline())
    _authorize(service)
    submitted = service.submit_entry(
        profile="paper",
        authorization_id="auth-1",
        intent=_intent(),
        notional=Decimal("10"),
    )
    service.confirm_entry(
        profile="paper",
        measurement_id=submitted.payload["measurement_id"],
        approval_id="approval-1",
    )
    service.record_safety_exit(
        measurement_id=submitted.payload["measurement_id"],
        exit_reason="measurement_abort",
        safety_event_reference="protector-2",
    )
    names = {path.name for path in service.store.directory.iterdir()}
    assert names <= {
        "authorization.jsonl",
        "measurement.jsonl",
        "attempt.jsonl",
        "exit_provenance.jsonl",
        "sample_evaluation.jsonl",
    }
    assert not any(
        token in name for name in names for token in ("candidate", "certif", "strateg")
    )
    registry_after = json.loads(
        Path("config/production/strategy_registry.json").read_text(encoding="utf-8")
    )
    assert registry_after == registry_before
    assert registry_after["records"] == []


# -- Test G: no automatic loop ------------------------------------------------


def test_g_no_automatic_loop_construct_exists() -> None:
    import ast

    assert_no_automatic_loop()
    assert REAL_MEASUREMENT_AUTHORIZED is False
    forbidden_modules = {
        "sched",
        "schedule",
        "apscheduler",
        "croniter",
        "threading",
        "multiprocessing",
        "celery",
    }
    for relative in (
        "src/sigforge/application/bootstrap_measurement.py",
        "src/sigforge/application/bootstrap_measurement_service.py",
        "src/sigforge/application/bootstrap_fill_adapter.py",
        "src/sigforge/application/bootstrap_evidence.py",
        "src/sigforge/cli/bootstrap_measurement.py",
    ):
        tree = ast.parse(Path(relative).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    head = alias.name.split(".")[0]
                    assert head not in forbidden_modules, f"{relative}: {alias.name}"
            elif isinstance(node, ast.ImportFrom):
                head = (node.module or "").split(".")[0]
                assert head not in forbidden_modules, f"{relative}: {node.module}"
            elif isinstance(node, ast.While):
                assert not (
                    isinstance(node.test, ast.Constant) and node.test.value is True
                ), f"{relative} must not contain an unbounded loop"


# -- CLI surface ---------------------------------------------------------------


def _parse_cli(argv: list[str]) -> argparse.Namespace:
    from sigforge.cli import bootstrap_measurement as cli

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    cli.register_parsers(sub)
    return parser.parse_args([cli._COMMAND, *argv])


def test_cli_create_status_and_guards(tmp_path: Path, capsys) -> None:
    from sigforge.cli import bootstrap_measurement as cli

    data_dir = str(tmp_path)
    create = _parse_cli(
        [
            "--data-dir",
            data_dir,
            "create-authorization",
            "--authorization-id",
            "auth-cli",
            "--human",
            "human-operator",
            "--issued-at",
            "2026-01-01T00:00:00Z",
            "--expires-at",
            "2027-01-01T00:00:00Z",
            "--procedure-id",
            "proc-v1",
            "--maximum-notional",
            "25",
            "--maximum-capital",
            "50",
            "--window-start",
            "2026-01-01T00:00:00Z",
            "--window-end",
            "2027-01-01T00:00:00Z",
            "--symbols",
            "BTC/USDT",
        ]
    )
    assert cli.dispatch("bootstrap-measurement", create) == 0
    capsys.readouterr()

    guards = _parse_cli(
        [
            "--data-dir",
            data_dir,
            "guards",
            "--authorization-id",
            "auth-cli",
            "--symbol",
            "BTC/USDT",
            "--notional",
            "10",
        ]
    )
    assert cli.dispatch("bootstrap-measurement", guards) == 0
    assert "ok: True" in capsys.readouterr().out

    status = _parse_cli(
        ["--data-dir", data_dir, "status", "--authorization-id", "auth-cli"]
    )
    assert cli.dispatch("bootstrap-measurement", status) == 0


def test_cli_refuses_real_measurement_profiles(tmp_path: Path, capsys) -> None:
    from sigforge.cli import bootstrap_measurement as cli

    args = _parse_cli(
        [
            "--data-dir",
            str(tmp_path),
            "submit-entry",
            "--profile",
            "live",
            "--authorization-id",
            "auth-1",
            "--symbol",
            "BTC/USDT",
            "--side",
            "long",
            "--notional",
            "10",
            "--stop-loss-pct",
            "0.01",
            "--take-profit-pct",
            "0.02",
        ]
    )
    assert cli.dispatch("bootstrap-measurement", args) == 1
    assert "REAL_MEASUREMENT_NOT_AUTHORIZED" in capsys.readouterr().out


def test_cli_does_not_create_an_evidence_ledger(tmp_path: Path, capsys) -> None:
    from sigforge.cli import bootstrap_measurement as cli

    ledger = tmp_path / "missing_evaluation.db"
    args = _parse_cli(
        [
            "--data-dir",
            str(tmp_path),
            "publish-edge",
            "--research-run-id",
            "run-1",
            "--symbol",
            "BTC/USDT",
            "--horizon",
            "4h",
            "--timestamp-utc",
            "2026-09-20T06:00:00Z",
            "--trace-id",
            "trace-1",
            "--ledger-path",
            str(ledger),
        ]
    )
    assert cli.dispatch("bootstrap-measurement", args) == 1
    assert ledger.exists() is False


def test_service_refuses_non_paper_profile(tmp_path: Path) -> None:
    service = _service(tmp_path)
    with pytest.raises(BootstrapMeasurementServiceError):
        service.assert_submission_profile("live")

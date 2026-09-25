"""Governance check: the Futures measurement plane decides nothing itself."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sigforge.governance.checks.futures_measurement import (
    FuturesMeasurementCheck,
    _boundary_hits,
)
from sigforge.governance.model import Severity, Verdict


def test_governance_check_passes_and_declares_block_severity() -> None:
    check = FuturesMeasurementCheck()
    assert check.check_id == "futures_measurement"
    assert check.severity is Severity.BLOCK
    assert check.pending_allowed is False
    result = check.run(SimpleNamespace(root=Path.cwd()), cfg=None)
    assert result.verdict is Verdict.PASS, [f.message for f in result.findings]
    assert result.meta["real_trading_eligible"] == (
        "NOT_TOUCHED_BY_FUTURES_MEASUREMENT"
    )
    assert result.meta["real_measurement_authorized"] is False


def test_governance_check_is_registered() -> None:
    from sigforge.governance import checks  # noqa: F401 - registration side effect
    from sigforge.governance.runner import REGISTRY

    assert "futures_measurement" in REGISTRY


def test_governance_check_detects_an_unexpected_gate_state(monkeypatch) -> None:
    import sigforge.application.futures_account_scope as account_scope

    monkeypatch.setattr(account_scope, "CANONICAL_ACCOUNT_SCOPE_APPROVED", False)
    findings = FuturesMeasurementCheck().run(
        SimpleNamespace(root=Path.cwd()), cfg=None
    ).findings
    assert any("CANONICAL_ACCOUNT_SCOPE_APPROVED" in f.message for f in findings)


def test_governance_check_detects_a_real_measurement_authorization(monkeypatch) -> None:
    import sigforge.application.bootstrap_measurement_service as service

    monkeypatch.setattr(service, "REAL_MEASUREMENT_AUTHORIZED", True)
    findings = FuturesMeasurementCheck().run(
        SimpleNamespace(root=Path.cwd()), cfg=None
    ).findings
    assert any("REAL_MEASUREMENT_AUTHORIZED" in f.message for f in findings)


def test_frozen_zone_and_strategy_imports_are_rejected() -> None:
    assert _boundary_hits("x.py", "sigforge.layer5_execution.pipeline", 3)
    assert _boundary_hits("x.py", "sigforge.application.strategy_engine.contract", 9)
    assert _boundary_hits("x.py", "threading", 12)
    assert _boundary_hits("x.py", "sigforge.application.futures_provenance", 1) == []

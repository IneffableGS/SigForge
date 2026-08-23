"""P0: PilotReadinessGate - offline composition of existing safety checks."""

from __future__ import annotations

import os

from sigforge.core.config.settings import load_sigforge_settings
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.readiness import PilotReadinessGate


def _gate(tmp_path) -> PilotReadinessGate:
    return PilotReadinessGate(
        config_dir="config/pilot",
        data_dir=tmp_path / "pilot_data",
    )


def _check(gate: PilotReadinessGate, phase: PilotPhase, name: str):
    report = gate.evaluate(PilotConfig.for_phase(phase))
    return next((c for c in report.checks if c.name == name), None)


def test_paper_phase_passes_offline(tmp_path):
    gate = _gate(tmp_path)
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P1_PAPER))
    assert report.passed is True
    assert report.authorized is False


def test_readiness_pass_is_never_trading_authorization(tmp_path):
    gate = _gate(tmp_path)
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P1_PAPER))
    assert report.passed is True
    assert report.trading_authorized is False


def test_demo_requires_demo_credential_source(tmp_path, monkeypatch):
    monkeypatch.delenv("BINANCE_DEMO_API_KEY", raising=False)
    gate = _gate(tmp_path)
    check = _check(gate, PilotPhase.P2_DEMO, "credential_boundary")
    assert check is not None
    assert check.ok is False


def test_demo_credential_presence_still_requires_runtime_truth(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "presence-only")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "presence-only")
    gate = _gate(tmp_path)
    check = _check(gate, PilotPhase.P2_DEMO, "credential_boundary")
    assert check.ok is True
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P2_DEMO))
    assert report.passed is False  # runtime truth not verified offline


def test_mainnet_requires_mainnet_credential_source(tmp_path, monkeypatch):
    monkeypatch.delenv("BINANCE_MAINNET_API_KEY", raising=False)
    gate = _gate(tmp_path)
    check = _check(gate, PilotPhase.P3_MAINNET_50, "credential_boundary")
    assert check.ok is False


def test_mainnet_readiness_fails_closed_without_runtime_truth(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("BINANCE_MAINNET_API_KEY", "presence-only")
    monkeypatch.setenv("BINANCE_MAINNET_API_SECRET", "presence-only")
    gate = _gate(tmp_path)
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P3_MAINNET_50))
    assert report.passed is False
    names = {c.name for c in report.checks}
    assert "runtime_truth" in names


class _Approval:
    def __init__(self, approval_id: str) -> None:
        self.approval_id = approval_id


class _ApprovalManager:
    def __init__(self, pending) -> None:
        self._pending = list(pending)

    def list_pending(self):
        return list(self._pending)


class _Repo:
    def load_safety_state(self):
        return {"state": "normal"}


class _Runtime:
    def __init__(self, approval_manager) -> None:
        self.pipeline = type("P", (), {"approval_manager": approval_manager})()
        self.repository = _Repo()


def test_hitl_pending_does_not_block_approval_being_confirmed(tmp_path):
    """The approval currently being confirmed must not self-block the gate."""
    gate = _gate(tmp_path)
    runtime = _Runtime(_ApprovalManager([_Approval("appr-X")]))
    check = gate._hitl_pending_check(
        runtime, real_phase=True, excluding_approval_id="appr-X"
    )
    assert check.ok is True
    assert check.detail == "pending_approvals=0"


def test_hitl_pending_still_blocks_other_unrelated_approvals(tmp_path):
    gate = _gate(tmp_path)
    runtime = _Runtime(
        _ApprovalManager([_Approval("appr-X"), _Approval("appr-Y")])
    )
    check = gate._hitl_pending_check(
        runtime, real_phase=True, excluding_approval_id="appr-X"
    )
    assert check.ok is False
    assert "pending_approvals=1" in check.detail


def test_hitl_pending_without_exclusion_unchanged(tmp_path):
    """Request path keeps strict zero-pending semantics (no exclusion)."""
    gate = _gate(tmp_path)
    runtime = _Runtime(_ApprovalManager([_Approval("appr-X")]))
    check = gate._hitl_pending_check(runtime, real_phase=True)
    assert check.ok is False
    assert "pending_approvals=1" in check.detail


def test_auto_confirm_modes_nonempty_fails_readiness(tmp_path):
    gate = _gate(tmp_path)
    settings = load_sigforge_settings("config/pilot").model_copy(
        update={
            "execution": load_sigforge_settings(
                "config/pilot"
            ).execution.model_copy(update={"auto_confirm_modes": ["live"]}),
        }
    )
    report = gate.evaluate(
        PilotConfig.for_phase(PilotPhase.P1_PAPER),
        settings=settings,
    )
    check = next((c for c in report.checks if c.name == "auto_confirm_modes"), None)
    assert check is not None
    assert check.ok is False


def test_force_open_true_fails_readiness(tmp_path):
    gate = _gate(tmp_path)
    base = load_sigforge_settings("config/pilot")
    settings = base.model_copy(
        update={
            "alpha": base.alpha.model_copy(
                update={
                    "ops_gate": base.alpha.ops_gate.model_copy(
                        update={"force_open": True}
                    )
                }
            )
        }
    )
    report = gate.evaluate(
        PilotConfig.for_phase(PilotPhase.P1_PAPER),
        settings=settings,
    )
    check = next((c for c in report.checks if c.name == "force_open"), None)
    assert check is not None
    assert check.ok is False


def test_watchdog_required_for_real_phases(tmp_path, monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "presence-only")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "presence-only")
    gate = _gate(tmp_path)
    base = load_sigforge_settings("config/pilot")
    settings = base.model_copy(
        update={
            "observability": base.observability.model_copy(
                update={
                    "watchdog": base.observability.watchdog.model_copy(
                        update={"enabled": False}
                    )
                }
            )
        }
    )
    report = gate.evaluate(
        PilotConfig.for_phase(PilotPhase.P2_DEMO),
        settings=settings,
    )
    check = next((c for c in report.checks if c.name == "watchdog_config"), None)
    assert check is not None
    assert check.ok is False


def test_risk_yaml_valid(tmp_path):
    gate = _gate(tmp_path)
    check = _check(gate, PilotPhase.P1_PAPER, "risk_yaml")
    assert check is not None
    assert check.ok is True


def test_report_distinguishes_phases(tmp_path):
    gate = _gate(tmp_path)
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P1_PAPER))
    assert report.phase == PilotPhase.P1_PAPER

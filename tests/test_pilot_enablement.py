"""Blocker Clearance: P3 enablement checklist + runtime recovery (paper)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.enablement import (
    P3EnablementEvidence,
    evaluate_p3_enablement,
)
from sigforge.pilot.evidence import PilotEvidenceStore
from sigforge.pilot.harness import PilotHarness, PilotRuntime
from sigforge.pilot.state import PilotStateMachine


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.10,
        max_risk_per_trade_pct=0.02,
        max_daily_loss_pct=0.03,
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=0.005,
        max_leverage=1,
        liquidation_buffer_pct=0.2,
    )


def _paper_context() -> TradingContext:
    return TradingContext(
        mode=TradingMode.PAPER,
        venue="fake",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="pilot",
        approval_policy="hitl",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("100"), max_usdt=Decimal("200")
        ),
        allow_real_order=False,
    )


def _runtime(tmp_path, *, data_dir=None) -> tuple[PilotRuntime, FakeExchange]:
    settings = load_sigforge_settings("config/pilot")
    d = Path(data_dir) if data_dir else tmp_path
    exchange = FakeExchange(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(d / "sigforge.db")
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        _limits(),
        audit_dir=d / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=d,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        policy_spine_v1=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        capital_thin_limits_v0=bool(settings.execution.capital_thin_limits_v0),
        capital_thin_limits=getattr(settings, "capital_thin_limits", None),
        trading_context=_paper_context(),
    )
    return (
        PilotRuntime(
            pipeline=pipeline,
            repository=repo,
            settings=settings,
            data_dir=d,
            mode="paper",
            config_dir=Path("config/pilot"),
        ),
        exchange,
    )


def _harness(tmp_path, runtime=None, *, data_dir=None):
    runtime, exchange = runtime or _runtime(tmp_path, data_dir=data_dir)
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER, run_id="run-rec")
    return (
        PilotHarness(
            config,
            runtime,
            consent=False,
            state=PilotStateMachine(initial=PilotPhase.P1_PAPER),
            evidence=PilotEvidenceStore(Path(data_dir) if data_dir else tmp_path),
        ),
        exchange,
    )


def test_enablement_checklist_has_20_contract_items():
    config = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
    report = evaluate_p3_enablement(config=config)
    names = {item.name for item in report.items}
    assert len(names) >= 20
    for name in (
        "credential_boundary",
        "config_validation",
        "risk_validation",
        "capital_cap",
        "symbol_allowlist",
        "leverage_one",
        "hitl_mandatory",
        "no_auto_confirm",
        "no_scheduler",
        "data_isolation",
        "watchdog",
        "kill_switch",
        "emergency_flatten",
        "reconciliation",
        "execution_truth",
        "idempotency",
        "fill_truth",
        "protection_order",
        "exit_authority",
        "tca_evidence_isolation",
        "venue_readiness",
    ):
        assert name in names, f"missing enablement item {name}"


def test_enablement_not_ready_without_runtime_evidence(monkeypatch):
    # Hermetic: the workspace .env may provide real mainnet credentials via
    # load_dotenv (bootstrap), which would make credential_boundary.ok True.
    # The test's intent is "no credentials AND no runtime evidence -> not
    # ready", so force a credential-less environment deterministically.
    monkeypatch.delenv("BINANCE_MAINNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_MAINNET_API_SECRET", raising=False)
    config = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
    report = evaluate_p3_enablement(config=config)
    assert report.ready is False
    detail = {item.name: item for item in report.items}
    assert detail["credential_boundary"].ok is False
    assert detail["execution_truth"].ok is False
    assert detail["reconciliation"].ok is False
    assert detail["venue_readiness"].ok is False


def test_enablement_ready_with_full_evidence():
    config = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
    evidence = P3EnablementEvidence(
        mainnet_credentials_present=True,
        runtime_truth={"passed": True, "reconciliation_ok": True},
        venue_readiness={"ready": True},
    )
    report = evaluate_p3_enablement(config=config, evidence=evidence)
    assert report.ready is True, [
        (i.name, i.ok, i.detail) for i in report.items if not i.ok
    ]


def test_enablement_rejects_force_open():
    config = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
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
    evidence = P3EnablementEvidence(
        mainnet_credentials_present=True,
        runtime_truth={"passed": True},
        venue_readiness={"ready": True},
    )
    report = evaluate_p3_enablement(
        config=config, settings=settings, evidence=evidence
    )
    item = next(i for i in report.items if i.name == "force_open")
    assert item.ok is False
    assert report.ready is False


def test_enablement_rejects_auto_confirm():
    config = PilotConfig.for_phase(PilotPhase.P3_MAINNET_50)
    base = load_sigforge_settings("config/pilot")
    settings = base.model_copy(
        update={
            "execution": base.execution.model_copy(
                update={"auto_confirm_modes": ["live"]}
            )
        }
    )
    evidence = P3EnablementEvidence(
        mainnet_credentials_present=True,
        runtime_truth={"passed": True},
        venue_readiness={"ready": True},
    )
    report = evaluate_p3_enablement(
        config=config, settings=settings, evidence=evidence
    )
    item = next(i for i in report.items if i.name == "no_auto_confirm")
    assert item.ok is False
    assert report.ready is False


def test_pilot_profile_has_all_required_safety_flags():
    from sigforge.application.live_preflight import REQUIRED_SAFETY_FLAGS

    settings = load_sigforge_settings("config/pilot")
    missing = [
        flag
        for flag, _label in REQUIRED_SAFETY_FLAGS
        if getattr(settings.execution, flag, None) is not True
    ]
    assert missing == []


def test_pending_approval_recovery_across_restart(tmp_path):
    data_dir = tmp_path / "shared"
    harness_a, exchange_a = _harness(tmp_path, data_dir=data_dir)
    intent = harness_a.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    proposal = harness_a.propose(intent)
    approval_id = proposal.approval.approval_id

    # New runtime/harness on the same data dir (simulated restart).
    harness_b, exchange_b = _harness(tmp_path, data_dir=data_dir)
    assert harness_b.runtime.pipeline.approval_manager.list_pending()
    order = harness_b.confirm(approval_id)
    assert order.success is True
    assert order.fill_price == Decimal("150")


def test_exit_replay_reconstructs_lifecycle_after_restart(tmp_path):
    data_dir = tmp_path / "shared_exit"
    harness_a, exchange_a = _harness(tmp_path, data_dir=data_dir)
    intent = harness_a.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    proposal = harness_a.propose(intent)
    harness_a.confirm(proposal.approval.approval_id)

    harness_b, exchange_b = _harness(tmp_path, data_dir=data_dir)
    outcome = harness_b.exit_replay(symbol="SOL/USDT")
    assert outcome.accepted is True
    assert outcome.action == "closed"
    assert getattr(outcome.order, "close_execution_verified", False) is True

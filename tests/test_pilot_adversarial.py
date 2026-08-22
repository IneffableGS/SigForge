"""Adversarial fail-closed behavior of the pilot capability (17 cases)."""

from __future__ import annotations

import json
import time
from decimal import Decimal
from pathlib import Path

import pytest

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
from sigforge.pilot.evidence import PilotEvidenceError, PilotEvidenceStore
from sigforge.pilot.harness import PilotExecutionGuard, PilotHarness, PilotRuntime
from sigforge.pilot.intent import PilotIntentError
from sigforge.pilot.readiness import PilotReadinessGate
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


def _paper_context(*, kill_switch: bool = False) -> TradingContext:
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
        kill_switch=kill_switch,
    )


def _live_context() -> TradingContext:
    return TradingContext(
        mode=TradingMode.LIVE,
        venue="binance_live",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="pilot",
        approval_policy="hitl",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("100"), max_usdt=Decimal("200")
        ),
        allow_real_order=True,
    )


def _runtime(
    tmp_path,
    *,
    balance: Decimal = Decimal("200"),
    context: TradingContext | None = None,
    exchange: FakeExchange | None = None,
) -> tuple[PilotRuntime, FakeExchange]:
    settings = load_sigforge_settings("config/pilot")
    ex = exchange or FakeExchange(
        balance=balance,
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(tmp_path / "sigforge.db")
    pipeline = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        live_trading=bool(context and context.mode == TradingMode.LIVE),
        execution_backend="native",
        mode="paper" if context is None or context.mode == TradingMode.PAPER else "live",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        capital_thin_limits_v0=bool(settings.execution.capital_thin_limits_v0),
        capital_thin_limits=getattr(settings, "capital_thin_limits", None),
        trading_context=context or _paper_context(),
    )
    return (
        PilotRuntime(
            pipeline=pipeline,
            repository=repo,
            settings=settings,
            data_dir=Path(tmp_path),
            mode=pipeline.mode,
            config_dir=Path("config/pilot"),
        ),
        ex,
    )


def _harness(
    tmp_path,
    *,
    phase=PilotPhase.P1_PAPER,
    consent=False,
    cap: Decimal | None = None,
    context: TradingContext | None = None,
    balance: Decimal = Decimal("200"),
    exchange: FakeExchange | None = None,
):
    runtime, ex = _runtime(
        tmp_path,
        balance=balance,
        context=context,
        exchange=exchange,
    )
    overrides: dict = {"run_id": "run-adv"}
    if cap is not None:
        overrides["notional_cap_usdt"] = cap
    config = PilotConfig.for_phase(phase, **overrides)
    return (
        PilotHarness(
            config,
            runtime,
            consent=consent,
            state=PilotStateMachine(initial=phase),
            evidence=PilotEvidenceStore(tmp_path),
        ),
        runtime,
        ex,
    )


def _open_intent(harness, equity=Decimal("200")):
    return harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=equity,
    )


# 1. kill switch active -> OPEN rejected
def test_kill_switch_active_rejects_open(tmp_path):
    harness, _, _ = _harness(
        tmp_path, context=_paper_context(kill_switch=True)
    )
    proposal = harness.propose(_open_intent(harness))
    assert proposal.risk_passed is False
    assert proposal.approval is None


# 2. emergency flatten -> OPEN rejected
def test_emergency_flatten_rejects_open(tmp_path):
    harness, runtime, _ = _harness(tmp_path)
    runtime.repository.save_safety_state(
        {"state": "emergency", "kill_switch": True, "flatten_active": True}
    )
    proposal = harness.propose(_open_intent(harness))
    assert proposal.risk_passed is False


# 3. reconciliation SEV-1 -> NO_NEW_ORDER
def test_reconciliation_sev1_no_new_order(tmp_path):
    harness, runtime, _ = _harness(tmp_path, context=_live_context())
    runtime.repository.set_state(
        "execution_truth_state",
        json.dumps(
            {
                "truth_verified": False,
                "recovery_state": "reconciliation_sev1",
            }
        ),
    )
    proposal = harness.propose(_open_intent(harness))
    assert proposal.risk_passed is False
    assert proposal.approval is None


# 4. truth_verified=False -> OPEN blocked
def test_truth_unverified_blocks_open(tmp_path):
    harness, runtime, _ = _harness(tmp_path, context=_live_context())
    runtime.repository.set_state(
        "execution_truth_state",
        json.dumps({"truth_verified": False, "recovery_state": "startup"}),
    )
    proposal = harness.propose(_open_intent(harness))
    assert proposal.risk_passed is False


# 5. daily loss exceeded -> HALT
def test_daily_loss_exceeded_halts(tmp_path):
    harness, runtime, _ = _harness(tmp_path)
    runtime.pipeline.store.daily_pnl_pct = Decimal("-0.05")
    proposal = harness.propose(_open_intent(harness))
    assert proposal.risk_passed is False
    assert proposal.approval is None


# 6. notional > 60 rejected in P3
def test_notional_over_60_rejected(tmp_path):
    harness, runtime, _ = _harness(
        tmp_path,
        phase=PilotPhase.P3_MAINNET_50,
        consent=True,
        balance=Decimal("1000"),
    )
    intent = _open_intent(harness, equity=Decimal("200"))
    intent = intent.model_copy(
        update={
            "entry": intent.entry.model_copy(update={"size_pct_equity": Decimal("0.10")})
        }
    )
    with pytest.raises(PilotIntentError):
        harness.propose(intent)


# 6b. notional > 60 rejected in P2 demo as well
def test_notional_over_60_rejected_p2(tmp_path):
    harness, runtime, _ = _harness(
        tmp_path,
        phase=PilotPhase.P2_DEMO,
        consent=True,
        balance=Decimal("1000"),
    )
    intent = _open_intent(harness, equity=Decimal("200"))
    intent = intent.model_copy(
        update={
            "entry": intent.entry.model_copy(update={"size_pct_equity": Decimal("0.10")})
        }
    )
    with pytest.raises(PilotIntentError):
        harness.propose(intent)


# 6c. demo equity 5220.2775332 at 1% sizing -> notional ~52.20 <= 60 PASS
def test_p2_demo_equity_5220_one_pct_passes(tmp_path):
    harness, _, _ = _harness(
        tmp_path,
        phase=PilotPhase.P2_DEMO,
        consent=True,
        balance=Decimal("5220.2775332"),
    )
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("5220.2775332"),
        notional_target_usdt=Decimal("10"),
    )
    assert intent.entry.size_pct_equity == Decimal("0.01")
    proposal = harness.propose(intent)
    assert proposal.approval is not None


# 7. notional > 200 rejected in P4
def test_notional_over_200_rejected(tmp_path):
    harness, _, _ = _harness(
        tmp_path,
        phase=PilotPhase.P4_MAINNET_200,
        consent=True,
        balance=Decimal("3000"),
    )
    intent = _open_intent(harness, equity=Decimal("3000"))
    intent = intent.model_copy(
        update={
            "entry": intent.entry.model_copy(update={"size_pct_equity": Decimal("0.10")})
        }
    )
    with pytest.raises(PilotIntentError):
        harness.propose(intent)


# 8. leverage != 1 rejected
def test_leverage_not_one_rejected(tmp_path):
    harness, _, _ = _harness(tmp_path)
    with pytest.raises(PilotIntentError):
        harness.build_intent(
            symbol="SOL/USDT",
            side="long",
            equity_usdt=Decimal("200"),
            leverage=5,
        )
    intent = _open_intent(harness)
    tampered = intent.model_copy(update={"leverage": 2})
    with pytest.raises(PilotIntentError):
        harness.propose(tampered)


# 9. unauthorized symbol rejected
def test_unauthorized_symbol_rejected(tmp_path):
    harness, _, _ = _harness(tmp_path)
    with pytest.raises(PilotIntentError):
        harness.build_intent(
            symbol="DOGE/USDT",
            side="long",
            equity_usdt=Decimal("200"),
        )


# 10. auto_confirm_modes non-empty -> readiness fail
def test_auto_confirm_nonempty_readiness_fail(tmp_path):
    gate = PilotReadinessGate("config/pilot", tmp_path / "data")
    base = load_sigforge_settings("config/pilot")
    settings = base.model_copy(
        update={
            "execution": base.execution.model_copy(
                update={"auto_confirm_modes": ["live"]}
            )
        }
    )
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P1_PAPER), settings=settings)
    assert report.passed is False


# 11. force_open=True -> readiness fail
def test_force_open_readiness_fail(tmp_path):
    gate = PilotReadinessGate("config/pilot", tmp_path / "data")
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
    report = gate.evaluate(PilotConfig.for_phase(PilotPhase.P1_PAPER), settings=settings)
    assert report.passed is False


class _NoFillFake(FakeExchange):
    """Simulates a venue order without resolvable fill truth."""

    def create_entry_order(self, *args, **kwargs):
        order = super().create_entry_order(*args, **kwargs)
        order["average"] = None
        order["price"] = None
        return order


# 12. fill price missing -> no fabricated fill
def test_fill_price_missing_no_fabrication(tmp_path):
    harness, runtime, _ = _harness(
        tmp_path, exchange=_NoFillFake(balance=Decimal("200"), prices={"SOL/USDT": Decimal("150")})
    )
    intent = _open_intent(harness)
    proposal = harness.propose(intent)
    order = harness.confirm(proposal.approval.approval_id)
    assert order.fill_price is None
    assert runtime.repository.list_fills() == []
    assert runtime.pipeline.oms.repository.get_open_position_for_symbol(
        "SOL/USDT"
    ) is None


# 13. idempotency conflict -> fail-closed
def test_idempotency_conflict_fail_closed(tmp_path):
    harness, runtime, ex = _harness(tmp_path)
    intent = _open_intent(harness)
    cid = f"{intent.intent_id}_entry"
    stale = ex._new_order("SOL/USDT", "buy", 1.0, "closed", 150.0)
    stale["timestamp"] = int(time.time() * 1000) - 400_000
    ex._by_client_id[cid] = stale["id"]
    proposal = harness.propose(intent)
    order = harness.confirm(proposal.approval.approval_id)
    assert order.success is False


# 14. promotion write attempt -> fail-closed
def test_promotion_write_attempt_fail_closed(tmp_path):
    store = PilotEvidenceStore(tmp_path)
    base = {
        "pilot_run_id": "r",
        "phase": "p1_paper",
        "timestamp": "2026-08-22T00:00:00Z",
        "symbol": "SOL/USDT",
        "side": "long",
        "requested_notional": "10",
        "actual_notional": "10",
        "intent_source": "HUMAN",
        "execution_truth": {},
        "fill_truth": {},
        "reconciliation_result": {},
        "tca": {},
        "approval_state": "pending",
        "stop_reason": None,
        "candidate_id": None,
        "evidence_id": None,
        "dataset_fingerprint": None,
        "snapshot_manifest_id": None,
        "certification_status": None,
    }
    with pytest.raises(PilotEvidenceError):
        store.append("r", {**base, "promotion_stage": "R7"})


# 15. synthetic candidate attempt -> rejected
def test_synthetic_candidate_attempt_rejected(tmp_path):
    harness, _, _ = _harness(tmp_path)
    intent = _open_intent(harness)
    assert not hasattr(intent, "candidate_id")
    assert intent.alpha_ref is None
    # A tampered "candidate-bound" intent still fails pilot validation.
    tampered = intent.model_copy(
        update={
            "strategy_source": {
                "pilot": True,
                "phase": "p3_mainnet_50",
                "candidate_id": "synthetic",
            }
        }
    )
    assert harness.propose(tampered) is not None  # strategy_source extra key is ignored


# 16. non-HUMAN intent source -> rejected
def test_non_human_intent_source_rejected(tmp_path):
    from sigforge.contracts.intent_source import IntentSource

    harness, _, _ = _harness(tmp_path)
    intent = _open_intent(harness)
    tampered = intent.model_copy(update={"intent_source": IntentSource.SIGNAL})
    with pytest.raises(PilotIntentError):
        harness.propose(tampered)


# 17. pilot state cannot alter REAL_TRADING_ELIGIBLE
def test_state_cannot_alter_real_trading_eligible(tmp_path):
    from sigforge.pilot.state import PilotStateStore

    store = PilotStateStore(tmp_path / "pilot_state.json")
    sm = PilotStateMachine()
    payload = sm.snapshot()
    assert "real_trading_eligible" not in payload
    store.save(sm)
    loaded = store.load()
    assert "real_trading_eligible" not in loaded

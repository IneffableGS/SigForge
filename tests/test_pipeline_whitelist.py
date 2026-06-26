from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer2_factor.schema import FactorRow
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.bridge.whitelist import build_whitelist_snapshot, save_whitelist
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits():
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _intent(symbol: str = "ETH/USDT"):
    return TradeIntent(
        intent_id="i1",
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={"a1": {"bias": "long"}},
        dissent=[],
        thesis_summary="whitelist test",
    )


def test_pipeline_rejects_non_whitelisted_open(tmp_path):
    repo = Repository(tmp_path / "repo.db")
    wl_path = tmp_path / "freqtrade_whitelist.json"
    snapshot = build_whitelist_snapshot(
        [FactorRow(symbol="BTC/USDT", factors={}, composite_score=0.2)],
        profile="live_alpha",
        timeframe="1h",
        max_positions=1,
    )
    save_whitelist(wl_path, snapshot)

    bridge = SignalBridge(tmp_path / "signals.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"ETH/USDT": Decimal("100")})
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="freqtrade",
        signal_bridge=bridge,
        whitelist_enabled=True,
        whitelist_path=wl_path,
    )
    result = pipe._queue_freqtrade_intent(_intent("ETH/USDT"), trace_id="tr1", regime="trend")
    assert result.success is False
    assert "whitelist" in result.message
    assert bridge.list_pending() == []

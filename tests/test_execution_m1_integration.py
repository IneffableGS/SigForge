from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits():
    return RiskLimits(
        max_position_pct=0.08, max_risk_per_trade_pct=0.015, max_daily_loss_pct=0.03,
        max_open_positions=3, approval_timeout_sec=90, price_drift_pct=0.005,
        max_leverage=3, liquidation_buffer_pct=0.2,
    )


def test_full_paper_flow_propose_confirm_protect(tmp_path):
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        risk_guard_v0=True,
        policy_spine_v1=True,
        trading_context=make_paper_trading_context(),
    )

    intent = TradeIntent(
        intent_id="i1", symbol="BTC/USDT", intent_type=IntentType.OPEN_LONG, confidence=0.8,
        # fixture must satisfy its own risk limits: 0.03 * leverage 2 = 6% <= max_position_pct 8%
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.03")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={}, dissent=[], thesis_summary="contract", leverage=2,
    )

    proposal = pipe.propose(intent)
    assert proposal.approval is not None

    order = pipe.confirm_and_execute(proposal.approval.approval_id)
    assert order.success is True
    assert order.leverage == 2
    pos = repo.list_open_positions()[0]
    assert pos.stop_loss_order_id is not None
    assert pos.leverage == 2

    protector = Protector(ex, repo, liquidation_warn_pct=0.05)
    report = protector.run_once()
    assert report["errors"] == []
    assert report["checked"] == 1

    assert list((tmp_path / "audit").glob("audit-*.jsonl"))

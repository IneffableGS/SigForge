from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.position_service import build_position_from_execution
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository


def test_exchange_to_position_to_store(tmp_path):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    store = ExecutionStore(repo, approval_timeout_sec=90)

    # simulate a filled entry on the fake exchange
    order = ex.create_entry_order("BTC/USDT", "buy", "market", Decimal("0.3"))
    assert order["status"] == "closed"

    intent = TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=2,
    )
    result = OrderResult(
        success=True,
        order_id=order["id"],
        fill_price=Decimal(str(order["average"])),
        amount=Decimal("0.3"),
        position_id="pos-1",
        leverage=2,
        liquidation_price=Decimal("55"),
    )
    # T1/Wave C: preview-only — no persistence side effect.
    preview = build_position_from_execution(intent, result, repository=repo)
    assert repo.get_position(preview.position_id) is None
    # Canonical persistence: fill projection (pipeline order: record_fill → recompute).
    repo.record_fill(
        fill_id=order["id"], symbol="BTC/USDT", side="buy", amount=result.amount,
        price=result.fill_price, fee_usdt=Decimal("0"), intent_type="open_long",
        immutable=True,
    )
    repo.recompute_position("BTC/USDT")
    assert store.open_position_count == 1
    reloaded = repo.get_open_position_for_symbol("BTC/USDT")
    assert reloaded is not None
    # Canonical projection is fill-derived: leverage/liquidation are not fill
    # fields and default to the projection contract (1 / None). Risk paths read
    # intent.leverage, not position.leverage (verified in portfolio/order OMS).
    assert reloaded.position_id == "pos-btc_usdt"
    assert reloaded.size == Decimal("0.3")
    assert reloaded.entry_price == Decimal("100")
    assert reloaded.side == "long"
    assert reloaded.leverage == 1
    assert reloaded.liquidation_price is None

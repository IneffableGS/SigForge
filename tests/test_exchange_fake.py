from decimal import Decimal

from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.exchange.fake import FakeExchange


def test_fake_is_exchange_client():
    assert isinstance(FakeExchange(), ExchangeClient)


def test_balance_and_price_defaults():
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    assert ex.fetch_balance_usdt() == Decimal("300")
    assert ex.fetch_ticker_price("BTC/USDT") == Decimal("100")


def test_create_entry_order_returns_filled_market_order():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    order = ex.create_entry_order("BTC/USDT", "buy", "market", Decimal("1"))
    assert order["status"] == "closed"
    assert Decimal(str(order["average"])) == Decimal("100")
    assert order["id"]


def test_stop_loss_and_take_profit_orders_are_open():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    sl = ex.create_stop_loss("BTC/USDT", "sell", Decimal("1"), Decimal("98"))
    tp = ex.create_take_profit("BTC/USDT", "sell", Decimal("1"), Decimal("106"))
    assert ex.order_is_open(sl["id"], "BTC/USDT") is True
    assert ex.order_is_open(tp["id"], "BTC/USDT") is True
    assert ex.order_is_filled(sl["id"], "BTC/USDT") is False


def test_cancel_makes_order_not_open():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    sl = ex.create_stop_loss("BTC/USDT", "sell", Decimal("1"), Decimal("98"))
    ex.cancel_order(sl["id"], "BTC/USDT")
    assert ex.order_is_open(sl["id"], "BTC/USDT") is False


def test_fill_order_marks_filled():
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    sl = ex.create_stop_loss("BTC/USDT", "sell", Decimal("1"), Decimal("98"))
    ex.fill_order(sl["id"])
    assert ex.order_is_filled(sl["id"], "BTC/USDT") is True
    assert ex.order_is_open(sl["id"], "BTC/USDT") is False


def test_fill_conditional_order_applies_reduce_only_position_effect():
    """A filled STOP/TP is a reduce-only fill: it reduces the venue position."""
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("1"))
    assert ex.fetch_position_size("BTC/USDT") == Decimal("1")
    sl = ex.create_stop_loss("BTC/USDT", "sell", Decimal("0.4"), Decimal("98"))
    ex.fill_order(sl["id"])
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0.6")


def test_set_leverage_recorded():
    ex = FakeExchange()
    ex.set_leverage("BTC/USDT", 3)
    assert ex.leverage_calls == [("BTC/USDT", 3)]

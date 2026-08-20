from decimal import Decimal

from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.exchange.binance import BinanceExchange


class _FakeCCXT:
    def __init__(self):
        self.created = []
        self.leverage_set = []

    def fetch_balance(self):
        return {"free": {"USDT": 250.0}}

    def fetch_ticker(self, symbol):
        return {"last": 100.0}

    def amount_to_precision(self, symbol, amount):
        return f"{amount:.3f}"

    def price_to_precision(self, symbol, price):
        return f"{price:.2f}"

    def set_leverage(self, leverage, symbol):
        self.leverage_set.append((leverage, symbol))

    def create_order(self, symbol, type_, side, amount, price=None, params=None):
        order = {"id": f"o{len(self.created)+1}", "status": "closed", "average": price or 100.0}
        self.created.append((symbol, type_, side, amount, price, params))
        return order


def test_binance_is_exchange_client():
    assert isinstance(BinanceExchange(client=_FakeCCXT()), ExchangeClient)


def test_fetch_balance_and_price():
    ex = BinanceExchange(client=_FakeCCXT())
    assert ex.fetch_balance_usdt() == Decimal("250.0")
    assert ex.fetch_ticker_price("BTC/USDT") == Decimal("100.0")


def test_precision_helpers():
    ex = BinanceExchange(client=_FakeCCXT())
    assert ex.amount_to_precision("BTC/USDT", Decimal("0.123456")) == Decimal("0.123")
    assert ex.price_to_precision("BTC/USDT", Decimal("100.129")) == Decimal("100.13")


def test_set_leverage_delegates_to_client():
    fake = _FakeCCXT()
    ex = BinanceExchange(client=fake)
    ex.set_leverage("BTC/USDT", 3)
    assert fake.leverage_set == [(3, "BTC/USDT")]


def test_create_entry_market_order_passes_client_order_id():
    fake = _FakeCCXT()
    ex = BinanceExchange(client=fake)
    order = ex.create_entry_order("BTC/USDT", "buy", "market", Decimal("1"), client_order_id="c1")
    assert order["id"] == "o1"
    symbol, type_, side, amount, price, params = fake.created[0]
    assert type_ == "market"
    assert params["newClientOrderId"] == "c1"


def test_resolve_fill_uses_venue_average_and_fee():
    class _Venue:
        def fetch_order(self, order_id, symbol):
            return {"id": order_id, "average": 86.90, "price": None, "fee": None}

        def fetch_my_trades(self, symbol, limit=None):
            return [
                {
                    "order": "233903172951",
                    "price": 86.90,
                    "fee": {"currency": "USDT", "cost": 0.0047795},
                }
            ]

    ex = BinanceExchange(client=_Venue())
    avg, fee = ex.resolve_fill("SOL/USDT:USDT", "233903172951")
    assert avg == Decimal("86.90")
    assert fee == Decimal("0.0047795")


def test_resolve_fill_falls_back_to_zero_when_venue_unavailable():
    class _Venue:
        def fetch_order(self, order_id, symbol):
            raise RuntimeError("venue unavailable")

        def fetch_my_trades(self, symbol, limit=None):
            raise RuntimeError("venue unavailable")

    ex = BinanceExchange(client=_Venue())
    avg, fee = ex.resolve_fill("SOL/USDT:USDT", "x")
    assert avg == Decimal("0")
    assert fee == Decimal("0")

"""C: Shadow Trading Framework tests (virtual only, zero execution)."""

from __future__ import annotations

from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.shadow_trading import ShadowTradingService


def test_open_mark_close_pnl(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "shadow.db")
    svc = ShadowTradingService(ledger=ledger)
    svc.open("BTC/USDT", price=100.0, qty=1.0, family="trend")
    assert svc.mark("BTC/USDT", price=110.0) == 10.0
    result = svc.close("BTC/USDT", price=110.0, regime="trending")
    assert result is not None
    assert result["pnl"] == 10.0
    assert result["return_pct"] == 0.1
    assert result["family"] == "trend"
    assert svc.snapshot() == []


def test_multiple_symbols_independent() -> None:
    svc = ShadowTradingService()
    svc.open("BTC/USDT", price=100.0, qty=1.0)
    svc.open("ETH/USDT", price=2000.0, qty=2.0)
    svc.mark("BTC/USDT", price=110.0)
    assert svc.mark("ETH/USDT", price=2100.0) == 200.0
    snap = {s["symbol"]: s["unrealized_pnl"] for s in svc.snapshot()}
    assert snap == {"BTC/USDT": 10.0, "ETH/USDT": 200.0}


def test_open_duplicate_rejected() -> None:
    svc = ShadowTradingService()
    svc.open("BTC/USDT", price=100.0, qty=1.0)
    try:
        svc.open("BTC/USDT", price=100.0, qty=1.0)
        raise AssertionError("duplicate open must raise")
    except ValueError:
        pass


def test_ledger_records_shadow_alpha(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "shadow.db")
    svc = ShadowTradingService(ledger=ledger)
    svc.open("BTC/USDT", price=100.0, qty=1.0)
    svc.close("BTC/USDT", price=110.0, regime="ranging")
    records = ledger.by_kind("shadow_alpha")
    assert len(records) == 1
    payload = records[0]["payload"]
    assert payload["return_pct"] == 0.1
    assert payload["pnl"] == 10.0
    assert records[0]["regime"] == "ranging"


def test_price_fn_source_no_order_calls() -> None:
    from sigforge.layer5_execution.exchange.fake import FakeExchange

    ex = FakeExchange(prices={"BTC/USDT": 100.0})
    order_calls = []
    original = ex.create_entry_order

    def _counting(*args, **kwargs):
        order_calls.append(args)
        return original(*args, **kwargs)

    ex.create_entry_order = _counting  # type: ignore[method-assign]
    svc = ShadowTradingService(price_fn=lambda s: ex.fetch_ticker_price(s))
    svc.open("BTC/USDT", qty=1.0)  # price from real (fake) market
    assert svc.mark("BTC/USDT") is not None
    svc.close("BTC/USDT")
    assert order_calls == []  # zero OMS/exchange order calls


def test_close_missing_symbol_returns_none() -> None:
    svc = ShadowTradingService()
    assert svc.close("NOPE", price=1.0) is None

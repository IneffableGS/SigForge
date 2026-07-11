from __future__ import annotations

from types import SimpleNamespace

from sigforge.cli.symbol_picker import all_universe_symbols, normalize_user_symbol, top_symbols_by_volume


def test_normalize_user_symbol_variants():
    assert normalize_user_symbol("sol") == "SOL/USDT"
    assert normalize_user_symbol("SOL/USDT") == "SOL/USDT"
    assert normalize_user_symbol("solusdt") == "SOL/USDT"
    assert normalize_user_symbol("BTC/USDT:USDT") == "BTC/USDT"


def test_top_symbols_by_volume_sorts_by_ticker_cache(monkeypatch):
    class FakeSvc:
        def load_filtered_symbols(self):
            return ["BTC/USDT", "ETH/USDT", "SOL/USDT"]

        def ticker_volumes(self):
            return {"BTC/USDT": 100.0, "ETH/USDT": 500.0, "SOL/USDT": 200.0}

        def refresh(self, *, fetch_tickers=True):
            _ = fetch_tickers
            return self.load_filtered_symbols()

    monkeypatch.setattr(
        "sigforge.cli.symbol_picker.universe_service_for",
        lambda _app: FakeSvc(),
    )
    top = top_symbols_by_volume(SimpleNamespace(settings=None), limit=2)
    assert top == ["ETH/USDT", "SOL/USDT"]


def test_all_universe_symbols(monkeypatch):
    class FakeSvc:
        def load_filtered_symbols(self):
            return ["BTC/USDT", "ETH/USDT"]

        def refresh(self, *, fetch_tickers=True):
            _ = fetch_tickers
            return ["BTC/USDT"]

    monkeypatch.setattr(
        "sigforge.cli.symbol_picker.universe_service_for",
        lambda _app: FakeSvc(),
    )
    assert all_universe_symbols(SimpleNamespace(settings=None)) == ["BTC/USDT", "ETH/USDT"]

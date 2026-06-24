from sigforge.application.symbols.registry import SymbolRegistry


def test_registry_merges_watchlist_and_favorites(tmp_path):
    reg = SymbolRegistry(
        watchlist=["BTC/USDT"],
        favorites_path=tmp_path / "watchlist.json",
        markets_cache_path=tmp_path / "markets.json",
    )
    reg.add_favorite("SOL/USDT")
    syms = reg.list_symbols()
    assert "BTC/USDT" in syms
    assert "SOL/USDT" in syms


def test_registry_filter_markets(tmp_path):
    reg = SymbolRegistry(
        watchlist=["BTC/USDT"],
        favorites_path=tmp_path / "watchlist.json",
        markets_cache_path=tmp_path / "markets.json",
    )
    reg._write_markets_cache(["BTC/USDT", "ETH/USDT", "SOL/USDT"])  # noqa: SLF001
    out = reg.fetch_markets(search="SOL", limit=10)
    assert out == ["SOL/USDT"]

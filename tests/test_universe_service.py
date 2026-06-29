import json

from sigforge.core.config.settings import SigForgeSettings, UniverseSettings
from sigforge.layer0_universe.service import UniverseService


def test_universe_list_from_cache(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = SigForgeSettings(universe=UniverseSettings(mode="universe"))
    svc = UniverseService(settings, data_dir)
    cache = svc.markets_cache_path()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(
        json.dumps(
            {
                "symbols": ["BTC/USDT", "ETH/USDT", "SOL/USDT"],
                "raw_count": 5,
            }
        ),
        encoding="utf-8",
    )
    result = svc.list_symbols(limit=2, offset=0)
    assert result.total == 3
    assert result.symbols == ["BTC/USDT", "ETH/USDT"]
    assert result.mode == "universe"


def test_universe_resolve_single_mode():
    settings = SigForgeSettings(
        universe=UniverseSettings(mode="single", symbol="SOL/USDT"),
    )
    svc = UniverseService(settings, "/tmp/data")
    assert svc.resolve_symbols() == ["SOL/USDT"]


def test_universe_stats_from_cache(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = SigForgeSettings(universe=UniverseSettings(mode="universe"))
    svc = UniverseService(settings, data_dir)
    cache = svc.markets_cache_path()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(
        json.dumps({"symbols": ["BTC/USDT", "ETH/USDT"], "raw_count": 10, "cached_at": "t0"}),
        encoding="utf-8",
    )
    ticker = svc.ticker_cache_path()
    ticker.parent.mkdir(parents=True, exist_ok=True)
    ticker.write_text(
        json.dumps({"volumes": {"BTC/USDT": 1e9, "ETH/USDT": 5e8}}),
        encoding="utf-8",
    )
    stats = svc.stats()
    assert stats.after_filters == 2
    assert stats.total_markets == 10
    assert stats.cached_at == "t0"


def test_universe_load_filtered_symbols_refresh_fallback(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = SigForgeSettings(
        symbols=["BTC/USDT", "ETH/USDT"],
        universe=UniverseSettings(mode="universe"),
    )
    svc = UniverseService(settings, data_dir)

    def _boom(*_a, **_k):
        raise TimeoutError("network down")

    monkeypatch.setattr(svc, "refresh", _boom)
    assert svc.load_filtered_symbols() == ["BTC/USDT", "ETH/USDT"]

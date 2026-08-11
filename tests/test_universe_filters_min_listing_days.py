"""P0-C Step A: min_listing_days filter (TDD).

- apply_universe_filters honors listing_dates (ms epoch) vs min_listing_days;
  symbols without a listing date are KEPT (no false exclusion);
  default (min_listing_days=0 / no dates) behavior unchanged.
- UniverseService.refresh extracts onboardDate into the cache and persists it;
  load_filtered_symbols re-applies the filter from the cached dates.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sigforge.core.config.settings import SigForgeSettings, UniverseSettings
from sigforge.layer0_universe.filters import apply_universe_filters
from sigforge.layer0_universe.service import UniverseService


def _ms(days_ago: float) -> float:
    return (
        datetime.now(timezone.utc) - timedelta(days=days_ago)
    ).timestamp() * 1000.0


def _settings(min_listing_days: int) -> SigForgeSettings:
    return SigForgeSettings(
        universe=UniverseSettings(
            mode="universe",
            market_type="spot",
            filters={
                "min_volume_24h_usdt": 0.0,
                "min_listing_days": min_listing_days,
                "max_symbols": 100,
            },
        )
    )


def test_apply_universe_filters_min_listing_days() -> None:
    filters = _settings(7).universe.filters
    symbols = ["OLD/USDT", "NEW/USDT", "UNKNOWN/USDT"]
    dates = {"OLD/USDT": _ms(30), "NEW/USDT": _ms(1)}
    kept = apply_universe_filters(
        symbols, filters=filters, listing_dates=dates
    )
    assert "OLD/USDT" in kept
    assert "NEW/USDT" not in kept   # too new
    assert "UNKNOWN/USDT" in kept   # missing date -> keep (no false exclusion)


def test_apply_universe_filters_default_unchanged() -> None:
    filters = _settings(0).universe.filters
    symbols = ["NEW/USDT", "OLD/USDT"]
    dates = {"NEW/USDT": _ms(1), "OLD/USDT": _ms(30)}
    kept = apply_universe_filters(symbols, filters=filters, listing_dates=dates)
    assert kept == ["NEW/USDT", "OLD/USDT"]  # min_listing_days=0 -> no date filter


def test_refresh_persists_and_applies_listing_dates(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = _settings(7)
    svc = UniverseService(settings, data_dir)

    class _FakeEx:
        def load_markets(self):
            return {
                "OLD/USDT": {"quote": "USDT", "active": True, "spot": True,
                             "info": {"onboardDate": _ms(30)}},
                "NEW/USDT": {"quote": "USDT", "active": True, "spot": True,
                             "info": {"onboardDate": _ms(1)}},
                "UNKNOWN/USDT": {"quote": "USDT", "active": True, "spot": True,
                                 "info": {}},
            }

        def fetch_tickers(self):
            return {
                "OLD/USDT": {"quoteVolume": 1e9},
                "NEW/USDT": {"quoteVolume": 1e9},
                "UNKNOWN/USDT": {"quoteVolume": 1e9},
            }

    monkeypatch.setattr(svc, "_fetch_exchange", lambda: _FakeEx())
    result = svc.refresh(fetch_tickers=True)
    assert "OLD/USDT" in result
    assert "NEW/USDT" not in result
    assert "UNKNOWN/USDT" in result
    cache = json.loads(svc.markets_cache_path().read_text(encoding="utf-8"))
    assert "listing_dates" in cache
    assert "NEW/USDT" in cache["listing_dates"]

    # load_filtered_symbols re-applies the filter from cached dates
    again = svc.load_filtered_symbols()
    assert "NEW/USDT" not in again
    assert "OLD/USDT" in again

"""Focused slice: Spot vs Binance Futures canonical data-path (offline).

Covers the confirmed futures data-path fix only. No network, no H03 LOCK,
no real dataset, no H03 Admission re-audit. Static fixtures only.

1. existing Spot path remains valid
2. Futures path selects Binance Futures (real CCXT futures configuration)
3. Futures acquisition manifest reports Futures
4. Futures dataset identity does not contain binance-spot
5. provider / venue / market_type are internally consistent
6. H03 SOLUSDT Futures profile resolves correctly
7. ambiguous/unsupported market profile fails closed
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application import research_market as rm
from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    persist_dataset,
)
from sigforge.application.closed_candle_acquisition import (
    acquire_closed_candle_window,
    build_acquisition_manifest,
)
from sigforge.application.h03_research_market_profile import h03_market_profile
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource


HOUR = 3_600_000


def _bars(n: int = 5, *, start_ms: int = 1_700_000_000_000) -> list[dict]:
    return [
        {
            "timestamp": start_ms + i * HOUR,
            "open": 100.0 + i,
            "high": 101.0 + i,
            "low": 99.0 + i,
            "close": 100.5 + i,
            "volume": 1.0,
        }
        for i in range(n)
    ]


def _intent(tmp_path: Path, **overrides) -> ResearchIntent:
    values = dict(
        hypothesis_id="H03",
        symbol="SOL/USDT",
        timeframe="1h",
        bars=120,
        run_root=tmp_path / "run",
        producer_identity="futures-fix-test-v1",
    )
    values.update(overrides)
    return ResearchIntent(**values)


class _StubSource:
    source_id = "stub_ohlcv"

    def __init__(self, bars: list[dict], *, observed_at_ms: int) -> None:
        self._bars = bars
        self._observed = observed_at_ms

    async def fetch(self, query):
        return [b for b in self._bars if query.since is None or int(b["timestamp"]) >= query.since][: query.limit]

    async def fetch_server_time_ms(self) -> int:
        return self._observed


# 1. existing Spot path remains valid (backward compatible default)
def test_1_spot_default_preserved(tmp_path: Path) -> None:
    bars = _bars()
    dataset = persist_dataset(bars, run_root=tmp_path / "run", intent=_intent(tmp_path))
    assert dataset["dataset_ref"].startswith("binance-spot-solusdt-1h-")
    assert dataset["manifest"]["venue"] == "binance_spot_public"
    assert dataset["manifest"]["market"] == "spot"
    assert "binance-futures" not in dataset["dataset_ref"]


# 2. Futures path selects Binance Futures (real CCXT futures configuration)
def test_2_futures_selects_real_futures_source() -> None:
    src = rm.make_ohlcv_source("futures", testnet=False)
    assert isinstance(src, CcxtOHLCVSource)
    assert src.market_type == "future"
    opts = src._exchange.options or {}
    assert opts.get("defaultType") == "future"


# 3. Futures acquisition manifest reports Futures
def test_3_futures_acquisition_manifest_reports_futures() -> None:
    manifest = build_acquisition_manifest(
        symbol="SOL/USDT",
        timeframe="1h",
        start_ms=1_700_000_000_000,
        end_ms=1_700_000_000_000 + 5 * HOUR,
        observed_at_ms=1_700_000_000_000 + 6 * HOUR,
        started_at_ms=1_700_000_000_000 + 6 * HOUR,
        completed_at_ms=1_700_000_000_000 + 6 * HOUR,
        raw_bars=5,
        exclusions={"excluded_unclosed_tail": 0, "excluded_out_of_window": 0},
        facts={
            "accepted_bars": 5,
            "first_accepted_ts_ms": 1_700_000_000_000,
            "last_accepted_ts_ms": 1_700_000_000_000 + 4 * HOUR,
            "last_accepted_close_time_ms": 1_700_000_000_000 + 5 * HOUR,
            "missing_intervals": 0,
        },
        source_id="ccxt_ohlcv",
        market="futures",
    )
    assert manifest["provider"] == "ccxt-binance-futures-public"
    assert manifest["venue"] == "binance_futures_public"
    assert manifest["market_type"] == "future"
    assert manifest["market"] == "futures"


# 4. Futures dataset identity does not contain binance-spot
def test_4_futures_dataset_ref_has_no_spot(tmp_path: Path) -> None:
    bars = _bars()
    dataset = persist_dataset(
        bars, run_root=tmp_path / "run", intent=_intent(tmp_path), market="futures"
    )
    assert dataset["dataset_ref"].startswith("binance-futures-solusdt-1h-")
    assert "binance-spot" not in dataset["dataset_ref"]
    assert "binance-spot" not in json.dumps(dataset["manifest"], sort_keys=True)


# 5. provider / venue / market_type are internally consistent
@pytest.mark.parametrize("market", ["spot", "futures"])
def test_5_provider_venue_market_type_consistent(market: str) -> None:
    assert rm.provider_for(market) == (
        "ccxt-binance-spot-public" if market == "spot" else "ccxt-binance-futures-public"
    )
    assert rm.venue_for(market) == (
        "binance_spot_public" if market == "spot" else "binance_futures_public"
    )
    assert rm.manifest_market_type_for(market) == ("spot" if market == "spot" else "future")
    assert rm.dataset_prefix_for(market) == (
        "binance-spot" if market == "spot" else "binance-futures"
    )


# 6. H03 SOLUSDT Futures profile resolves correctly
def test_6_h03_solusdt_futures_profile_resolves(tmp_path: Path) -> None:
    profile = h03_market_profile()
    assert profile["research_unit_id"] == "H03-SOL-1H-V1"
    assert profile["symbol_canonical"] == "SOLUSDT"
    assert profile["market"] == "usdt-m-futures"
    # The Tier-1 futures market maps to the generic futures data-path.
    bars = _bars()
    dataset = persist_dataset(
        bars,
        run_root=tmp_path / "run",
        intent=_intent(tmp_path, symbol="SOL/USDT"),
        market="futures",
    )
    assert dataset["dataset_ref"].startswith("binance-futures-solusdt-1h-")
    assert dataset["manifest"]["venue"] == "binance_futures_public"


# 7. ambiguous/unsupported market profile fails closed
def test_7_ambiguous_market_fails_closed() -> None:
    with pytest.raises(rm.MarketProfileError):
        rm.resolve_market("perp-unknown-venue")
    with pytest.raises(rm.MarketProfileError):
        rm.resolve_market("")
    with pytest.raises(rm.MarketProfileError):
        rm.resolve_market(None, default=None)
    with pytest.raises(rm.MarketProfileError):
        rm.make_ohlcv_source("perp-unknown-venue")
    # explicit-vs-source conflict fails closed (no silent relabelling)
    src = rm.make_ohlcv_source("futures", testnet=False)
    with pytest.raises(rm.MarketProfileError):
        rm.resolve_market("spot", source=src)


def test_acquire_window_threads_market() -> None:
    import asyncio

    bars = _bars(6)
    observed = bars[0]["timestamp"] + 6 * HOUR
    result = asyncio.run(
        acquire_closed_candle_window(
            source=_StubSource(bars, observed_at_ms=observed),  # type: ignore[arg-type]
            symbol="SOL/USDT",
            timeframe="1h",
            start_ms=bars[0]["timestamp"],
            end_ms=bars[0]["timestamp"] + 6 * HOUR,
            market="futures",
        )
    )
    assert result["market"] == "futures"
    assert result["acquisition_manifest"]["provider"] == "ccxt-binance-futures-public"
    assert result["acquisition_manifest"]["venue"] == "binance_futures_public"
    assert result["acquisition_manifest"]["market_type"] == "future"

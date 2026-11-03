"""R0: data completion adversarial audit (VERIFIED vs DATA_INSUFFICIENT)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.layer7_evolution.research.governance import venue_cost_verified_from_provider
from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)
from sigforge.layer7_evolution.research.snapshot import (
    load_snapshot_manifest,
    resolve_research_paths,
)


@pytest.mark.skipif(
    not Path("data/phase10c/funding/manifest.json").exists(),
    reason="requires local funding manifest (gitignored; absent in fresh CI checkout)",
)
def test_funding_history_is_verified_with_provenance() -> None:
    manifest = json.loads(Path("data/phase10c/funding/manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 19
    for sym, meta in manifest.items():
        assert meta["source"] == "binance_fapi_fundingRate"
        assert meta["rows"] >= 1700  # extended history (2025-01 -> 2026-08)
        assert meta["first"] <= "2025-01-02"
        assert meta["last"] >= "2026-08-20"


def test_l1_spread_remains_data_insufficient_and_no_proxy() -> None:
    store = MicrostructureStore("data/orderbook_timeseries.db")
    assert store.count() == 0  # no real historical data layer yet
    assert venue_cost_verified_from_provider(
        StoreSpreadProvider(store), symbol="BTC/USDT", probe_ts_ms=[1]
    ) is False
    # no high-low / fixed-spread proxy in the TCA chain
    tca = Path("src/sigforge/layer7_evolution/alpha/tca_record.py").read_text(encoding="utf-8")
    assert "high" not in tca.lower().split("proxy")[0] or "never high-low proxy" in tca
    assert "spread_bps=Decimal(\"0\")" not in tca


def test_live_acquisition_path_has_no_l1_primitive() -> None:
    """The live data path stays realtime-only; historical data layer lives in the
    dedicated R2-L1 acquisition module, which fails closed without data."""
    ws = Path("src/sigforge/layer1_data/sources/orderbook/binance_ws.py").read_text(
        encoding="utf-8"
    )
    assert "diffDepth" in ws  # realtime only
    acquisition = Path("src/sigforge/layer7_evolution/alpha/acquisition.py").read_text(
        encoding="utf-8"
    )
    assert "bookTicker" not in acquisition
    assert "depth" not in acquisition
    l1_module = Path(
        "src/sigforge/layer7_evolution/research/book_ticker_acquisition.py"
    ).read_text(encoding="utf-8")
    assert "TARDIS_BOOK_TICKER" in l1_module
    assert "TARDIS_API_KEY" in l1_module  # fail-closed download guard


def test_l1_acquisition_download_fails_closed_without_key(tmp_path) -> None:
    from sigforge.layer7_evolution.research.book_ticker_acquisition import (
        L1AcquisitionError,
        download_tardis_book_ticker,
    )

    with pytest.raises(L1AcquisitionError):
        download_tardis_book_ticker(
            symbol="BTCUSDT",
            ts_ms=1735689600000,
            out_path=tmp_path / "x.csv.gz",
            api_key=None,
        )
    assert not (tmp_path / "x.csv.gz").exists()


@pytest.mark.skipif(
    not Path("data/phase10c/snapshots/r0-20260821/manifest.json").exists(),
    reason="requires local immutable snapshot (gitignored; absent in fresh CI checkout)",
)
def test_snapshot_is_immutable_and_reproducible() -> None:
    manifest1 = load_snapshot_manifest("data/phase10c/snapshots/r0-20260821")
    manifest2 = load_snapshot_manifest("data/phase10c/snapshots/r0-20260821")
    assert manifest1["fingerprint"] == manifest2["fingerprint"]
    klines_path, funding_path, panel_db = resolve_research_paths("data/phase10c/snapshots/r0-20260821")
    assert klines_path.exists() and funding_path.exists() and panel_db.exists()


def test_venue_cost_verified_chain_returns_true_only_with_real_data() -> None:
    class _Real:
        def spread_bps(self, *, symbol, ts_ms):
            return Decimal("2")

    assert venue_cost_verified_from_provider(_Real(), symbol="BTC/USDT", probe_ts_ms=[1, 2, 3]) is True

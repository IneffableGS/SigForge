"""Wave N P1 - Production Alpha Provider (real factor panel -> signals).

Read-only: no governance writes; fail-closed (no data -> []); never produces
expected_edge_bps.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sigforge.layer7_evolution.alpha.production_provider import (
    ProductionAlphaProvider,
    build_production_alpha_provider,
    produce_from_panel_store,
)


def _seed_store(tmp_path: Path, symbol: str = "BTC/USDT"):
    from sigforge.layer2_factor.store import FactorPanelStore

    store = FactorPanelStore(tmp_path / "factor_panel.db")
    store.upsert_factors(
        ts="2026-08-10T00:00:00Z",
        exchange="binance_futures",
        symbol=symbol,
        factors={
            "ob_imbalance": 0.5,
            "ob_microprice_dev": 20.0,
            "ob_spread_bps": -2.0,
            "ob_depth_slope": 0.6,
            "ob_tob_concentration": 0.3,
        },
    )
    return store


def test_produce_from_panel_store_returns_signal(tmp_path: Path) -> None:
    store = _seed_store(tmp_path)
    signals = produce_from_panel_store(
        store,
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    )
    assert len(signals) == 1
    signal = signals[0]
    assert signal.symbol == "BTC/USDT"
    assert signal.horizon == 12
    assert signal.expected_edge_bps is None
    assert signal.data_provenance["as_of_ts"] == "2026-08-10T00:00:00Z"
    assert signal.data_provenance["store"] == str(store.path)


def test_produce_empty_store_fail_closed(tmp_path: Path) -> None:
    from sigforge.layer2_factor.store import FactorPanelStore

    store = FactorPanelStore(tmp_path / "empty.db")
    assert produce_from_panel_store(
        store,
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    ) == []


def test_produce_symbol_missing_fail_closed(tmp_path: Path) -> None:
    store = _seed_store(tmp_path, symbol="ETH/USDT")
    assert produce_from_panel_store(
        store,
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    ) == []


def test_provider_callable(tmp_path: Path) -> None:
    store = _seed_store(tmp_path)
    provider = ProductionAlphaProvider(
        factor_store=store,
        config_fingerprint="cfp",
    )
    signals = provider("BTC/USDT", 12, "trending")
    assert len(signals) == 1
    assert signals[0].alpha_ref
    assert signals[0].expected_edge_bps is None


def test_provider_config_fingerprint_stable(tmp_path: Path) -> None:
    store = _seed_store(tmp_path)
    provider = ProductionAlphaProvider(
        factor_store=store,
        config_fingerprint="cfp",
    )
    a = provider("BTC/USDT", 12, "trending")
    b = provider("BTC/USDT", 12, "ranging")
    assert a[0].config_fingerprint == b[0].config_fingerprint == "cfp"


def test_build_provider_with_existing_store(tmp_path: Path) -> None:
    store = _seed_store(tmp_path)
    app = SimpleNamespace(data_dir=str(tmp_path), settings=None)
    provider = build_production_alpha_provider(app, profile=None)
    assert provider is not None
    signals = provider("BTC/USDT", 12, "trending")
    assert len(signals) == 1


def test_build_provider_missing_store_returns_none(tmp_path: Path) -> None:
    app = SimpleNamespace(data_dir=str(tmp_path / "empty"), settings=None)
    assert build_production_alpha_provider(app, profile=None) is None


def test_no_edge_derivation(tmp_path: Path) -> None:
    store = _seed_store(tmp_path)
    signals = produce_from_panel_store(
        store,
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint="cfp",
    )
    assert signals[0].expected_edge_bps is None
    assert "expected_edge_bps" not in signals[0].to_dict().get("factors", {})

"""Tests for shared-capital multi-asset portfolio engine and historical precision registry."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer7_evolution.research.historical_precision import (
    HistoricalPrecisionRecord,
    HistoricalPrecisionRegistry,
    RC1_PRECISION_BLOCKED_SYMBOLS,
    STATUS_BLOCKED_FUTURE_ONLY,
    STATUS_BLOCKED_MISSING,
    STATUS_VERIFIED_HISTORICAL,
    audit_universe_historical_precision,
)
from sigforge.layer7_evolution.research.shared_capital_portfolio import (
    AssetBarPanel,
    SharedPortfolioSpec,
    run_shared_capital_portfolio,
)


def _panel(symbol: str, close: np.ndarray, *, volume: float = 1_000_000.0) -> AssetBarPanel:
    open_ = np.concatenate([[close[0]], close[:-1] * 1.0005])
    high = np.maximum(open_, close) * 1.005
    low = np.minimum(open_, close) * 0.995
    vol = np.full(len(close), volume, dtype=np.float64)
    return AssetBarPanel(symbol=symbol, open=open_, high=high, low=low, close=close, volume=vol)


def test_historical_precision_registry_blocks_missing_and_future_only_snapshots():
    t_start = 1_788_220_800_000  # 2026-09-01 UTC
    t_end = 1_796_083_200_000    # 2026-12-01 UTC
    t_future = 1_797_000_000_000

    reg = HistoricalPrecisionRegistry(
        [
            HistoricalPrecisionRecord(
                symbol="BTCUSDT",
                effective_from_ms=t_start - 86_400_000,
                effective_until_ms=None,
                tick_size=0.1,
                qty_step=0.001,
                min_qty=0.001,
                min_notional=5.0,
                source="archived_exchange_info",
            ),
            HistoricalPrecisionRecord(
                symbol="AAVEUSDT",
                effective_from_ms=t_future,
                effective_until_ms=None,
                tick_size=0.01,
                qty_step=0.1,
                min_qty=0.1,
                min_notional=5.0,
                source="live_snapshot_only",
            ),
        ]
    )

    audit = audit_universe_historical_precision(
        ["BTCUSDT", *RC1_PRECISION_BLOCKED_SYMBOLS],
        window_start_ms=t_start,
        window_end_ms=t_end,
        registry=reg,
    )
    assert audit["admitted_symbols"] == ["BTCUSDT"]
    assert audit["resolutions"]["BTCUSDT"]["status"] == STATUS_VERIFIED_HISTORICAL
    # Future-only snapshot MUST NOT backfill past historical window!
    assert audit["resolutions"]["AAVEUSDT"]["status"] == STATUS_BLOCKED_FUTURE_ONLY
    assert audit["resolutions"]["1000PEPEUSDT"]["status"] == STATUS_BLOCKED_MISSING
    assert audit["blocked_count"] == len(RC1_PRECISION_BLOCKED_SYMBOLS)
    assert audit["backfill_prohibited"] is True


def test_shared_capital_portfolio_unified_cash_funding_partial_fills_and_causality():
    n = 96
    bar_ms = 3_600_000
    ts = [1_750_000_000_000 + i * bar_ms for i in range(n)]
    t_arr = np.arange(n, dtype=np.float64)
    btc_close = 100.0 * np.exp(0.0015 * t_arr + 0.01 * np.sin(t_arr / 5.0))
    eth_close = 50.0 * np.exp(-0.0010 * t_arr + 0.015 * np.cos(t_arr / 4.0))

    # Deliberately tight volume on ETH to trigger liquidity-capped partial fills.
    panels = {
        "BTCUSDT": _panel("BTCUSDT", btc_close, volume=5000.0),
        "ETHUSDT": _panel("ETHUSDT", eth_close, volume=500.0),
    }
    signals = {
        "BTCUSDT": np.where(t_arr >= 24, 1.0, 0.0),
        "ETHUSDT": np.where(t_arr >= 24, -1.0, 0.0),
    }

    # Explicit 8h funding schedule covering [ts[0], ts[-1]].
    settle_ts = [t for idx, t in enumerate(ts) if idx % 8 == 0]
    funding_rates = {
        "BTCUSDT": [(t, 0.0001) for t in settle_ts],  # long pays
        "ETHUSDT": [(t, 0.0002) for t in settle_ts],  # short receives
    }
    calendar = {"BTCUSDT": settle_ts, "ETHUSDT": settle_ts}

    reg = HistoricalPrecisionRegistry(
        [
            HistoricalPrecisionRecord("BTCUSDT", ts[0] - bar_ms, None, 0.1, 0.001, 0.001, 5.0),
            HistoricalPrecisionRecord("ETHUSDT", ts[0] - bar_ms, None, 0.01, 0.01, 0.01, 5.0),
        ]
    )

    spec = SharedPortfolioSpec(
        symbols=("BTCUSDT", "ETHUSDT"),
        bar_hours=1.0,
        initial_equity=100_000.0,
        weighting_mode="inverse_vol",
        vol_window=24,
        max_gross_leverage=1.0,
        max_net_exposure=0.5,
        max_weight_per_asset=0.6,
        rebalance_threshold=0.02,
        fee_bps=5.0,
        slippage_bps=3.5,
        max_volume_participation=0.10,
        liquidate_at_end=True,
        require_historical_precision=True,
        n_boot=20,
    )

    res = run_shared_capital_portfolio(
        ts,
        panels,
        signals,
        spec,
        funding_rates=funding_rates,
        settlement_calendar=calendar,
        precision_registry=reg,
        number_of_trials=5,
    )
    assert res["stat_kind"] == "EXPLORATORY"
    assert res["authorizes_orders"] is False
    assert res["execution_timing"]["same_bar_close_fill"] is False
    assert res["summary"]["fills"] > 0
    assert res["summary"]["partial_fills"] > 0  # ETH volume cap exercised!
    assert res["summary"]["terminal_liquidation_fills"] == 2
    assert res["summary"]["terminal_liquidation_cost_usdt"] > 0
    assert res["summary"]["total_fees_usdt"] > 0
    assert res["summary"]["total_slippage_usdt"] > 0
    assert res["summary"]["max_gross_exposure_observed"] <= spec.max_gross_leverage + 0.05
    assert res["funding_diagnostics"]["status"] == "COMPLETE"
    assert res["funding_diagnostics"]["funding_interval_source"] == "explicit_schedule"
    assert res["funding_diagnostics"]["settlement_event_count"] > 0
    # Signed funding reconciliation: BTC long paid (-), ETH short received (+).
    btc_f = sum(e["cashflow_usdt"] for e in res["funding_events"] if e["symbol"] == "BTCUSDT")
    eth_f = sum(e["cashflow_usdt"] for e in res["funding_events"] if e["symbol"] == "ETHUSDT")
    assert btc_f < 0.0 and eth_f > 0.0
    assert res["summary"]["total_funding_usdt"] == pytest.approx(btc_f + eth_f, abs=1e-9)

    # Strict next-bar-open causality check: every regular fill executes strictly after its decision bar.
    for fl in res["fills"]:
        if fl.get("reason") != "terminal_liquidation":
            assert fl["fill_ts_ms"] > fl["decision_ts_ms"]
            assert fl["fill_ts_ms"] == fl["visible_ts_ms"]

    # Missing historical precision MUST fail closed when require_historical_precision=True.
    empty_reg = HistoricalPrecisionRegistry([])
    with pytest.raises(ValueError, match="BLOCKED_MISSING_HISTORICAL_PRECISION"):
        run_shared_capital_portfolio(
            ts, panels, signals, spec, precision_registry=empty_reg
        )

    # Calendar mismatch MUST fail closed.
    bad_cal = {"BTCUSDT": settle_ts[:-1], "ETHUSDT": settle_ts}
    with pytest.raises(ValueError, match="CALENDAR_MISMATCH"):
        run_shared_capital_portfolio(
            ts, panels, signals, spec, funding_rates=funding_rates, settlement_calendar=bad_cal, precision_registry=reg
        )

"""Isolated tests for Gianluca Wave Expectancy compounding sizing, Binance brackets, persistence & REST API.

Zero access to real local SQLite databases; every test uses synthetic OHLCV fixtures and ``tmp_path``.
"""

from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application import gianluca_wave_service as gws
from sigforge.application.factory import build_paper_app
from sigforge.indicators.series import OHLCVSeries
from sigforge.layer7_evolution.research.gianluca_wave_expectancy import (
    DEFAULT_BINANCE_PERP_CONSTRAINTS,
    CompoundingSizingConfig,
    DirectionMode,
    DrawdownBasis,
    EquityMode,
    ExecutionCostConfig,
    ExpectancyStrategyConfig,
    LeverageBracketTier,
    LocalPerpetualDataset,
    PerpetualVenueConstraint,
    VolumeFilterMode,
    compute_dynamic_isolated_leverage,
    compute_effective_equity,
    default_min_intraday_bars,
    resolve_leverage_bracket,
    run_expectancy_backtest,
)

HOUR_MS = 3_600_000
API_KEY = "test-gw-key"


def _make_clean_trending_ohlcv(
    *,
    n_days: int = 32,
    base_price: float = 100.0,
    seed: int = 11,
    drift_per_day: float = 2.0,
    vol_scale: float = 1.0,
    start_ts_ms: int = 1_735_689_600_000,  # 2025-01-01 00:00 UTC
    crash_day: int | None = None,
    crash_drop_frac: float = 0.25,
) -> OHLCVSeries:
    """Synthetic deterministic 1h OHLCV series generating clean bullish VAH pullback-engulfing entries."""
    rng = np.random.default_rng(seed)
    n_bars = n_days * 24
    ts = np.empty(n_bars, dtype=np.int64)
    op = np.empty(n_bars, dtype=np.float64)
    hi = np.empty(n_bars, dtype=np.float64)
    lo = np.empty(n_bars, dtype=np.float64)
    cl = np.empty(n_bars, dtype=np.float64)
    vol = np.empty(n_bars, dtype=np.float64)
    qvol = np.empty(n_bars, dtype=np.float64)

    cur_ts = start_ts_ms
    price = base_price
    for i in range(n_bars):
        ts[i] = cur_ts
        cur_ts += HOUR_MS
        hr = i % 24
        day = i // 24

        if crash_day is not None and day >= crash_day:
            o_px = price
            step_drop = -price * (crash_drop_frac / 24.0) if day == crash_day else -price * 0.002
            c_px = max(1.0, o_px + step_drop)
            h_px = max(o_px, c_px) * 1.003
            l_px = min(o_px, c_px) * 0.992
            v_val = 2800.0 * vol_scale
        else:
            target_level = base_price + day * drift_per_day
            if hr == 14:
                o_px = price
                c_px = max(target_level - 1.1 * drift_per_day, price * 0.985)
                h_px = max(o_px, c_px) + 0.15 * vol_scale
                l_px = min(o_px, c_px) - 0.35 * vol_scale
                v_val = 2200.0 * vol_scale
            elif hr == 15:
                o_px = price
                c_px = max(hi[i - 1] + 0.8 * vol_scale, target_level + 0.9 * drift_per_day)
                l_px = min(o_px, target_level - 1.2 * drift_per_day)
                h_px = c_px + 0.2 * vol_scale
                v_val = 1400.0 * vol_scale
            elif hr == 18:
                o_px = price
                c_px = price + 2.6 * vol_scale
                l_px = o_px - 0.15 * vol_scale
                h_px = c_px + 0.9 * vol_scale
                v_val = 1900.0 * vol_scale
            else:
                step = (target_level - price) * 0.18 + float(rng.normal(0.0, 0.22 * vol_scale))
                o_px = price
                c_px = max(5.0, o_px + step)
                h_px = max(o_px, c_px) + abs(float(rng.normal(0.20, 0.06))) * vol_scale
                l_px = max(1.0, min(o_px, c_px) - abs(float(rng.normal(0.20, 0.06))) * vol_scale)
                v_val = float(1600.0 + rng.uniform(0.0, 500.0)) * vol_scale

        op[i] = o_px
        hi[i] = max(h_px, o_px, c_px)
        lo[i] = min(l_px, o_px, c_px)
        cl[i] = c_px
        vol[i] = max(10.0, v_val)
        qvol[i] = vol[i] * c_px
        price = c_px

    return OHLCVSeries(
        ts=ts,
        open=op,
        high=hi,
        low=lo,
        close=cl,
        volume=vol,
        timeframe_minutes=60,
        quote_volume=qvol,
    )


def _zero_funding_for(ser: OHLCVSeries) -> tuple[tuple[int, float], ...]:
    start = int(ser.ts[0])
    end = int(ser.ts[-1])
    out: list[tuple[int, float]] = []
    t = start
    while t <= end:
        out.append((t, 0.0001))
        t += 8 * HOUR_MS
    return tuple(out)


def test_compounding_live_equity_vs_fixed_base_equity_and_caps() -> None:
    """Position notional scales proportionally with live compounded equity vs fixed initial equity, and obeys caps."""
    comp_cfg = CompoundingSizingConfig(
        equity_mode=EquityMode.COMPOUND_LIVE_EQUITY,
        equity_allocation_pct=0.80,
        max_equity_cap_usdt=2_000.0,
    )
    assert compute_effective_equity(130.0, initial_equity=130.0, compounding=comp_cfg) == pytest.approx(104.0)
    assert compute_effective_equity(500.0, initial_equity=130.0, compounding=comp_cfg) == pytest.approx(400.0)
    assert compute_effective_equity(10_000.0, initial_equity=130.0, compounding=comp_cfg) == pytest.approx(2_000.0)

    fixed_cfg = CompoundingSizingConfig(equity_mode=EquityMode.FIXED_BASE_EQUITY, equity_allocation_pct=1.0)
    assert compute_effective_equity(5_000.0, initial_equity=130.0, compounding=fixed_cfg) == pytest.approx(130.0)

    ser = _make_clean_trending_ohlcv(n_days=35, base_price=100.0, drift_per_day=2.5, seed=21)
    base_kwargs = dict(
        symbols=("SOLUSDT",),
        timeframe_minutes=60,
        initial_equity=1_000.0,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        base_risk_pct=0.04,
        max_risk_per_trade_pct=0.04,
        portfolio_risk_cap=0.12,
        max_leverage=15,
        rr=2.0,
        enable_struct_cap=False,
        cost=ExecutionCostConfig(entry_fee_bps=0.0, tp_fee_bps=0.0, sl_fee_bps=0.0, slippage_bps=0.0),
    )
    cfg_compound = ExpectancyStrategyConfig(
        **base_kwargs,
        compounding=CompoundingSizingConfig(equity_mode=EquityMode.COMPOUND_LIVE_EQUITY),
    )
    cfg_fixed = ExpectancyStrategyConfig(
        **base_kwargs,
        compounding=CompoundingSizingConfig(equity_mode=EquityMode.FIXED_BASE_EQUITY),
    )
    cfg_notional_capped = ExpectancyStrategyConfig(
        **base_kwargs,
        compounding=CompoundingSizingConfig(
            equity_mode=EquityMode.COMPOUND_LIVE_EQUITY,
            max_notional_per_symbol_usdt=400.0,
        ),
    )

    fmap = {"SOLUSDT": _zero_funding_for(ser)}
    res_comp = run_expectancy_backtest({"SOLUSDT": ser}, fmap, cfg_compound)
    res_fixed = run_expectancy_backtest({"SOLUSDT": ser}, fmap, cfg_fixed)
    res_capped = run_expectancy_backtest({"SOLUSDT": ser}, fmap, cfg_notional_capped)

    assert res_comp["summary"]["trades"] >= 4
    assert res_comp["summary"]["final_equity"] > cfg_compound.initial_equity
    # Under compounding on winning trades, later positions grow larger than fixed-base positions
    assert res_comp["summary"]["final_equity"] > res_fixed["summary"]["final_equity"]
    assert res_capped["summary"]["clamped_by_max_notional_per_symbol"] > 0
    assert all(tr["notional"] <= 400.01 for tr in res_capped["trades"])
    assert len(res_comp["equity_curve"]) > 0


def test_binance_tiered_leverage_bracket_downgrade_at_high_notional() -> None:
    """Large compounded notionals automatically step down leverage & update MMR/MA per Binance brackets."""
    sol_constraint = DEFAULT_BINANCE_PERP_CONSTRAINTS["SOLUSDT"]
    # Tier 1: < 10k -> 50x, MMR=0.005; Tier 4: 250k..1M -> 10x, MMR=0.05
    lev_small, tier_small, down_small = compute_dynamic_isolated_leverage(
        0.015,
        target_notional=4_000.0,
        constraint=sol_constraint,
        max_leverage=25,
        safety_factor=0.45,
    )
    assert lev_small == 25
    assert tier_small.bracket == 1
    assert down_small is False

    lev_large, tier_large, down_large = compute_dynamic_isolated_leverage(
        0.015,
        target_notional=300_000.0,
        constraint=sol_constraint,
        max_leverage=25,
        safety_factor=0.45,
    )
    assert tier_large.bracket == 4
    assert tier_large.initial_leverage == 10
    assert tier_large.maint_margin_ratio == pytest.approx(0.05)
    assert lev_large == 10
    assert down_large is True

    # Verify simulator records bracket_leverage_downgrades on large notional account
    custom_constraint = PerpetualVenueConstraint(
        symbol="SOLUSDT",
        tick_size=0.001,
        step_size=0.01,
        min_qty=0.01,
        min_notional=5.0,
        maintenance_margin_rate=0.005,
        maintenance_amount=0.0,
        leverage_brackets=(
            LeverageBracketTier(1, 0.0, 500.0, 25, 0.005, 0.0),
            LeverageBracketTier(2, 500.0, math.inf, 6, 0.025, 10.0),
        ),
    )
    ser = _make_clean_trending_ohlcv(n_days=20, base_price=100.0, drift_per_day=2.2, seed=31)
    cfg = ExpectancyStrategyConfig(
        symbols=("SOLUSDT",),
        timeframe_minutes=60,
        initial_equity=10_000.0,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        base_risk_pct=0.02,
        max_risk_per_trade_pct=0.02,
        max_leverage=25,
        leverage_safety_factor=0.45,
        enable_struct_cap=False,
    )
    res = run_expectancy_backtest(
        {"SOLUSDT": ser},
        {"SOLUSDT": _zero_funding_for(ser)},
        cfg,
        venue_constraints={"SOLUSDT": custom_constraint},
    )
    assert res["summary"]["trades"] >= 1
    assert res["summary"]["bracket_leverage_downgrades"] >= 1
    assert all(tr["isolated_leverage"] <= 6 for tr in res["trades"])
    assert resolve_leverage_bracket(600.0, custom_constraint).bracket == 2


def test_peak_equity_high_watermark_circuit_breaker_and_tiered_derisk() -> None:
    """Peak-watermark breaker halts after drawdown from peak even while above initial equity; derisking scales risk."""
    # Multi-symbol portfolio: climbs strongly to peak > 130U, opens 3 concurrent positions on day 18
    # (signal at hr 15 -> entry at hr 16), then suffers a sharp flush at day 18 hr 17 triggering >= 12% peak DD.
    bars: dict[str, OHLCVSeries] = {}
    funding: dict[str, tuple[tuple[int, float], ...]] = {}
    for idx_s, sym in enumerate(("SOLUSDT", "ETHUSDT", "BNBUSDT")):
        ser = _make_clean_trending_ohlcv(
            n_days=28,
            base_price=100.0 + idx_s * 10.0,
            drift_per_day=2.5,
            seed=44 + idx_s,
        )
        # Inject an immediate intrabar gap-down flush at day 18 hr 17 (while day 18 hr 16 entries are open)
        # followed by a mild recovery so subsequent entries after a non-halting run experience drawdown de-risking
        crash_idx = 18 * 24 + 17
        op = ser.open.copy()
        hi = ser.high.copy()
        lo = ser.low.copy()
        cl = ser.close.copy()
        op[crash_idx] = ser.open[crash_idx] * 0.80
        lo[crash_idx] = ser.open[crash_idx] * 0.72
        cl[crash_idx] = ser.open[crash_idx] * 0.78
        hi[crash_idx] = max(op[crash_idx], cl[crash_idx])
        ser = OHLCVSeries(
            ts=ser.ts,
            open=op,
            high=hi,
            low=lo,
            close=cl,
            volume=ser.volume,
            timeframe_minutes=60,
            quote_volume=ser.quote_volume,
        )
        bars[sym] = ser
        funding[sym] = _zero_funding_for(ser)

    common = dict(
        symbols=("SOLUSDT", "ETHUSDT", "BNBUSDT"),
        timeframe_minutes=60,
        initial_equity=130.0,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        base_risk_pct=0.05,
        max_risk_per_trade_pct=0.05,
        portfolio_risk_cap=0.15,
        max_concurrent_positions=3,
        max_leverage=15,
        max_account_drawdown_pct=0.12,
        enable_struct_cap=False,
        cost=ExecutionCostConfig(entry_fee_bps=0.0, tp_fee_bps=0.0, sl_fee_bps=0.0, slippage_bps=0.0),
    )

    cfg_peak_halt = ExpectancyStrategyConfig(
        **common,
        compounding=CompoundingSizingConfig(
            equity_mode=EquityMode.COMPOUND_LIVE_EQUITY,
            drawdown_basis=DrawdownBasis.PEAK_EQUITY,
            halt_on_max_drawdown=True,
            enable_drawdown_risk_scaling=True,
            drawdown_derisk_threshold_pct=0.02,
            drawdown_derisk_multiplier=0.50,
        ),
    )
    cfg_no_halt = ExpectancyStrategyConfig(
        **common,
        compounding=CompoundingSizingConfig(
            equity_mode=EquityMode.COMPOUND_LIVE_EQUITY,
            drawdown_basis=DrawdownBasis.PEAK_EQUITY,
            halt_on_max_drawdown=False,
            enable_drawdown_risk_scaling=True,
            drawdown_derisk_threshold_pct=0.02,
            drawdown_derisk_multiplier=0.50,
        ),
    )
    res_halt = run_expectancy_backtest(bars, funding, cfg_peak_halt)
    res_obs = run_expectancy_backtest(bars, funding, cfg_no_halt)

    assert res_halt["summary"]["peak_equity"] > 130.0
    assert res_halt["summary"]["circuit_breaker_triggered"] is True
    assert res_halt["summary"]["circuit_breaker_peak_equity"] >= res_halt["summary"]["initial_equity"]
    assert res_halt["summary"]["circuit_breaker_threshold_equity"] == pytest.approx(
        res_halt["summary"]["circuit_breaker_peak_equity"] * (1.0 - 0.12), rel=1e-4
    )
    # Without hard halt, would_halt_ts_ms is still observed and drawdown de-risking engages on post-crash entries
    assert res_obs["summary"]["circuit_breaker_triggered"] is False
    assert res_obs["summary"]["would_halt_ts_ms"] is not None
    assert res_obs["summary"]["derisked_entries_by_drawdown"] >= 1


def test_small_capital_skips_btc_then_auto_unlocks_after_compounding() -> None:
    """At 130 USDT, BTCUSDT (<100 USDT min_notional) is gracefully skipped; once SOL compounds equity, BTC unlocks."""
    sol_ser = _make_clean_trending_ohlcv(n_days=45, base_price=100.0, drift_per_day=3.2, seed=77)
    btc_ser = _make_clean_trending_ohlcv(
        n_days=45,
        base_price=60_000.0,
        drift_per_day=260.0,
        vol_scale=220.0,
        seed=78,
    )
    cfg = ExpectancyStrategyConfig(
        symbols=("BTCUSDT", "SOLUSDT"),
        timeframe_minutes=60,
        initial_equity=130.0,
        enable_regime_filter=False,
        enable_bocpd=False,
        enable_wave_exhaustion=False,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        base_risk_pct=0.04,
        max_risk_per_trade_pct=0.04,
        portfolio_risk_cap=0.12,
        max_concurrent_positions=3,
        max_leverage=15,
        # At 130U: target_notional = 130*0.04/0.05 = 104U -> at $60,000 step=0.001 => 0.001 BTC = $60 < $100 min_notional!
        # Once SOL compounds equity to > 180U: target_notional > 144U => 0.002 BTC >= $120 >= $100 -> auto unlocks!
        min_stop_pct=0.05,
        max_stop_pct=0.12,
        rr=2.5,
        enable_struct_cap=False,
        cost=ExecutionCostConfig(entry_fee_bps=0.0, tp_fee_bps=0.0, sl_fee_bps=0.0, slippage_bps=0.0),
        compounding=CompoundingSizingConfig(
            equity_mode=EquityMode.COMPOUND_LIVE_EQUITY,
            halt_on_max_drawdown=False,
        ),
    )

    res = run_expectancy_backtest(
        {"BTCUSDT": btc_ser, "SOLUSDT": sol_ser},
        {"BTCUSDT": _zero_funding_for(btc_ser), "SOLUSDT": _zero_funding_for(sol_ser)},
        cfg,
    )
    rej_map = res["summary"]["step_min_notional_rejections_by_symbol"]
    assert rej_map.get("BTCUSDT", 0) >= 1
    btc_trades = [t for t in res["trades"] if t["symbol"] == "BTCUSDT"]
    assert len(btc_trades) >= 1
    assert "BTCUSDT" in res["summary"]["symbols_unlocked_after_compounding"]
    unlock_info = res["summary"]["symbols_unlocked_after_compounding"]["BTCUSDT"]
    assert unlock_info["equity"] > 130.0
    assert unlock_info["notional"] >= 100.0


def test_sanitize_json_value_eliminates_nan_and_inf() -> None:
    dirty = {
        "a": float("nan"),
        "b": [1.5, float("inf"), float("-inf"), {"nested": float("nan")}],
        "flag": True,
        "none": None,
    }
    clean = gws.sanitize_json_value(dirty)
    assert clean == {"a": None, "b": [1.5, None, None, {"nested": None}], "flag": True, "none": None}
    # Must serialize strictly under allow_nan=False
    dumped = json.dumps(clean, allow_nan=False)
    assert "NaN" not in dumped and "Infinity" not in dumped


def test_interactive_verdict_fail_closed_hurdles() -> None:
    base_ok = {
        "trades": 35,
        "total_return": 0.15,
        "sharpe_annualized": 1.2,
        "liquidation_count": 0,
        "circuit_breaker_triggered": False,
    }
    verdict, reasons = gws.evaluate_interactive_verdict(base_ok, base_ok)
    assert verdict == "PASS_EXPLORATORY"
    assert reasons == []

    # Fewer than 30 trades -> INSUFFICIENT
    v_low_n, r_low_n = gws.evaluate_interactive_verdict({**base_ok, "trades": 29}, base_ok)
    assert v_low_n == "INSUFFICIENT"
    assert any("TRADES_BELOW_30" in r for r in r_low_n)

    # 2x Sharpe <= 0 -> INSUFFICIENT
    v_s2, r_s2 = gws.evaluate_interactive_verdict(base_ok, {**base_ok, "sharpe_annualized": 0.0})
    assert v_s2 == "INSUFFICIENT"
    assert "SHARPE_2X_NON_POSITIVE" in r_s2

    # Liquidation occurred -> INSUFFICIENT
    v_liq, r_liq = gws.evaluate_interactive_verdict({**base_ok, "liquidation_count": 1}, base_ok)
    assert v_liq == "INSUFFICIENT"
    assert any("LIQUIDATION" in r for r in r_liq)


def test_decoupled_bocpd_direction_mode_and_auto_intraday_bars() -> None:
    """BOCPD works independently of ATR filter; direction_mode isolates sides; 4h min_intraday_bars auto-scales."""
    assert default_min_intraday_bars(15) == 24
    assert default_min_intraday_bars(60) == 6
    assert default_min_intraday_bars(240) == 2

    ser = _make_clean_trending_ohlcv(n_days=28, base_price=100.0, drift_per_day=2.5, seed=55)
    fmap = {"SOLUSDT": _zero_funding_for(ser)}
    base_kw = dict(
        symbols=("SOLUSDT",),
        timeframe_minutes=60,
        initial_equity=10_000.0,
        enable_regime_filter=False,
        enable_wave_exhaustion=False,
        enable_serial_filter=False,
        enable_scoring_kelly=False,
        volume_filter_mode=VolumeFilterMode.NONE,
        enable_struct_cap=False,
    )

    # 1. direction_mode isolates long vs short cleanly on uptrending fixture
    res_long = run_expectancy_backtest(
        {"SOLUSDT": ser}, fmap, ExpectancyStrategyConfig(**base_kw, enable_bocpd=False, direction_mode=DirectionMode.LONG_ONLY)
    )
    res_short = run_expectancy_backtest(
        {"SOLUSDT": ser}, fmap, ExpectancyStrategyConfig(**base_kw, enable_bocpd=False, direction_mode=DirectionMode.SHORT_ONLY)
    )
    assert res_long["summary"]["trades"] >= 3
    assert all(tr["side"] == "long" for tr in res_long["trades"])
    assert res_short["summary"]["trades"] == 0

    # 2. enable_bocpd=True still filters when enable_regime_filter=False (no longer silently ignored!)
    res_bocpd_off = run_expectancy_backtest(
        {"SOLUSDT": ser}, fmap, ExpectancyStrategyConfig(**base_kw, enable_bocpd=False)
    )
    res_bocpd_strict = run_expectancy_backtest(
        {"SOLUSDT": ser}, fmap, ExpectancyStrategyConfig(**base_kw, enable_bocpd=True, bocpd_max_regime_age=1)
    )
    assert res_bocpd_off["counters"]["qualified_signals"] > res_bocpd_strict["counters"]["qualified_signals"]


def test_legacy_v1_config_json_migrates_cleanly_to_v2(tmp_path: Path) -> None:
    """Existing v1 saved config.json files auto-migrate cleanly to v2 schema without losing user intent."""
    v1_payload = {
        "schema_version": 1,
        "updated_at_utc": "2026-12-07T12:00:00+00:00",
        "config": {
            "symbols": ["ETHUSDT", "SOLUSDT"],
            "timeframe_minutes": 240,
            "start_date": "2025-01-01",
            "end_date": "2026-12-06",
            "initial_equity": 500.0,
            "equity_mode": "compound_live_equity",
            "equity_allocation_pct": 0.8,
            "max_equity_cap_usdt": 5000.0,
            "max_notional_per_symbol_usdt": None,
            "risk_per_trade_pct": 0.025,
            "max_risk_per_trade_pct": 0.025,
            "max_leverage": 10,
            "leverage_safety_factor": 0.45,
            "value_area_mode": "intraday_expanding",
            "min_intraday_bars": 6,
            "volume_filter_mode": "none",
            "enable_regime_filter": True,
            "allowed_atr_pct_min": 0.0,
            "allowed_atr_pct_max": 100.0,
            "enable_bocpd": True,
            "bocpd_max_regime_age": 45,
            "stop_buffer_atr": 0.25,
            "min_stop_pct": 0.008,
            "max_stop_pct": 0.06,
            "reject_below_min_stop": True,
            "rr": 2.5,
            "enable_struct_cap": False,
            "enable_wave_exhaustion": True,
            "exhaustion_scale": 0.5,
            "enable_serial_filter": False,
            "serial_filter_scope": "per_symbol",
            "enable_scoring_kelly": False,
            "include_wave_score_q6": True,
            "min_quality_score": 1,
            "kelly_fraction_scale": 0.25,
            "max_concurrent_positions": 2,
            "portfolio_risk_cap": 0.06,
            "portfolio_risk_policy": "scale_down",
            "max_trades_per_day_per_symbol": 2,
            "symbol_loss_cooldown_bars": 4,
            "drawdown_basis": "peak_equity",
            "halt_on_max_drawdown": True,
            "max_account_drawdown_pct": 0.20,
            "enable_drawdown_risk_scaling": False,
            "drawdown_derisk_threshold_pct": 0.10,
            "drawdown_derisk_multiplier": 0.50,
        },
    }
    cfg_path = tmp_path / gws.CONFIG_RELPATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(v1_payload), encoding="utf-8")

    view = gws.get_config_view(tmp_path)
    assert view["schema_version"] == 2
    assert view["source"] == "user_saved"
    cfg = view["config"]
    assert cfg["risk_sizing_mode"] == "fixed"
    assert cfg["min_stop_policy"] == "reject"
    # No-op [0, 100] ATR filter migrated cleanly to disabled with meaningful [25, 85] defaults
    assert cfg["enable_atr_regime_filter"] is False
    assert cfg["allowed_atr_pct_min"] == pytest.approx(25.0)
    assert cfg["allowed_atr_pct_max"] == pytest.approx(85.0)
    assert cfg["direction_mode"] == "both"
    assert cfg["min_breakout_atr"] == pytest.approx(0.15)
    assert cfg["allow_continuation_entries"] is True
    # Auto cold-start bar count for 4h timeframe is 2 (not 6!)
    assert view["execution_assumptions"]["auto_min_intraday_bars"] == 2
    strat_cfg = gws.GianlucaWaveConfigModel.model_validate(cfg).to_strategy_config()
    assert strat_cfg.min_intraday_bars == 2
    assert strat_cfg.enable_scoring_kelly is False
    assert strat_cfg.reject_below_min_stop is True


def test_api_config_validation_persistence_reset_409_and_backtest_runs(tmp_path: Path) -> None:
    app = create_app(build_paper_app(data_dir=tmp_path, static_data=True), api_key=API_KEY)
    authed = TestClient(app, headers={"X-API-Key": API_KEY})
    anon = TestClient(app)

    # 1. GET config is public read-only and exposes v2 schema + execution_assumptions
    r_get = anon.get("/api/research/gianluca-wave/config")
    assert r_get.status_code == 200
    body = r_get.json()
    assert body["schema_version"] == 2
    assert body["stat_kind"] == "EXPLORATORY"
    assert body["authorizes_orders"] is False
    assert body["source"] == "default_yaml"
    assert body["bounds"]["max_leverage"]["max"] == 30
    assert body["execution_assumptions"]["leverage_safety_factor"] == pytest.approx(0.45)
    assert body["execution_assumptions"]["entry_fee_bps"] == pytest.approx(5.0)
    assert body["empirical_risk_notice"]["historical_6y_status"] == "INSUFFICIENT"

    # 2. PUT requires API key
    r_unauth = anon.put("/api/research/gianluca-wave/config", json=body["config"])
    assert r_unauth.status_code == 401

    # 3. PUT rejects out-of-bounds & retired/unknown payloads with HTTP 422
    bad_cases = [
        {**body["config"], "max_leverage": 50},
        {**body["config"], "leverage_safety_factor": 0.85},  # retired extra key forbidden
        {**body["config"], "risk_per_trade_pct": 0.20, "max_risk_per_trade_pct": 0.20},
        {**body["config"], "symbols": ["FAKECOINUSDT"]},
        {**body["config"], "timeframe_minutes": 5},
        {**body["config"], "timeframe_minutes": 15, "start_date": "2023-01-01", "end_date": "2025-12-31"},
        {**body["config"], "min_stop_pct": 0.04, "max_stop_pct": 0.02},
        {**body["config"], "min_breakout_atr": 2.5},
        {**body["config"], "direction_mode": "invalid_side"},
        {
            **body["config"],
            "enable_drawdown_risk_scaling": True,
            "halt_on_max_drawdown": True,
            "drawdown_derisk_threshold_pct": 0.25,
            "max_account_drawdown_pct": 0.20,
        },
    ]
    for invalid_cfg in bad_cases:
        resp = authed.put("/api/research/gianluca-wave/config", json=invalid_cfg)
        assert resp.status_code == 422, f"Expected 422 for {invalid_cfg}, got {resp.status_code}"

    # 3b. Fixed sizing mode allows raising risk_per_trade_pct above stale max_risk_per_trade_pct without 422
    fixed_risk_cfg = {
        **body["config"],
        "risk_sizing_mode": "fixed",
        "risk_per_trade_pct": 0.035,
        "max_risk_per_trade_pct": 0.02,
        "halt_on_max_drawdown": False,
        "enable_drawdown_risk_scaling": True,
        "drawdown_derisk_threshold_pct": 0.25,
        "max_account_drawdown_pct": 0.20,
    }
    r_fixed = authed.put("/api/research/gianluca-wave/config", json=fixed_risk_cfg)
    assert r_fixed.status_code == 200

    # 4. PUT valid config with high leverage (20x) saves atomically and flags warning
    updated_cfg = {
        **body["config"],
        "initial_equity": 130.0,
        "direction_mode": "long_only",
        "min_breakout_atr": 0.20,
        "allow_continuation_entries": False,
        "max_leverage": 20,
        "equity_mode": "compound_live_equity",
        "enable_drawdown_risk_scaling": True,
        "drawdown_derisk_threshold_pct": 0.10,
        "drawdown_derisk_multiplier": 0.50,
    }
    r_put = authed.put("/api/research/gianluca-wave/config", json=updated_cfg)
    assert r_put.status_code == 200
    put_body = r_put.json()
    assert put_body["ok"] is True
    assert put_body["source"] == "user_saved"
    assert put_body["high_leverage_warning"] is True
    assert put_body["config"]["initial_equity"] == 130.0
    assert put_body["config"]["direction_mode"] == "long_only"
    assert put_body["config"]["allow_continuation_entries"] is False
    assert (tmp_path / gws.CONFIG_RELPATH).is_file()

    # 5. POST /backtest returns HTTP 409 when single-flight lock is already held
    assert gws._BACKTEST_LOCK.acquire(blocking=False)
    try:
        r_busy = authed.post("/api/research/gianluca-wave/backtest", json={"config": updated_cfg})
        assert r_busy.status_code == 409
        assert r_busy.json()["detail"]["code"] == "BACKTEST_IN_PROGRESS"
    finally:
        gws._BACKTEST_LOCK.release()

    # 6. POST /backtest runs cleanly (1x+2x and 1x-only fast mode), records run summaries, and GET /runs returns them
    ser = _make_clean_trending_ohlcv(n_days=25, base_price=100.0, drift_per_day=2.2, seed=91)
    synth_ds = LocalPerpetualDataset(
        bars_by_symbol={"SOLUSDT": ser},
        funding_by_symbol={"SOLUSDT": _zero_funding_for(ser)},
        contract_types={"SOLUSDT": ("PERPETUAL", "COIN")},
        bucket_audit={"SOLUSDT": {"COMPLETE_BUCKETS": len(ser)}},
        store_paths={},
    )
    run_cfg = {
        **updated_cfg,
        "symbols": ["SOLUSDT"],
        "start_date": "2025-01-01",
        "end_date": "2025-02-01",
    }
    with patch.object(gws, "load_local_perpetual_dataset", return_value=synth_ds):
        r_bt = authed.post("/api/research/gianluca-wave/backtest", json={"config": run_cfg, "cost_stress_2x": True})
        r_bt_1x = authed.post("/api/research/gianluca-wave/backtest", json={"config": run_cfg, "cost_stress_2x": False})
    assert r_bt.status_code == 200
    bt_body = r_bt.json()
    assert bt_body["stat_kind"] == "EXPLORATORY"
    assert bt_body["authorizes_orders"] is False
    assert bt_body["verdict"] in ("PASS_EXPLORATORY", "INSUFFICIENT")
    assert bt_body["cost_1x"]["equity_mode"] == "compound_live_equity"
    assert bt_body["cost_1x"]["direction_mode"] == "long_only"
    assert bt_body["cost_2x"] is not None
    assert isinstance(bt_body["equity_curve_1x"], list)

    assert r_bt_1x.status_code == 200
    bt_1x_body = r_bt_1x.json()
    assert bt_1x_body["cost_2x"] is None
    assert bt_1x_body["verdict"] == "INSUFFICIENT"
    assert "COST_STRESS_2X_NOT_RUN" in bt_1x_body["verdict_reasons"]

    r_runs = anon.get("/api/research/gianluca-wave/runs?limit=10")
    assert r_runs.status_code == 200
    runs_body = r_runs.json()
    assert runs_body["count"] == 2
    assert runs_body["runs"][0]["run_id"] == bt_1x_body["run_id"]

    # 7. POST /config/reset restores default YAML
    r_reset = authed.post("/api/research/gianluca-wave/config/reset")
    assert r_reset.status_code == 200
    reset_body = r_reset.json()
    assert reset_body["source"] == "default_yaml"
    assert reset_body["high_leverage_warning"] is False
    assert not (tmp_path / gws.CONFIG_RELPATH).exists()

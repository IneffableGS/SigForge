"""Phase 2 single-contract research clock. Legacy run_backtest stays the default."""
from __future__ import annotations

import hashlib

import numpy as np
import pytest

from sigforge.indicators import MINUTE_MS, OHLCVSeries, align_higher_timeframe, ema, sma
from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.indicators.volatility_trend import atr
from sigforge.layer7_evolution.research.divergence_reversal_strategy import DivergenceReversalStrategy
from sigforge.layer7_evolution.research.generic_intraday_strategy import (
    GenericDeclarativeParams,
    GenericDeclarativeStrategy,
)
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    _run_phase2_single_contract,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_strategies import (
    ConfigurableTAStrategy,
    MACrossoverIntradayStrategy,
)
from sigforge.layer7_evolution.research.intraday_backtest_job import ENGINE, SpecError, run_spec
from sigforge.layer7_evolution.research.research_input_manifest import (
    OHLCV_CANONICAL_V1,
    PHASE2_ADMITTED_INDICATORS,
    ohlcv_canonical_sha256,
)

PHASE2 = "phase2_single_contract"
START = 1_704_067_200_000  # 2023-12-01 00:00:00 UTC


def _series(rows: list[tuple[float, float, float, float]], *, tf: int = 5) -> OHLCVSeries:
    n = len(rows)
    ts = START + np.arange(n, dtype=np.int64) * tf * MINUTE_MS
    arr = np.array(rows, dtype=np.float64)
    return OHLCVSeries(
        ts=ts,
        open=arr[:, 0],
        high=arr[:, 1],
        low=arr[:, 2],
        close=arr[:, 3],
        volume=np.ones(n, dtype=np.float64),
        timeframe_minutes=tf,
    )


def _inst() -> InstrumentSpec:
    return InstrumentSpec(symbol="BTCUSDT", tick_size=0.01, slippage_ticks=0.0, commission_bps=0.0)


def _risk() -> AccountRiskConfig:
    return AccountRiskConfig(initial_equity=100_000.0, risk_per_trade=1_000.0, max_daily_loss=50_000.0, max_trades_per_day=20)


def _market(order_id: str = "e1", *, stop: float = 1.0) -> PendingOrder:
    return PendingOrder(
        order_id=order_id,
        side="long",
        trigger_price=0.0,
        stop_loss=stop,
        order_type="market",
        fixed_qty=1.0,
    )


class _Script(IntradayStrategy):
    strategy_id = "phase2_script"

    def __init__(self, actions: dict[int, EngineStepOrders]) -> None:
        self.actions = actions
        self.prepared = False
        self.seen: list[tuple[int, str | None]] = []

    def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
        self.prepared = True

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        side = None if ctx.open_position is None else ctx.open_position.side
        self.seen.append((ctx.bar_index, side))
        return self.actions.get(ctx.bar_index)


def _admitted(**over: object) -> GenericDeclarativeStrategy:
    body: dict[str, object] = {
        "exec_timeframe_minutes": 5,
        "trade_direction": "long_only",
        "atr_period": 1,
        "indicators": ({"alias": "px", "tf": 5, "name": "price", "params": {}, "output": "close"},),
        "long_entry_rules": ({"left": "px", "op": ">", "right": 0.0},),
        "short_entry_rules": (),
        "long_exit_rules": (),
        "entry_order_mode": "market",
        "exit_on_opposite_signal": False,
        "tp_mode": "none",
        "stop_mode": "pct",
        "stop_pct": 50.0,
    }
    body.update(over)
    return GenericDeclarativeStrategy(GenericDeclarativeParams(**body))  # type: ignore[arg-type]


def _facts(report) -> list[tuple]:
    return [
        (
            row["open_ts"],
            row["position_side"],
            row["realized_net"],
            row["halted_reason"],
            row["closed_trade_count"],
            tuple(row["pending_entry_ids"]),
            row["pending_exit_reason"],
        )
        for row in report.diagnostics["research_trace"]
    ]


def test_legacy_signal_exit_still_uses_the_decision_close_and_force_closes():
    series = _series([(10, 10, 10, 11), (20, 20, 20, 21), (30, 30, 30, 31)])
    strategy = _Script({0: EngineStepOrders(submit_orders=[_market()]), 1: EngineStepOrders(close_position_reason="signal_exit")})
    report = run_backtest(series, strategy, instrument=_inst(), risk_config=_risk())
    assert len(report.trades) == 1
    trade = report.trades[0]
    assert trade.entry_price == 20
    assert trade.exit_price == 21
    assert trade.exit_reason == "signal_exit"
    assert "input_manifest" not in report.diagnostics


def test_phase2_signal_entry_and_exit_fill_at_the_next_open():
    series = _series([(10, 12, 9, 11), (20, 22, 19, 21), (30, 32, 29, 31), (40, 42, 39, 41)])
    report = run_backtest(
        series,
        _admitted(long_exit_rules=({"left": "px", "op": ">", "right": 25.0},)),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    trade = report.trades[0]
    assert trade.entry_price == 20
    assert trade.exit_price == 40
    assert trade.exit_reason == "custom_exit_rule"
    assert trade.metadata["time_basis"] == "BAR_OPEN_TIME_PROXY"
    assert trade.metadata["holding_start_ts"] == int(series.ts[1])
    assert trade.metadata["holding_end_ts"] == int(series.ts[3])
    assert trade.metadata["trigger_time_status"] == "NOT_APPLICABLE"
    assert report.summary["total_net_pnl"] == pytest.approx((40.0 - 20.0) * trade.qty)
    assert report.diagnostics["research_clock"] == PHASE2


def test_phase2_new_open_fill_is_checked_for_stop_on_the_same_bar():
    series = _series([(100, 101, 99, 100), (100, 101, 90, 95), (100, 100, 100, 100)])
    report = run_backtest(series, _admitted(stop_pct=5.0), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    trade = report.trades[0]
    assert trade.entry_bar == trade.exit_bar == 1
    assert trade.entry_price == 100
    assert trade.exit_price == 95
    assert trade.exit_reason == "stop_loss"
    assert trade.metadata["time_basis"] == "BAR_OPEN_TIME_PROXY"
    assert trade.metadata["trigger_time_status"] == "NOT_RECONSTRUCTED_FROM_OHLC"
    assert trade.metadata["stop_tp_priority"] == "SIMULATION_CONVENTION"
    assert report.diagnostics["events"][:2] == ["bar:1:open_fill:entry", "bar:1:intrabar:stop_loss"]


def test_phase2_stop_wins_when_stop_and_target_are_both_inside_the_bar():
    series = _series([(100, 101, 99, 100), (100, 130, 80, 110)])
    report = run_backtest(
        series,
        _admitted(stop_pct=10.0, tp_mode="pct", tp1_pct=0.0, tp2_pct=20.0),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    assert report.trades[0].exit_reason == "stop_loss"
    assert report.trades[0].exit_price == 90


def test_phase2_does_not_invent_a_fill_without_a_next_bar():
    series = _series([(10, 11, 9, 10), (110, 111, 109, 110)])
    report = run_backtest(
        series,
        _admitted(long_entry_rules=({"left": "px", "op": ">", "right": 50.0},)),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    assert report.trades == ()
    assert report.diagnostics["unfilled_orders"][0]["reason"] == "SAMPLE_END_NO_NEXT_BAR"
    assert report.summary["total_net_pnl"] == 0


def test_phase2_open_position_stays_unrealized_at_sample_end():
    series = _series([(10, 12, 9, 11), (20, 22, 19, 21), (30, 32, 29, 31)])
    report = run_backtest(
        series,
        _admitted(),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    assert report.trades == ()
    assert report.summary["total_net_pnl"] == 0
    position = report.diagnostics["sample_end_position"]
    assert position["status"] == "OPEN_AT_SAMPLE_END"
    assert position["holding_end_ts"] is None
    assert position["time_basis"] == "BAR_OPEN_TIME_PROXY"
    assert position["mtm_price_source"] == "LAST_BAR_CLOSE"
    assert position["mtm_status"] == "MARK_TO_LAST_CLOSE_UNREALIZED"
    assert position["unrealized_pnl"] == pytest.approx(11.0 * position["qty"])
    assert report.summary["unrealized_pnl"] == pytest.approx(11.0 * position["qty"])
    assert report.summary["ending_equity"] == report.summary["initial_equity"]


def test_phase2_rejects_non_market_signal_orders_and_positive_funding():
    series = _series([(10, 12, 9, 11), (11, 12, 10, 11)])
    limit_strategy = _admitted(entry_order_mode="pullback_pct")
    with pytest.raises(ValueError, match="market"):
        run_backtest(series, limit_strategy, instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert limit_strategy._seq == 0
    assert len(limit_strategy._atr) == 0
    funded = InstrumentSpec(symbol="BTCUSDT", tick_size=0.01, slippage_ticks=0.0, commission_bps=0.0, funding_bps_per_8h=1.0)
    funded_strategy = _admitted()
    with pytest.raises(ValueError, match="NOT_MODELED"):
        run_backtest(series, funded_strategy, instrument=funded, risk_config=_risk(), research_clock=PHASE2)
    assert len(funded_strategy._atr) == 0
    assert not hasattr(funded_strategy, "research_clock")


def test_ohlcv_canonical_v1_is_ordered_little_endian_and_rejects_bad_rows():
    ts = np.array([START + MINUTE_MS, START], dtype=np.int64)
    price = np.array([2.0, 1.0], dtype=np.float64)
    volume = np.array([4.0, 3.0], dtype=np.float64)
    first = ohlcv_canonical_sha256(ts, price, price, price, price, volume)
    second = ohlcv_canonical_sha256(ts[::-1], price[::-1], price[::-1], price[::-1], price[::-1], volume[::-1])
    assert first == second
    ordered_ts = np.array([START, START + MINUTE_MS], dtype="<i8")
    ordered_px = np.array([1.0, 2.0], dtype="<f8")
    ordered_vol = np.array([3.0, 4.0], dtype="<f8")
    payload = b"".join([ordered_ts.tobytes(), ordered_px.tobytes(), ordered_px.tobytes(), ordered_px.tobytes(), ordered_px.tobytes(), ordered_vol.tobytes()])
    assert first == hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValueError, match="DUPLICATE"):
        ohlcv_canonical_sha256(np.array([START, START]), price, price, price, price, volume)
    with pytest.raises(ValueError, match="NON_FINITE"):
        ohlcv_canonical_sha256(ordered_ts, ordered_px, ordered_px, ordered_px, np.array([1.0, np.nan]), ordered_vol)


def test_strict_resample_drops_incomplete_buckets_before_the_clock_runs():
    n = 9
    ts = START + np.arange(n, dtype=np.int64) * MINUTE_MS
    ones = np.ones(n, dtype=np.float64)
    source = OHLCVSeries(ts, ones, ones, ones, ones * 2, ones, timeframe_minutes=1)
    checked = strict_resample_ohlcv(source, 5)
    assert len(checked.series) == 1
    assert checked.dropped_incomplete == 1
    report = run_backtest(
        checked.series,
        _admitted(long_entry_rules=({"left": "px", "op": ">", "right": 1e18},)),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    assert report.bars == 1


def test_higher_timeframe_incomplete_bucket_is_not_visible_on_the_phase2_path():
    # 5m opens at 0, 5 and 15 minutes. The 15m bucket [0, 15) has only two bars.
    ts = START + np.array([0, 5, 15], dtype=np.int64) * MINUTE_MS
    close = np.array([1.0, 2.0, 9.0], dtype=np.float64)
    source = OHLCVSeries(ts, close, close, close, close, np.ones(3), timeframe_minutes=5)
    strategy = GenericDeclarativeStrategy(
        GenericDeclarativeParams(
            exec_timeframe_minutes=5,
            indicators=({"alias": "htf", "tf": 15, "name": "sma", "params": {"length": 1}, "output": "value"},),
            long_entry_rules=(),
            short_entry_rules=(),
            exit_on_opposite_signal=False,
            tp_mode="none",
        )
    )
    strategy.research_clock = PHASE2
    phase2_values = strategy._compute_slot(source, strategy.params.indicators[0], {})
    assert np.isnan(phase2_values[-1])
    legacy = GenericDeclarativeStrategy(strategy.params)
    legacy_values = legacy._compute_slot(source, legacy.params.indicators[0], {})
    assert np.isfinite(legacy_values[-1])
    higher = strict_resample_ohlcv(source, 15).series
    aligned = align_higher_timeframe(source.close_ts, higher.close_ts, higher.close) if len(higher) else np.full(len(source), np.nan)
    assert np.isnan(aligned[-1])


def _prefix_equal(left: np.ndarray, right: np.ndarray) -> None:
    both_nan = np.isnan(left) & np.isnan(right)
    assert np.all(both_nan | np.isclose(left, right, equal_nan=False))


def test_admitted_indicators_do_not_change_when_the_future_changes():
    close = np.arange(40, dtype=np.float64) + 100.0
    high = close + 1.0
    low = close - 1.0
    future = close.copy()
    future[30:] += 50.0
    _prefix_equal(sma(close, 4)[:30], sma(future, 4)[:30])
    _prefix_equal(ema(close, 4)[:30], ema(future, 4)[:30])
    _prefix_equal(atr(high, low, close, 4)[:30], atr(high[:30], low[:30], close[:30], 4))
    assert {"price", "sma", "ema", "atr"} <= PHASE2_ADMITTED_INDICATORS
    assert "rsi" not in PHASE2_ADMITTED_INDICATORS


def test_future_ohlcv_missingness_and_higher_timeframe_do_not_change_past_facts():
    rows = [(100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i) for i in range(12)]
    full = _series(rows)
    changed = rows.copy()
    changed[8] = (100.0, 180.0, 40.0, 160.0)
    mutated = _series(changed)
    def _banded() -> GenericDeclarativeStrategy:
        return _admitted(
            long_entry_rules=(
                {"left": "px", "op": ">", "right": 101.0},
                {"left": "px", "op": "<", "right": 102.0},
            ),
            long_exit_rules=(
                {"left": "px", "op": ">", "right": 104.0},
                {"left": "px", "op": "<", "right": 105.0},
            ),
        )

    full_report = run_backtest(full, _banded(), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    mutated_report = run_backtest(mutated, _banded(), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    cutoff = int(full.ts[7])
    assert [row for row in _facts(full_report) if row[0] <= cutoff] == [row for row in _facts(mutated_report) if row[0] <= cutoff]

    shortened_rows = rows[:8]
    short = _series(shortened_rows)
    short_report = run_backtest(short, _banded(), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert _facts(short_report) == [row for row in _facts(full_report) if row[0] <= int(short.ts[-1])]

    class _Higher(IntradayStrategy):
        strategy_id = "higher_probe"

        def __init__(self) -> None:
            self.prepared = False
            self.seen: list[tuple[int, float]] = []

        def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
            self.prepared = True

        def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
            self.seen.append((ctx.ts, float(ctx.close)))
            return None

    probe = _Higher()
    with pytest.raises(ValueError, match="GenericDeclarativeStrategy"):
        run_backtest(_series([(10, 11, 9, 10)]), probe, instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert probe.prepared is False
    assert probe.seen == []


def _spec(params: dict) -> dict:
    return {
        "engine": ENGINE,
        "strategy_id": "generic_strategy",
        "symbol": "BTCUSDT",
        "exec_timeframe_minutes": 5,
        "start": "2023-12-01",
        "end": "2023-12-01",
        "research_clock": PHASE2,
        "params": params,
        "instrument": {
            "symbol": "BTCUSDT",
            "tick_size": 0.01,
            "point_value": 1.0,
            "qty_step": 0.001,
            "min_qty": 0.001,
            "commission_per_unit": 0.0,
            "commission_bps": 4.0,
            "slippage_ticks": 1.0,
            "slippage_bps": 0.0,
            "funding_bps_per_8h": 0.0,
            "session_open_utc_minutes": None,
            "session_close_utc_minutes": None,
            "opening_avoidance_minutes": 0,
        },
        "risk": {
            "initial_equity": 100_000.0,
            "risk_per_trade": 500.0,
            "risk_is_fraction": False,
            "max_daily_loss": 1_500.0,
            "daily_profit_target": None,
            "max_trades_per_day": 5,
            "max_total_position": 25.0,
            "max_leverage": None,
            "slippage_limit_ticks": 8.0,
        },
    }


def _quiet_params() -> dict:
    return {
        "exec_timeframe_minutes": 5,
        "indicators": [{"alias": "px", "tf": 5, "name": "price", "params": {}, "output": "close"}],
        "long_entry_rules": [{"left": "px", "op": ">", "right": 1e18}],
        "short_entry_rules": [],
        "entry_order_mode": "market",
        "exit_on_opposite_signal": False,
        "tp_mode": "none",
        "stop_mode": "pct",
    }


def test_phase2_spec_records_two_fingerprints_and_stays_exploratory(tmp_path):
    n = 9
    ts = START + np.arange(n, dtype=np.int64) * MINUTE_MS
    ones = np.ones(n)
    source = OHLCVSeries(ts, ones, ones + 1, ones, ones * 3, ones * 4, timeframe_minutes=1)
    result, records, _trades = run_spec(tmp_path, "IS-TEST", "phase2", _spec(_quiet_params()), "a" * 64, series_override=source)
    manifest = result["config_snapshot"]["input_manifest"]
    assert manifest["fingerprint_algorithm"] == OHLCV_CANONICAL_V1
    assert manifest["source_slice_sha256"] != manifest["research_series_sha256"]
    assert manifest["source_slice_sha256"] == ohlcv_canonical_sha256(source.ts, source.open, source.high, source.low, source.close, source.volume)
    assert manifest["bar_integrity"]["dropped_incomplete"] == 1
    assert manifest["universe_id"] == "single_contract:BTCUSDT"
    assert manifest["availability"] == "AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE"
    assert manifest["costs"]["funding"] == "NOT_MODELED"
    assert manifest["costs"]["commission"] == "MODELED_AS_SPECIFIED"
    assert result["stat_kind"] == "EXPLORATORY"
    assert result["authorizes_orders"] is False
    assert records[0].exploratory_stat["stat_kind"] == "EXPLORATORY"
    assert result["bars"] == 1


def test_phase2_spec_rejects_unadmitted_indicators_models_and_funding(tmp_path):
    source = _series([(1, 1, 1, 1)] * 5, tf=5)
    rsi_params = _quiet_params()
    rsi_params["indicators"] = [{"alias": "r", "tf": 5, "name": "rsi", "params": {"length": 14}, "output": "rsi"}]
    with pytest.raises(SpecError, match="not admitted"):
        run_spec(tmp_path, "IS-TEST", "phase2", _spec(rsi_params), "b" * 64, series_override=source)
    model_params = _quiet_params()
    model_params["sequence_model_id"] = "DS-1"
    with pytest.raises(SpecError, match="sequence_model_id"):
        run_spec(tmp_path, "IS-TEST", "phase2", _spec(model_params), "c" * 64, series_override=source)
    funded = _spec(_quiet_params())
    funded["instrument"]["funding_bps_per_8h"] = 1.0
    with pytest.raises(SpecError, match="NOT_MODELED"):
        run_spec(tmp_path, "IS-TEST", "phase2", funded, "d" * 64, series_override=source)
    costly = _spec(_quiet_params())
    costly["params"]["cost_bps_per_side"] = 8.5
    with pytest.raises(SpecError, match="cost_bps_per_side"):
        run_spec(tmp_path, "IS-TEST", "phase2", costly, "e" * 64, series_override=source)


def test_phase2_clock_admits_only_the_generic_strategy_at_every_entry():
    series = _series([(10, 12, 9, 11), (20, 22, 19, 21), (30, 32, 29, 31)])
    admitted = run_backtest(series, _admitted(), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert admitted.diagnostics["research_clock"] == PHASE2
    assert admitted.trades == ()
    assert admitted.diagnostics["sample_end_position"]["status"] == "OPEN_AT_SAMPLE_END"
    direct = _run_phase2_single_contract(
        series,
        _admitted(),
        instrument=_inst(),
        risk_config=_risk(),
        equity_sample_stride=60,
        research_clock=PHASE2,
    )
    assert direct.diagnostics["research_clock"] == PHASE2

    class _Custom(IntradayStrategy):
        strategy_id = "custom_unlisted"

        def __init__(self) -> None:
            self.prepared = False
            self.bars = 0

        def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
            self.prepared = True

        def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
            self.bars += 1
            return EngineStepOrders(submit_orders=[_market()])

    rejected = [
        _Custom(),
        DivergenceReversalStrategy(),
        MACrossoverIntradayStrategy(),
        ConfigurableTAStrategy(),
        _Script({0: EngineStepOrders(submit_orders=[_market()])}),
    ]
    for strategy in rejected:
        with pytest.raises(ValueError, match="GenericDeclarativeStrategy"):
            run_backtest(series, strategy, instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
        with pytest.raises(ValueError, match="GenericDeclarativeStrategy"):
            _run_phase2_single_contract(
                series,
                strategy,
                instrument=_inst(),
                risk_config=_risk(),
                equity_sample_stride=60,
                research_clock=PHASE2,
            )
    custom = rejected[0]
    assert custom.prepared is False and custom.bars == 0
    assert len(rejected[2]._fast) == 0
    assert rejected[1]._div_series is None
    script = rejected[4]
    assert script.prepared is False and script.seen == []

    rsi = _admitted(indicators=({"alias": "r", "tf": 5, "name": "rsi", "params": {"length": 14}, "output": "rsi"},))
    with pytest.raises(ValueError, match="not admitted"):
        run_backtest(series, rsi, instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert rsi._seq == 0
    modeled = _admitted(sequence_model_id="DS-1")
    with pytest.raises(ValueError, match="sequence_model_id"):
        run_backtest(series, modeled, instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert len(modeled._atr) == 0
    attached = _admitted()
    attached.attach_external_signals({"ml_signal": {int(series.ts[0]): 1.0}})
    with pytest.raises(ValueError, match="ml_signal"):
        run_backtest(series, attached, instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert attached._seq == 0

    legacy = run_backtest(series, _Script({0: EngineStepOrders(submit_orders=[_market()])}), instrument=_inst(), risk_config=_risk())
    assert "research_clock" not in legacy.diagnostics
    assert len(legacy.trades) == 1

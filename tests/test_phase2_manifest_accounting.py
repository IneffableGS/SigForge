"""Phase 2 manifest identity and partial-close accounting. Research inputs stay separate from derived PnL."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest

from sigforge.indicators import MINUTE_MS, OHLCVSeries
from sigforge.layer1_data.sources.vision_minute_klines import SCHEMA as MINUTE_SCHEMA
from sigforge.layer1_data.sources.vision_timeframe_klines import SCHEMA as TF_SCHEMA
from sigforge.layer7_evolution.research.generic_intraday_strategy import (
    GenericDeclarativeParams,
    GenericDeclarativeStrategy,
)
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    InstrumentSpec,
    IntradayStrategy,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_backtest_job import ENGINE, SpecError, run_spec
from sigforge.layer7_evolution.research.research_input_manifest import file_sha256, replay_identity

PHASE2 = "phase2_single_contract"
START = 1_704_067_200_000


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


def _generic(**over: object) -> GenericDeclarativeStrategy:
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
        "tp_mode": "pct",
        "tp1_pct": 10.0,
        "tp2_pct": 20.0,
        "tp1_position_ratio": 0.5,
        "move_to_breakeven_on_tp1": False,
        "stop_mode": "pct",
        "stop_pct": 40.0,
    }
    body.update(over)
    return GenericDeclarativeStrategy(GenericDeclarativeParams(**body))  # type: ignore[arg-type]


def _inst(**over: object) -> InstrumentSpec:
    body: dict[str, object] = {
        "symbol": "BTCUSDT",
        "tick_size": 0.01,
        "point_value": 1.0,
        "qty_step": 0.001,
        "min_qty": 0.001,
        "commission_bps": 10.0,
        "slippage_ticks": 0.0,
    }
    body.update(over)
    return InstrumentSpec(**body)  # type: ignore[arg-type]


def _risk() -> AccountRiskConfig:
    return AccountRiskConfig(
        initial_equity=100_000.0,
        risk_per_trade=1_000.0,
        max_daily_loss=50_000.0,
        max_trades_per_day=20,
        max_total_position=1_000.0,
    )


def _entry_rows() -> list[tuple[float, float, float, float]]:
    return [
        (100, 102, 98, 100),
        (100, 105, 99, 104),
        (104, 115, 103, 114),
        (114, 130, 113, 128),
    ]


def _spec(params: dict, *, clock: str | None = PHASE2, bar_source: str = "5m") -> dict:
    body = {
        "engine": ENGINE,
        "strategy_id": "generic_strategy",
        "symbol": "TESTUSDT",
        "exec_timeframe_minutes": 5,
        "bar_source": bar_source,
        "start": "2023-12-01",
        "end": "2023-12-01",
        "params": params,
        "instrument": {
            "symbol": "TESTUSDT",
            "tick_size": 0.01,
            "point_value": 1.0,
            "qty_step": 0.001,
            "min_qty": 0.001,
            "commission_per_unit": 0.0,
            "commission_bps": 10.0,
            "slippage_ticks": 0.0,
            "slippage_bps": 0.0,
            "funding_bps_per_8h": 0.0,
            "session_open_utc_minutes": None,
            "session_close_utc_minutes": None,
            "opening_avoidance_minutes": 0,
        },
        "risk": {
            "initial_equity": 100_000.0,
            "risk_per_trade": 1_000.0,
            "risk_is_fraction": False,
            "max_daily_loss": 50_000.0,
            "daily_profit_target": None,
            "max_trades_per_day": 20,
            "max_total_position": 1_000.0,
            "max_leverage": None,
            "slippage_limit_ticks": None,
        },
    }
    if clock is not None:
        body["research_clock"] = clock
    return body


def _params(**over: object) -> dict:
    body: dict[str, object] = {
        "exec_timeframe_minutes": 5,
        "trade_direction": "long_only",
        "atr_period": 1,
        "indicators": [{"alias": "px", "tf": 5, "name": "price", "params": {}, "output": "close"}],
        "long_entry_rules": [{"left": "px", "op": ">", "right": 0.0}],
        "short_entry_rules": [],
        "entry_order_mode": "market",
        "exit_on_opposite_signal": False,
        "tp_mode": "pct",
        "tp1_pct": 10.0,
        "tp2_pct": 20.0,
        "tp1_position_ratio": 0.5,
        "move_to_breakeven_on_tp1": False,
        "stop_mode": "pct",
        "stop_pct": 40.0,
    }
    body.update(over)
    return body


def _trace_prefix(report, cutoff_ts: int) -> list[tuple]:
    return [
        (
            row["open_ts"],
            row["position_side"],
            row["realized_net"],
            row["closed_trade_count"],
            tuple(row["pending_entry_ids"]),
            row["pending_exit_reason"],
        )
        for row in report.diagnostics["research_trace"]
        if row["open_ts"] <= cutoff_ts
    ]


def test_partial_then_final_target_keeps_one_trade_and_reconciles_slices():
    report = run_backtest(_series(_entry_rows()), _generic(), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    assert len(report.trades) == 1
    trade = report.trades[0]
    partials = trade.metadata["partial_fills"]
    assert len(partials) == 1
    partial = partials[0]
    assert partial["kind"] == "PARTIAL_CLOSE"
    assert partial["economic_status"] == "REALIZED_ON_OPEN_POSITION"
    assert partial["reason"] == "tp1"
    assert trade.exit_reason == "tp2"
    assert trade.tp1_filled is True
    assert partial["qty"] + partial["remaining_qty"] == pytest.approx(trade.qty)
    assert partial["qty"] < trade.qty
    tail_qty = trade.qty - partial["qty"]
    tail_gross = (trade.exit_price - trade.entry_price) * tail_qty

    def _fee(price: float, qty: float) -> float:
        return qty * abs(price) * 10.0 / 10_000.0

    assert trade.gross_pnl == pytest.approx(partial["gross_pnl"] + tail_gross)
    assert trade.metadata["entry_commission"] == pytest.approx(_fee(trade.entry_price, trade.qty))
    assert partial["exit_commission"] == pytest.approx(_fee(partial["price"], partial["qty"]))
    assert trade.commission_paid == pytest.approx(
        _fee(trade.entry_price, trade.qty) + _fee(partial["price"], partial["qty"]) + _fee(trade.exit_price, tail_qty)
    )
    assert trade.net_pnl == pytest.approx(trade.gross_pnl - trade.commission_paid - trade.funding_paid)
    assert report.summary["total_net_pnl"] == pytest.approx(trade.net_pnl)
    assert report.summary["total_net_pnl"] != pytest.approx(partial["gross_pnl"])
    assert "bar:2:partial_close:tp1" in report.diagnostics["events"]
    assert report.diagnostics["partial_fills"] == partials


def test_partial_then_stop_closes_only_the_remainder():
    rows = _entry_rows()
    rows[3] = (114, 116, 50, 110)
    report = run_backtest(
        _series(rows),
        _generic(move_to_breakeven_on_tp1=True),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    trade = report.trades[0]
    partial = trade.metadata["partial_fills"][0]
    assert trade.exit_reason == "breakeven_stop"
    assert partial["remaining_qty"] == pytest.approx(trade.qty - partial["qty"])
    assert trade.qty == pytest.approx(partial["qty"] + partial["remaining_qty"])
    assert trade.net_pnl == pytest.approx(trade.gross_pnl - trade.commission_paid)


def test_open_partial_is_not_closed_trade_pnl():
    report = run_backtest(
        _series(_entry_rows()[:3]),
        _generic(),
        instrument=_inst(),
        risk_config=_risk(),
        research_clock=PHASE2,
    )
    assert report.trades == ()
    assert report.summary["total_net_pnl"] == 0
    position = report.diagnostics["sample_end_position"]
    assert position["status"] == "OPEN_AT_SAMPLE_END"
    assert position["total_net_pnl_scope"] == "CLOSED_TRADES_ONLY"
    assert len(position["partial_fills"]) == 1
    partial = position["partial_fills"][0]
    assert position["qty"] == pytest.approx(partial["remaining_qty"])
    assert position["initial_qty"] == pytest.approx(partial["qty"] + position["qty"])
    assert position["entry_commission_paid"] > 0
    assert position["partial_realized_net"] == pytest.approx(position["partial_realized_gross"] - position["partial_exit_commission"])
    assert position["partial_realized_net_excludes_entry_commission"] is True
    assert position["unrealized_pnl"] == pytest.approx((114.0 - position["entry_price"]) * position["qty"])
    assert report.summary["ending_equity"] == report.summary["initial_equity"]
    assert report.diagnostics["partial_fills"][0]["economic_status"] == "REALIZED_ON_OPEN_POSITION"


def test_generic_counterfactual_keeps_past_facts_and_changes_the_input_hash(tmp_path: Path):
    rows = [(100.0 + (i % 3), 102.0 + (i % 3), 99.0 + (i % 3), 100.5 + (i % 3)) for i in range(36)]
    full = _series(rows)
    changed = rows.copy()
    changed[30] = (100.0, 180.0, 40.0, 160.0)
    mutated = _series(changed)
    params = _params(
        indicators=[
            {"alias": "px", "tf": 5, "name": "price", "params": {}, "output": "close"},
            {"alias": "htf", "tf": 15, "name": "sma", "params": {"length": 1, "source": "close"}, "output": "value"},
        ],
        long_entry_rules=[{"left": "px", "op": ">", "right": 0.0}],
        tp_mode="none",
    )
    spec = _spec(params)
    first, first_records, _ = run_spec(tmp_path, "IS-CF", "counterfactual", spec, "a" * 64, series_override=full)
    second, _, _ = run_spec(tmp_path, "IS-CF", "counterfactual", spec, "a" * 64, series_override=mutated)
    cutoff = int(full.ts[24])
    assert _trace_prefix(SimpleReport(first), cutoff) == _trace_prefix(SimpleReport(second), cutoff)
    assert first["config_snapshot"]["input_manifest"]["source_slice_sha256"] != second["config_snapshot"]["input_manifest"]["source_slice_sha256"]
    assert first["summary"]["total_net_pnl"] == 0
    assert second["summary"]["total_net_pnl"] != first["summary"]["total_net_pnl"]
    short, _, _ = run_spec(tmp_path, "IS-CF", "counterfactual", spec, "a" * 64, series_override=_series(rows[:24]))
    assert _trace_prefix(SimpleReport(short), int(full.ts[23])) == _trace_prefix(SimpleReport(first), int(full.ts[23]))
    manifest = first["config_snapshot"]["input_manifest"]
    roles = [(row["role"], row["timeframe_minutes"]) for row in manifest["series"]]
    assert ("source", 5) in roles
    assert ("execution", 5) in roles
    assert ("indicator", 15) in roles
    assert manifest["fact_class"] == "RESEARCH_INPUT"
    assert "total_net_pnl" in manifest["facts"]["derived_not_hashed"]
    assert manifest["identity"]["spec_sha256"] == "a" * 64
    assert first["authorizes_orders"] is False
    assert first_records[0].exploratory_stat["total_net_pnl"] == first["summary"]["total_net_pnl"]
    assert replay_identity(manifest) == replay_identity(first["config_snapshot"]["input_manifest"])


class SimpleReport:
    def __init__(self, result: dict) -> None:
        self.diagnostics = result["diagnostics"]


def test_same_manifest_identity_replays_the_same_economics_and_a_new_file_is_detected(tmp_path: Path):
    series = _series(_entry_rows())
    spec = _spec(_params())
    left, left_records, left_trades = run_spec(tmp_path, "IS-TP", "partial", spec, "b" * 64, series_override=series)
    right, _, right_trades = run_spec(tmp_path, "IS-TP", "partial", spec, "b" * 64, series_override=series)
    assert replay_identity(left["config_snapshot"]["input_manifest"]) == replay_identity(right["config_snapshot"]["input_manifest"])
    assert left["summary"]["total_net_pnl"] == right["summary"]["total_net_pnl"]
    assert left_trades[0]["net_pnl"] == right_trades[0]["net_pnl"]
    assert left_records[0].exploratory_stat["total_net_pnl"] == left["summary"]["total_net_pnl"]
    assert len(left_trades[0]["metadata"]["partial_fills"]) == 1
    renamed = dict(spec)
    other, _, _ = run_spec(tmp_path, "IS-OTHER", "partial", renamed, "c" * 64, series_override=series)
    assert other["config_snapshot"]["input_manifest"]["source_slice_sha256"] == left["config_snapshot"]["input_manifest"]["source_slice_sha256"]
    assert replay_identity(other["config_snapshot"]["input_manifest"]) != replay_identity(left["config_snapshot"]["input_manifest"])

    _write_stores(tmp_path)
    stored = _spec(_params(exec_timeframe_minutes=15, indicators=[{"alias": "px", "tf": 15, "name": "price", "params": {}, "output": "close"}]), bar_source="15m")
    stored["exec_timeframe_minutes"] = 15
    opened, _, _ = run_spec(tmp_path, "IS-STORE", "store", stored, "d" * 64)
    origin = opened["config_snapshot"]["input_manifest"]["origin"]
    assert origin["bar_source"] == "15m"
    assert origin["series_override"] is False
    assert str(origin["store_path"]).endswith("timeframe_klines.db")
    assert origin["store_sha256"] == file_sha256(Path(origin["store_path"]))
    assert origin["store_sha256"] != file_sha256(tmp_path / "research" / "studies" / "minute_klines.db")


def test_phase2_admission_and_legacy_path_stay_in_place():
    series = _series(_entry_rows())

    class _Custom(IntradayStrategy):
        strategy_id = "custom_blocked"

        def on_bar(self, ctx):  # noqa: ANN001
            return None

    with pytest.raises(ValueError, match="GenericDeclarativeStrategy"):
        run_backtest(series, _Custom(), instrument=_inst(), risk_config=_risk(), research_clock=PHASE2)
    legacy = run_backtest(series, _generic(), instrument=_inst(), risk_config=_risk())
    assert "research_clock" not in legacy.diagnostics
    with pytest.raises(SpecError, match="cost_bps_per_side"):
        run_spec(Path("unused"), "IS-NO", "no", _spec(_params(cost_bps_per_side=8.5)), "e" * 64, series_override=series)


def _write_stores(data_dir: Path) -> None:
    studies = data_dir / "research" / "studies"
    studies.mkdir(parents=True, exist_ok=True)
    minute = studies / "minute_klines.db"
    timeframe = studies / "timeframe_klines.db"
    with closing(sqlite3.connect(minute)) as con, con:
        con.executescript(MINUTE_SCHEMA)
        con.execute(
            "INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("TESTUSDT", 1_701_388_800_000, 1, 1, 1, 1, 1, 1),
        )
    with closing(sqlite3.connect(timeframe)) as con, con:
        con.executescript(TF_SCHEMA)
        for k in range(4):
            px = 100.0 + k
            con.execute(
                "INSERT INTO klines_tf VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("TESTUSDT", 15, 1_701_388_800_000 + k * 15 * MINUTE_MS, px, px + 1, px - 1, px, 1, px, None),
            )

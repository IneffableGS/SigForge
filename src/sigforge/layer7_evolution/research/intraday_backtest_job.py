"""Run-once exploratory multi-timeframe intraday strategy spec checker and runner.

Mirrors ``weekly_backtest_job.py`` for intraday event/indicator strategies backed by ``minute_klines.db``
(or arbitrary ``OHLCVSeries`` in programmatic usage). Runs are strictly EXPLORATORY under Option-A accounting
and never emit formal evidence or alter locked studies.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.indicators.series import DAY_MS, OHLCVSeries, resample_ohlcv
from sigforge.layer1_data.sources.vision_timeframe_klines import (
    TF_INTERVALS,
    load_timeframe_klines_db,
    timeframe_klines_symbols,
)
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    InstrumentSpec,
    load_minute_klines_db,
    minute_klines_symbols,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_strategies import (
    STRATEGY_METADATA,
    build_strategy,
    normalize_strategy_params,
)
from sigforge.layer7_evolution.research.weekly_discovery import quarter_of

ENGINE = "intraday_backtest/1"
ALLOWED_EXEC_TIMEFRAMES = (1, 5, 15, 60, 240)
DEFAULT_INSTRUMENT = {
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
}
DEFAULT_RISK = {
    "initial_equity": 100_000.0,
    "risk_per_trade": 500.0,
    "risk_is_fraction": False,
    "max_daily_loss": 1_500.0,
    "daily_profit_target": None,
    "max_trades_per_day": 5,
    "max_total_position": 25.0,
    "max_leverage": None,
    "slippage_limit_ticks": 8.0,
}


class SpecError(ValueError):
    """Validation failure on an intraday strategy spec; ``code`` is stable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise SpecError("WINDOW", f"{what} must be a day YYYY-MM-DD") from exc


def _normalize_instrument(symbol: str, raw: Mapping[str, Any] | None) -> dict[str, Any]:
    data = dict(DEFAULT_INSTRUMENT)
    if raw:
        unknown = set(raw) - (set(DEFAULT_INSTRUMENT) | {"symbol"})
        if unknown:
            raise SpecError("INSTRUMENT", f"unknown instrument fields: {sorted(unknown)}")
        data.update(raw)
    data["symbol"] = symbol
    try:
        spec = InstrumentSpec(**data)
    except (TypeError, ValueError) as exc:
        raise SpecError("INSTRUMENT", str(exc)) from exc
    return {
        "symbol": spec.symbol,
        "tick_size": spec.tick_size,
        "point_value": spec.point_value,
        "qty_step": spec.qty_step,
        "min_qty": spec.min_qty,
        "commission_per_unit": spec.commission_per_unit,
        "commission_bps": spec.commission_bps,
        "slippage_ticks": spec.slippage_ticks,
        "slippage_bps": spec.slippage_bps,
        "funding_bps_per_8h": spec.funding_bps_per_8h,
        "session_open_utc_minutes": spec.session_open_utc_minutes,
        "session_close_utc_minutes": spec.session_close_utc_minutes,
        "opening_avoidance_minutes": spec.opening_avoidance_minutes,
    }


def _normalize_risk(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    data = dict(DEFAULT_RISK)
    if raw:
        unknown = set(raw) - set(DEFAULT_RISK)
        if unknown:
            raise SpecError("RISK", f"unknown risk fields: {sorted(unknown)}")
        data.update(raw)
        if data.get("max_leverage") is not None and "max_total_position" not in raw:
            # Leverage-capped notional sizing should not be artificially throttled by a 25-unit count cap on low-priced assets.
            data["max_total_position"] = 1_000_000_000.0
    try:
        cfg = AccountRiskConfig(**data)
    except (TypeError, ValueError) as exc:
        raise SpecError("RISK", str(exc)) from exc
    return {
        "initial_equity": cfg.initial_equity,
        "risk_per_trade": cfg.risk_per_trade,
        "risk_is_fraction": cfg.risk_is_fraction,
        "max_daily_loss": cfg.max_daily_loss,
        "daily_profit_target": cfg.daily_profit_target,
        "max_trades_per_day": cfg.max_trades_per_day,
        "max_total_position": cfg.max_total_position,
        "max_leverage": cfg.max_leverage,
        "slippage_limit_ticks": cfg.slippage_limit_ticks,
    }


def available_symbol_coverages(data_dir: Path | str) -> dict[str, dict[str, Any]]:
    """Merge ``minute_klines.db`` and ``timeframe_klines.db`` coverages per symbol."""
    m1 = minute_klines_symbols(data_dir)
    tfs = timeframe_klines_symbols(data_dir)
    out: dict[str, dict[str, Any]] = {}
    for sym in sorted(set(m1) | set(tfs)):
        tf_map: dict[str, dict[str, Any]] = {}
        sources: list[str] = []
        if sym in m1:
            tf_map["1"] = dict(m1[sym])
            sources.append("1m")
        for tf_val in sorted(tfs.get(sym, {})):
            tf_map[str(tf_val)] = dict(tfs[sym][tf_val])
            sources.append(f"{tf_val}m")
        primary = m1.get(sym) or tfs[sym][min(tfs[sym])]
        out[sym] = {
            "symbol": sym,
            "bars": int(primary["bars"]),
            "start_ts": int(primary["start_ts"]),
            "end_ts": int(primary["end_ts"]),
            "start": str(primary["start"]),
            "end": str(primary["end"]),
            "sources": sources,
            "timeframes": tf_map,
        }
    return out


def _pick_source_for_window(
    meta: Mapping[str, Any],
    exec_tf: int,
    start: date,
    end: date,
    today: date,
) -> tuple[str, int]:
    """Pick finest local kline store (``1m`` or native ``15m/60m/240m``) covering ``[start, end]``."""
    yesterday = today - timedelta(days=1)
    tfs_raw = meta.get("timeframes")
    if not isinstance(tfs_raw, Mapping):
        # Legacy test fixtures pass flat {start, end, bars} 1m coverage
        sym_start = date.fromisoformat(str(meta["start"]))
        sym_end = min(date.fromisoformat(str(meta["end"])), yesterday)
        if start < sym_start:
            raise SpecError("WINDOW", f"start {start.isoformat()} is before coverage start {sym_start.isoformat()}")
        if end > sym_end:
            raise SpecError("WINDOW", f"end {end.isoformat()} is after {sym_end.isoformat()}")
        return "1m", 1

    eligible: list[tuple[int, date, date]] = []
    if "1" in tfs_raw:
        m = tfs_raw["1"]
        eligible.append((1, date.fromisoformat(str(m["start"])), min(date.fromisoformat(str(m["end"])), yesterday)))
    if exec_tf >= 15:
        for src_tf in sorted(TF_INTERVALS):
            if exec_tf % src_tf == 0 and str(src_tf) in tfs_raw:
                m = tfs_raw[str(src_tf)]
                eligible.append(
                    (src_tf, date.fromisoformat(str(m["start"])), min(date.fromisoformat(str(m["end"])), yesterday))
                )

    if not eligible:
        raise SpecError(
            "TIMEFRAME",
            f"symbol {meta.get('symbol')} has no compatible kline store for {exec_tf}m (available: {list(meta.get('sources') or [])}); "
            "hydrate 1m for <=5m strategies or native >=15m bars",
        )

    for src_tf, s_d, e_d in eligible:
        if start >= s_d and end <= e_d:
            return ("1m" if src_tf == 1 else f"{src_tf}m"), src_tf

    best_tf, best_s, best_e = eligible[0]
    if start < best_s:
        raise SpecError(
            "WINDOW",
            f"start {start.isoformat()} is before {meta.get('symbol')} ({best_tf}m) coverage start {best_s.isoformat()}",
        )
    raise SpecError(
        "WINDOW",
        f"end {end.isoformat()} is after {meta.get('symbol')} ({best_tf}m) coverage end {best_e.isoformat()}",
    )


def check_spec(
    payload: Mapping[str, Any],
    *,
    symbols_meta: Mapping[str, Mapping[str, Any]],
    today: date,
) -> dict[str, Any]:
    """Validate and canonicalize an exploratory intraday strategy spec without reading returns."""
    symbol = str(payload.get("symbol") or "").strip().upper()
    if not symbol or symbol not in symbols_meta:
        avail = ", ".join(sorted(symbols_meta)) or "(none)"
        raise SpecError("SYMBOL", f"symbol {symbol!r} has no local klines (1m or 15m/1h/4h); available: {avail}")

    strategy_id = str(payload.get("strategy_id") or "").strip()
    if strategy_id not in STRATEGY_METADATA:
        raise SpecError("STRATEGY", f"strategy_id must be one of {', '.join(STRATEGY_METADATA)}")

    exec_tf = int(payload.get("exec_timeframe_minutes") or 5)
    if exec_tf not in ALLOWED_EXEC_TIMEFRAMES:
        raise SpecError("TIMEFRAME", f"exec_timeframe_minutes must be one of {ALLOWED_EXEC_TIMEFRAMES}")

    start, end = _day(payload.get("start"), "start"), _day(payload.get("end"), "end")
    if (end - start).days < 1:
        raise SpecError("WINDOW", "window must span at least 2 days (start < end)")

    meta = symbols_meta[symbol]
    bar_source, _ = _pick_source_for_window(meta, exec_tf, start, end, today)

    raw_params = dict(payload.get("params") if isinstance(payload.get("params"), Mapping) else {})
    raw_params["exec_timeframe_minutes"] = exec_tf
    try:
        params = normalize_strategy_params(strategy_id, raw_params)
    except (TypeError, ValueError) as exc:
        raise SpecError("PARAMS", str(exc)) from exc
    if strategy_id == "divergence_reversal":
        div_tf = int(params.get("divergence_timeframe_minutes") or exec_tf)
        if div_tf < exec_tf:
            raise SpecError(
                "PARAMS",
                f"divergence_timeframe_minutes ({div_tf}m) cannot be shorter than exec_timeframe_minutes ({exec_tf}m)",
            )
    elif strategy_id == "configurable_ta_rule":
        htf_mode = str(params.get("htf_filter_mode") or "none")
        htf_tf = int(params.get("htf_timeframe_minutes") or exec_tf)
        if htf_mode != "none" and htf_tf < exec_tf:
            raise SpecError(
                "PARAMS",
                f"htf_timeframe_minutes ({htf_tf}m) cannot be shorter than exec_timeframe_minutes ({exec_tf}m)",
            )

    instrument = _normalize_instrument(symbol, payload.get("instrument") if isinstance(payload.get("instrument"), Mapping) else None)
    risk = _normalize_risk(payload.get("risk") if isinstance(payload.get("risk"), Mapping) else None)

    return {
        "engine": ENGINE,
        "symbol": symbol,
        "strategy_id": strategy_id,
        "exec_timeframe_minutes": exec_tf,
        "bar_source": bar_source,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "params": params,
        "instrument": instrument,
        "risk": risk,
    }


def _date_bounds_ms(start_day: str, end_day: str) -> tuple[int, int]:
    s = datetime.fromisoformat(start_day).replace(tzinfo=timezone.utc)
    e = datetime.fromisoformat(end_day).replace(tzinfo=timezone.utc)
    start_ms = int(s.timestamp() * 1000)
    end_ms = int(e.timestamp() * 1000) + DAY_MS - 1
    return start_ms, end_ms


def load_ohlcv_for_spec(data_dir: Path | str, spec: Mapping[str, Any]) -> tuple[OHLCVSeries, str, int]:
    """Load finest matching OHLCVSeries (1m or native 15m/1h/4h) for ``spec``."""
    sym = str(spec["symbol"]).upper()
    exec_tf = int(spec["exec_timeframe_minutes"])
    start_ms, end_ms = _date_bounds_ms(str(spec["start"]), str(spec["end"]))
    preferred = str(spec.get("bar_source") or "")

    covs = available_symbol_coverages(data_dir)
    meta = covs.get(sym) or {}
    tfs_raw = meta.get("timeframes") if isinstance(meta, Mapping) else {}

    if preferred.endswith("m") and preferred[:-1].isdigit():
        pref_tf = int(preferred[:-1])
        if pref_tf == 1 and "1" in tfs_raw:
            return load_minute_klines_db(data_dir, sym, start_ts=start_ms, end_ts=end_ms), "1m", 1
        if pref_tf in TF_INTERVALS and str(pref_tf) in tfs_raw and exec_tf % pref_tf == 0:
            return load_timeframe_klines_db(data_dir, sym, pref_tf, start_ts=start_ms, end_ts=end_ms), f"{pref_tf}m", pref_tf

    # Fallback resolution: 1m if available covering the window, else finest native <= exec_tf
    d_start, d_end = date.fromisoformat(str(spec["start"])), date.fromisoformat(str(spec["end"]))
    if isinstance(tfs_raw, Mapping) and "1" in tfs_raw:
        s_d = date.fromisoformat(str(tfs_raw["1"]["start"]))
        e_d = date.fromisoformat(str(tfs_raw["1"]["end"]))
        if d_start >= s_d and d_end <= e_d:
            return load_minute_klines_db(data_dir, sym, start_ts=start_ms, end_ts=end_ms), "1m", 1
    for tf_cand in sorted(TF_INTERVALS):
        if exec_tf >= 15 and exec_tf % tf_cand == 0 and isinstance(tfs_raw, Mapping) and str(tf_cand) in tfs_raw:
            s_d = date.fromisoformat(str(tfs_raw[str(tf_cand)]["start"]))
            e_d = date.fromisoformat(str(tfs_raw[str(tf_cand)]["end"]))
            if d_start >= s_d and d_end <= e_d:
                return load_timeframe_klines_db(data_dir, sym, tf_cand, start_ts=start_ms, end_ts=end_ms), f"{tf_cand}m", tf_cand

    return load_minute_klines_db(data_dir, sym, start_ts=start_ms, end_ts=end_ms), "1m", 1


def coverage_check(data_dir: Path | str, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    """Count available bars in the chosen window (reads timestamps only, never returns)."""
    symbols_meta = available_symbol_coverages(data_dir)
    sym = spec.get("symbol")
    if sym not in symbols_meta:
        return None
    raw_series, bar_source, src_tf = load_ohlcv_for_spec(data_dir, spec)
    tf = int(spec.get("exec_timeframe_minutes") or 5)
    ratio = max(1, tf // max(1, src_tf))
    return {
        "bars_1m": len(raw_series),
        "bars_raw": len(raw_series),
        "bar_source": bar_source,
        "exec_bars_est": len(raw_series) // ratio,
        "days": (date.fromisoformat(spec["end"]) - date.fromisoformat(spec["start"])).days + 1,
    }


def _load_sequence_signals(data_dir: Path | str, seq_model_id: str) -> dict[int, float]:
    from sigforge.application import research_runs as runs

    sig_path = runs.run_dir(data_dir, seq_model_id) / "signals.json"
    if not sig_path.is_file():
        raise SpecError("PARAMS", f"sequence_model_id {seq_model_id!r} has no OOS signals.json")
    body = json.loads(sig_path.read_text(encoding="utf-8"))
    raw = body.get("signals") or {}
    return {int(k): float(v) for k, v in raw.items()}


def run_spec(
    data_dir: Path | str,
    record_id: str,
    name: str,
    spec: Mapping[str, Any],
    spec_sha256: str,
    *,
    now: datetime | None = None,
    series_override: OHLCVSeries | None = None,
) -> tuple[dict[str, Any], list[ExplorationRecord], list[dict[str, Any]]]:
    """Execute an exploratory intraday strategy spec and produce result, Option-A ledger record, and trade rows."""
    now = now or datetime.now(timezone.utc)
    if spec.get("engine") != ENGINE:
        raise SpecError("ENGINE", f"spec engine {spec.get('engine')!r} is not {ENGINE}")

    if series_override is not None:
        raw_series = series_override
    else:
        raw_series, _, _ = load_ohlcv_for_spec(data_dir, spec)

    exec_tf = int(spec["exec_timeframe_minutes"])
    exec_series = raw_series if raw_series.timeframe_minutes == exec_tf else resample_ohlcv(raw_series, exec_tf)
    strategy = build_strategy(str(spec["strategy_id"]), spec.get("params"))
    seq_id = str((spec.get("params") or {}).get("sequence_model_id") or "").strip()
    if seq_id and hasattr(strategy, "attach_external_signals"):
        strategy.attach_external_signals({"ml_signal": _load_sequence_signals(data_dir, seq_id)})
    instrument = InstrumentSpec(**spec["instrument"])
    risk_cfg = AccountRiskConfig(**spec["risk"])

    report = run_backtest(exec_series, strategy, instrument=instrument, risk_config=risk_cfg)
    trade_rows = [t.to_dict() for t in report.trades]
    summary = dict(report.summary)
    result = {
        "record_id": record_id,
        "kind": "intraday_spec",
        "name": name,
        "spec": dict(spec),
        "spec_sha256": spec_sha256,
        "evaluated_at": now.isoformat(),
        "stat_kind": "EXPLORATORY",
        "symbol": report.symbol,
        "strategy_id": report.strategy_id,
        "timeframe_minutes": report.timeframe_minutes,
        "bars": report.bars,
        "summary": summary,
        "daily_pnl": list(report.daily_pnl),
        "equity_curve": list(report.equity_curve),
        "trades_preview": trade_rows[:50],
        "trades_count": len(trade_rows),
        "diagnostics": dict(report.diagnostics),
    }

    keys = (
        "trades",
        "win_rate",
        "profit_factor",
        "mean_r",
        "total_net_pnl",
        "total_return_pct",
        "max_drawdown_pct",
        "daily_sharpe",
    )
    record = ExplorationRecord(
        exploration_id=f"{record_id}:{spec_sha256[:12]}",
        unit_id=record_id,
        utc_day=now.date().isoformat(),
        description=f"exploratory intraday backtest ({report.strategy_id}): {name}",
        outcome="RECORDED",
        parameters={
            "kind": "intraday_spec",
            "record_id": record_id,
            "spec_sha256": spec_sha256,
            "quarter": quarter_of(now.date()),
            "symbol": spec["symbol"],
            "strategy_id": spec["strategy_id"],
            "exec_timeframe_minutes": exec_tf,
            "start": spec["start"],
            "end": spec["end"],
        },
        exploratory_stat={"stat_kind": "EXPLORATORY", **{k: summary.get(k) for k in keys}},
    )
    return result, [record], trade_rows

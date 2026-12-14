"""Run-once exploratory multi-timeframe intraday strategy spec checker and runner.

Mirrors ``weekly_backtest_job.py`` for intraday event/indicator strategies backed by ``minute_klines.db``
(or arbitrary ``OHLCVSeries`` in programmatic usage). Runs are strictly EXPLORATORY under Option-A accounting
and never emit formal evidence or alter locked studies.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.indicators.series import DAY_MS, OHLCVSeries, resample_ohlcv
from sigforge.layer1_data.sources.vision_timeframe_klines import (
    TF_INTERVALS,
    load_timeframe_klines_db,
    timeframe_klines_db_path,
    timeframe_klines_symbols,
)
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord
from sigforge.layer7_evolution.research.validation_diagnostics import (
    daily_net_returns,
    single_run_validation_diagnostics,
    trial_count_from_ledger,
)
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    InstrumentSpec,
    load_minute_klines_db,
    minute_klines_db_path,
    minute_klines_symbols,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_param_catalog import (
    CONFIGURABLE_SCHEMA,
    DIVERGENCE_SCHEMA,
    GENERIC_RULE_BUILDER_SUBKEYS,
    GENERIC_SCHEMA,
    INSTRUMENT_SCHEMA,
    MA_CROSS_SCHEMA,
    RISK_SCHEMA,
    SPEC_CORE_SCHEMA,
    STRATEGY_VERSIONS,
    resolve_symbol_instrument_profile,
)
from sigforge.layer7_evolution.research.research_input_manifest import (
    PHASE2_ADMITTED_INDICATORS,
    PHASE2_RESEARCH_CLOCK,
    build_input_manifest,
    file_sha256,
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

    def __init__(self, code: str, message: str, *, issues: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.issues: list[dict[str, Any]] = list(issues or [])


def _issue(field: str, scope: str, step: int, code: str, message: str) -> dict[str, Any]:
    return {"field": field, "scope": scope, "step": step, "code": code, "message": message}


def _strategy_param_schema(strategy_id: str) -> list[dict[str, Any]]:
    return {
        "divergence_reversal": DIVERGENCE_SCHEMA,
        "generic_strategy": GENERIC_SCHEMA,
        "configurable_ta_rule": CONFIGURABLE_SCHEMA,
        "ma_crossover_intraday": MA_CROSS_SCHEMA,
    }.get(strategy_id, [])


def _is_field_applicable(field: Mapping[str, Any], flat_values: Mapping[str, Any]) -> bool:
    deps = field.get("depends_on")
    if not isinstance(deps, Mapping) or not deps:
        return True
    for dep_key, expected in deps.items():
        actual = flat_values.get(dep_key)
        if isinstance(expected, (list, tuple, set)):
            if actual not in expected:
                return False
        elif actual != expected:
            return False
    return True


def _values_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) is bool(b) and type(a) is type(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_values_equal(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        return set(a) == set(b) and all(_values_equal(a[k], b[k]) for k in a)
    if a is None or b is None:
        return a is None and b is None
    return str(a).strip() == str(b).strip()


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
    inspected_at = datetime.now(timezone.utc).isoformat()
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
        has_tbv = bool(
            (m1.get(sym) or {}).get("has_taker_buy_volume")
            or any(tf_info.get("has_taker_buy_volume") for tf_info in tfs.get(sym, {}).values())
        )
        ver_payload = json.dumps({"symbol": sym, "timeframes": tf_map, "has_taker_buy_volume": has_tbv}, sort_keys=True)
        data_version = hashlib.sha256(ver_payload.encode("utf-8")).hexdigest()[:12]
        out[sym] = {
            "symbol": sym,
            "bars": int(primary["bars"]),
            "start_ts": int(primary["start_ts"]),
            "end_ts": int(primary["end_ts"]),
            "start": str(primary["start"]),
            "end": str(primary["end"]),
            "sources": sources,
            "timeframes": tf_map,
            "data_version": data_version,
            "inspected_at": inspected_at,
            "capabilities": {
                "has_taker_buy_volume": has_tbv,
                "has_spread": False,
                "has_session_tags": False,
            },
            "instrument_profile": resolve_symbol_instrument_profile(sym),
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
            msg = f"start {start.isoformat()} is before coverage start {sym_start.isoformat()}"
            raise SpecError("WINDOW", msg, issues=[_issue("start", "spec", 1, "WINDOW", msg)])
        if end > sym_end:
            msg = f"end {end.isoformat()} is after {sym_end.isoformat()}"
            raise SpecError("WINDOW", msg, issues=[_issue("end", "spec", 1, "WINDOW", msg)])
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
        msg = (
            f"symbol {meta.get('symbol')} has no compatible kline store for {exec_tf}m (available: {list(meta.get('sources') or [])}); "
            "hydrate 1m for <=5m strategies or native >=15m bars"
        )
        raise SpecError("TIMEFRAME", msg, issues=[_issue("exec_timeframe_minutes", "spec", 2, "TIMEFRAME", msg)])

    for src_tf, s_d, e_d in eligible:
        if start >= s_d and end <= e_d:
            return ("1m" if src_tf == 1 else f"{src_tf}m"), src_tf

    best_tf, best_s, best_e = eligible[0]
    if start < best_s:
        msg = f"start {start.isoformat()} is before {meta.get('symbol')} ({best_tf}m) coverage start {best_s.isoformat()}"
        raise SpecError("WINDOW", msg, issues=[_issue("start", "spec", 1, "WINDOW", msg)])
    msg = f"end {end.isoformat()} is after {meta.get('symbol')} ({best_tf}m) coverage end {best_e.isoformat()}"
    raise SpecError("WINDOW", msg, issues=[_issue("end", "spec", 1, "WINDOW", msg)])


def _validate_strict_confirmation(
    *,
    payload: Mapping[str, Any],
    spec: Mapping[str, Any],
    meta: Mapping[str, Any],
    raw_params: Mapping[str, Any],
    raw_instrument: Mapping[str, Any] | None,
    raw_risk: Mapping[str, Any] | None,
) -> None:
    issues: list[dict[str, Any]] = []
    strategy_id = str(spec["strategy_id"])
    params = spec["params"]
    instrument = spec["instrument"]
    risk = spec["risk"]
    flat_values: dict[str, Any] = {
        **params,
        **instrument,
        **risk,
        "symbol": spec["symbol"],
        "strategy_id": strategy_id,
        "exec_timeframe_minutes": spec["exec_timeframe_minutes"],
        "start": spec["start"],
        "end": spec["end"],
        "name": str(payload.get("name") or "").strip(),
        "submitted_by": str(payload.get("submitted_by") or "").strip(),
        "hypothesis_id": str(payload.get("hypothesis_id") or "").strip(),
    }

    if not flat_values["name"]:
        issues.append(_issue("name", "spec", 1, "NAME", "必须填写规格名称"))
    if not flat_values["submitted_by"]:
        flat_values["submitted_by"] = "owner"
    if not isinstance(payload.get("params"), Mapping):
        issues.append(_issue("params", "params", 2, "PARAMS", "必须提供完整的策略参数配置"))
    if not isinstance(raw_instrument, Mapping):
        issues.append(_issue("instrument", "instrument", 3, "INSTRUMENT", "必须提供完整的合约执行与成本参数"))
    if not isinstance(raw_risk, Mapping):
        issues.append(_issue("risk", "risk", 3, "RISK", "必须提供完整的仓位与风险控制参数"))

    strat_schema = _strategy_param_schema(strategy_id)
    for field in strat_schema:
        key = field["key"]
        if not _is_field_applicable(field, flat_values):
            continue
        if field.get("type") == "rule_builder":
            for subk in GENERIC_RULE_BUILDER_SUBKEYS:
                if subk not in raw_params:
                    issues.append(_issue(subk, "params", int(field["step"]), "MISSING_PARAM", f"缺少通用规则必填字段: {subk}"))
        elif key not in raw_params:
            issues.append(_issue(key, "params", int(field["step"]), "MISSING_PARAM", f"缺少策略参数: {field['label']}"))

    if isinstance(raw_instrument, Mapping):
        for field in INSTRUMENT_SCHEMA:
            key = field["key"]
            if _is_field_applicable(field, flat_values) and key not in raw_instrument:
                issues.append(_issue(key, "instrument", int(field["step"]), "MISSING_PARAM", f"缺少合约执行参数: {field['label']}"))

    if isinstance(raw_risk, Mapping):
        for field in RISK_SCHEMA:
            key = field["key"]
            if _is_field_applicable(field, flat_values) and key not in raw_risk:
                issues.append(_issue(key, "risk", int(field["step"]), "MISSING_PARAM", f"缺少风险控制参数: {field['label']}"))

    confirmation = payload.get("confirmation")
    if not isinstance(confirmation, Mapping):
        issues.append(_issue("confirmation", "spec", 4, "UNCONFIRMED", "缺少配置快照"))
    else:
        if not str(confirmation.get("confirmed_at") or "").strip():
            issues.append(_issue("confirmed_at", "spec", 4, "UNCONFIRMED", "缺少确认时间戳"))

        expected_auto = confirmation.get("expected_auto")
        if isinstance(expected_auto, Mapping):
            if "bar_source" in expected_auto and expected_auto["bar_source"] != spec["bar_source"]:
                issues.append(_issue("bar_source", "spec", 1, "AUTO_DRIFT", f"数据源已变化: 确认={expected_auto['bar_source']} 实际={spec['bar_source']}"))
            if "data_version" in expected_auto and expected_auto["data_version"] != spec["data_version"]:
                issues.append(_issue("data_version", "spec", 1, "AUTO_DRIFT", f"数据版本已变化: 确认={expected_auto['data_version']} 实际={spec['data_version']}"))
            if "strategy_version" in expected_auto and expected_auto["strategy_version"] != spec["strategy_version"]:
                issues.append(_issue("strategy_version", "spec", 1, "AUTO_DRIFT", f"策略版本已变化: 确认={expected_auto['strategy_version']} 实际={spec['strategy_version']}"))

        manual_conf = confirmation.get("manual") if isinstance(confirmation.get("manual"), Mapping) else {}
        rec_conf = confirmation.get("recommended") if isinstance(confirmation.get("recommended"), Mapping) else {}
        profile = meta.get("instrument_profile") if isinstance(meta.get("instrument_profile"), Mapping) else resolve_symbol_instrument_profile(str(spec["symbol"]))
        auto_resolved = bool(profile.get("auto_resolved"))

        for field in [*SPEC_CORE_SCHEMA, *strat_schema, *INSTRUMENT_SCHEMA, *RISK_SCHEMA]:
            key = field["key"]
            if not _is_field_applicable(field, flat_values):
                continue
            pclass = str(field["param_class"])
            canonical_val = flat_values.get(key)

            # Opening avoidance > 0 turns session_open_utc_minutes into a mandatory manual confirmation
            if key == "session_open_utc_minutes" and int(instrument.get("opening_avoidance_minutes") or 0) > 0:
                pclass = "manual"
            if field["scope"] == "instrument" and key in ("tick_size", "point_value", "qty_step", "min_qty"):
                if not auto_resolved or not _values_equal(canonical_val, profile.get(key)):
                    pclass = "manual"

            if pclass == "manual":
                entry = manual_conf.get(key)
                if not isinstance(entry, Mapping) or entry.get("confirmed") is not True:
                    issues.append(_issue(key, field["scope"], int(field["step"]), "UNCONFIRMED_MANUAL", f"人工参数「{field['label']}」尚未确认"))
                elif not _values_equal(entry.get("value"), canonical_val):
                    issues.append(_issue(key, field["scope"], int(field["step"]), "CONFIRM_MISMATCH", f"人工参数「{field['label']}」确认值与提交值不一致"))
            elif pclass == "recommended":
                entry = rec_conf.get(key)
                if not isinstance(entry, Mapping) or entry.get("confirmed") is not True:
                    issues.append(_issue(key, field["scope"], int(field["step"]), "UNCONFIRMED_RECOMMENDED", f"推荐参数「{field['label']}」尚未确认接受或修改"))
                elif entry.get("status") not in ("accepted", "modified"):
                    issues.append(_issue(key, field["scope"], int(field["step"]), "UNCONFIRMED_RECOMMENDED", f"推荐参数「{field['label']}」缺少有效确认状态"))
                elif not _values_equal(entry.get("value"), canonical_val):
                    issues.append(_issue(key, field["scope"], int(field["step"]), "CONFIRM_MISMATCH", f"推荐参数「{field['label']}」确认值与提交值不一致"))

    if issues:
        msg = issues[0]["message"] + (f"（另有 {len(issues) - 1} 项待处理）" if len(issues) > 1 else "")
        raise SpecError(issues[0]["code"], msg, issues=issues)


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
        msg = f"symbol {symbol!r} has no local klines (1m or 15m/1h/4h); available: {avail}"
        raise SpecError("SYMBOL", msg, issues=[_issue("symbol", "spec", 1, "SYMBOL", msg)])

    strategy_id = str(payload.get("strategy_id") or "").strip()
    if strategy_id not in STRATEGY_METADATA:
        msg = f"strategy_id must be one of {', '.join(STRATEGY_METADATA)}"
        raise SpecError("STRATEGY", msg, issues=[_issue("strategy_id", "spec", 1, "STRATEGY", msg)])

    exec_tf = int(payload.get("exec_timeframe_minutes") or 5)
    if exec_tf not in ALLOWED_EXEC_TIMEFRAMES:
        msg = f"exec_timeframe_minutes must be one of {ALLOWED_EXEC_TIMEFRAMES}"
        raise SpecError("TIMEFRAME", msg, issues=[_issue("exec_timeframe_minutes", "spec", 1, "TIMEFRAME", msg)])

    start, end = _day(payload.get("start"), "start"), _day(payload.get("end"), "end")
    if (end - start).days < 1:
        msg = "window must span at least 2 days (start < end)"
        raise SpecError("WINDOW", msg, issues=[_issue("start", "spec", 1, "WINDOW", msg)])

    meta = symbols_meta[symbol]
    bar_source, _ = _pick_source_for_window(meta, exec_tf, start, end, today)

    raw_params_input = payload.get("params") if isinstance(payload.get("params"), Mapping) else {}
    raw_params = dict(raw_params_input)
    raw_params["exec_timeframe_minutes"] = exec_tf
    try:
        params = normalize_strategy_params(strategy_id, raw_params)
    except (TypeError, ValueError) as exc:
        raise SpecError("PARAMS", str(exc), issues=[_issue("params", "params", 2, "PARAMS", str(exc))]) from exc

    caps = meta.get("capabilities") if isinstance(meta.get("capabilities"), Mapping) else {"has_taker_buy_volume": False}
    if strategy_id == "divergence_reversal":
        div_tf = int(params.get("divergence_timeframe_minutes") or exec_tf)
        if div_tf < exec_tf or div_tf % exec_tf != 0:
            msg = (
                f"divergence_timeframe_minutes ({div_tf}m) must be >= exec_timeframe_minutes ({exec_tf}m) "
                "and an integer multiple of it"
            )
            raise SpecError("PARAMS", msg, issues=[_issue("divergence_timeframe_minutes", "params", 1, "PARAMS", msg)])
        if (params.get("enable_orderflow_confirm") or params.get("require_orderflow_confirm")) and not caps.get("has_taker_buy_volume", False):
            msg = "当前本地 OHLCV 数据源不含主动买成交量（taker_buy_volume），请在第 1 步点击「补全主动买成交量」后再开启订单流确认"
            raise SpecError("DATA_CAPABILITY", msg, issues=[_issue("enable_orderflow_confirm", "params", 2, "DATA_CAPABILITY", msg)])
    elif strategy_id == "configurable_ta_rule":
        htf_mode = str(params.get("htf_filter_mode") or "none")
        htf_tf = int(params.get("htf_timeframe_minutes") or exec_tf)
        if htf_mode != "none" and (htf_tf < exec_tf or htf_tf % exec_tf != 0):
            msg = (
                f"htf_timeframe_minutes ({htf_tf}m) must be >= exec_timeframe_minutes ({exec_tf}m) "
                "and an integer multiple of it"
            )
            raise SpecError("PARAMS", msg, issues=[_issue("htf_timeframe_minutes", "params", 1, "PARAMS", msg)])
    elif strategy_id == "generic_strategy":
        td = str(params.get("trade_direction") or "both")
        has_long = bool(params.get("long_entry_rules")) or bool(str(params.get("long_entry_expr") or "").strip())
        has_short = bool(params.get("short_entry_rules")) or bool(str(params.get("short_entry_expr") or "").strip())
        if td in ("both", "long_only") and not has_long:
            msg = "交易方向允许做多时，必须至少配置一条做多入场规则或做多安全表达式"
            raise SpecError("PARAMS", msg, issues=[_issue("indicators", "params", 2, "PARAMS", msg)])
        if td in ("both", "short_only") and not has_short:
            msg = "交易方向允许做空时，必须至少配置一条做空入场规则或做空安全表达式"
            raise SpecError("PARAMS", msg, issues=[_issue("indicators", "params", 2, "PARAMS", msg)])

    raw_instrument_input = payload.get("instrument") if isinstance(payload.get("instrument"), Mapping) else None
    raw_risk_input = payload.get("risk") if isinstance(payload.get("risk"), Mapping) else None
    instrument = _normalize_instrument(symbol, raw_instrument_input)
    risk = _normalize_risk(raw_risk_input)

    if int(instrument.get("opening_avoidance_minutes") or 0) > 0 and instrument.get("session_open_utc_minutes") is None:
        msg = "设置开盘禁交易时长 (>0) 时必须同时指定交易时段开盘时刻"
        raise SpecError("INSTRUMENT", msg, issues=[_issue("session_open_utc_minutes", "instrument", 2, "INSTRUMENT", msg)])
    if instrument.get("session_open_utc_minutes") is not None and not (0 <= int(instrument["session_open_utc_minutes"]) <= 1439):
        msg = "开盘时刻必须在 0..1439 分钟之间"
        raise SpecError("INSTRUMENT", msg, issues=[_issue("session_open_utc_minutes", "instrument", 2, "INSTRUMENT", msg)])
    if instrument.get("session_close_utc_minutes") is not None and not (0 <= int(instrument["session_close_utc_minutes"]) <= 1439):
        msg = "收盘时刻必须在 0..1439 分钟之间"
        raise SpecError("INSTRUMENT", msg, issues=[_issue("session_close_utc_minutes", "instrument", 2, "INSTRUMENT", msg)])

    slip_lim = risk.get("slippage_limit_ticks")
    if slip_lim is not None and float(instrument.get("slippage_ticks") or 0.0) > float(slip_lim):
        msg = f"单边固定滑点 ({instrument['slippage_ticks']} ticks) 超过了滑点门禁上限 ({slip_lim} ticks)，将导致全部交易被拦截"
        raise SpecError("RISK", msg, issues=[_issue("slippage_ticks", "instrument", 3, "RISK", msg)])

    if risk.get("risk_is_fraction"):
        if not (0.0 < float(risk["risk_per_trade"]) <= 0.25):
            msg = "开启按权益比例定仓时，单笔风险比例必须在 (0, 0.25] 之间"
            raise SpecError("RISK", msg, issues=[_issue("risk_per_trade", "risk", 3, "RISK", msg)])
    else:
        if float(risk["risk_per_trade"]) >= float(risk["initial_equity"]):
            msg = "单笔风险预算必须严格小于初始账户权益"
            raise SpecError("RISK", msg, issues=[_issue("risk_per_trade", "risk", 3, "RISK", msg)])
        if float(risk["risk_per_trade"]) > float(risk["max_daily_loss"]):
            msg = "单笔风险预算不得大于当日最大亏损熔断线"
            raise SpecError("RISK", msg, issues=[_issue("risk_per_trade", "risk", 3, "RISK", msg)])
    if risk.get("daily_profit_target") is not None and float(risk["daily_profit_target"]) <= 0:
        msg = "启用当日盈利目标时必须大于 0"
        raise SpecError("RISK", msg, issues=[_issue("daily_profit_target", "risk", 3, "RISK", msg)])

    spec = {
        "engine": ENGINE,
        "symbol": symbol,
        "strategy_id": strategy_id,
        "strategy_version": STRATEGY_VERSIONS.get(strategy_id, f"{strategy_id}/1.0"),
        "exec_timeframe_minutes": exec_tf,
        "bar_source": bar_source,
        "data_version": str(meta.get("data_version") or "legacy"),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "params": params,
        "instrument": instrument,
        "risk": risk,
    }
    if "research_clock" in payload:
        clock = payload.get("research_clock")
        if clock != PHASE2_RESEARCH_CLOCK:
            msg = "research_clock must be phase2_single_contract"
            raise SpecError("CLOCK", msg, issues=[_issue("research_clock", "spec", 1, "CLOCK", msg)])
        _reject_phase2_spec(spec)
        spec["research_clock"] = PHASE2_RESEARCH_CLOCK

    if payload.get("strict_confirm"):
        _validate_strict_confirmation(
            payload=payload,
            spec=spec,
            meta=meta,
            raw_params=raw_params_input,
            raw_instrument=raw_instrument_input,
            raw_risk=raw_risk_input,
        )

    return spec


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


def _phase2_indicator_series(strategy: Any, spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    consumed = getattr(strategy, "_phase2_consumed_series", None)
    if not isinstance(consumed, Mapping):
        return []
    aliases: dict[int, list[str]] = {}
    for slot in (spec.get("params") or {}).get("indicators") or []:
        if not isinstance(slot, Mapping):
            continue
        tf = int(slot.get("tf") or spec["exec_timeframe_minutes"])
        alias = str(slot.get("alias") or "")
        if alias:
            aliases.setdefault(tf, []).append(alias)
    rows: list[dict[str, Any]] = []
    for tf in sorted(consumed):
        series = consumed[tf]
        rows.append(
            {
                "timeframe_minutes": int(tf),
                "aliases": aliases.get(int(tf), []),
                "ts": series.ts,
                "open": series.open,
                "high": series.high,
                "low": series.low,
                "close": series.close,
                "volume": series.volume,
            }
        )
    return rows


def _phase2_store_path(data_dir: Path | str, series_override: bool, bar_source: str) -> Path | None:
    if series_override:
        return None
    if bar_source == "1m":
        path = minute_klines_db_path(data_dir)
    elif bar_source.endswith("m") and bar_source[:-1].isdigit() and int(bar_source[:-1]) in TF_INTERVALS:
        path = timeframe_klines_db_path(data_dir)
    else:
        return None
    return path if path.is_file() else None


def _reject_phase2_spec(spec: Mapping[str, Any]) -> None:
    if str(spec.get("strategy_id")) != "generic_strategy":
        raise SpecError("CLOCK", "phase2_single_contract admits generic_strategy only")
    params = dict(spec.get("params") or {})
    if str(params.get("sequence_model_id") or "").strip():
        raise SpecError("CLOCK", "phase2_single_contract rejects sequence_model_id and ml_signal")
    if params.get("entry_order_mode") not in (None, "market"):
        raise SpecError("CLOCK", "phase2_single_contract accepts market signal orders only")
    if "cost_bps_per_side" in spec or "cost_bps_per_side" in params:
        raise SpecError("CLOCK", "phase2_single_contract does not accept weekly cost_bps_per_side")
    from sigforge.layer7_evolution.research.generic_intraday_strategy import normalize_generic_params

    normalized = normalize_generic_params(params)
    for slot in normalized["indicators"]:
        name = str(slot.get("name") or "")
        if name not in PHASE2_ADMITTED_INDICATORS:
            raise SpecError("INDICATOR", f"indicator {name} is not admitted on phase2_single_contract")
    funding = float((spec.get("instrument") or {}).get("funding_bps_per_8h") or 0.0)
    if funding > 0:
        raise SpecError("COST", "phase2 funding_bps_per_8h > 0 is NOT_MODELED")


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
        bar_source = f"{raw_series.timeframe_minutes}m"
    else:
        raw_series, bar_source, _src_tf = load_ohlcv_for_spec(data_dir, spec)

    exec_tf = int(spec["exec_timeframe_minutes"])
    research_clock = spec.get("research_clock")
    phase2_manifest = None
    if research_clock is not None and research_clock != PHASE2_RESEARCH_CLOCK:
        raise SpecError("CLOCK", f"unsupported research_clock {research_clock!r}")
    if research_clock == PHASE2_RESEARCH_CLOCK:
        _reject_phase2_spec(spec)
        checked = strict_resample_ohlcv(raw_series, exec_tf)
        if len(checked.series) == 0:
            raise SpecError("INTEGRITY", "phase2 research series has no complete buckets")
        exec_series = checked.series
        strategy = build_strategy(str(spec["strategy_id"]), spec.get("params"))
        instrument = InstrumentSpec(**spec["instrument"])
        risk_cfg = AccountRiskConfig(**spec["risk"])
        report = run_backtest(
            exec_series,
            strategy,
            instrument=instrument,
            risk_config=risk_cfg,
            research_clock=PHASE2_RESEARCH_CLOCK,
        )
        store = _phase2_store_path(data_dir, series_override is not None, bar_source)
        phase2_manifest = build_input_manifest(
            source_ts=raw_series.ts,
            source_open=raw_series.open,
            source_high=raw_series.high,
            source_low=raw_series.low,
            source_close=raw_series.close,
            source_volume=raw_series.volume,
            research_ts=exec_series.ts,
            research_open=exec_series.open,
            research_high=exec_series.high,
            research_low=exec_series.low,
            research_close=exec_series.close,
            research_volume=exec_series.volume,
            symbol=str(spec["symbol"]),
            source_timeframe_minutes=raw_series.timeframe_minutes,
            exec_timeframe_minutes=exec_tf,
            start=str(spec["start"]),
            end=str(spec["end"]),
            buckets=checked.buckets,
            dropped_incomplete=checked.dropped_incomplete,
            commission_bps=instrument.commission_bps,
            slippage_ticks=instrument.slippage_ticks,
            store_path=None if store is None else str(store),
            store_sha256=file_sha256(store),
            record_id=record_id,
            spec_sha256=spec_sha256,
            research_clock=PHASE2_RESEARCH_CLOCK,
            bar_source=bar_source,
            series_override=series_override is not None,
            indicator_series=_phase2_indicator_series(strategy, spec),
        )
    else:
        is_dual_tsmom = (
            spec["strategy_id"] == "configurable_ta_rule"
            and spec.get("params", {}).get("signal_kind") == "dual_tsmom"
        )
        if is_dual_tsmom:
            checked = strict_resample_ohlcv(raw_series, exec_tf)
            start_ms, end_ms = _date_bounds_ms(spec["start"], spec["end"])
            expected = (end_ms + 1 - start_ms) // (exec_tf * 60_000)
            if (checked.dropped_incomplete or len(checked.series) != expected
                    or not expected or checked.series.ts[0] != start_ms):
                raise SpecError("INTEGRITY", "dual_tsmom requires complete execution buckets")
            exec_series = checked.series
        else:
            exec_series = raw_series if raw_series.timeframe_minutes == exec_tf else resample_ohlcv(raw_series, exec_tf)
        strategy = build_strategy(str(spec["strategy_id"]), spec.get("params"))
        seq_id = str((spec.get("params") or {}).get("sequence_model_id") or "").strip()
        if seq_id and hasattr(strategy, "attach_external_signals"):
            strategy.attach_external_signals({"ml_signal": _load_sequence_signals(data_dir, seq_id)})
        instrument = InstrumentSpec(**spec["instrument"])
        risk_cfg = AccountRiskConfig(**spec["risk"])
        sig_exit_timing = str(
            spec.get("signal_exit_timing") or ("next_bar_open" if is_dual_tsmom else "same_bar_close_legacy")
        )
        report = run_backtest(
            exec_series,
            strategy,
            instrument=instrument,
            risk_config=risk_cfg,
            signal_exit_timing=sig_exit_timing,
        )
    trade_rows = [t.to_dict() for t in report.trades]
    summary = dict(report.summary)
    strategy_version = str(spec.get("strategy_version") or STRATEGY_VERSIONS.get(str(spec["strategy_id"]), "unknown"))
    data_version = str(spec.get("data_version") or "unknown")
    config_snapshot = {
        "engine": spec["engine"],
        "strategy_id": spec["strategy_id"],
        "strategy_version": strategy_version,
        "symbol": spec["symbol"],
        "bar_source": spec.get("bar_source"),
        "data_version": data_version,
        "exec_timeframe_minutes": exec_tf,
        "start": spec["start"],
        "end": spec["end"],
        "spec_sha256": spec_sha256,
        "params": dict(spec.get("params") or {}),
        "instrument": dict(spec.get("instrument") or {}),
        "risk": dict(spec.get("risk") or {}),
    }
    if phase2_manifest is not None:
        config_snapshot["research_clock"] = PHASE2_RESEARCH_CLOCK
        config_snapshot["input_manifest"] = phase2_manifest
    try:
        daily_rets = daily_net_returns(report.daily_pnl, float(summary["initial_equity"]))
    except (KeyError, TypeError, ValueError, OverflowError):
        daily_rets = []  # Invalid account path. Keep the job, with DSR NOT_EVALUABLE.
    result = {
        "record_id": record_id,
        "kind": "intraday_spec",
        "name": name,
        "spec": dict(spec),
        "spec_sha256": spec_sha256,
        "strategy_version": strategy_version,
        "data_version": data_version,
        "config_snapshot": config_snapshot,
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
        "validation_diagnostics": single_run_validation_diagnostics(
            daily_rets,
            number_of_trials=trial_count_from_ledger(data_dir, kind="intraday_spec", record_id=record_id),
            trial_count_source="LEDGER_KIND_PLUS_CURRENT:intraday_spec",
            purge_gap=None,
            post_test_embargo="NOT_APPLICABLE",
        ),
    }
    if phase2_manifest is not None:
        result["authorizes_orders"] = False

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

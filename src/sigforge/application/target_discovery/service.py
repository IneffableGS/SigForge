"""Orchestration service for Research Target Council discovery and backtest handoff."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import research_hypotheses as rh
from sigforge.application.research_records import RecordError
from sigforge.application.target_discovery import store
from sigforge.application.target_discovery.collectors import (
    make_live_fetcher,
    run_stage1_and_stage2,
)
from sigforge.application.target_discovery.council_seats import evaluate_finalists
from sigforge.application.target_discovery.minute_hydration import (
    hydrate_symbol_minute_klines,
    minute_db_path,
    symbol_minute_coverage,
)
from sigforge.application.target_discovery.models import (
    DEFAULT_FINALIST_LIMIT,
    DEFAULT_MAX_SPREAD_BPS,
    DEFAULT_MIN_QUOTE_VOL_24H,
    DEFAULT_MIN_TOP10_DEPTH_USDT,
    DEFAULT_SCAN_LIMIT,
    SCORER_VERSION,
    SEAT_META,
    SELECTION_BIAS_WARNING,
)
from sigforge.core.config.settings import load_provider_env_settings
from sigforge.intelligence import llm_client
from sigforge.layer1_data.sources.vision_timeframe_klines import (
    hydrate_symbol_timeframe_klines,
    symbol_timeframe_coverage,
)
from sigforge.layer7_evolution.research.intraday_backtest import minute_klines_symbols
from sigforge.layer7_evolution.research.intraday_backtest_job import (
    ALLOWED_EXEC_TIMEFRAMES,
    DEFAULT_INSTRUMENT,
    DEFAULT_RISK,
)
from sigforge.layer7_evolution.research.intraday_strategies import normalize_strategy_params

_MODES = ("deterministic", "dual_llm")


def _utc_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _local_source_inventory(data_dir: Path) -> dict[str, Any]:
    """Inspect local SQLite stores strictly read-only without issuing network requests."""
    hl_path = data_dir / "hyperliquid" / "positioning.db"
    hl_info: dict[str, Any] = {"available": hl_path.is_file(), "snapshots": 0, "latest_ts_utc": None}
    if hl_path.is_file():
        try:
            with sqlite3.connect(f"file:{hl_path.as_posix()}?mode=ro", uri=True) as conn:
                row = conn.execute("SELECT COUNT(*), MAX(snapshot_at) FROM snapshots").fetchone()
                if row:
                    hl_info["snapshots"] = int(row[0] or 0)
                    hl_info["latest_ts_utc"] = row[1]
        except sqlite3.Error:
            pass

    min_syms = minute_klines_symbols(data_dir)
    return {
        "hyperliquid": hl_info,
        "announcements_db": (data_dir / "announcements" / "binance.db").is_file(),
        "news_archive_db": (data_dir / "news_archive.db").is_file(),
        "free_sources_db": (data_dir / "research_sources" / "free_sources.db").is_file(),
        "minute_klines": {
            "available": minute_db_path(data_dir).is_file(),
            "symbol_count": len(min_syms),
            "symbols": sorted(min_syms),
        },
    }


def form_defaults(data_dir: Path | str, *, config_dir: Path | str | None = None) -> dict[str, Any]:
    """Return offline discovery configuration, available sources, and thresholds."""
    root_data = Path(data_dir)
    try:
        llm_ready = bool(llm_client.llm_configured())
    except Exception:  # noqa: BLE001
        llm_ready = False
    try:
        coinalyze_ready = bool(load_provider_env_settings().coinalyze_api_key)
    except Exception:  # noqa: BLE001
        coinalyze_ready = False

    inventory = _local_source_inventory(root_data)
    return {
        "scorer_version": SCORER_VERSION,
        "seat_meta": SEAT_META,
        "selection_bias_warning": SELECTION_BIAS_WARNING,
        "research_only": True,
        "authorizes_orders": False,
        "defaults": {
            "mode": "dual_llm" if llm_ready else "deterministic",
            "scan_limit": DEFAULT_SCAN_LIMIT,
            "finalist_limit": DEFAULT_FINALIST_LIMIT,
            "min_quote_vol_24h": DEFAULT_MIN_QUOTE_VOL_24H,
            "max_spread_bps": DEFAULT_MAX_SPREAD_BPS,
            "min_top10_depth_usdt": DEFAULT_MIN_TOP10_DEPTH_USDT,
        },
        "environment": {
            "llm_available": llm_ready,
            "coinalyze_configured": coinalyze_ready,
            "config_dir": str(config_dir) if config_dir else None,
            **inventory,
        },
    }


def council_overview(
    data_dir: Path | str,
    *,
    config_dir: Path | str | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    """Offline-safe overview used on initial page mount and golden probes."""
    root_data = Path(data_dir)
    runs = store.list_runs(root_data, limit=limit)
    return {
        "form_defaults": form_defaults(root_data, config_dir=config_dir),
        "runs": runs,
        "latest": runs[0] if runs else None,
    }


def get_target_selection(data_dir: Path | str, selection_id: str) -> dict[str, Any]:
    """Return one immutable Research Target Council snapshot by ``CD-*`` id."""
    return store.get_run(Path(data_dir), selection_id)


def _build_generic_params(archetype: str, exec_tf: int, htf: int) -> dict[str, Any]:
    htf_clean = max(exec_tf, (htf // exec_tf) * exec_tf)
    if archetype == "mean_reversion":
        indicators = [
            {"alias": "bb_lo", "tf": exec_tf, "name": "bb", "params": {"length": 20, "mult": 2.0, "source": "close"}, "output": "lower"},
            {"alias": "bb_hi", "tf": exec_tf, "name": "bb", "params": {"length": 20, "mult": 2.0, "source": "close"}, "output": "upper"},
            {"alias": "rsi_exec", "tf": exec_tf, "name": "rsi", "params": {"length": 14, "source": "close"}, "output": "rsi"},
            {"alias": "st_htf", "tf": htf_clean, "name": "supertrend", "params": {"factor": 3.0, "atr_period": 10}, "output": "direction"},
        ]
        long_rules = [
            {"left": "close", "op": "<=", "right": "bb_lo", "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "rsi_exec", "op": "<", "right": 35.0, "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "st_htf", "op": ">", "right": 0.0, "offset_atr": 0.0, "offset_pct": 0.0},
        ]
        short_rules = [
            {"left": "close", "op": ">=", "right": "bb_hi", "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "rsi_exec", "op": ">", "right": 65.0, "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "st_htf", "op": "<", "right": 0.0, "offset_atr": 0.0, "offset_pct": 0.0},
        ]
        order_mode = "dynamic_fib_zone"
    else:
        indicators = [
            {"alias": "ema_fast", "tf": exec_tf, "name": "ema", "params": {"length": 20, "source": "close"}, "output": "value"},
            {"alias": "ema_slow", "tf": exec_tf, "name": "ema", "params": {"length": 50, "source": "close"}, "output": "value"},
            {"alias": "adx_exec", "tf": exec_tf, "name": "dmi", "params": {"di_length": 14, "adx_smoothing": 14}, "output": "adx"},
            {"alias": "rsi_exec", "tf": exec_tf, "name": "rsi", "params": {"length": 14, "source": "close"}, "output": "rsi"},
            {"alias": "st_htf", "tf": htf_clean, "name": "supertrend", "params": {"factor": 3.0, "atr_period": 10}, "output": "direction"},
        ]
        long_rules = [
            {"left": "ema_fast", "op": "cross_above", "right": "ema_slow", "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "st_htf", "op": ">", "right": 0.0, "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "adx_exec", "op": ">=", "right": 20.0, "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "rsi_exec", "op": "<", "right": 70.0, "offset_atr": 0.0, "offset_pct": 0.0},
        ]
        short_rules = [
            {"left": "ema_fast", "op": "cross_below", "right": "ema_slow", "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "st_htf", "op": "<", "right": 0.0, "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "adx_exec", "op": ">=", "right": 20.0, "offset_atr": 0.0, "offset_pct": 0.0},
            {"left": "rsi_exec", "op": ">", "right": 30.0, "offset_atr": 0.0, "offset_pct": 0.0},
        ]
        order_mode = "atr_breakout" if archetype == "trend_breakout" else "market"

    return normalize_strategy_params(
        "generic_strategy",
        {
            "exec_timeframe_minutes": exec_tf,
            "trade_direction": "both",
            "combine_mode": "all",
            "indicators": indicators,
            "long_entry_rules": long_rules,
            "short_entry_rules": short_rules,
            "entry_order_mode": order_mode,
            "trigger_mode": "trade",
            "stop_mode": "atr",
            "stop_atr_mult": 1.5,
            "tp_mode": "rr",
            "tp1_rr": 1.5,
            "tp2_rr": 3.0,
        },
    )


def build_backtest_handoff(
    selection_id: str,
    candidate: dict[str, Any],
    minute_cov: dict[str, Any],
    *,
    hypothesis_id: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compile validated ``intraday_spec`` and ``hypothesis`` prefills for the chosen finalist."""
    ref_today = _utc_now(now).date()
    yesterday = ref_today - timedelta(days=1)
    sym = str(candidate["symbol"]).upper()
    archetype = str(candidate.get("recommended_archetype") or "generic_strategy")

    raw_tf = int(candidate.get("suggested_exec_tf") or 5)
    exec_tf = raw_tf if raw_tf in ALLOWED_EXEC_TIMEFRAMES else 5
    htf = max(exec_tf, int(candidate.get("suggested_htf") or 60))

    if archetype == "divergence_reversal":
        strategy_id = "divergence_reversal"
        params = normalize_strategy_params(
            "divergence_reversal",
            {
                "exec_timeframe_minutes": exec_tf,
                "divergence_timeframe_minutes": htf,
                "trade_direction": "both",
                "fib_entry_mode": "atr_adaptive",
                "fib_entry_ratio": 0.236,
                "fib_atr_scale": 0.5,
                "trigger_mode": "trade",
                "fib_tp1_ratio": 0.382,
                "fib_tp2_ratio": 0.66,
                "enable_volume_profile_sr": True,
            },
        )
    else:
        strategy_id = "generic_strategy"
        params = _build_generic_params(archetype, exec_tf, htf)

    cov_first = str(minute_cov.get("first") or "")
    cov_last = str(minute_cov.get("last") or "")
    ready_for_backtest = False
    if cov_first and cov_last:
        try:
            d_first = date.fromisoformat(cov_first)
            d_end = min(date.fromisoformat(cov_last), yesterday)
            d_start = max(d_first, d_end - timedelta(days=30))
            if (d_end - d_start).days >= 1:
                start_iso, end_iso = d_start.isoformat(), d_end.isoformat()
                ready_for_backtest = True
            else:
                start_iso = (yesterday - timedelta(days=30)).isoformat()
                end_iso = yesterday.isoformat()
        except ValueError:
            start_iso = (yesterday - timedelta(days=30)).isoformat()
            end_iso = yesterday.isoformat()
    else:
        start_iso = (yesterday - timedelta(days=30)).isoformat()
        end_iso = yesterday.isoformat()

    instrument = {**DEFAULT_INSTRUMENT, "tick_size": float(candidate.get("tick_size") or 0.0001)}
    spec_prefill = {
        "name": f"合议遴选 {sym} · {archetype} ({selection_id})",
        "symbol": sym,
        "strategy_id": strategy_id,
        "exec_timeframe_minutes": exec_tf,
        "start": start_iso,
        "end": end_iso,
        "params": params,
        "instrument": instrument,
        "risk": dict(DEFAULT_RISK),
        "hypothesis_id": hypothesis_id,
        "selection_id": selection_id,
    }

    score_txt = f"{candidate.get('composite_score', '--')}"
    support_txt = "；".join(candidate.get("support_summary") or [])[:240]
    risk_txt = "；".join(candidate.get("risks") or [])[:240]
    hypothesis_prefill = {
        "kind": "strategy",
        "direction": "both",
        "frequency": "intraday",
        "shape": "event",
        "data_families": ["price"],
        "extra_data": ["intraday_bars"],
        "plan": ["exploration_backtest"],
        "literature": [],
        "other_sources": [
            {
                "note": f"Research Target Council {selection_id}: {sym} composite={score_txt}, archetype={archetype}",
            }
        ],
        "statement": f"{sym} 在高波动高关注度状态下，基于 {archetype} 多周期结构规则具备统计可交易优势。",
        "mechanism": support_txt or f"经六席位合议交叉验证（综合评分 {score_txt}），筛选为日内事件策略候选。",
        "falsification": (
            f"在独立前瞻窗口或保留样本检验中净 Expectancy <= 0 R 或回撤超出风险门槛即证伪。"
            + (f" 需重点监控风险：{risk_txt}" if risk_txt else "")
        ),
    }

    return {
        "selection_id": selection_id,
        "symbol": sym,
        "recommended_archetype": archetype,
        "ready_for_backtest": ready_for_backtest,
        "minute_coverage": minute_cov,
        "selection_bias_warning": SELECTION_BIAS_WARNING,
        "intraday_spec_prefill": spec_prefill,
        "hypothesis_prefill": hypothesis_prefill,
    }


async def discover_targets(
    data_dir: Path | str,
    *,
    mode: str = "deterministic",
    scan_limit: int = DEFAULT_SCAN_LIMIT,
    finalist_limit: int = DEFAULT_FINALIST_LIMIT,
    min_quote_vol_24h: float = DEFAULT_MIN_QUOTE_VOL_24H,
    max_spread_bps: float = DEFAULT_MAX_SPREAD_BPS,
    min_top10_depth_usdt: float = DEFAULT_MIN_TOP10_DEPTH_USDT,
    fetcher: Any = None,
    llm_factory: Any = None,
    config_dir: Path | str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run full 3-stage Research Target Council pipeline and persist immutable CD-* snapshot."""
    root_data = Path(data_dir)
    as_of = _utc_now(now)
    req_mode = mode if mode in _MODES else "deterministic"

    own_fetcher = fetcher is None
    active_fetcher = fetcher or make_live_fetcher()
    try:
        stage12 = await run_stage1_and_stage2(
            active_fetcher,
            data_dir=root_data,
            as_of=as_of,
            scan_limit=scan_limit,
            finalist_limit=finalist_limit,
            min_quote_vol_24h=min_quote_vol_24h,
            max_spread_bps=max_spread_bps,
            min_top10_depth_usdt=min_top10_depth_usdt,
        )
    finally:
        if own_fetcher and hasattr(active_fetcher, "aclose"):
            await active_fetcher.aclose()

    finalists, actual_mode, llm_model = await evaluate_finalists(
        stage12["finalist_bundles"],
        mode=req_mode,
        llm_factory=llm_factory,
    )

    non_vetoed = [c for c in finalists if not c.get("risk_veto")]
    winner = non_vetoed[0] if non_vetoed else None
    if not finalists:
        winner_status = "NO_CANDIDATES"
    elif winner is None:
        winner_status = "ALL_VETOED"
    else:
        winner_status = "SELECTED"

    draft_id = ""
    run_payload = {
        "scorer_version": SCORER_VERSION,
        "research_only": True,
        "authorizes_orders": False,
        "selection_bias_warning": SELECTION_BIAS_WARNING,
        "created_at_utc": as_of.isoformat(),
        "as_of_utc": as_of.isoformat(),
        "requested_mode": req_mode,
        "actual_mode": actual_mode,
        "llm_model": llm_model,
        "parameters": {
            "scan_limit": scan_limit,
            "finalist_limit": finalist_limit,
            "min_quote_vol_24h": min_quote_vol_24h,
            "max_spread_bps": max_spread_bps,
            "min_top10_depth_usdt": min_top10_depth_usdt,
        },
        "universe_stats": stage12["universe_stats"],
        "winner_status": winner_status,
        "winner_symbol": winner["symbol"] if winner else None,
        "winner": winner,
        "finalists": finalists,
        "rejected": stage12["rejected"],
        "handoff_preview": None,
        "config_dir": str(config_dir) if config_dir else None,
    }
    handoff_target = winner or (finalists[0] if finalists else None)
    with store.TARGET_SELECTION_STORE.lock:
        st = store.read_store(root_data)
        selection_id = store.TARGET_SELECTION_STORE.next_id(st, as_of)
        handoff_preview = None
        if handoff_target is not None:
            cov = dict(
                handoff_target.get("minute_coverage")
                or symbol_minute_coverage(handoff_target["symbol"], root_data, now=as_of)
            )
            handoff_preview = build_backtest_handoff(selection_id, handoff_target, cov, now=as_of)
        saved = {**run_payload, "selection_id": selection_id, "handoff_preview": handoff_preview}
        st["runs"].append(saved)
        store.TARGET_SELECTION_STORE.write(root_data, st, as_of)

    return saved


def prepare_backtest_handoff(
    data_dir: Path | str,
    selection_id: str,
    *,
    symbol: str | None = None,
    hydrate: bool = True,
    create_hypothesis: bool = False,
    author: str = "",
    config_dir: Path | str | None = None,
    now: datetime | None = None,
    http_client: Any = None,
) -> dict[str, Any]:
    """Hydrate missing 1m history for a selected finalist and emit ready backtest + hypothesis prefills."""
    root_data = Path(data_dir)
    ref_now = _utc_now(now)
    run = store.get_run(root_data, selection_id)
    finalists: list[dict[str, Any]] = list(run.get("finalists") or [])
    if not finalists:
        raise RecordError(422, "NO_FINALISTS", f"{selection_id} has no eligible finalists to hand off")

    target_sym = str(symbol or "").strip().upper()
    if target_sym:
        matched = [f for f in finalists if str(f.get("symbol") or "").upper() == target_sym]
        if not matched:
            raise RecordError(404, "CANDIDATE_NOT_FOUND", f"{target_sym} is not in finalists of {selection_id}")
        candidate = matched[0]
    else:
        candidate = run.get("winner") or finalists[0]
        target_sym = str(candidate["symbol"]).upper()

    hydration_report: dict[str, Any] | None = None
    exec_tf = int(candidate.get("suggested_exec_tf") or 5)
    archetype = str(candidate.get("recommended_archetype") or "generic_strategy")
    prefer_native_tf = exec_tf >= 15 and archetype != "divergence_reversal"

    cov = symbol_minute_coverage(target_sym, root_data, now=ref_now)
    if hydrate and cov.get("needs_hydration"):
        if prefer_native_tf:
            tf_cov = symbol_timeframe_coverage(target_sym, exec_tf, root_data, now=ref_now)
            if tf_cov.get("needs_hydration"):
                hydration_report = hydrate_symbol_timeframe_klines(
                    target_sym,
                    exec_tf,
                    data_dir=root_data,
                    config_dir=config_dir,
                    http_client=http_client,
                    now=ref_now,
                )
                cov = dict(hydration_report.get("coverage") or tf_cov)
            else:
                cov = tf_cov
        else:
            hydration_report = hydrate_symbol_minute_klines(
                target_sym,
                data_dir=root_data,
                config_dir=config_dir,
                http_client=http_client,
                now=ref_now,
            )
            cov = dict(hydration_report.get("coverage") or cov)

    created_hyp: dict[str, Any] | None = None
    draft_handoff = build_backtest_handoff(selection_id, candidate, cov, now=ref_now)
    if create_hypothesis:
        who = str(author or "").strip()
        if not who:
            raise RecordError(422, "CREATED_BY", "author name is required to record a hypothesis")
        hyp_payload = {
            **draft_handoff["hypothesis_prefill"],
            "created_by": who,
            "source": "human",
        }
        created_hyp = rh.record_hypothesis(root_data, hyp_payload, now=ref_now)
        draft_handoff = build_backtest_handoff(
            selection_id,
            candidate,
            cov,
            hypothesis_id=created_hyp["hypothesis_id"],
            now=ref_now,
        )

    return {
        "selection_id": selection_id,
        "symbol": target_sym,
        "winner_status": run.get("winner_status"),
        "risk_veto": bool(candidate.get("risk_veto")),
        "minute_coverage": cov,
        "hydration": hydration_report,
        "hypothesis": created_hyp,
        "handoff": draft_handoff,
    }

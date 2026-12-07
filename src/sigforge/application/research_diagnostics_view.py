"""Read-only workbench view models for PBO, Funding Diagnostics, StatArb & AI Benchmark.

Zero writes, zero live network calls, zero order authorization (``stat_kind="EXPLORATORY"``,
``authorizes_orders=False``). Reads completed exploratory run artifacts under
``<data_dir>/research/runs/`` and optional local read-only ``perp_daily.db`` closes via
``data_hygiene.load_tradable_daily_bars``.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import OrderedDict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.application import research_authoring as ra
from sigforge.application.exploratory_result_adapter import adapt_exploratory_result
from sigforge.layer7_evolution.research import data_hygiene as dh
from sigforge.layer7_evolution.research import stat_arb_backtest as sab
from sigforge.layer7_evolution.research import stat_arb_portfolio as sap
from sigforge.layer7_evolution.research.ai_model_benchmark import (
    FREEZE_POLICY_ID,
    NON_FROZEN_AI_FAMILIES,
    compare_non_frozen_models,
)

MAX_SCAN_RUNS = 200
MAX_SCREEN_SYMBOLS = 15
HARD_MAX_SCREEN_SYMBOLS = 25
SCREEN_CACHE_MAX_ENTRIES = 32
PERSISTED_SCREEN_RELPATH = Path("research") / "diagnostics" / "stat_arb_screen_latest.json"

_SCREEN_CACHE: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()


def clear_stat_arb_screen_cache() -> None:
    """Clear the bounded in-memory read-only screening cache (for isolated tests)."""
    _SCREEN_CACHE.clear()


def _sanitize_json_value(obj: Any) -> Any:
    """Recursively replace non-finite floats (NaN/inf) with None for strict JSON compliance."""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _sanitize_json_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json_value(v) for v in obj]
    return obj


def _load_completed_runs(data_dir: Path) -> list[dict[str, Any]]:
    runs_root = data_dir / "research" / "runs"
    if not runs_root.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for run_dir in sorted(runs_root.iterdir(), reverse=True):
        if len(out) >= MAX_SCAN_RUNS:
            break
        result_path = run_dir / "result.json"
        if not result_path.is_file():
            continue
        try:
            payload = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            payload.setdefault("record_id", run_dir.name)
            out.append(payload)
    return out


def diagnostics_overview_view(data_dir: Path | str) -> dict[str, Any]:
    """Read-only overview combining Funding Diagnostics, PBO, Non-Frozen AI Benchmark & StatArb."""
    root = Path(data_dir)
    completed = _load_completed_runs(root)

    funding_runs: list[dict[str, Any]] = []
    pbo_candidates: dict[str, list[str]] = {
        "strategy_spec": [],
        "model_experiment": [],
        "intraday_spec": [],
        "deep_sequence": [],
        "stat_arb_portfolio": [],
    }
    ai_runs: list[dict[str, Any]] = []
    stat_arb_runs: list[dict[str, Any]] = []

    for run in completed:
        kind = str(run.get("kind") or "")
        rid = str(run.get("record_id") or "")
        if kind in pbo_candidates and rid:
            pbo_candidates[kind].append(rid)

        fd = run.get("funding_diagnostics")
        if isinstance(fd, dict):
            q_hash: str | None = None
            try:
                env = adapt_exploratory_result(run)
                q_hash = env.lineage.quality_report_hash
            except Exception:
                q_hash = None
            funding_runs.append(
                {
                    "record_id": rid,
                    "kind": kind,
                    "name": run.get("name"),
                    "status": fd.get("status"),
                    "coverage_ratio": fd.get("coverage_ratio"),
                    "total_weight_slots": fd.get("total_weight_slots"),
                    "missing_slots": fd.get("missing_slots"),
                    "has_silent_zero_fallback": fd.get("has_silent_zero_fallback"),
                    "observed_intervals_hours": fd.get("observed_intervals_hours") or [],
                    "funding_interval_source": fd.get("funding_interval_source") or "inferred",
                    "quality_report_hash": q_hash,
                }
            )

        if kind in ("model_experiment", "deep_sequence", "har_rv_benchmark"):
            ai_runs.append(run)

        if kind == "stat_arb_portfolio":
            summ = run.get("summary") if isinstance(run.get("summary"), dict) else {}
            stat_arb_runs.append(
                {
                    "record_id": rid,
                    "name": run.get("name"),
                    "mode": run.get("mode") or (run.get("spec") or {}).get("mode"),
                    "periods": summ.get("periods"),
                    "sharpe_annualized": summ.get("sharpe_annualized"),
                    "total_return": summ.get("total_return"),
                    "total_return_2x_cost": summ.get("total_return_2x_cost"),
                    "total_candidate_pairs_screened": run.get("total_candidate_pairs_screened"),
                    "stat_kind": "EXPLORATORY",
                    "authorizes_orders": False,
                }
            )

    # Automatic read-only CSCV PBO over completed weekly strategy specs (if >=2)
    weekly_ids = pbo_candidates["strategy_spec"]
    if len(weekly_ids) >= 2:
        try:
            pbo_summary = ra.evaluate_pbo_for_records(root, weekly_ids[:16], n_blocks=8)
        except Exception as exc:
            pbo_summary = {
                "status": "NOT_EVALUABLE",
                "reason": str(exc),
                "pbo": None,
                "n_configs": len(weekly_ids),
                "n_blocks": 8,
                "config_ids": weekly_ids[:16],
                "aligned_periods": 0,
                "diagnostic_only": True,
                "stat_kind": "EXPLORATORY",
                "authorizes_orders": False,
            }
    else:
        pbo_summary = {
            "status": "NOT_APPLICABLE",
            "reason": "FEWER_THAN_TWO_WEEKLY_RUNS",
            "pbo": None,
            "n_configs": len(weekly_ids),
            "n_blocks": 8,
            "config_ids": weekly_ids,
            "aligned_periods": 0,
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }

    ai_benchmark = compare_non_frozen_models(ai_runs)

    return _sanitize_json_value(
        {
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "freeze_policy": FREEZE_POLICY_ID,
            "completed_runs_scanned": len(completed),
            "funding_diagnostics_runs": funding_runs,
            "pbo_candidates": pbo_candidates,
            "pbo_summary": pbo_summary,
            "non_frozen_ai_benchmark": ai_benchmark,
            "stat_arb_portfolio_runs": stat_arb_runs,
            "capabilities": {
                "cpcv_available": True,
                "stat_arb_pair_engine": sab.ENGINE,
                "stat_arb_portfolio_engine": sap.ENGINE,
                "stat_arb_authoring_kind": sap.KIND,
                "non_frozen_ai_families": list(NON_FROZEN_AI_FAMILIES),
            },
        }
    )


def pbo_diagnostics_view(
    data_dir: Path | str,
    *,
    record_ids: Sequence[str] | None = None,
    n_blocks: int = 8,
) -> dict[str, Any]:
    """Read-only CSCV PBO evaluation over explicit or auto-discovered weekly runs."""
    root = Path(data_dir)
    ids = [str(r).strip() for r in (record_ids or ()) if str(r).strip()]
    if not ids:
        completed = _load_completed_runs(root)
        ids = [
            str(r.get("record_id"))
            for r in completed
            if str(r.get("kind") or "") == "strategy_spec" and r.get("record_id")
        ][:16]
    if len(ids) < 2:
        return {
            "status": "NOT_APPLICABLE",
            "reason": "FEWER_THAN_TWO_RECORDS",
            "pbo": None,
            "n_configs": len(ids),
            "n_blocks": int(n_blocks),
            "config_ids": ids,
            "aligned_periods": 0,
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }
    try:
        raw_pbo = ra.evaluate_pbo_for_records(root, ids, n_blocks=max(2, int(n_blocks)))
    except Exception as exc:
        raw_pbo = {
            "status": "NOT_EVALUABLE",
            "reason": str(exc),
            "pbo": None,
            "n_configs": len(ids),
            "n_blocks": max(2, int(n_blocks)),
            "config_ids": ids,
            "aligned_periods": 0,
            "diagnostic_only": True,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
        }
    return _sanitize_json_value(raw_pbo)


def _load_persisted_screen_artifact(
    root: Path, *, max_pairs: int
) -> dict[str, Any] | None:
    """Prefer an existing read-only screening artifact over synchronous O(N^2) HTTP scans."""
    diag_file = root / PERSISTED_SCREEN_RELPATH
    if diag_file.is_file():
        try:
            body = json.loads(diag_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            body = None
        if isinstance(body, dict) and isinstance(body.get("candidates"), list):
            return {
                "status": str(body.get("status") or "SCREENED"),
                "stat_kind": "EXPLORATORY",
                "authorizes_orders": False,
                "source": "persisted_artifact",
                "artifact_path": PERSISTED_SCREEN_RELPATH.as_posix(),
                "cache_hit": False,
                "engine": str(body.get("engine") or sap.ENGINE),
                "symbols_scanned": int(body.get("symbols_scanned") or 0),
                "common_days": int(body.get("common_days") or 0),
                "universe_total_eligible": body.get("universe_total_eligible"),
                "universe_scanned_cap": body.get("universe_scanned_cap"),
                "universe_truncated": bool(body.get("universe_truncated", False)),
                "truncation_rule": body.get("truncation_rule") or "persisted_read_only_artifact",
                "total_candidate_pairs_tested": body.get("total_candidate_pairs_tested"),
                "data_hygiene": body.get("data_hygiene"),
                "candidates": list(body["candidates"])[:max_pairs],
            }

    # Also check most recent completed stat_arb_portfolio run with screened_candidates
    for run in _load_completed_runs(root):
        if str(run.get("kind") or "") != "stat_arb_portfolio":
            continue
        cands = run.get("screened_candidates")
        if isinstance(cands, list) and cands:
            return {
                "status": "SCREENED",
                "stat_kind": "EXPLORATORY",
                "authorizes_orders": False,
                "source": "persisted_run_artifact",
                "artifact_record_id": str(run.get("record_id") or ""),
                "cache_hit": False,
                "engine": str((run.get("spec") or {}).get("engine") or sap.ENGINE),
                "symbols_scanned": len(run.get("symbols_universe") or []),
                "common_days": int(run.get("common_days_count") or 0),
                "universe_total_eligible": len(run.get("symbols_universe") or []),
                "universe_scanned_cap": len(run.get("symbols_universe") or []),
                "universe_truncated": False,
                "truncation_rule": "persisted_stat_arb_portfolio_run",
                "total_candidate_pairs_tested": run.get("total_candidate_pairs_screened"),
                "data_hygiene": run.get("store_data_hygiene") or run.get("data_hygiene"),
                "candidates": cands[:max_pairs],
            }
    return None


def stat_arb_screen_view(
    data_dir: Path | str,
    *,
    max_pairs: int = 5,
    min_obs: int = 80,
    max_half_life: float = 30.0,
    max_symbols: int = MAX_SCREEN_SYMBOLS,
    prefer_persisted: bool = True,
) -> dict[str, Any]:
    """Read-only cointegration screening with persisted-artifact priority, hygiene & bounded cache."""
    root = Path(data_dir)
    bounded_max_pairs = max(1, min(int(max_pairs), 10))
    bounded_min_obs = max(20, int(min_obs))
    bounded_half_life = max(1.0, float(max_half_life))
    bounded_cap = max(2, min(int(max_symbols), HARD_MAX_SCREEN_SYMBOLS))

    if prefer_persisted:
        persisted = _load_persisted_screen_artifact(root, max_pairs=bounded_max_pairs)
        if persisted is not None:
            return _sanitize_json_value(persisted)

    perp_db = root / dh.STORE_RELPATH
    if not perp_db.is_file():
        return {
            "status": "NO_LOCAL_DATA",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "source": "live_bounded_scan",
            "cache_hit": False,
            "symbols_scanned": 0,
            "universe_total_eligible": 0,
            "universe_scanned_cap": bounded_cap,
            "universe_truncated": False,
            "truncation_rule": "none",
            "candidates": [],
        }

    try:
        st = perp_db.stat()
        cache_key = (
            str(perp_db.resolve()),
            st.st_mtime_ns,
            st.st_size,
            bounded_max_pairs,
            bounded_min_obs,
            round(bounded_half_life, 4),
            bounded_cap,
        )
    except OSError:
        cache_key = None

    if cache_key is not None and cache_key in _SCREEN_CACHE:
        _SCREEN_CACHE.move_to_end(cache_key)
        cached = dict(_SCREEN_CACHE[cache_key])
        cached["cache_hit"] = True
        return _sanitize_json_value(cached)

    try:
        bars = dh.load_tradable_daily_bars(root)
    except (sqlite3.Error, OSError):
        return {
            "status": "EMPTY_OR_UNREADABLE_STORE",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "source": "live_bounded_scan",
            "cache_hit": False,
            "symbols_scanned": 0,
            "universe_total_eligible": 0,
            "universe_scanned_cap": bounded_cap,
            "universe_truncated": False,
            "truncation_rule": "none",
            "candidates": [],
        }

    eligible_all = sorted(
        ((sym, day_map) for sym, day_map in bars.closes.items() if len(day_map) >= bounded_min_obs),
        key=lambda item: (-len(item[1]), item[0]),
    )
    total_eligible = len(eligible_all)
    ranked = eligible_all[:bounded_cap]
    truncated = total_eligible > bounded_cap
    trunc_rule = (
        f"top_{bounded_cap}_by_tradable_history_length_then_symbol_asc"
        if truncated
        else "full_eligible_tradable_universe"
    )
    if len(ranked) < 2:
        return _sanitize_json_value(
            {
                "status": "INSUFFICIENT_SYMBOLS",
                "stat_kind": "EXPLORATORY",
                "authorizes_orders": False,
                "source": "live_bounded_scan",
                "cache_hit": False,
                "symbols_scanned": len(ranked),
                "universe_total_eligible": total_eligible,
                "universe_scanned_cap": bounded_cap,
                "universe_truncated": truncated,
                "truncation_rule": trunc_rule,
                "data_hygiene": bars.hygiene.to_dict(),
                "candidates": [],
            }
        )

    common_days = sorted(set.intersection(*(set(m.keys()) for _, m in ranked)))
    if len(common_days) < bounded_min_obs:
        price_map = {sym: [day_map[d] for d in sorted(day_map)] for sym, day_map in ranked}
    else:
        price_map = {sym: [day_map[d] for d in common_days] for sym, day_map in ranked}

    candidates, total_tested = sap.screen_cointegrated_pairs_with_accounting(
        price_map,
        max_pairs=bounded_max_pairs,
        use_log_prices=True,
        min_obs=bounded_min_obs,
        max_half_life=bounded_half_life,
    )
    payload = _sanitize_json_value(
        {
            "status": "SCREENED",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "source": "live_bounded_scan",
            "cache_hit": False,
            "engine": sap.ENGINE,
            "symbols_scanned": len(price_map),
            "common_days": len(common_days),
            "universe_total_eligible": total_eligible,
            "universe_scanned_cap": bounded_cap,
            "universe_truncated": truncated,
            "truncation_rule": trunc_rule,
            "survivorship_bias_warning": (
                "live bounded screen ranks by full-store history length; "
                "use an approved rolling walk-forward stat_arb_portfolio run for causal evaluation"
            ),
            "total_candidate_pairs_tested": total_tested,
            "data_hygiene": bars.hygiene.to_dict(),
            "candidates": [c.to_dict() for c in candidates],
        }
    )

    if cache_key is not None:
        _SCREEN_CACHE[cache_key] = dict(payload)
        while len(_SCREEN_CACHE) > SCREEN_CACHE_MAX_ENTRIES:
            _SCREEN_CACHE.popitem(last=False)

    return payload


__all__ = [
    "clear_stat_arb_screen_cache",
    "diagnostics_overview_view",
    "pbo_diagnostics_view",
    "stat_arb_screen_view",
]

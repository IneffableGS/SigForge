"""Read-only Phase 2 workbench view models for PBO, Funding Diagnostics, StatArb & AI Benchmark.

Zero writes, zero live network calls, zero order authorization (``stat_kind="EXPLORATORY"``,
``authorizes_orders=False``). Reads completed exploratory run artifacts under
``<data_dir>/research/runs/`` and optional local read-only ``perp_daily.db`` closes.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.application import research_authoring as ra
from sigforge.application.exploratory_result_adapter import adapt_exploratory_result
from sigforge.layer7_evolution.research import stat_arb_backtest as sab
from sigforge.layer7_evolution.research import stat_arb_portfolio as sap
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.ai_model_benchmark import (
    FREEZE_POLICY_ID,
    NON_FROZEN_AI_FAMILIES,
    compare_non_frozen_models,
)

MAX_SCAN_RUNS = 200
MAX_SCREEN_SYMBOLS = 15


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
    }
    ai_runs: list[dict[str, Any]] = []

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
                    "quality_report_hash": q_hash,
                }
            )

        if kind in ("model_experiment", "deep_sequence", "har_rv_benchmark"):
            ai_runs.append(run)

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
            "capabilities": {
                "cpcv_available": True,
                "stat_arb_pair_engine": sab.ENGINE,
                "stat_arb_portfolio_engine": sap.ENGINE,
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


def stat_arb_screen_view(
    data_dir: Path | str,
    *,
    max_pairs: int = 5,
    min_obs: int = 80,
    max_half_life: float = 30.0,
) -> dict[str, Any]:
    """Read-only cointegration screening over local perp_daily.db closes (bounded symbol cap)."""
    root = Path(data_dir)
    perp_db = root / wrd.STORE / "perp_daily.db"
    if not perp_db.is_file():
        return {
            "status": "NO_LOCAL_DATA",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "symbols_scanned": 0,
            "candidates": [],
        }

    try:
        closes = wrd.load_closes(root)
    except (sqlite3.Error, OSError):
        return {
            "status": "EMPTY_OR_UNREADABLE_STORE",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "symbols_scanned": 0,
            "candidates": [],
        }
    # Pick top MAX_SCREEN_SYMBOLS with longest daily histories for fast bounded read-only scan
    ranked = sorted(
        ((sym, day_map) for sym, day_map in closes.items() if len(day_map) >= min_obs),
        key=lambda item: (-len(item[1]), item[0]),
    )[:MAX_SCREEN_SYMBOLS]
    if len(ranked) < 2:
        return {
            "status": "INSUFFICIENT_SYMBOLS",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "symbols_scanned": len(ranked),
            "candidates": [],
        }

    common_days = sorted(set.intersection(*(set(m.keys()) for _, m in ranked)))
    if len(common_days) < min_obs:
        # Fall back to pairwise latest tail alignment on individual histories
        price_map = {
            sym: [day_map[d] for d in sorted(day_map)]
            for sym, day_map in ranked
        }
    else:
        price_map = {
            sym: [day_map[d] for d in common_days]
            for sym, day_map in ranked
        }

    candidates = sap.screen_cointegrated_pairs(
        price_map,
        max_pairs=max(1, min(int(max_pairs), 10)),
        use_log_prices=True,
        min_obs=max(20, int(min_obs)),
        max_half_life=max(1.0, float(max_half_life)),
    )
    return _sanitize_json_value(
        {
            "status": "SCREENED",
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "engine": sap.ENGINE,
            "symbols_scanned": len(price_map),
            "common_days": len(common_days),
            "candidates": [c.to_dict() for c in candidates],
        }
    )


__all__ = [
    "diagnostics_overview_view",
    "pbo_diagnostics_view",
    "stat_arb_screen_view",
]

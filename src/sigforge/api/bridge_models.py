"""Forecast-model registry and evaluation evidence for the models page (read-only).

* ``GET /api/models`` -- the running app's forecast layer: every configured model, whether it is
  actually registered (``layer2_forecast.registry_report.forecast_registry_status``, the same view as
  ``sf doctor``), its ensemble role (``ForecastEngine.describe``) and whether the evidence freeze covers it
  (``docs/governance/2026-11-05-evidence-freeze-decision.md``: no qualified forecast model, removal
  2027-01-31 unless positive evidence). Nothing is admitted, trained or changed from here.
* ``GET /api/models/evaluations`` -- the evaluations the workspace actually holds under ``research/``:
  the long-history walk-forward reports of the direction model (``l2_eval_*``), the HAR-RV volatility
  evaluation (``vol_model_eval_*``), the cross-sectional ranker scan (``l2_xs_ranker_scan_*``), the
  exploratory skill scan (``l2_skill_scan_*``) and the analysis latency baselines (``latency_*``). Values are
  copied from the files; a missing file is an empty list, never a placeholder result.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-models"])

FREEZE_RECORD = "docs/governance/2026-11-05-evidence-freeze-decision.md"
FREEZE_DEADLINE = "2027-01-31"
#: The forecast models the evidence freeze lists (its table row "没有资格的预测模型"), by model id.
FROZEN_MODEL_IDS = frozenset(
    {"ml-direction", "kronos-small", "kronos", "chronos-2", "chronos2", "amazon-chronos",
     "macro-timesfm", "timesfm", "macro", "timegpt", "event-market", "polymarket"}
)
_MAX_REPORTS = 12


def _json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- registry


def model_registry(sf: Any) -> dict[str, Any]:
    """Configured vs registered forecast models of the running app, with roles and freeze status."""
    settings = getattr(sf, "settings", None)
    engine = getattr(sf, "forecast_engine", None)
    if settings is None or getattr(settings, "forecast", None) is None:
        return {"models": [], "configured": [], "registered": [], "ensemble": None,
                "source": "forecast-engine:no-settings"}
    from sigforge.layer2_forecast.registry_report import forecast_registry_status

    status = forecast_registry_status(settings.forecast, engine)
    roles = engine.describe() if engine is not None and hasattr(engine, "describe") else None
    research_only = set((roles or {}).get("research_only") or [])
    qualified = (roles or {}).get("direction_qualified")
    weights = (roles or {}).get("weights") or {}
    models = []
    for model_id in status["configured"]:
        info = status["models"].get(model_id) or {}
        registered = bool(info.get("registered"))
        models.append({
            "model_id": model_id,
            "configured": True,
            "registered": registered,
            "status": info.get("status"),
            "hint": info.get("hint"),
            "artifact_count": info.get("artifact_count"),
            "role": None if not registered else ("research_only" if model_id in research_only else "ensemble"),
            "direction_qualified": None if qualified is None or not registered else model_id in qualified,
            "weight": weights.get(model_id),
            "frozen": model_id in FROZEN_MODEL_IDS,
        })
    return {
        "models": models,
        "configured": status["configured"],
        "registered": status["registered"],
        "ensemble": roles,
        "ml_direction": status.get("ml_direction"),
        "freeze": {"record": FREEZE_RECORD, "deadline": FREEZE_DEADLINE},
        "source": "forecast-engine:runtime (registry_report.forecast_registry_status)",
    }


@router.get("/models")
async def bridge_models(request: Request) -> dict[str, Any]:
    sf = request.app.state.sf
    try:
        return await run_in_threadpool(model_registry, sf)
    except Exception as exc:  # noqa: BLE001 - reported, never replaced by a list
        logger.warning("model registry read failed: %s", exc)
        return {"models": [], "configured": [], "registered": [], "ensemble": None,
                "source": "forecast-engine:error", "detail": f"{type(exc).__name__}: {exc}"}


# ------------------------------------------------------------------------ evaluations

_DIRECTION_FIELDS = (
    "symbol", "horizon", "feature_set", "oos_points", "first_oos_ms", "last_oos_ms",
    "model_accuracy", "model_accuracy_wilson95", "always_up_accuracy", "momentum_accuracy",
    "majority_accuracy", "best_baseline", "brier_model_raw", "brier_climatology",
    "brier_prequential_calibrated", "mcnemar_p_two_sided",
)
_PARAM_FIELDS = ("days", "step", "min_train_samples", "feature_set", "backend", "calibrate", "interval", "data_source")


def _direction_reports(research: Path) -> list[dict[str, Any]]:
    reports = []
    for folder in sorted(research.glob("l2_eval_*"), reverse=True)[:_MAX_REPORTS]:
        if not folder.is_dir():
            continue
        parts = [_json(folder / "report.json")] if (folder / "report.json").exists() else [
            _json(p) for p in sorted(folder.glob("*_h*.json"))
        ]
        parts = [p for p in parts if isinstance(p, dict)]
        if not parts:
            continue
        first = parts[0]
        params = first.get("params") or {}
        datasets: dict[str, Any] = {}
        results: list[dict[str, Any]] = []
        for part in parts:
            datasets.update(part.get("datasets") or {})
            for row in part.get("results") or []:
                if isinstance(row, dict):
                    results.append({k: row.get(k, params.get(k) if k == "feature_set" else None) for k in _DIRECTION_FIELDS})
        reports.append({
            "id": folder.name,
            "path": f"research/{folder.name}",
            "generated_at": first.get("generated_at_utc"),
            "params": {k: params.get(k) for k in _PARAM_FIELDS},
            "datasets": datasets,
            "results": results,
        })
    return reports


def _latest(research: Path, pattern: str) -> tuple[Path, Any] | None:
    for path in sorted(research.glob(pattern), reverse=True):
        body = _json(path)
        if isinstance(body, dict):
            return path, body
    return None


def _volatility(research: Path) -> dict[str, Any] | None:
    hit = _latest(research, "vol_model_eval_*.json")
    if hit is None:
        return None
    path, body = hit
    return {"path": f"research/{path.name}", "generated_at": body.get("generated_at"), "kind": body.get("kind"),
            "model": body.get("model"), "summary": body.get("summary"),
            "symbols": sorted((body.get("per_symbol") or {}).keys())}


def _ranker(research: Path) -> dict[str, Any] | None:
    hit = _latest(research, "l2_xs_ranker_scan_*.json")
    if hit is None:
        return None
    path, body = hit
    panels = [{"timeframe": p.get("timeframe"), "factors": p.get("factors"), "oos_from": p.get("oos_from"),
               "ranker": p.get("ranker"), "baseline_reversal": p.get("baseline_reversal")}
              for p in body.get("panels") or [] if isinstance(p, dict)]
    return {"path": f"research/{path.name}", "generated_at": body.get("generated_at"), "governed": body.get("governed"),
            "cost_bps_per_period_full_turnover": body.get("cost_bps_per_period_full_turnover"),
            "quantile": body.get("quantile"), "panels": panels}


def _skill(research: Path) -> dict[str, Any] | None:
    hit = _latest(research, "l2_skill_scan_*.json")
    if hit is None:
        return None
    path, body = hit
    vol = body.get("volatility_24h") or {}
    return {"path": f"research/{path.name}", "generated_at": body.get("generated_at"), "kind": body.get("kind"),
            "volatility_24h": {"symbols": len(vol.get("per_symbol") or {}), "median_spearman": vol.get("median_spearman"),
                               "median_oos_r2": vol.get("median_oos_r2")},
            "cross_section_4h_ic": body.get("cross_section_4h_ic")}


_L2_START, _L2_DONE = "L2 预测", "L2 完成"


def latency_run(row: dict[str, Any]) -> dict[str, Any]:
    """One analysis latency run: wall time, exit code and the forecast stage (L2) span and model health."""
    stages = [(float(t), str(s)) for t, s in row.get("stages") or [] if isinstance(t, (int, float))]
    start = next((t for t, s in stages if s.startswith(_L2_START)), None)
    done = next(((t, s) for t, s in stages if s.startswith(_L2_DONE)), None)
    health = None
    if done is not None and "[" in done[1] and "]" in done[1]:
        health = done[1][done[1].index("[") + 1 : done[1].rindex("]")]
    return {"run": row.get("run"), "rc": row.get("rc"), "wall_s": row.get("wall_s"),
            "l2_s": round(done[0] - start, 1) if start is not None and done is not None else None,
            "model_health": health}


def _latency(research: Path) -> list[dict[str, Any]]:
    out = []
    for folder in sorted(research.glob("latency_*"), reverse=True):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            body = _json(path)
            rows = body if isinstance(body, list) else []
            runs = [latency_run(r) for r in rows if isinstance(r, dict)]
            if runs:
                out.append({"id": path.stem, "path": f"research/{folder.name}/{path.name}", "runs": runs})
    return out


def model_evaluations(data_dir: Path | None) -> dict[str, Any]:
    research = data_dir / "research" if data_dir is not None else None
    if research is None or not research.is_dir():
        return {"direction": [], "volatility": None, "ranker": None, "skill": None, "latency": [],
                "source": "workspace research dir missing"}
    return {"direction": _direction_reports(research), "volatility": _volatility(research),
            "ranker": _ranker(research), "skill": _skill(research), "latency": _latency(research),
            "source": "workspace research/ (read-only)"}


@router.get("/models/evaluations")
async def bridge_model_evaluations(request: Request) -> dict[str, Any]:
    return await run_in_threadpool(model_evaluations, workspace_data_dir(request))

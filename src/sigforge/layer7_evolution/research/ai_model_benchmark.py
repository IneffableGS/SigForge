"""Unified offline evaluation & baseline comparison for non-frozen Financial AI models (Batch 6).

Strictly enforces ``FREEZE-2026-11-05`` (``docs/governance/2026-11-05-evidence-freeze-decision.md``):
- Permitted non-frozen model families ONLY:
  - ``weekly_ml_factor`` (``model_experiment_job`` — Ridge / shallow GBM cross-sectional factors)
  - ``deep_sequence_torch`` (``deep_sequence_job`` — CPU PyTorch GRU / LSTM / Causal TCN)
  - ``har_rv_volatility`` (``layer2_forecast.volatility`` — Corsi 2009 HAR-RV risk model)
- Explicitly rejects all Evidence Freeze model families (Kronos, Chronos2, TimesFM,
  TimeGPT, ml_direction, event_market, macro, regime_router, regime_engine_v3, LLM council).
- Strictly separates ``RETURN_ALPHA_FORECAST`` models from ``RISK_VOLATILITY_FORECAST``
  models; never conflates QLIKE risk loss with Sharpe alpha metrics, and never authorizes orders.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from sigforge.contracts.feature_label_time import (
    FeatureLabelTimeRecord,
    validate_feature_label_times,
)
from sigforge.core.canonical_json import canonical_json
from sigforge.layer2_forecast import volatility as har

FREEZE_POLICY_ID = "FREEZE-2026-11-05"
NON_FROZEN_AI_FAMILIES = (
    "weekly_ml_factor",
    "deep_sequence_torch",
    "har_rv_volatility",
)
FROZEN_MODEL_FAMILIES = (
    "kronos",
    "chronos2",
    "timesfm",
    "timesfm_runtime",
    "timegpt",
    "ml_direction",
    "event_market",
    "macro",
    "regime_router",
    "regime_engine_v3",
    "layer3_research",
    "layer4_decision",
    "llm_council",
)

TASK_RETURN_ALPHA = "RETURN_ALPHA_FORECAST"
TASK_RISK_VOLATILITY = "RISK_VOLATILITY_FORECAST"
MS_PER_HOUR = 3_600_000


def assert_non_frozen_model_family(family: str) -> str:
    """Reject any Evidence Freeze or unknown model family fail-closed."""
    norm = str(family or "").strip().lower()
    if norm in FROZEN_MODEL_FAMILIES:
        raise ValueError(f"EVIDENCE_FREEZE_MODEL_PROHIBITED:{norm}")
    if norm not in NON_FROZEN_AI_FAMILIES:
        raise ValueError(f"UNSUPPORTED_AI_MODEL_FAMILY:{norm}")
    return norm


def _closes_slice_sha256(
    closes: np.ndarray, *, symbol: str, horizon: int, refit_every: int
) -> str:
    h = hashlib.sha256()
    h.update(f"har_rv|{symbol.strip().upper()}|{int(horizon)}|{int(refit_every)}|{closes.size}|".encode())
    h.update(np.ascontiguousarray(closes, dtype=np.float64).tobytes())
    return h.hexdigest()


def _finite_or_none(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def evaluate_har_rv_benchmark(
    closes_1h: Sequence[float],
    *,
    symbol: str = "SYNTH",
    start_ts_ms: int = 1_672_531_200_000,
    horizon: int = har.DAY_H,
    refit_every: int = 24 * 30,
    record_id: str | None = None,
) -> dict[str, Any]:
    """Run walk-forward HAR-RV volatility benchmark with three-clock hygiene & baseline checks."""
    arr = np.asarray(closes_1h, dtype=np.float64)
    if arr.ndim != 1 or arr.size < har.MONTH_H + horizon + 2:
        raise ValueError("insufficient 1h closes for HAR-RV walk-forward evaluation")
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0.0):
        raise ValueError("closes_1h must be finite and strictly positive")

    points = har.walk_forward(arr, horizon=horizon, refit_every=refit_every)
    metrics = har.evaluate(points)

    time_records = [
        FeatureLabelTimeRecord(
            feature_available_ts_ms=int(start_ts_ms + p.t * MS_PER_HOUR),
            decision_ts_ms=int(start_ts_ms + p.t * MS_PER_HOUR),
            label_realized_ts_ms=int(start_ts_ms + (p.t + horizon) * MS_PER_HOUR),
            record_id=f"{symbol}:t={p.t}",
        )
        for p in points
    ]
    time_hygiene = validate_feature_label_times(time_records)

    spec = {
        "engine": "har_rv/1",
        "family": "har_rv_volatility",
        "symbol": str(symbol).strip().upper(),
        "horizon_hours": int(horizon),
        "refit_every_hours": int(refit_every),
        "windows_hours": [har.DAY_H, har.WEEK_H, har.MONTH_H],
        "min_train": har.MIN_TRAIN,
    }
    spec_sha256 = hashlib.sha256(canonical_json(spec).encode("utf-8")).hexdigest()
    logical_hash = _closes_slice_sha256(arr, symbol=spec["symbol"], horizon=horizon, refit_every=refit_every)

    q_har = _finite_or_none(metrics.get("qlike_har"))
    q_naive = _finite_or_none(metrics.get("qlike_naive"))
    q_monthly = _finite_or_none(metrics.get("qlike_monthly"))
    q_delta = (q_har - q_naive) if (q_har is not None and q_naive is not None) else None
    beats_naive = (q_har < q_naive) if (q_har is not None and q_naive is not None) else None

    return {
        "record_id": record_id,
        "kind": "har_rv_benchmark",
        "family": "har_rv_volatility",
        "task_kind": TASK_RISK_VOLATILITY,
        "name": f"HAR-RV {spec['symbol']} ({horizon}h)",
        "freeze_policy": FREEZE_POLICY_ID,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "spec": spec,
        "spec_sha256": spec_sha256,
        "input_lineage": {
            "logical_dataset_hash": logical_hash,
            "bars": int(arr.size),
            "first_ts_ms": int(start_ts_ms),
            "last_ts_ms": int(start_ts_ms + (arr.size - 1) * MS_PER_HOUR),
        },
        "time_hygiene": time_hygiene.to_dict(),
        "metrics": {k: _finite_or_none(v) if k != "n" else int(v) for k, v in metrics.items()},
        "baseline_comparison": {
            "qlike_har": q_har,
            "qlike_naive": q_naive,
            "qlike_monthly": q_monthly,
            "qlike_vs_naive_delta": round(q_delta, 6) if q_delta is not None else None,
            "beats_naive_qlike": beats_naive,
            "dm_qlike_har_vs_naive": _finite_or_none(metrics.get("dm_qlike_har_vs_naive")),
            "dm_qlike_har_vs_monthly": _finite_or_none(metrics.get("dm_qlike_har_vs_monthly")),
        },
    }


def _resolve_family(run: Mapping[str, Any]) -> str:
    explicit = run.get("family") or run.get("model_family")
    if explicit is not None:
        return assert_non_frozen_model_family(str(explicit))
    spec = run.get("spec") if isinstance(run.get("spec"), Mapping) else {}
    spec_fam = spec.get("family") or (spec.get("model") or {}).get("family") if isinstance(spec.get("model"), Mapping) else spec.get("family")
    if spec_fam is not None and str(spec_fam).strip().lower() in FROZEN_MODEL_FAMILIES:
        return assert_non_frozen_model_family(str(spec_fam))
    kind = str(run.get("kind") or "").strip().lower()
    if kind == "model_experiment":
        return assert_non_frozen_model_family("weekly_ml_factor")
    if kind == "deep_sequence":
        return assert_non_frozen_model_family("deep_sequence_torch")
    if kind == "har_rv_benchmark":
        return assert_non_frozen_model_family("har_rv_volatility")
    raise ValueError(f"UNSUPPORTED_AI_MODEL_FAMILY:{kind or 'unknown'}")


def _dsr_evaluated(run: Mapping[str, Any]) -> bool:
    diag = run.get("validation_diagnostics")
    if isinstance(diag, Mapping):
        dsr = diag.get("deflated_sharpe")
        if isinstance(dsr, Mapping) and dsr.get("status") == "EVALUATED":
            return True
    return False


def compare_non_frozen_models(runs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compare non-frozen Financial AI runs with strict alpha/risk task separation."""
    return_alpha_models: list[dict[str, Any]] = []
    risk_volatility_models: list[dict[str, Any]] = []

    for idx, run in enumerate(runs):
        family = _resolve_family(run)
        spec = run.get("spec") if isinstance(run.get("spec"), Mapping) else {}
        summary = run.get("summary") if isinstance(run.get("summary"), Mapping) else {}
        input_lin = run.get("input_lineage") if isinstance(run.get("input_lineage"), Mapping) else {}
        logical_hash = str(input_lin.get("logical_dataset_hash") or "") or None
        label = str(run.get("name") or run.get("record_id") or f"{family}_{idx}")

        if family == "har_rv_volatility":
            metrics = run.get("metrics") if isinstance(run.get("metrics"), Mapping) else {}
            bcmp = run.get("baseline_comparison") if isinstance(run.get("baseline_comparison"), Mapping) else {}
            th = run.get("time_hygiene") if isinstance(run.get("time_hygiene"), Mapping) else {}
            risk_volatility_models.append(
                {
                    "family": family,
                    "task_kind": TASK_RISK_VOLATILITY,
                    "model_label": label,
                    "record_id": run.get("record_id"),
                    "spec_sha256": run.get("spec_sha256"),
                    "logical_dataset_hash": logical_hash,
                    "oos_periods": int(metrics.get("n") or 0),
                    "qlike_har": _finite_or_none(bcmp.get("qlike_har") if bcmp else metrics.get("qlike_har")),
                    "qlike_naive": _finite_or_none(bcmp.get("qlike_naive") if bcmp else metrics.get("qlike_naive")),
                    "qlike_vs_naive_delta": _finite_or_none(bcmp.get("qlike_vs_naive_delta")),
                    "dm_qlike_har_vs_naive": _finite_or_none(
                        bcmp.get("dm_qlike_har_vs_naive") if bcmp else metrics.get("dm_qlike_har_vs_naive")
                    ),
                    "beats_naive_baseline": bcmp.get("beats_naive_qlike"),
                    "time_hygiene_valid": bool(th.get("valid")) if "valid" in th else None,
                }
            )
            continue

        if family == "deep_sequence_torch":
            bcmp = run.get("baseline_comparison") if isinstance(run.get("baseline_comparison"), Mapping) else {}
            tot_pct = _finite_or_none(summary.get("total_return_pct"))
            mdd_pct = _finite_or_none(summary.get("max_drawdown_pct"))
            beats = (
                bool(bcmp.get("beats_always_long")) and bool(bcmp.get("beats_trailing_sign"))
                if ("beats_always_long" in bcmp and "beats_trailing_sign" in bcmp)
                else None
            )
            return_alpha_models.append(
                {
                    "family": family,
                    "task_kind": TASK_RETURN_ALPHA,
                    "model_label": label,
                    "record_id": run.get("record_id"),
                    "spec_sha256": run.get("spec_sha256"),
                    "logical_dataset_hash": logical_hash,
                    "oos_periods": int(summary.get("oos_steps") or 0),
                    "rank_ic": _finite_or_none(summary.get("rank_ic")),
                    "sharpe_annualized": _finite_or_none(summary.get("sharpe_annualized")),
                    "total_return": (tot_pct / 100.0) if tot_pct is not None else None,
                    "max_drawdown": (mdd_pct / 100.0) if mdd_pct is not None else None,
                    "dsr_evaluated": _dsr_evaluated(run),
                    "beats_naive_baseline": beats,
                    "baseline_summary": dict(bcmp) if bcmp else None,
                }
            )
        else:
            # weekly_ml_factor
            return_alpha_models.append(
                {
                    "family": family,
                    "task_kind": TASK_RETURN_ALPHA,
                    "model_label": label,
                    "record_id": run.get("record_id"),
                    "spec_sha256": run.get("spec_sha256"),
                    "logical_dataset_hash": logical_hash,
                    "oos_periods": int(summary.get("weeks") or 0),
                    "rank_ic": _finite_or_none(summary.get("rank_ic_mean")),
                    "sharpe_annualized": _finite_or_none(summary.get("sharpe_annualized")),
                    "total_return": _finite_or_none(summary.get("total_return")),
                    "max_drawdown": _finite_or_none(summary.get("max_drawdown")),
                    "dsr_evaluated": _dsr_evaluated(run),
                    "beats_naive_baseline": (
                        bool(float(summary["mean_weekly_2x_cost"]) > 0.0)
                        if summary.get("mean_weekly_2x_cost") is not None
                        else None
                    ),
                    "baseline_summary": {
                        "p_positive": _finite_or_none(summary.get("p_positive")),
                        "p_positive_2x_cost": _finite_or_none(summary.get("p_positive_2x_cost")),
                        "model_spec": dict(spec.get("model")) if isinstance(spec.get("model"), Mapping) else None,
                    },
                }
            )

    return_alpha_models.sort(
        key=lambda r: (
            -(r["sharpe_annualized"] if r["sharpe_annualized"] is not None else -1e9),
            r["model_label"],
        )
    )
    risk_volatility_models.sort(
        key=lambda r: (
            r["qlike_har"] if r["qlike_har"] is not None else 1e9,
            r["model_label"],
        )
    )

    body = {
        "freeze_policy": FREEZE_POLICY_ID,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "total_models": len(return_alpha_models) + len(risk_volatility_models),
        "return_alpha_models": return_alpha_models,
        "risk_volatility_models": risk_volatility_models,
    }
    return {
        **body,
        "benchmark_sha256": hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest(),
    }


__all__ = [
    "FREEZE_POLICY_ID",
    "FROZEN_MODEL_FAMILIES",
    "NON_FROZEN_AI_FAMILIES",
    "TASK_RETURN_ALPHA",
    "TASK_RISK_VOLATILITY",
    "assert_non_frozen_model_family",
    "compare_non_frozen_models",
    "evaluate_har_rv_benchmark",
]

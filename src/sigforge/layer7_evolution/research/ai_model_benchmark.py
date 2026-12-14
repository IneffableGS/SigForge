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
import json
import math
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path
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
    closes: np.ndarray, *, symbol: str, horizon: int, refit_every: int, first_close: int, clock_source: str
) -> str:
    h = hashlib.sha256()
    h.update(f"har_rv|{symbol.strip().upper()}|{int(horizon)}|{int(refit_every)}|{closes.size}|".encode())
    h.update(f"hourly_v2|{first_close}|{clock_source}|".encode())
    h.update(np.ascontiguousarray(closes, dtype="<f8").tobytes())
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
    start_ts_ms: int | None = None,
    close_ts_ms: Sequence[int] | None = None,
    holdout_start_ms: int | None = None,
    horizon: int = har.DAY_H,
    refit_every: int = 24 * 30,
    record_id: str | None = None,
) -> dict[str, Any]:
    """Evaluate hourly close observations. Without timestamps the grid is an assumption."""
    if any(type(v) is not int or v < 1 for v in (horizon, refit_every)):
        raise ValueError("horizon and refit_every must be positive integer hours")
    if start_ts_ms is not None and type(start_ts_ms) is not int:
        raise ValueError("start_ts_ms must be an integer")
    arr = np.asarray(closes_1h, dtype=np.float64)
    if arr.ndim != 1 or arr.size < har.MONTH_H + horizon + 2:
        raise ValueError("insufficient 1h closes for HAR-RV walk-forward evaluation")
    if not np.all(np.isfinite(arr)) or np.any(arr <= 0.0):
        raise ValueError("closes_1h must be finite and strictly positive")

    clock_source = "ASSUMED_HOURLY"
    if close_ts_ms is not None:
        if len(close_ts_ms) != arr.size or any(
            not isinstance(ts, Integral) or isinstance(ts, bool) for ts in close_ts_ms
        ):
            raise ValueError("expected one integer close timestamp per observation")
        first = int(close_ts_ms[0])
        if (start_ts_ms is not None and start_ts_ms != first) or any(
            int(ts) != first + i * MS_PER_HOUR for i, ts in enumerate(close_ts_ms)
        ):
            raise ValueError("inconsistent start or discontinuous 1h close timestamps")
        start_ts_ms = first
        clock_source = "SUPPLIED_HOURLY"
    if start_ts_ms is None:
        start_ts_ms = 1_672_531_200_000

    points = har.walk_forward(arr, horizon=horizon, refit_every=refit_every)
    metrics = har.evaluate(points)
    split = {}
    if holdout_start_ms is not None:
        if (close_ts_ms is None or type(holdout_start_ms) is not int
                or holdout_start_ms not in close_ts_ms):
            raise ValueError("holdout must match a supplied close")
        cutoff = (holdout_start_ms - start_ts_ms) // MS_PER_HOUR
        holdout = [p for p in points if p.t >= cutoff]
        split = {
            "holdout_start_ms": holdout_start_ms,
            "holdout_metrics": {k: int(v) if k == "n" else _finite_or_none(v)
                                for k, v in har.evaluate(holdout).items()},
            "holdout_probability": _oos_risk_probabilities(points, horizon=horizon, score_from=cutoff),
        }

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
    logical_hash = _closes_slice_sha256(
        arr, symbol=spec["symbol"], horizon=horizon, refit_every=refit_every,
        first_close=start_ts_ms, clock_source=clock_source,
    )

    q_har = _finite_or_none(metrics.get("qlike_har"))
    q_naive = _finite_or_none(metrics.get("qlike_naive"))
    q_monthly = _finite_or_none(metrics.get("qlike_monthly"))
    q_delta = (q_har - q_naive) if (q_har is not None and q_naive is not None) else None
    beats_naive = (q_har < q_naive) if (q_har is not None and q_naive is not None) else None

    return {
        "record_id": record_id,
        **split,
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
            "clock_source": clock_source,
            "hash_version": "hourly_v2",
            "bars": int(arr.size),
            "first_ts_ms": int(start_ts_ms),
            "last_ts_ms": int(start_ts_ms + (arr.size - 1) * MS_PER_HOUR),
        },
        "time_hygiene": time_hygiene.to_dict(),
        "probability_comparison": _oos_risk_probabilities(points, horizon=horizon),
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
    from sigforge.layer7_evolution.research.validation_diagnostics import dsr_was_evaluated

    diag = run.get("validation_diagnostics")
    if isinstance(diag, Mapping):
        dsr = diag.get("deflated_sharpe")
        return dsr_was_evaluated(dsr)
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

    # An inventory may mix clocks, instruments, costs and holdouts. Sorting it
    # by Sharpe or QLIKE would turn incomparable runs into a leaderboard.
    for group in (return_alpha_models, risk_volatility_models):
        group.sort(key=lambda row: (str(row["record_id"] or ""), row["model_label"]))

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


# ---------------------------------------------------------------------------
# Unified Non-Frozen Financial AI Evaluation & Lineage Primitives
# ---------------------------------------------------------------------------


def compute_probability_calibration(
    y_true: Sequence[int | float],
    y_prob: Sequence[float],
    *,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute Brier score, LogLoss, and Expected Calibration Error (ECE).

    Drops non-finite pairs explicitly and reports ``n_dropped`` (never silent).
    """
    if n_bins < 2:
        raise ValueError("n_bins must be >= 2")
    yt_raw = np.asarray(y_true, dtype=np.float64)
    yp_raw = np.asarray(y_prob, dtype=np.float64)
    if yt_raw.ndim != 1 or yp_raw.ndim != 1 or yt_raw.size != yp_raw.size:
        raise ValueError("y_true and y_prob must be 1D sequences of equal length")

    valid = np.isfinite(yt_raw) & np.isfinite(yp_raw)
    n_total = int(yt_raw.size)
    n_obs = int(np.sum(valid))
    n_dropped = n_total - n_obs
    if n_obs == 0:
        return {
            "status": "INSUFFICIENT_DATA",
            "stat_kind": "EXPLORATORY",
            "n_obs": 0,
            "n_dropped": n_dropped,
            "brier_score": None,
            "log_loss": None,
            "ece": None,
            "positive_rate": None,
            "mean_predicted_prob": None,
            "reliability_bins": [],
        }

    yt, yp = yt_raw[valid], yp_raw[valid]
    if np.any((yt != 0) & (yt != 1)) or np.any((yp < 0) | (yp > 1)):
        raise ValueError("expected binary outcomes and probabilities in [0, 1]")
    brier = float(np.mean((yp - yt) ** 2))
    eps = 1e-15
    yp_safe = np.clip(yp, eps, 1.0 - eps)
    ll = float(-np.mean(yt * np.log(yp_safe) + (1.0 - yt) * np.log(1.0 - yp_safe)))

    edges = np.linspace(0.0, 1.0, int(n_bins) + 1)
    ece = 0.0
    bins_out: list[dict[str, Any]] = []
    for idx in range(int(n_bins)):
        lo, hi = float(edges[idx]), float(edges[idx + 1])
        mask = (yp >= lo) & (yp < hi if idx < int(n_bins) - 1 else yp <= hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        avg_conf = float(np.mean(yp[mask]))
        avg_acc = float(np.mean(yt[mask]))
        ece += (cnt / n_obs) * abs(avg_conf - avg_acc)
        bins_out.append(
            {
                "bin_low": round(lo, 6),
                "bin_high": round(hi, 6),
                "count": cnt,
                "mean_predicted_prob": round(avg_conf, 6),
                "empirical_positive_rate": round(avg_acc, 6),
            }
        )

    return {
        "status": "EVALUATED",
        "stat_kind": "EXPLORATORY",
        "n_obs": n_obs,
        "n_dropped": n_dropped,
        "brier_score": round(brier, 8),
        "log_loss": round(ll, 8),
        "ece": round(float(ece), 8),
        "positive_rate": round(float(np.mean(yt)), 6),
        "mean_predicted_prob": round(float(np.mean(yp)), 6),
        "reliability_bins": bins_out,
    }


def _oos_risk_probabilities(points: Sequence[har.WalkForwardPoint], *, horizon: int, score_from: int = 0) -> dict[str, Any]:
    """Score excess RV risk using each model's previously realized OOS errors.

    The trailing month variance is scaled to the forecast horizon. Both models
    score exactly the same label with Laplace smoothing of exceedance counts.
    """
    warmup, window = 20, 120
    labels: list[int] = []
    forecasts: dict[str, list[float]] = {"har": [], "naive": []}
    errors: dict[str, deque[float]] = {key: deque(maxlen=window) for key in forecasts}
    previous_end = None
    for point in points:
        if previous_end is not None and point.t < previous_end:
            raise ValueError("overlapping or unordered OOS forecasts")
        if not all(math.isfinite(v) for v in (point.log_rv_true, point.har, point.naive, point.monthly)):
            raise ValueError("non-finite OOS forecast or outcome")
        previous_end = point.t + horizon
        if point.t >= score_from and len(errors["har"]) >= warmup:
            for key, history in errors.items():
                threshold = point.monthly - getattr(point, key)
                count = sum(e > threshold for e in history)
                forecasts[key].append((1 + count) / (2 + len(history)))
            labels.append(int(point.log_rv_true > point.monthly))
        for key, history in errors.items():
            history.append(point.log_rv_true - getattr(point, key))

    skill = None
    if labels:
        y = np.asarray(labels)
        brier = {key: float(np.mean((np.asarray(ps) - y) ** 2)) for key, ps in forecasts.items()}
        skill = 1 - brier["har"] / brier["naive"]
    return {
        "status": "EVALUATED" if labels else "INSUFFICIENT_DATA",
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "event": "FUTURE_RV_ABOVE_SCALED_TRAILING_MONTH_RV",
        "method": "lagged_oos_log_rv_residuals_laplace/1",
        "min_history": warmup,
        "max_history": window,
        "brier_skill_vs_naive": skill,
        **{key: compute_probability_calibration(labels, ps) for key, ps in forecasts.items()},
    }


def _compare_row_payload(
    ts_key: Any,
    full_val: Any,
    trunc_val: Any,
    *,
    atol: float,
    rtol: float,
    check_labels: bool,
) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    ts_str = str(ts_key)

    if isinstance(full_val, Mapping) and isinstance(trunc_val, Mapping):
        if "symbols" in trunc_val or "symbols" in full_val:
            if list(trunc_val.get("symbols") or []) != list(full_val.get("symbols") or []):
                alerts.append({"ts": ts_str, "field": "symbols", "reason": "SYMBOL_SET_MISMATCH", "max_abs_diff": None})
                return alerts
        if "X" in trunc_val or "X" in full_val:
            xf = np.asarray(full_val.get("X"), dtype=np.float64)
            xt = np.asarray(trunc_val.get("X"), dtype=np.float64)
            if xf.shape != xt.shape or not np.allclose(xf, xt, rtol=rtol, atol=atol, equal_nan=True):
                diff = float(np.nanmax(np.abs(xf - xt))) if xf.shape == xt.shape and xf.size else None
                alerts.append({"ts": ts_str, "field": "X", "reason": "FEATURE_VALUE_DRIFT", "max_abs_diff": diff})
        if check_labels and ("y" in trunc_val and "y" in full_val):
            yf = np.asarray(full_val.get("y"), dtype=np.float64)
            yt = np.asarray(trunc_val.get("y"), dtype=np.float64)
            if yf.shape != yt.shape or not np.allclose(yf, yt, rtol=rtol, atol=atol, equal_nan=True):
                diff = float(np.nanmax(np.abs(yf - yt))) if yf.shape == yt.shape and yf.size else None
                alerts.append({"ts": ts_str, "field": "y", "reason": "LABEL_VALUE_DRIFT", "max_abs_diff": diff})
        if "X" not in trunc_val and "symbols" not in trunc_val:
            # Flat symbol -> numeric score mapping
            if set(trunc_val.keys()) != set(full_val.keys()):
                alerts.append({"ts": ts_str, "field": "keys", "reason": "KEY_SET_MISMATCH", "max_abs_diff": None})
            else:
                for k in sorted(trunc_val.keys(), key=str):
                    vf = float(full_val[k]) if full_val[k] is not None else float("nan")
                    vt = float(trunc_val[k]) if trunc_val[k] is not None else float("nan")
                    if not np.isclose(vf, vt, rtol=rtol, atol=atol, equal_nan=True):
                        diff = abs(vf - vt) if (math.isfinite(vf) and math.isfinite(vt)) else None
                        alerts.append({"ts": ts_str, "field": str(k), "reason": "VALUE_DRIFT", "max_abs_diff": diff})
        return alerts

    af = np.asarray(full_val, dtype=np.float64)
    at = np.asarray(trunc_val, dtype=np.float64)
    if af.shape != at.shape or not np.allclose(af, at, rtol=rtol, atol=atol, equal_nan=True):
        diff = float(np.nanmax(np.abs(af - at))) if af.shape == at.shape and af.size else None
        alerts.append({"ts": ts_str, "field": "array", "reason": "ARRAY_VALUE_DRIFT", "max_abs_diff": diff})
    return alerts


def evaluate_truncation_invariance(
    full_rows_by_ts: Mapping[Any, Any],
    truncated_rows_by_ts: Mapping[Any, Any],
    *,
    cutoff_ts: Any,
    compare_until_ts: Any | None = None,
    check_labels: bool = False,
    atol: float = 1e-12,
    rtol: float = 1e-9,
) -> dict[str, Any]:
    """Verify that truncating future data at ``cutoff_ts`` does not alter past features/labels."""
    alerts: list[dict[str, Any]] = []
    checked = 0

    for ts_key in sorted(truncated_rows_by_ts):
        if compare_until_ts is not None:
            if ts_key > compare_until_ts:
                continue
        elif ts_key >= cutoff_ts:
            continue

        checked += 1
        if ts_key not in full_rows_by_ts:
            alerts.append({"ts": str(ts_key), "field": "row", "reason": "MISSING_IN_FULL", "max_abs_diff": None})
            continue
        alerts.extend(
            _compare_row_payload(
                ts_key,
                full_rows_by_ts[ts_key],
                truncated_rows_by_ts[ts_key],
                atol=atol,
                rtol=rtol,
                check_labels=check_labels,
            )
        )

    if checked == 0:
        status = "INSUFFICIENT_DATA"
    elif alerts:
        status = "LEAKAGE_DETECTED"
    else:
        status = "CLEAN"

    return {
        "status": status,
        "stat_kind": "EXPLORATORY",
        "cutoff_ts": str(cutoff_ts),
        "compare_until_ts": str(compare_until_ts) if compare_until_ts is not None else None,
        "timestamps_checked": checked,
        "alert_count": len(alerts),
        "truncation_leakage_alerts": alerts,
    }


def check_truncation_invariance(
    builder: Callable[[Any], Mapping[Any, Any]],
    *,
    full_input: Any,
    truncated_input: Any,
    cutoff_ts: Any,
    compare_until_ts: Any | None = None,
    check_labels: bool = False,
    atol: float = 1e-12,
    rtol: float = 1e-9,
) -> dict[str, Any]:
    """Run ``builder`` on full vs truncated inputs and validate causal truncation invariance."""
    full_rows = builder(full_input)
    trunc_rows = builder(truncated_input)
    return evaluate_truncation_invariance(
        full_rows,
        trunc_rows,
        cutoff_ts=cutoff_ts,
        compare_until_ts=compare_until_ts,
        check_labels=check_labels,
        atol=atol,
        rtol=rtol,
    )


def _normalize_artifact_value(obj: Any) -> Any:
    if isinstance(obj, bool) or obj is None or isinstance(obj, (str, int)):
        return obj
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        if not math.isfinite(f):
            raise ValueError(f"non-finite value {f!r} not permitted in deterministic model artifact")
        return round(f, 12)
    if isinstance(obj, np.ndarray):
        return [_normalize_artifact_value(v) for v in obj.tolist()]
    if isinstance(obj, Mapping):
        return {str(k): _normalize_artifact_value(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_normalize_artifact_value(v) for v in obj]
    raise TypeError(f"unsupported artifact value type: {type(obj).__name__}")


def persist_model_artifact(
    artifact_dir: Path | str,
    *,
    model_name: str,
    weights_or_params: Mapping[str, Any],
    predictions: Mapping[str, Any] | Sequence[Any],
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically persist model weights/predictions and return ``artifact_sha256``."""
    safe_name = "".join(ch if (ch.isalnum() or ch in ("-", "_")) else "_" for ch in str(model_name).strip())
    if not safe_name:
        raise ValueError("model_name must contain at least one alphanumeric character")

    out_dir = Path(artifact_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "ai_model_artifact/1",
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "freeze_policy": FREEZE_POLICY_ID,
        "model_name": str(model_name),
        "metadata": _normalize_artifact_value(metadata or {}),
        "weights_or_params": _normalize_artifact_value(weights_or_params),
        "predictions": _normalize_artifact_value(predictions),
    }
    raw_bytes = canonical_json(payload).encode("utf-8")
    digest = hashlib.sha256(raw_bytes).hexdigest()

    artifact_path = out_dir / f"{safe_name}.artifact.json"
    tmp_path = out_dir / f"{safe_name}.artifact.json.tmp"
    tmp_path.write_bytes(raw_bytes)
    tmp_path.replace(artifact_path)

    return {
        "model_name": str(model_name),
        "artifact_path": str(artifact_path),
        "artifact_sha256": digest,
        "bytes": len(raw_bytes),
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
    }


def verify_model_artifact(artifact_path: Path | str, expected_sha256: str) -> dict[str, Any]:
    """Verify byte-level SHA-256 integrity and JSON validity of a persisted model artifact."""
    path = Path(artifact_path)
    if not path.is_file():
        return {
            "verified": False,
            "expected_sha256": str(expected_sha256),
            "actual_sha256": None,
            "reason": "ARTIFACT_NOT_FOUND",
        }
    raw_bytes = path.read_bytes()
    actual = hashlib.sha256(raw_bytes).hexdigest()
    if actual != str(expected_sha256):
        return {
            "verified": False,
            "expected_sha256": str(expected_sha256),
            "actual_sha256": actual,
            "reason": "SHA256_MISMATCH",
        }
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {
            "verified": False,
            "expected_sha256": str(expected_sha256),
            "actual_sha256": actual,
            "reason": "INVALID_JSON",
        }
    if not isinstance(parsed, dict) or parsed.get("authorizes_orders") is not False:
        return {
            "verified": False,
            "expected_sha256": str(expected_sha256),
            "actual_sha256": actual,
            "reason": "CONTRACT_VIOLATION",
        }
    return {
        "verified": True,
        "expected_sha256": str(expected_sha256),
        "actual_sha256": actual,
        "reason": "OK",
        "model_name": parsed.get("model_name"),
    }


@dataclass(frozen=True)
class SignalSmoothingConfig:
    """Optional decoupled causal signal smoothing & turnover deadband configuration.

    Defaults to ``enabled=False`` so existing unsmoothed model pipelines stay identical.
    """

    enabled: bool = False
    ema_alpha: float = 1.0
    min_weight_delta: float = 0.0
    rebalance_buffer_band: float = 0.0

    def __post_init__(self) -> None:
        if not (0.0 < float(self.ema_alpha) <= 1.0):
            raise ValueError("ema_alpha must be in (0, 1]")
        if float(self.min_weight_delta) < 0.0:
            raise ValueError("min_weight_delta must be >= 0")
        if float(self.rebalance_buffer_band) < 0.0:
            raise ValueError("rebalance_buffer_band must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": bool(self.enabled),
            "ema_alpha": float(self.ema_alpha),
            "min_weight_delta": float(self.min_weight_delta),
            "rebalance_buffer_band": float(self.rebalance_buffer_band),
        }


def apply_signal_smoothing(
    scores_by_ts: Mapping[Any, Mapping[str, float]],
    config: SignalSmoothingConfig | None = None,
) -> dict[Any, dict[str, float]]:
    """Apply strictly causal per-symbol EMA smoothing over chronological score snapshots."""
    if config is None or not config.enabled or config.ema_alpha >= 1.0 - 1e-12:
        return {ts: {str(s): float(v) for s, v in row.items()} for ts, row in scores_by_ts.items()}

    alpha = float(config.ema_alpha)
    prev_ema: dict[str, float] = {}
    out: dict[Any, dict[str, float]] = {}
    for ts in sorted(scores_by_ts):
        row = scores_by_ts[ts]
        smoothed: dict[str, float] = {}
        for sym, raw_val in row.items():
            s = str(sym)
            v = float(raw_val)
            if not math.isfinite(v):
                continue
            if s in prev_ema:
                ema_val = alpha * v + (1.0 - alpha) * prev_ema[s]
            else:
                ema_val = v
            prev_ema[s] = ema_val
            smoothed[s] = ema_val
        out[ts] = smoothed
    return out


def apply_turnover_buffer(
    target_weights_by_ts: Mapping[Any, Mapping[str, float]],
    config: SignalSmoothingConfig | None = None,
) -> dict[Any, dict[str, float]]:
    """Apply strictly causal deadband / turnover buffer on chronological target weights."""
    if config is None or not config.enabled:
        return {ts: {str(s): float(v) for s, v in row.items()} for ts, row in target_weights_by_ts.items()}

    band = max(float(config.min_weight_delta), float(config.rebalance_buffer_band))
    if band <= 0.0:
        return {ts: {str(s): float(v) for s, v in row.items()} for ts, row in target_weights_by_ts.items()}

    prev_w: dict[str, float] = {}
    out: dict[Any, dict[str, float]] = {}
    for ts in sorted(target_weights_by_ts):
        target = {str(s): float(v) for s, v in target_weights_by_ts[ts].items() if math.isfinite(float(v))}
        if not prev_w:
            out[ts] = dict(target)
            prev_w = dict(target)
            continue
        next_w: dict[str, float] = {}
        for sym in sorted(set(target) | set(prev_w)):
            t_val = target.get(sym, 0.0)
            p_val = prev_w.get(sym, 0.0)
            w_val = p_val if abs(t_val - p_val) < band else t_val
            if abs(w_val) > 1e-12:
                next_w[sym] = w_val
        # Preserve target gross exposure if buffered weights exceed target gross
        target_gross = sum(abs(v) for v in target.values())
        next_gross = sum(abs(v) for v in next_w.values())
        if target_gross > 1e-12 and next_gross > target_gross + 1e-12:
            scale = target_gross / next_gross
            next_w = {s: w * scale for s, w in next_w.items()}
        out[ts] = next_w
        prev_w = dict(next_w)
    return out


__all__ = [
    "FREEZE_POLICY_ID",
    "FROZEN_MODEL_FAMILIES",
    "NON_FROZEN_AI_FAMILIES",
    "SignalSmoothingConfig",
    "TASK_RETURN_ALPHA",
    "TASK_RISK_VOLATILITY",
    "apply_signal_smoothing",
    "apply_turnover_buffer",
    "assert_non_frozen_model_family",
    "check_truncation_invariance",
    "compare_non_frozen_models",
    "compute_probability_calibration",
    "evaluate_har_rv_benchmark",
    "evaluate_truncation_invariance",
    "persist_model_artifact",
    "verify_model_artifact",
]

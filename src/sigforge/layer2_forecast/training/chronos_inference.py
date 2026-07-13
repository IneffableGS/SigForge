from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_CHRONOS2_REPO = "amazon/chronos-2"

_pipeline: Any | None = None
_load_error: str | None = None
_loaded_repo: str | None = None


@dataclass
class ChronosForecastResult:
    forecast_return: float
    last_close: float
    forecast_path: list[float]
    engine: str
    quantiles: dict[str, float] | None = None


def chronos_deps_available() -> bool:
    try:
        import chronos  # noqa: F401

        return True
    except ImportError:
        return False


def chronos_load_error() -> str | None:
    return _load_error


def reset_chronos_runtime_for_tests() -> None:
    global _pipeline, _load_error, _loaded_repo
    _pipeline = None
    _load_error = None
    _loaded_repo = None


def _get_pipeline(repo_id: str, device: str) -> Any | None:
    global _pipeline, _load_error, _loaded_repo
    if _pipeline is not None and _loaded_repo == repo_id:
        return _pipeline
    if _load_error is not None and _loaded_repo == repo_id:
        return None
    try:
        from chronos import Chronos2Pipeline

        device_map = "cpu" if device in {"", "cpu", "auto"} else device
        _pipeline = Chronos2Pipeline.from_pretrained(repo_id, device_map=device_map)
        _loaded_repo = repo_id
        _load_error = None
        return _pipeline
    except Exception as exc:  # noqa: BLE001
        _load_error = str(exc)
        _loaded_repo = repo_id
        _pipeline = None
        logger.warning("Chronos-2 load failed: %s", exc)
        return None


def chronos2_forecast_closes(
    closes: list[float],
    horizon: int,
    *,
    repo_id: str = DEFAULT_CHRONOS2_REPO,
    device: str = "cpu",
    max_context: int = 512,
) -> ChronosForecastResult | None:
    if len(closes) < 8:
        return None
    pipeline = _get_pipeline(repo_id, device)
    if pipeline is None:
        return None

    ctx = closes[-max_context:]
    last = float(ctx[-1])
    try:
        import pandas as pd

        n = len(ctx)
        context_df = pd.DataFrame(
            {
                "id": ["series"] * n,
                "timestamp": pd.date_range("2020-01-01", periods=n, freq="h"),
                "target": [float(x) for x in ctx],
            }
        )
        pred_df = pipeline.predict_df(
            context_df,
            prediction_length=int(horizon),
            quantile_levels=[0.1, 0.5, 0.9],
            id_column="id",
            timestamp_column="timestamp",
            target="target",
        )
        # Chronos-2 columns: predictions / 0.5 / 0.1 / 0.9 depending on version
        if "predictions" in pred_df.columns:
            path = [float(x) for x in pred_df["predictions"].tolist()]
        elif "0.5" in pred_df.columns:
            path = [float(x) for x in pred_df["0.5"].tolist()]
        else:
            # fallback: first numeric non-meta column
            skip = {"id", "timestamp", "item_id", "target"}
            num_cols = [c for c in pred_df.columns if c not in skip]
            if not num_cols:
                return None
            path = [float(x) for x in pred_df[num_cols[0]].tolist()]
        if not path:
            return None
        p50 = float(path[-1]) if path else last
        forecast_return = (p50 / last) - 1.0 if last else 0.0
        q: dict[str, float] | None = None
        if "0.1" in pred_df.columns and "0.9" in pred_df.columns:
            q = {
                "p10": float(pred_df["0.1"].iloc[-1]),
                "p50": float(pred_df["0.5"].iloc[-1]) if "0.5" in pred_df.columns else p50,
                "p90": float(pred_df["0.9"].iloc[-1]),
            }
        return ChronosForecastResult(
            forecast_return=forecast_return,
            last_close=last,
            forecast_path=path,
            engine="chronos-2",
            quantiles=q,
        )
    except Exception as exc:  # noqa: BLE001
        global _load_error
        _load_error = str(exc)
        logger.warning("Chronos-2 predict failed: %s", exc)
        return None


def chronos_to_direction_prob(forecast_return: float, vol: float) -> float:
    scale = max(vol, 1e-4) * 2.0
    z = forecast_return / scale
    # logistic
    return 1.0 / (1.0 + math.exp(-z))

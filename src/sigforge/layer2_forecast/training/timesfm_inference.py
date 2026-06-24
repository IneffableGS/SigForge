from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TIMESFM_REPO = "google/timesfm-2.5-200m-pytorch"


@dataclass
class TimesFmForecastResult:
    forecast_return: float
    forecast_path: list[float]
    horizon: int
    last_close: float
    engine: str = "timesfm"


@dataclass
class _TimesFmRuntime:
    version: str
    model: Any
    repo_id: str


_RUNTIME: _TimesFmRuntime | None = None
_LOAD_ERROR: str | None = None
_LOAD_ATTEMPTED = False


def timesfm_load_error() -> str | None:
    return _LOAD_ERROR


def timesfm_runtime_status() -> dict[str, Any]:
    if _RUNTIME is not None:
        return {
            "loaded": True,
            "version": _RUNTIME.version,
            "repo_id": _RUNTIME.repo_id,
            "error": None,
        }
    return {
        "loaded": False,
        "version": None,
        "repo_id": DEFAULT_TIMESFM_REPO,
        "error": _LOAD_ERROR,
    }


def _load_timesfm_runtime(
    *,
    repo_id: str = DEFAULT_TIMESFM_REPO,
    max_context: int = 1024,
    max_horizon: int = 256,
) -> _TimesFmRuntime | None:
    global _RUNTIME, _LOAD_ERROR, _LOAD_ATTEMPTED
    if _RUNTIME is not None:
        return _RUNTIME
    if _LOAD_ATTEMPTED:
        return None
    _LOAD_ATTEMPTED = True

    try:
        import timesfm  # type: ignore
    except ImportError as exc:
        _LOAD_ERROR = f"timesfm not installed (pip install sigforge[timesfm]): {exc}"
        return None

    try:
        if hasattr(timesfm, "TimesFM_2p5_200M_torch"):
            model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(repo_id)
            model.compile(
                timesfm.ForecastConfig(
                    max_context=max_context,
                    max_horizon=max_horizon,
                    normalize_inputs=True,
                    use_continuous_quantile_head=True,
                    force_flip_invariance=True,
                    infer_is_positive=True,
                    fix_quantile_crossing=True,
                )
            )
            _RUNTIME = _TimesFmRuntime("2.5", model, repo_id)
            return _RUNTIME

        if hasattr(timesfm, "TimesFm"):
            return _load_timesfm_v2_legacy(timesfm, repo_id=repo_id, max_horizon=max_horizon)

        _LOAD_ERROR = "unsupported timesfm package (need >=2.0 with TimesFM_2p5_200M_torch)"
        return None
    except Exception as exc:  # noqa: BLE001
        _LOAD_ERROR = str(exc)
        logger.warning("TimesFM load failed: %s", exc)
        return None


def _load_timesfm_v2_legacy(timesfm_mod: Any, *, repo_id: str, max_horizon: int) -> _TimesFmRuntime | None:
    global _RUNTIME, _LOAD_ERROR
    try:
        model = timesfm_mod.TimesFm(
            context_len=512,
            horizon_len=max_horizon,
            input_patch_len=32,
            output_patch_len=128,
            num_layers=20,
            model_dims=1280,
            backend="cpu",
        )
        model.load_from_checkpoint(repo_id=repo_id)
        _RUNTIME = _TimesFmRuntime("2.0-legacy", model, repo_id)
        return _RUNTIME
    except Exception as exc:  # noqa: BLE001
        _LOAD_ERROR = str(exc)
        return None


def timesfm_forecast_closes(
    closes: list[float],
    horizon: int,
    *,
    repo_id: str = DEFAULT_TIMESFM_REPO,
    max_context: int = 1024,
) -> TimesFmForecastResult | None:
    """Run TimesFM on close prices when the package and model checkpoint load."""
    if len(closes) < 32 or horizon < 1:
        return None

    last = closes[-1]
    if last <= 0:
        return None

    runtime = _load_timesfm_runtime(repo_id=repo_id, max_context=max_context, max_horizon=max(horizon, 64))
    if runtime is None:
        return None

    import numpy as np

    arr = np.array(closes[-max_context:], dtype=np.float32)
    try:
        if runtime.version == "2.5":
            point, _quant = runtime.model.forecast(horizon=horizon, inputs=[arr])
            path = [float(x) for x in point[0][:horizon]]
        elif runtime.version == "2.0-legacy":
            point, _quant = runtime.model.forecast(arr, freq=[0])
            path = [float(x) for x in point[0][:horizon]]
        else:
            return None
    except Exception as exc:  # noqa: BLE001
        global _LOAD_ERROR
        _LOAD_ERROR = str(exc)
        logger.warning("TimesFM forecast failed: %s", exc)
        return None

    end = path[-1] if path else last
    return TimesFmForecastResult(
        forecast_return=(end - last) / last,
        forecast_path=path,
        horizon=horizon,
        last_close=last,
        engine=f"timesfm-{runtime.version}",
    )


def timesfm_to_direction_prob(forecast_return: float, volatility: float) -> float:
    scale = max(volatility, 0.005) * 4
    logit = forecast_return / scale
    return max(min(0.5 + math.tanh(logit) * 0.45, 0.95), 0.05)


def reset_timesfm_runtime_for_tests() -> None:
    """Test helper to clear cached model."""
    global _RUNTIME, _LOAD_ERROR, _LOAD_ATTEMPTED
    _RUNTIME = None
    _LOAD_ERROR = None
    _LOAD_ATTEMPTED = False

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from sigforge.layer2_forecast.training.timesfm_inference import timesfm_to_direction_prob


@dataclass
class TimeGptForecastResult:
    forecast_return: float
    forecast_path: list[float]
    horizon: int
    last_close: float
    source: str = "timegpt"


def timegpt_forecast_closes(
    closes: list[float],
    horizon: int,
    *,
    timestamps: list[int] | None = None,
    freq: str = "H",
) -> TimeGptForecastResult | None:
    """Forecast closes via Nixtla TimeGPT when API key or SDK is available."""
    if len(closes) < 20 or horizon < 1:
        return None
    last = closes[-1]
    if last <= 0:
        return None

    result = _forecast_nixtla_sdk(closes, horizon, timestamps=timestamps, freq=freq)
    if result is not None:
        return result
    return _forecast_nixtla_http(closes, horizon, timestamps=timestamps, freq=freq)


def _forecast_nixtla_sdk(
    closes: list[float],
    horizon: int,
    *,
    timestamps: list[int] | None,
    freq: str,
) -> TimeGptForecastResult | None:
    api_key = os.environ.get("NIXTLA_API_KEY", "")
    if not api_key:
        return None
    try:
        import pandas as pd
        from nixtla import NixtlaClient
    except ImportError:
        return None

    try:
        ds = _build_dates(closes, timestamps)
        df = pd.DataFrame({"unique_id": "series", "ds": ds, "y": closes})
        client = NixtlaClient(api_key=api_key)
        fc = client.forecast(df, h=horizon, freq=freq, time_col="ds", target_col="y")
        path = [float(v) for v in fc["TimeGPT"].tolist()[:horizon]]
        end = path[-1] if path else last_close(closes)
        last = last_close(closes)
        return TimeGptForecastResult(
            forecast_return=(end - last) / last,
            forecast_path=path,
            horizon=horizon,
            last_close=last,
            source="timegpt_sdk",
        )
    except Exception:
        return None


def _forecast_nixtla_http(
    closes: list[float],
    horizon: int,
    *,
    timestamps: list[int] | None,
    freq: str,
) -> TimeGptForecastResult | None:
    api_key = os.environ.get("NIXTLA_API_KEY", "")
    if not api_key:
        return None
    try:
        ds = _build_dates(closes, timestamps)
        payload = {
            "series": {"y": closes, "ds": [d.isoformat() for d in ds]},
            "h": horizon,
            "freq": freq,
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                "https://api.nixtla.io/forecast",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        point = data.get("forecast") or data.get("point") or data.get("y")
        if not point:
            return None
        path = [float(v) for v in list(point)[:horizon]]
        last = last_close(closes)
        end = path[-1] if path else last
        return TimeGptForecastResult(
            forecast_return=(end - last) / last,
            forecast_path=path,
            horizon=horizon,
            last_close=last,
            source="timegpt_http",
        )
    except Exception:
        return None


def timegpt_to_raw_forecast_fields(
    result: TimeGptForecastResult,
    *,
    volatility: float,
) -> dict:
    direction_prob = timesfm_to_direction_prob(result.forecast_return, volatility)
    if direction_prob > 0.55:
        trend = "up"
    elif direction_prob < 0.45:
        trend = "down"
    else:
        trend = "flat"
    confidence = min(abs(direction_prob - 0.5) * 2.0, 1.0)
    vol = max(volatility, 0.005)
    band = result.last_close * vol * math.sqrt(result.horizon)
    p50 = result.last_close * (1 + result.forecast_return)
    return {
        "forecast_return": result.forecast_return,
        "direction_prob": direction_prob,
        "trend": trend,
        "confidence": confidence,
        "forecast_path": result.forecast_path,
        "quantiles": {"p10": p50 - band, "p50": p50, "p90": p50 + band},
        "source": result.source,
    }


def _build_dates(closes: list[float], timestamps: list[int] | None) -> list[datetime]:
    if timestamps and len(timestamps) == len(closes):
        return [datetime.fromtimestamp(ts / 1000, tz=timezone.utc) for ts in timestamps]
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [base.replace(hour=(base.hour + i) % 24) for i in range(len(closes))]


def last_close(closes: list[float]) -> float:
    return float(closes[-1])

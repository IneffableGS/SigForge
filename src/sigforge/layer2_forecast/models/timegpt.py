from __future__ import annotations

import math
from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.schema import RawForecast
from sigforge.layer2_forecast.training.timegpt_inference import timegpt_forecast_closes, timegpt_to_raw_forecast_fields


class TimeGPTForecastModel:
    model_id = "timegpt"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        if not snapshot.ohlcv:
            return await HeuristicForecastModel().predict(snapshot, horizon)

        closes = [b.close for b in snapshot.ohlcv]
        timestamps = [b.timestamp for b in snapshot.ohlcv]
        tg = timegpt_forecast_closes(
            closes,
            horizon,
            timestamps=timestamps,
            freq=_map_timeframe(snapshot.timeframe),
        )
        if tg is None:
            raw = await HeuristicForecastModel().predict(snapshot, horizon)
            return raw.model_copy(
                update={
                    "model_id": self.model_id,
                    "details": {**raw.details, "status": "fallback", "engine": "timegpt"},
                }
            )

        from sigforge.layer2_forecast.training.ohlcv_features import extract_ohlcv_features

        vol = extract_ohlcv_features(snapshot.ohlcv).get("volatility", 0.01) or 0.01
        fields = timegpt_to_raw_forecast_fields(tg, volatility=vol)
        last = snapshot.ohlcv[-1].close
        forecast_price = Decimal(str(last * (1 + fields["forecast_return"])))

        return RawForecast(
            forecast_price=forecast_price,
            forecast_return=fields["forecast_return"],
            confidence=fields["confidence"],
            volatility=vol,
            risk_score=min(vol * 10, 1.0),
            trend=fields["trend"],
            horizon=horizon,
            model_id=self.model_id,
            direction_prob=fields["direction_prob"],
            quantiles=fields["quantiles"],
            forecast_path=fields["forecast_path"],
            details={
                "engine": "timegpt",
                "status": "live",
                "source": fields["source"],
            },
        )


def _map_timeframe(timeframe: str) -> str:
    mapping = {
        "1m": "T",
        "5m": "5T",
        "15m": "15T",
        "30m": "30T",
        "1h": "H",
        "4h": "4H",
        "1d": "D",
    }
    return mapping.get(timeframe.lower(), "H")

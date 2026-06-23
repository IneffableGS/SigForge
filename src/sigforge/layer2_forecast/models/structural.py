from __future__ import annotations

import math
from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.features import build_forecast_features
from sigforge.layer2_forecast.schema import RawForecast


class StructuralForecastModel:
    """Multi-signal forecast from L1 snapshot (derivatives, flow, onchain, OHLCV)."""

    model_id = "structural"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        feats = build_forecast_features(snapshot)
        if feats.feature_count == 0 or not feats.last_close:
            return RawForecast(
                forecast_price=Decimal("0"),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.0,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={"reason": "insufficient_features"},
            )

        score = (
            feats.momentum * 0.30
            + feats.funding_signal * 0.12
            + feats.derivatives_signal * 0.18
            + feats.orderflow_signal * 0.12
            + feats.onchain_signal * 0.13
            + feats.news_signal * 0.15
        )
        scale = horizon / 12.0
        forecast_return = max(min(score * 0.04 * scale, 0.15), -0.15)
        last = feats.last_close
        forecast_price = Decimal(str(last * (1 + forecast_return)))

        if forecast_return > 0.003:
            trend = "up"
        elif forecast_return < -0.003:
            trend = "down"
        else:
            trend = "flat"

        direction_prob = max(min(0.5 + score / 2.0, 0.95), 0.05)
        vol = feats.volatility
        p50 = last * (1 + forecast_return)
        band = last * vol * math.sqrt(horizon) if vol else last * 0.01

        quantiles = {
            "p10": p50 - band,
            "p50": p50,
            "p90": p50 + band,
        }
        step = forecast_return / max(horizon, 1)
        forecast_path = [last * (1 + step * (i + 1)) for i in range(horizon)]

        agreement = sum(
            1
            for s in (
                feats.momentum,
                feats.funding_signal,
                feats.derivatives_signal,
                feats.orderflow_signal,
                feats.onchain_signal,
                feats.news_signal,
            )
            if (s > 0 and score > 0) or (s < 0 and score < 0) or abs(s) < 1e-9
        )
        confidence = min(0.9, 0.35 + agreement * 0.1 + abs(score) * 0.3)
        risk_score = min(1.0, vol * 5 + (0.15 if abs(forecast_return) > 0.05 else 0.0))

        return RawForecast(
            forecast_price=forecast_price,
            forecast_return=forecast_return,
            confidence=confidence,
            volatility=vol,
            risk_score=risk_score,
            trend=trend,
            horizon=horizon,
            model_id=self.model_id,
            direction_prob=direction_prob,
            forecast_path=forecast_path,
            quantiles=quantiles,
            details={
                "momentum": feats.momentum,
                "funding_signal": feats.funding_signal,
                "derivatives_signal": feats.derivatives_signal,
                "orderflow_signal": feats.orderflow_signal,
                "onchain_signal": feats.onchain_signal,
                "news_signal": feats.news_signal,
                "composite_score": score,
            },
        )

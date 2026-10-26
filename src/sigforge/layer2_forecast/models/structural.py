from __future__ import annotations

import math
from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.features import build_forecast_features
from sigforge.layer2_forecast.schema import RawForecast


class StructuralForecastModel:
    """Multi-signal forecast from data layer snapshot (derivatives, flow, onchain, OHLCV)."""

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

        # Score/agreement only over AVAILABLE features; missing sources
        # must never masquerade as neutral 0 (which previously inflated the
        # agreement count and confidence).
        _SIGNAL_WEIGHTS = {
            "momentum": 0.30,
            "funding": 0.12,
            "derivatives": 0.18,
            "orderflow": 0.12,
            "onchain": 0.13,
            "news": 0.15,
        }
        available = feats.available
        available_signals = [n for n in _SIGNAL_WEIGHTS if n in available]
        if len(available_signals) < 2:
            return RawForecast(
                forecast_price=Decimal(str(feats.last_close)),
                forecast_return=0.0,
                confidence=0.35,
                volatility=feats.volatility,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={
                    "reason": "insufficient_available_features",
                    "available": sorted(available),
                },
            )

        avail_w = sum(_SIGNAL_WEIGHTS[n] for n in available_signals)

        def _sig(name: str) -> float:
            return getattr(
                feats, "momentum" if name == "momentum" else f"{name}_signal"
            )

        score = sum(
            _sig(n) * _SIGNAL_WEIGHTS[n]
            for n in available_signals
        ) / avail_w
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
            for n in available_signals
            for s in (_sig(n),)
            if abs(s) > 1e-9
            and ((s > 0 and score > 0) or (s < 0 and score < 0))
        )
        confidence = min(0.9, 0.35 + agreement * 0.1 + abs(score) * 0.3)
        # P1-A fail-closed: low feature coverage caps confidence so degraded
        # data cannot produce a strong directional OPEN signal.
        if len(available_signals) < 4:
            confidence = min(confidence, 0.5)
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

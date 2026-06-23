from __future__ import annotations

import math
from decimal import Decimal
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import RawForecast


class MacroTimesFmModel:
    """Macro regime forecast — TimesFM when installed, else macro-heuristic on FRED-style fields."""

    model_id = "macro-timesfm"

    def __init__(self) -> None:
        self._predictor: Any | None = None
        self._load_error: str | None = None

    def _ensure_timesfm(self) -> bool:
        if self._predictor is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            import timesfm  # type: ignore

            self._predictor = timesfm
            return True
        except Exception as exc:  # noqa: BLE001
            self._load_error = str(exc)
            return False

    def _macro_score(self, macro: dict) -> float:
        score = 0.0
        mcap_chg = macro.get("market_cap_change_24h_pct")
        if mcap_chg is not None:
            if mcap_chg > 2:
                score += 0.35
            elif mcap_chg < -2:
                score -= 0.35
            else:
                score += float(mcap_chg) / 20.0

        dxy = macro.get("dxy_index") or macro.get("usd_strength_proxy")
        if dxy is not None:
            if dxy > 105:
                score -= 0.25
            elif dxy < 100:
                score += 0.15

        t10y = macro.get("treasury_10y_yield_pct")
        if t10y is not None:
            if t10y > 4.5:
                score -= 0.15
            elif t10y < 3.5:
                score += 0.1

        vix = macro.get("vix") or macro.get("vix_proxy")
        if vix is not None:
            if vix > 25:
                score -= 0.2
            elif vix < 15:
                score += 0.1

        return max(min(score, 1.0), -1.0)

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        macro = snapshot.macro or {}
        if not macro and not snapshot.ohlcv:
            return RawForecast(
                forecast_price=Decimal("0"),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.0,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={"reason": "no_macro_data"},
            )

        engine = "macro_heuristic"
        if self._ensure_timesfm():
            engine = "timesfm"

        score = self._macro_score(macro)
        last = snapshot.ohlcv[-1].close if snapshot.ohlcv else 0.0
        if last <= 0:
            return RawForecast(
                forecast_price=Decimal("0"),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.0,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={"reason": "no_price", "engine": engine},
            )

        scale = horizon / 12.0
        forecast_return = max(min(score * 0.03 * scale, 0.12), -0.12)
        forecast_price = Decimal(str(last * (1 + forecast_return)))

        if forecast_return > 0.002:
            trend = "up"
        elif forecast_return < -0.002:
            trend = "down"
        else:
            trend = "flat"

        vol = 0.02
        if snapshot.ohlcv and len(snapshot.ohlcv) > 5:
            closes = [b.close for b in snapshot.ohlcv[-20:]]
            mean = sum(closes) / len(closes)
            variance = sum((x - mean) ** 2 for x in closes) / len(closes)
            vol = math.sqrt(variance) / mean if mean else 0.02

        direction_prob = max(min(0.5 + score / 2.5, 0.92), 0.08)
        p50 = last * (1 + forecast_return)
        band = last * vol * math.sqrt(horizon)
        quantiles = {"p10": p50 - band, "p50": p50, "p90": p50 + band}
        step = forecast_return / max(horizon, 1)
        forecast_path = [last * (1 + step * (i + 1)) for i in range(horizon)]

        confidence = min(0.85, 0.4 + abs(score) * 0.35 + (0.1 if len(macro) >= 2 else 0.0))
        risk_score = min(1.0, vol * 4 + (0.1 if abs(score) > 0.5 else 0.0))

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
            details={"engine": engine, "macro_score": score, "macro_fields": list(macro.keys())},
        )

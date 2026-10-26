from __future__ import annotations

from sigforge.layer2_forecast.evaluation import ForecastStore


class ForecastOutcomeService:
    def __init__(self, store: ForecastStore) -> None:
        self._store = store

    def evaluate_with_price(
        self,
        record_id: int,
        predicted_trend: str,
        forecast_return: float,
        price_at: float,
        price_after: float,
    ) -> bool:
        if price_at <= 0:
            return False
        actual_return = (price_after - price_at) / price_at
        if predicted_trend == "flat":
            correct = abs(actual_return) <= 0.001
        elif predicted_trend == "up":
            correct = actual_return > 0.001
        else:
            correct = actual_return < -0.001

        self._store.mark_outcome(
            record_id,
            price_after=price_after,
            direction_correct=correct,
            actual_return_pct=actual_return * 100,
            mae_pct=abs(actual_return - forecast_return) * 100,
        )
        return correct

    def evaluate_record(self, record, price_after: float) -> bool:
        return self.evaluate_with_price(
            record.id,
            record.trend,
            record.forecast_return,
            record.price_at_forecast,
            price_after,
        )


def maturity_ms(record, tf_ms: int) -> int | None:
    """When ``record``'s horizon ends: created_at + horizon bars of its timeframe."""
    if not record.created_at or not record.horizon:
        return None
    from datetime import datetime

    created = datetime.fromisoformat(record.created_at)
    return int(created.timestamp() * 1000) + int(record.horizon) * tf_ms


def close_at_maturity(bars, maturity: int, tf_ms: int) -> float | None:
    """Close of the last bar that closed at or before ``maturity`` (None if out of range).

    2026-10-26 (HG-FIX-1026E, D5): forecasts used to be scored against the
    price at the time the command ran, whatever their horizon.
    """
    closed = [b for b in bars if int(b.timestamp) + tf_ms <= maturity]
    if not closed or int(closed[-1].timestamp) + 2 * tf_ms <= maturity:
        return None  # the bar ending at maturity is not in the fetched window
    return float(closed[-1].close)


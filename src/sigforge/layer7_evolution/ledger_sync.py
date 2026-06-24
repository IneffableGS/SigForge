from __future__ import annotations

from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer7_evolution.ledger import EvaluationLedger


class LedgerSyncService:
    """Mirror ForecastStore outcomes into the unified EvaluationLedger."""

    def __init__(self, ledger: EvaluationLedger, store: ForecastStore) -> None:
        self._ledger = ledger
        self._store = store

    def sync_evaluated_forecasts(self, *, limit: int = 500) -> int:
        import sqlite3

        with sqlite3.connect(self._store._path) as conn:
            rows = conn.execute(
                """
                SELECT trace_id, symbol, trend, forecast_return, direction_prob,
                       direction_correct, actual_return_pct, mae_pct, outcome_checked
                FROM forecast_records
                WHERE outcome_checked = 1
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        synced = 0
        for row in rows:
            trace_id, symbol, trend, f_ret, prob, correct, actual, mae, checked = row
            if not trace_id:
                continue
            self._ledger.append(
                trace_id=str(trace_id),
                symbol=str(symbol),
                kind="forecast_outcome",
                payload={
                    "trend": trend,
                    "forecast_return": f_ret,
                    "direction_prob": prob,
                    "direction_correct": bool(correct),
                    "actual_return_pct": actual,
                    "mae_pct": mae,
                    "outcome_checked": bool(checked),
                    "source": "forecast_store",
                },
            )
            synced += 1
        return synced

    def record_outcome(
        self,
        *,
        trace_id: str,
        symbol: str,
        payload: dict,
        regime: str = "",
    ) -> int:
        return self._ledger.append(
            trace_id=trace_id,
            symbol=symbol,
            kind="forecast_outcome",
            regime=regime,
            payload={**payload, "source": "live_eval"},
        )

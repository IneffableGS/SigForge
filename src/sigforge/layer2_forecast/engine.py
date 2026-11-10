from __future__ import annotations

import time
from decimal import Decimal
from typing import TYPE_CHECKING, Iterable

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.base import ForecastModel
from sigforge.layer2_forecast.schema import Forecast, RawForecast

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus
    from sigforge.core.observability.metrics import Metrics


class ForecastEngine:
    def __init__(self, bus: EventBus | None = None, metrics: Metrics | None = None) -> None:
        self._models: dict[str, ForecastModel] = {}
        self._bus = bus
        self._metrics = metrics
        self._drop_fallback_duplicates = True
        self._min_models = 1
        self._model_weights: dict[str, float] = {}
        self._research_only: frozenset[str] = frozenset()
        # None: no gating (every model with a probability contributes, legacy).
        self._direction_qualified: frozenset[str] | None = None

    def set_direction_qualified_models(self, models: Iterable[str] | None) -> None:
        """Only these models feed the fused direction probability (OI-11 step 2)."""
        self._direction_qualified = None if models is None else frozenset(models)

    def set_model_weights(self, weights: dict[str, float]) -> None:
        self._model_weights = dict(weights)

    def configure_ensemble(
        self,
        *,
        drop_fallback_duplicates: bool = True,
        min_models: int = 1,
        research_only_models: Iterable[str] = (),
    ) -> None:
        self._drop_fallback_duplicates = drop_fallback_duplicates
        self._min_models = max(1, min_models)
        self._research_only = frozenset(research_only_models)

    def register(self, model: ForecastModel) -> None:
        self._models[model.model_id] = model

    def describe(self) -> dict[str, object]:
        """Read-only view of the ensemble: registered ids, roles and weights (nothing is changed)."""
        return {
            "registered": sorted(self._models),
            "research_only": sorted(self._research_only),
            # None: no direction gating (every model with a probability contributes).
            "direction_qualified": None if self._direction_qualified is None else sorted(self._direction_qualified),
            "weights": dict(self._model_weights),
            "min_models": self._min_models,
        }

    async def forecast(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        horizon: int = 12,
        models: list[str] | None = None,
        *,
        trace_id: str | None = None,
        publish: bool = True,
    ) -> Forecast:
        from sigforge.core.observability.analysis_trace.context import get_recorder
        from sigforge.core.observability.analysis_trace.models import SpanKind

        rec = get_recorder()
        span_id = rec.start_span(SpanKind.LAYER, "l2")
        status = "ok"
        try:
            started = time.perf_counter()
            selected = models or list(self._models.keys())
            if not selected:
                raise ValueError("No forecast models registered")

            raws: list[RawForecast] = []
            model_health: dict[str, str] = {}
            for model_id in selected:
                model = self._models.get(model_id)
                if model is None:
                    continue
                raw = await model.predict(snapshot, horizon)
                if raw.details.get("fallback"):
                    model_health[model_id] = "fallback"
                elif raw.details.get("reason") == "no_artifact":
                    model_health[model_id] = "missing_artifact"
                else:
                    model_health[model_id] = "ok"
                raws.append(raw)

            raws = self._filter_raws(raws)
            if len(raws) < self._min_models:
                raise ValueError("Insufficient forecast models after filtering")

            merged = self._ensemble(raws, symbol, model_health)
            if span_id:
                self._record_ensemble_calc(rec, span_id, raws, merged)

            trace = trace_id or new_trace_id()
            elapsed_ms = (time.perf_counter() - started) * 1000

            if self._metrics is not None:
                self._metrics.observe("forecast_latency_ms", elapsed_ms, {"symbol": symbol.replace("/", "_")})
                for mid, health in model_health.items():
                    self._metrics.inc("forecast_model_runs", {"model": mid, "status": health})
                if any(s == "fallback" for s in model_health.values()):
                    self._metrics.inc("forecast_fallback_total", {"symbol": symbol.replace("/", "_")})

            if publish and self._bus is not None:
                await self._bus.publish(
                    Event(
                        event_type=EventType.FORECAST,
                        trace_id=trace,
                        source="layer2_forecast.engine",
                        payload=merged.model_dump(mode="json"),
                    )
                )

            return merged
        except Exception:
            status = "error"
            raise
        finally:
            if span_id:
                try:
                    rec.end_span(span_id, status=status)
                except Exception:
                    pass

    def _record_ensemble_calc(self, rec, parent_span_id: str, raws: list[RawForecast], merged: Forecast) -> None:
        from sigforge.core.observability.analysis_trace.models import SpanKind

        calc_id = rec.start_span(SpanKind.CALC, "ensemble", parent_span_id=parent_span_id)
        if not calc_id:
            return
        steps: list[dict] = []
        for raw in raws:
            weight = self._weight_for(raw)
            steps.append(
                {
                    "op": "model_weight",
                    "model_id": raw.model_id,
                    "weight": weight,
                    "forecast_return": raw.forecast_return,
                }
            )
        steps.append({"op": "merged_return", "value": merged.forecast_return})
        try:
            rec.record_calc_steps(calc_id, steps)
            rec.end_span(calc_id, status="ok")
        except Exception:
            try:
                rec.end_span(calc_id, status="error")
            except Exception:
                pass

    def _filter_raws(self, raws: list[RawForecast]) -> list[RawForecast]:
        if not self._drop_fallback_duplicates:
            return raws
        filtered = [
            r
            for r in raws
            if not r.details.get("fallback") and r.details.get("reason") != "no_artifact"
        ]
        return filtered or raws

    def _ensemble(
        self,
        raws: list[RawForecast],
        symbol: str,
        model_health: dict[str, str],
    ) -> Forecast:
        # Research-only models are reported in model_ensemble but never fused
        # (weight 0); without any decision-eligible model the forecast fails closed.
        reported = {r.model_id: r.model_dump(mode="json") for r in raws}
        raws = [r for r in raws if r.model_id not in self._research_only]
        if not raws:
            raise ValueError("No decision-eligible forecast model (research-only models carry weight 0)")
        if len(raws) == 1:
            raw = raws[0]
            return Forecast(
                symbol=symbol,
                forecast_price=raw.forecast_price,
                forecast_return=raw.forecast_return,
                confidence=raw.confidence,
                volatility=raw.volatility,
                risk_score=raw.risk_score,
                trend=raw.trend,
                horizon=raw.horizon,
                model_ensemble=reported,
                forecast_path=raw.forecast_path,
                direction_prob=raw.direction_prob,
                quantiles=raw.quantiles,
                model_health=model_health,
            )

        weights = [self._weight_for(raw) for raw in raws]
        total_w = sum(weights)
        forecast_return = sum(r.forecast_return * w for r, w in zip(raws, weights)) / total_w
        confidence = sum(r.confidence * w for r, w in zip(raws, weights)) / total_w
        volatility = sum(r.volatility * w for r, w in zip(raws, weights)) / total_w
        risk_score = sum(r.risk_score * w for r, w in zip(raws, weights)) / total_w
        price_sum = sum(float(r.forecast_price) * w for r, w in zip(raws, weights))
        forecast_price = Decimal(str(price_sum / total_w))

        trend_votes = {"up": 0.0, "down": 0.0, "flat": 0.0}
        for raw, w in zip(raws, weights):
            trend_votes[raw.trend] += w
        trend = max(trend_votes, key=trend_votes.get)

        # AC-03: fail-closed - missing direction_prob never silently fills 0.5.
        # Only models carrying a real probability contribute (by their weight).
        # OI-11 step 2: when gating is configured, a model without qualified
        # direction skill does not contribute; with none left, abstain.
        qualified = self._direction_qualified
        present = [
            (r.direction_prob, w)
            for r, w in zip(raws, weights)
            if r.direction_prob is not None and (qualified is None or r.model_id in qualified)
        ]
        direction_prob_status = None
        if not present:
            direction_prob = None
            if qualified is not None:
                direction_prob_status = "abstain: no model with qualified direction skill"
        else:
            present_w = sum(w for _, w in present)
            direction_prob = sum(p * w for p, w in present) / present_w
            if qualified is not None:
                direction_prob_status = "qualified: " + ",".join(sorted(
                    r.model_id for r in raws if r.direction_prob is not None and r.model_id in qualified))

        path_len = max((len(r.forecast_path) for r in raws), default=0)
        forecast_path: list[float] = []
        if path_len:
            for i in range(path_len):
                vals = [r.forecast_path[i] for r in raws if len(r.forecast_path) > i]
                if vals:
                    forecast_path.append(sum(vals) / len(vals))

        quantiles: dict[str, float] = {}
        for key in ("p10", "p50", "p90"):
            vals = [r.quantiles[key] for r in raws if key in r.quantiles]
            if vals:
                quantiles[key] = sum(vals) / len(vals)

        return Forecast(
            symbol=symbol,
            forecast_price=forecast_price,
            forecast_return=forecast_return,
            confidence=confidence,
            volatility=volatility,
            risk_score=risk_score,
            trend=trend,
            horizon=raws[0].horizon,
            model_ensemble=reported,
            forecast_path=forecast_path,
            direction_prob=direction_prob,
            direction_prob_status=direction_prob_status,
            quantiles=quantiles,
            model_health=model_health,
        )

    def _weight_for(self, raw: RawForecast) -> float:
        if raw.model_id in self._research_only:
            return 0.0
        base = max(raw.confidence, 0.01)
        perf = self._model_weights.get(raw.model_id)
        if perf is None:
            return base
        return base * perf

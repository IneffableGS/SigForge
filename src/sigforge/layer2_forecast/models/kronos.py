from __future__ import annotations

import asyncio
import math
import threading
from decimal import Decimal
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.training.kronos_runtime import prepare_kronos_import
from sigforge.layer2_forecast.schema import RawForecast

# Loading (disk + HuggingFace) and torch sampling run in worker threads, one
# at a time: the predictor is shared and lazily built.
_INFERENCE_LOCK = threading.Lock()


class KronosForecastModel:
    """Wraps NeoQuasar/Kronos-small on CPU when torch + model code are available."""

    model_id = "kronos-small"

    def __init__(
        self,
        *,
        model_name: str = "NeoQuasar/Kronos-small",
        tokenizer_name: str = "NeoQuasar/Kronos-Tokenizer-base",
        device: str = "cpu",
        max_context: int = 512,
        fallback: HeuristicForecastModel | None = None,
        repo_path: str = "",
        data_dir: str | None = None,
        auto_clone: bool = True,
    ) -> None:
        self._model_name = model_name
        self._tokenizer_name = tokenizer_name
        self._device = device
        self._max_context = max_context
        self._fallback = fallback or HeuristicForecastModel()
        self._repo_path = repo_path
        self._data_dir = data_dir
        self._auto_clone = auto_clone
        self._predictor: Any | None = None
        self._load_error: str | None = None
        self._resolved_repo: str | None = None

    def _ensure_predictor(self) -> bool:
        if self._predictor is not None:
            return True
        if self._load_error is not None:
            return False

        ok, repo, err = prepare_kronos_import(
            env_path=self._repo_path,
            data_dir=self._data_dir,
            auto_clone=self._auto_clone,
        )
        if not ok:
            self._load_error = err
            return False
        self._resolved_repo = repo

        try:
            from model import Kronos, KronosPredictor, KronosTokenizer  # type: ignore

            tokenizer = KronosTokenizer.from_pretrained(self._tokenizer_name)
            model = Kronos.from_pretrained(self._model_name)
            self._predictor = KronosPredictor(
                model,
                tokenizer,
                device=self._device,
                max_context=self._max_context,
            )
            return True
        except Exception as exc:  # noqa: BLE001 — capture optional dependency failures
            self._load_error = str(exc)
            return False

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        # Blocking work stays off the event loop (concurrent analyses share it).
        if not await asyncio.to_thread(_locked, self._ensure_predictor):
            raw = await self._fallback.predict(snapshot, horizon)
            return raw.model_copy(
                update={
                    "model_id": self.model_id,
                    "details": {
                        **raw.details,
                        "fallback": True,
                        "load_error": self._load_error,
                        "kronos_repo": self._resolved_repo,
                    },
                }
            )

        if len(snapshot.ohlcv) < 10:
            raw = await self._fallback.predict(snapshot, horizon)
            return raw.model_copy(
                update={
                    "model_id": self.model_id,
                    "details": {**raw.details, "fallback": True, "reason": "short_ohlcv"},
                }
            )
        return await asyncio.to_thread(_locked, self._infer, snapshot, horizon)

    def _infer(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        import pandas as pd

        lookback = min(len(snapshot.ohlcv), self._max_context)
        bars = snapshot.ohlcv[-lookback:]
        df = pd.DataFrame(
            {
                "open": [b.open for b in bars],
                "high": [b.high for b in bars],
                "low": [b.low for b in bars],
                "close": [b.close for b in bars],
                "volume": [b.volume for b in bars],
                "amount": [b.close * b.volume for b in bars],
            }
        )
        x_timestamp = pd.Series(pd.to_datetime([b.timestamp for b in bars], unit="ms", utc=True))
        freq = pd.infer_freq(x_timestamp) or "1h"
        y_timestamp = pd.Series(
            pd.date_range(x_timestamp.iloc[-1], periods=horizon + 1, freq=freq)[1:]
        )
        x_df = df[["open", "high", "low", "close", "volume", "amount"]]

        pred_df = self._predictor.predict(
            df=x_df,
            x_timestamp=x_timestamp,
            y_timestamp=y_timestamp,
            pred_len=horizon,
            T=1.0,
            top_p=0.9,
            sample_count=1,
        )
        last_close = bars[-1].close
        forecast_close = float(pred_df["close"].iloc[-1])
        forecast_return = (forecast_close - last_close) / last_close if last_close else 0.0
        returns = df["close"].pct_change().dropna()
        volatility = float(returns.std()) if len(returns) else 0.0

        if forecast_return > 0.005:
            trend = "up"
        elif forecast_return < -0.005:
            trend = "down"
        else:
            trend = "flat"

        direction_prob = max(min(0.5 + forecast_return * 8, 0.95), 0.05)
        step = forecast_return / max(horizon, 1)
        forecast_path = [last_close * (1 + step * (i + 1)) for i in range(horizon)]
        band = last_close * volatility * math.sqrt(horizon) if volatility else last_close * 0.01
        p50 = last_close * (1 + forecast_return)
        quantiles = {"p10": p50 - band, "p50": p50, "p90": p50 + band}

        return RawForecast(
            forecast_price=Decimal(str(forecast_close)),
            forecast_return=forecast_return,
            confidence=0.7,
            volatility=volatility,
            risk_score=min(1.0, volatility * 5),
            trend=trend,
            horizon=horizon,
            model_id=self.model_id,
            direction_prob=direction_prob,
            forecast_path=forecast_path,
            quantiles=quantiles,
            details={
                "lookback": lookback,
                "engine": "kronos",
                "kronos_repo": self._resolved_repo,
            },
        )


def _locked(fn, *args):
    with _INFERENCE_LOCK:
        return fn(*args)

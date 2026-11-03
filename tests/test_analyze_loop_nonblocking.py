"""Blocking work on the analyze path must not stall the event loop.

Regression: with several symbols analysed concurrently (analyze-all), a
synchronous HTTP call (social sources) or synchronous model loading /
inference (Kronos, ml-direction) inside a coroutine froze the loop, so other
symbols' data layer fetches hit their wait_for and reported spurious
"timeout after 22s" fallback misses.
"""

from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace

import pandas as pd

import sigforge.layer1_data.news_feed_check as feed_check
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery, MarketSnapshot, OHLCVBar
from sigforge.layer1_data.sources.social import CryptoPanicSource, FearGreedSource
from sigforge.layer2_forecast.models.kronos import KronosForecastModel
from sigforge.layer2_forecast.models.ml_direction import MLDirectionForecastModel

BLOCK = 0.4


def _loop_kept_running(coro_factory) -> tuple[object, int]:
    """Run the coroutine next to a 20ms ticker; return (result, ticks while it ran)."""
    ticks: list[float] = []
    done = asyncio.Event()

    async def ticker():
        while not done.is_set():
            ticks.append(time.perf_counter())
            await asyncio.sleep(0.02)

    async def run():
        task = asyncio.create_task(ticker())
        try:
            return await coro_factory()
        finally:
            done.set()
            await task

    result = asyncio.run(run())
    return result, len(ticks)


class _SlowSession:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def get(self, *args, **kwargs):
        time.sleep(BLOCK)  # blocking, like requests
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: self._payload)


def _query() -> DataQuery:
    return DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL)


def test_fear_greed_fetch_does_not_block_loop():
    source = FearGreedSource(session=_SlowSession({"data": [{"value": "63"}]}))
    result, ticks = _loop_kept_running(lambda: source.fetch(_query()))
    assert result == {"fear_greed_index": 63, "event_risk": False}
    assert ticks >= 10


def test_cryptopanic_fetch_does_not_block_loop():
    source = CryptoPanicSource(session=_SlowSession({"results": []}), api_key="k")
    result, ticks = _loop_kept_running(lambda: source.fetch(_query()))
    assert result["status"] == "ok"
    assert ticks >= 10


def _snapshot(n: int = 40) -> MarketSnapshot:
    bars = [
        OHLCVBar(timestamp=1_700_000_000_000 + i * 3_600_000, open=100.0, high=101.0, low=99.0, close=100.0 + i * 0.1, volume=10.0)
        for i in range(n)
    ]
    return MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars)


def test_ml_direction_artifact_work_runs_off_loop(tmp_path, monkeypatch):
    model = MLDirectionForecastModel(artifact_dir=tmp_path)

    def slow_resolve(symbol, horizon):
        time.sleep(BLOCK)  # artifact load + admission hashing are blocking
        return None

    monkeypatch.setattr(model, "_resolve_artifact", slow_resolve)
    raw, ticks = _loop_kept_running(lambda: model.predict(_snapshot(), 12))
    assert raw.details["reason"] == "no_artifact"
    assert ticks >= 10


def test_ml_direction_predicts_do_not_interleave(tmp_path, monkeypatch):
    model = MLDirectionForecastModel(artifact_dir=tmp_path)
    events: list[str] = []
    active = threading.Lock()

    def slow_resolve(symbol, horizon):
        assert active.acquire(blocking=False), "two predicts overlapped"
        events.append(f"in:{horizon}")
        time.sleep(0.1)
        events.append(f"out:{horizon}")
        active.release()
        return None

    monkeypatch.setattr(model, "_resolve_artifact", slow_resolve)

    async def both():
        return await asyncio.gather(model.predict(_snapshot(), 6), model.predict(_snapshot(), 12))

    asyncio.run(both())
    assert len(events) == 4
    assert events[0].split(":")[1] == events[1].split(":")[1]


def test_kronos_load_runs_off_loop(monkeypatch):
    model = KronosForecastModel(auto_clone=False)

    def slow_load():
        time.sleep(BLOCK)  # from_pretrained: disk + HuggingFace HEAD requests
        model._load_error = "unavailable"
        return False

    monkeypatch.setattr(model, "_ensure_predictor", slow_load)
    raw, ticks = _loop_kept_running(lambda: model.predict(_snapshot(), 6))
    assert raw.details["fallback"] is True
    assert ticks >= 10


def test_kronos_inference_runs_off_loop():
    model = KronosForecastModel(auto_clone=False)

    class SlowPredictor:
        def predict(self, *, df, x_timestamp, y_timestamp, pred_len, **kwargs):
            time.sleep(BLOCK)  # torch sampling is CPU-bound
            return pd.DataFrame({"close": [float(df["close"].iloc[-1]) * 1.01] * pred_len})

    model._predictor = SlowPredictor()
    raw, ticks = _loop_kept_running(lambda: model.predict(_snapshot(), 6))
    assert raw.details["engine"] == "kronos"
    assert raw.trend == "up"
    assert ticks >= 10


def test_rss_feed_fetch_uses_shared_ssl_context(monkeypatch):
    captured: dict = {}

    def fake_get(url, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(raise_for_status=lambda: None, content=b"<rss></rss>", status_code=200)

    monkeypatch.setattr("httpx.get", fake_get)
    feed_check.fetch_parsed_feed("https://example.test/rss")
    assert captured["verify"] is shared_ssl_context()


def test_report_build_with_llm_narrative_runs_off_loop(monkeypatch):
    # Regression (2026-10-25): the CIO narrative is a synchronous LLM call made while
    # building the report; inside analyze it held the loop for ~25 s per run.
    import sigforge.layer4_decision.reports.builder as builder

    def slow_narrative(*args, **kwargs):
        time.sleep(BLOCK)
        return "narrative"

    monkeypatch.setattr(builder, "build_cio_narrative", slow_narrative)
    state = {"snapshot": _snapshot(), "analyst_reports": []}
    report, ticks = _loop_kept_running(lambda: builder.build_report_async(trace_id="t", state=state))
    assert report.trace_id == "t"
    assert ticks >= 10


def test_cio_narrative_llm_client_is_bounded(monkeypatch):
    import sigforge.layer4_decision.reports.narrative as narrative

    seen = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            seen.update(kwargs)
            raise TimeoutError("simulated")

    def fake_http_client(**kwargs):
        return SimpleNamespace(**kwargs)

    monkeypatch.setitem(__import__("sys").modules, "openai",
                        SimpleNamespace(OpenAI=FakeOpenAI, DefaultHttpxClient=fake_http_client))
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    text = narrative.build_cio_narrative(None, None, None, _snapshot())
    assert seen["timeout"] == narrative.NARRATIVE_TIMEOUT_S and seen["max_retries"] == 0
    # OI-14: the client reuses the process-wide SSL context instead of loading the CA bundle again
    from sigforge.layer1_data.http_client import shared_ssl_context

    assert seen["http_client"].verify is shared_ssl_context()
    assert text  # falls back to the template narrative

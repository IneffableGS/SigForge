"""Tests for Plan A remaining: LLM news, walk-forward."""

import pytest

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.news_features import extract_news_event_features
from sigforge.layer2_forecast.news_llm import NewsLLMScorer
from sigforge.layer2_forecast.walkforward import ForecastWalkForward


def _bars(n: int, start: float = 100.0, step: float = 1.0):
    out = []
    price = start
    for i in range(n):
        out.append(
            OHLCVBar(
                timestamp=i * 3_600_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10.0,
            )
        )
        price += step
    return out


def test_news_features_blend_llm_metadata():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        news=[NewsItem(title="neutral market update", source="test")],
    )
    snap.metadata["llm_news_signal"] = -0.8
    feats = extract_news_event_features(snap)
    assert feats.news_signal < -0.3
    assert feats.engine == "keyword+llm"


@pytest.mark.asyncio
async def test_news_llm_scorer_without_api_returns_none(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    scorer = NewsLLMScorer(api_key="")
    snap = MarketSnapshot(symbol="BTC/USDT", news=[NewsItem(title="ETF rally", source="t")])
    assert await scorer.score(snap) is None


@pytest.mark.asyncio
async def test_walkforward_uptrend_has_evaluations():
    bars = _bars(80, step=0.5)
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    wf = ForecastWalkForward(engine)
    result = await wf.run("BTC/USDT", bars, horizon=6, min_bars=30, step=10, models=["heuristic"])
    assert result.evaluated >= 3
    assert result.direction_accuracy is not None
    assert 0.0 <= result.direction_accuracy <= 1.0
    assert "heuristic" in result.per_model
    assert "momentum" in result.baselines
    assert "buy_hold" in result.baselines

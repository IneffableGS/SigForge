"""Historical replays must not read RAG memory: the store has no as-of filter, so
documents written after the replayed bar would leak into the decision."""

from types import SimpleNamespace

import pytest

from sigforge.application.full_replay_backtest import FullReplayBacktestService
from sigforge.application.pnl_backtest import PnlBacktestService
from tests.test_pnl_backtest_metrics import _AlternatingDecision, _bars, _StubForecast


class _RecordingResearch:
    def __init__(self) -> None:
        self.use_rag: list[bool] = []

    async def research(self, symbol, snapshot, *, publish=True, use_rag=True, **_):
        self.use_rag.append(use_rag)
        return SimpleNamespace(sentiment_score=0.0)


@pytest.mark.asyncio
async def test_pnl_full_pipeline_replay_disables_rag():
    research = _RecordingResearch()
    svc = PnlBacktestService(_StubForecast(), _AlternatingDecision())
    await svc.run(
        "BTC/USDT", _bars(80), horizon=6, min_bars=30, step=10,
        full_pipeline=True, research_engine=research,
    )
    assert research.use_rag and not any(research.use_rag)


@pytest.mark.asyncio
async def test_full_replay_disables_rag():
    research = _RecordingResearch()
    svc = FullReplayBacktestService(_StubForecast(), _AlternatingDecision(), research)
    await svc.run("BTC/USDT", _bars(80), horizon=6, min_bars=30, step=10)
    assert research.use_rag and not any(research.use_rag)

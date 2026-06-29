import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer1_data.quality import FieldStatus, assess_data_quality
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.application.backtest_service import BacktestService
from sigforge.layer4_decision.reports.builder import ReportBuilder
from sigforge.layer4_decision.reports.renderer import ReportRenderer
from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion
from sigforge.persistence.signal_store import SignalStore
from sigforge.layer7_evolution.leaderboard import AgentLeaderboard
from sigforge.layer7_evolution.signal_outcome import SignalOutcomeService


@pytest.fixture
def snapshot():
    bars = [
        OHLCVBar(timestamp=i, open=100 + i, high=101 + i, low=99 + i, close=100 + i, volume=10.0)
        for i in range(40)
    ]
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=bars,
        funding_rate=0.0002,
        fear_greed_index=45,
        metadata={
            "sources": {
                "ohlcv": {"source": "static_ohlcv"},
                "funding": {"source": "static"},
                "social": {"source": "fgi"},
            }
        },
    )


def test_data_quality_assessment(snapshot):
    q = assess_data_quality(snapshot)
    assert 0 <= q.score <= 100
    assert q.blocks["ohlcv"].status == FieldStatus.AVAILABLE


@pytest.mark.asyncio
async def test_fallback_data_source():
    primary = StaticOHLCVSource([])
    secondary = StaticOHLCVSource(
        [{"timestamp": 1, "open": 1, "high": 2, "low": 1, "close": 1.5, "volume": 1}]
    )
    fb = FallbackDataSource(
        [primary, secondary],
        source_id="test_fb",
        data_kind=DataKind.OHLCV,
    )
    data = await fb.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV))
    assert len(data) == 1
    assert fb.last_source_id == secondary.source_id


@pytest.mark.asyncio
async def test_fallback_skips_slow_source_on_timeout():
    import asyncio

    class SlowSource:
        source_id = "slow"
        data_kind = DataKind.OPEN_INTEREST

        async def fetch(self, query):
            await asyncio.sleep(5)
            return {"open_interest": 1.0}

    class FastSource:
        source_id = "fast"
        data_kind = DataKind.OPEN_INTEREST

        async def fetch(self, query):
            return {"open_interest": 2.0}

    fb = FallbackDataSource(
        [SlowSource(), FastSource()],
        source_id="test_oi_fb",
        data_kind=DataKind.OPEN_INTEREST,
        source_timeout_sec=0.05,
    )
    data = await fb.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.OPEN_INTEREST))
    assert data["open_interest"] == 2.0
    assert fb.last_source_id == "fast"
    assert any(e["source"] == "slow" for e in fb.last_errors)


def test_report_builder_and_renderer(snapshot):
    state = {
        "snapshot": snapshot,
        "forecast": None,
        "research": None,
        "debate": DebateConclusion(bias="long", confidence=0.6, summary="偏多"),
        "decision": None,
        "analyst_reports": [
            AnalystReport(agent_id="technical", bias="long", confidence=0.7, thesis="上升趋势"),
        ],
        "regime": "trending",
    }
    report = ReportBuilder.build(trace_id="t-1", state=state)
    md = ReportRenderer.render_markdown(report)
    assert "核心结论" in md
    assert "数据视角" in md
    assert report.committee.agreement > 0


def test_signal_store_and_outcome(tmp_path):
    store = SignalStore(tmp_path / "sig.db")
    sid = store.record(
        trace_id="tr1",
        symbol="BTC/USDT",
        regime="trending",
        bias="bullish",
        confidence=0.7,
        price_at_signal=100.0,
        agent_votes={"technical": {"bias": "long", "confidence": 0.8}},
    )
    svc = SignalOutcomeService(store)
    ok = svc.evaluate_with_price(sid, "bullish", 100.0, 102.0, store.get_agent_votes(sid))
    assert ok is True
    summary = store.accuracy_summary()
    assert summary["total_evaluated"] == 1


def test_agent_leaderboard(tmp_path):
    store = SignalStore(tmp_path / "sig.db")
    sid = store.record(
        trace_id="tr2",
        symbol="BTC/USDT",
        regime="ranging",
        bias="bullish",
        confidence=0.6,
        price_at_signal=100.0,
        agent_votes={"technical": {"bias": "long", "confidence": 0.8}},
    )
    SignalOutcomeService(store).evaluate_with_price(
        sid, "bullish", 100.0, 101.0, store.get_agent_votes(sid)
    )
    entries = AgentLeaderboard(store.db_path).compute()
    assert any(e.agent_id == "technical" for e in entries)


def test_backtest_service(snapshot):
    r = BacktestService().run(snapshot.ohlcv, symbol="BTC/USDT", min_bars=20, forward_bars=3)
    assert r.bars == len(snapshot.ohlcv)

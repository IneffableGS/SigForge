import pytest

from decimal import Decimal

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.application.trade_service import TradeService
from sigforge.core.config.settings import (
    ExecutionSettings,
    ForecastSettings,
    PredictionSettings,
    SigForgeSettings,
)
from sigforge.core.events.catalog import EventType


@pytest.mark.asyncio
async def test_analyze_service_l1_l4_only(tmp_path):
    app = build_paper_app(
        data_dir=tmp_path / "data",
        with_execution=False,
        static_data=True,
    )
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert result.trace_id
    assert result.forecast.symbol == "BTC/USDT"
    assert result.research.symbol == "BTC/USDT"
    assert result.event_count >= 8
    assert result.report is not None
    assert result.report.core_conclusion.one_liner
    replayed = await app.bus.replay(result.trace_id)
    types = {e.event_type for e in replayed}
    assert EventType.MARKET_DATA in types
    assert EventType.FORECAST in types
    assert EventType.RESEARCH in types


@pytest.mark.asyncio
async def test_analyze_respects_timeframe_param(tmp_path):
    app = build_paper_app(data_dir=tmp_path / "data", with_execution=False, static_data=True)
    service = AnalyzeService(app)
    result = await service.analyze("BTC/USDT", timeframe="15m")
    assert result.snapshot.timeframe == "15m"
    assert result.report is not None
    assert result.report.timeframe == "15m"


@pytest.mark.asyncio
async def test_trade_service_l1_l5_blocks_without_certified_candidate(tmp_path):
    bars = []
    price = 100.0
    for i in range(60):
        price += 1.2
        bars.append(
            {
                "timestamp": 1_700_000_000_000 + i * 3_600_000,
                "open": price - 0.5,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price,
                "volume": 50.0,
            }
        )
    app = build_paper_app(
        data_dir=tmp_path / "data",
        ohlcv_bars=bars,
        balance_usdt=Decimal("5000"),
        prices={"BTC/USDT": Decimal(str(bars[-1]["close"]))},
        with_execution=True,
        static_data=True,
        settings=SigForgeSettings(
            execution=ExecutionSettings(
                mode_runtime_v0=True,
                risk_guard_v0=True,
                    ),
            # Isolate the data-to-execution layers chain from locally trained ml-direction artifacts
            # (data/models/*.joblib): on strong synthetic uptrend the pretrained
            # model can vote "down", making this assertion non-deterministic.
            forecast=ForecastSettings(prediction=PredictionSettings(enabled=False)),
        ),
    )
    result = await TradeService(app).trade(
        "BTC/USDT",
        auto_confirm=True,
    )

    # P3 (ARCH-RESET Option A): the trade mainline publishes NO intent event
    # without a certified candidate (candidate_lifecycle contract:
    # NO-CANDIDATE -> NO-INTENT -> NO-ORDER -> NO-POSITION). The advisory decision layer
    # intent stays in-memory and is never published to the execution bus.
    assert result.intent is not None
    assert result.proposal is None
    assert result.order is None
    assert "NO_CERTIFIED_CANDIDATE" in (result.message or "")
    positions = app.repository.list_open_positions()
    assert len(positions) == 0

    replayed = await app.bus.replay(result.trace_id)
    assert EventType.TRADE_INTENT not in {e.event_type for e in replayed}
    # No execution-spine activity may occur either (no proposal, no order,
    # no position above) — the spine stays untouched without a candidate.

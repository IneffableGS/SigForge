"""/api/decision/pipeline/* bridge: master contract on the real AnalyzeService.

Offline: static market data only; analyze-all stubs AnalyzeService.analyze and
the universe listing.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_pipeline
from sigforge.api.app import create_app
from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.application.production_simulation.evidence import snapshot_production_state
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.core.events.catalog import EventType
from sigforge.layer0_universe.schema import UniverseListResult
from sigforge.layer0_universe.service import UniverseService
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.schema import AnalystReport, RiskAssessment, TradeDecision

API_KEY = "k"
MASTER_ANALYSIS_FIELDS = {
    "symbol",
    "timestampUtc",
    "timeframe",
    "regime",
    "regimeExplanation",
    "indicators",
    "seats",
    "consensusScore",
    "consensusDirection",
    "confidence",
    "grossEdgeBps",
    "grossEdgePct",
    "estimatedProfitUsdt",
    "executionIntent",
}
MASTER_INDICATOR_FIELDS = {
    "currentPrice",
    "ema9",
    "ema21",
    "ema50",
    "rsi14",
    "macd",
    "atr14",
    "atrPercent",
    "bollingerBands",
    "volumeRatio20",
    "annualizedVolatilityPct",
    "volatilityPercentile",
}
MASTER_SEAT_FIELDS = {
    "id",
    "name",
    "category",
    "score",
    "confidence",
    "weight",
    "direction",
    "rationale",
    "signals",
}
MASTER_INTENT_FIELDS = {
    "intentId",
    "symbol",
    "side",
    "recommendedLeverage",
    "quantity",
    "quantityStr",
    "limitPrice",
    "limitPriceStr",
    "stopLossPrice",
    "stopLossPriceStr",
    "takeProfitPrice",
    "takeProfitPriceStr",
    "notionalUsdt",
    "stepSize",
    "tickSize",
    "minNotionalPassed",
    "reason",
}
DIRECTIONS = {"BUY", "HOLD", "SELL"}


# --------------------------------------------------------------------- helpers


def _bars(n: int = 80) -> list[OHLCVBar]:
    out = []
    for i in range(n):
        close = 100.0 + 5 * math.sin(i / 6.0) + i * 0.2
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=close - 0.3,
                high=close + 1.0,
                low=close - 1.0,
                close=close,
                volume=50.0 + (i % 7),
            )
        )
    return out


def _intent(symbol: str, *, edge_bps: float | None) -> TradeIntent:
    return TradeIntent(
        intent_id=f"sig-{symbol}",
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="limit", price=Decimal("115"), size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=5),
        agent_votes={},
        dissent=[],
        thesis_summary="stub",
        decision_provenance=(
            DecisionProvenance(decision_id="d-1", expected_edge_bps=edge_bps)
            if edge_bps is not None
            else None
        ),
    )


def _stub_result(symbol: str, *, action: str = "open_long", edge_bps: float | None = None):
    bias = {"open_long": "long", "open_short": "short"}.get(action, "neutral")
    decision = TradeDecision(
        symbol=symbol,
        action=action,
        confidence=0.6,
        position_size=0.05 if action != "hold" else 0.0,
        stop_loss_pct=0.02,
        take_profit_pct=0.06,
        rationale=(
            "PM: stub; weighted=0.300" if action != "hold" else "加权分数未达阈值 (score=0.040)"
        ),
    )
    reports = [
        AnalystReport(agent_id="trend_follower", bias=bias, confidence=0.8, thesis="trend"),
        AnalystReport(agent_id="funding_carry", bias="neutral", confidence=0.4, thesis="carry"),
    ]
    return SimpleNamespace(
        trace_id=f"trace-{symbol}",
        symbol=symbol,
        snapshot=MarketSnapshot(symbol=symbol, timeframe="1h", ohlcv=_bars()),
        forecast=Forecast(
            symbol=symbol,
            forecast_price=Decimal("116"),
            forecast_return=0.01,
            confidence=0.6,
            volatility=0.02,
            risk_score=0.2,
            trend="up" if bias == "long" else "flat",
            horizon=12,
            direction_prob=0.6,
        ),
        decision=decision,
        intent=_intent(symbol, edge_bps=edge_bps) if action == "open_long" else None,
        regime="ranging",
        state={
            "analyst_reports": reports,
            "risk": RiskAssessment(risk_score=0.2, approved=True, notes=["ok"]),
        },
    )


@pytest.fixture(scope="module")
def real_client(tmp_path_factory):
    """Handler-less paper app (what ``sf serve`` builds): the legacy direct
    publication path is the one that must stay silent."""

    data_dir = tmp_path_factory.mktemp("pipeline") / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    assert sf.intent_handler is None
    published: list[str] = []
    original = sf.bus.publish

    async def spy(event):
        published.append(str(getattr(event, "event_type", "")))
        await original(event)

    sf.bus.publish = spy
    client = TestClient(create_app(sf, api_key=API_KEY), headers={"X-API-Key": API_KEY})
    return SimpleNamespace(client=client, sf=sf, published=published, data_dir=data_dir)


@pytest.fixture
def stub_client(tmp_path, monkeypatch):
    sf = build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)
    # Pipeline routes need the key even for GET (heavy model runs + writes).
    return TestClient(create_app(sf, api_key=API_KEY), headers={"X-API-Key": API_KEY})


# ----------------------------------------------------------------- real analyze


def test_analyze_real_service_returns_master_contract_without_publishing(real_client):
    resp = real_client.client.get(
        "/api/decision/pipeline/analyze",
        params={"symbol": "BTCUSDT", "timeframe": "1h", "targetAccountBalance": 10000},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["success"] is True
    analysis = body["analysis"]
    assert MASTER_ANALYSIS_FIELDS <= set(analysis)
    assert analysis["symbol"] == "BTCUSDT"
    assert analysis["pair"] == "BTC/USDT"
    assert analysis["consensusDirection"] in DIRECTIONS
    assert MASTER_INDICATOR_FIELDS <= set(analysis["indicators"])
    assert set(analysis["indicators"]["macd"]) == {"macdLine", "signalLine", "histogram"}
    assert {"upper", "middle", "lower", "bandwidth"} <= set(
        analysis["indicators"]["bollingerBands"]
    )
    assert analysis["seats"], "council analyst reports must map to seats"
    for seat in analysis["seats"]:
        assert MASTER_SEAT_FIELDS <= set(seat)
        assert seat["direction"] in {"LONG", "SHORT", "NEUTRAL"}
    # No measured/certified edge on a static paper analysis -> null, never a heuristic.
    assert analysis["grossEdgeBps"] is None
    assert analysis["grossEdgePct"] is None
    assert analysis["estimatedProfitUsdt"] is None
    assert analysis["leverageAdvisory"] is True
    assert analysis["tradeIntentPublished"] is False
    if analysis["consensusDirection"] == "HOLD":
        assert analysis["executionIntent"] is None
    else:
        intent = analysis["executionIntent"]
        assert MASTER_INTENT_FIELDS <= set(intent)
        assert intent["leverageAdvisory"] is True
        assert intent["published"] is False
        assert analysis["consensusDirection"] == intent["side"]

    # No TradeIntent left the analysis, and nothing reached the execution state.
    assert str(EventType.TRADE_INTENT) not in real_client.published
    assert str(EventType.TRADE_INTENT_SUBMITTED) not in real_client.published
    assert real_client.published, "analysis events are still published"
    assert snapshot_production_state(real_client.data_dir) == {
        "pending_approvals": 0,
        "execution_fills": 0,
        "oms_orders": 0,
    }


def test_analyze_with_handler_app_publishes_no_trade_intent(tmp_path):
    sf = build_paper_app(data_dir=tmp_path / "data", static_data=True)
    assert sf.intent_handler is not None
    result = asyncio.run(
        AnalyzeService(sf).analyze("BTC/USDT", timeframe="1h", publish_trade_intent=False)
    )
    events = asyncio.run(sf.bus.replay(result.trace_id))
    kinds = {str(e.event_type) for e in events}
    assert str(EventType.TRADE_INTENT) not in kinds
    assert snapshot_production_state(tmp_path / "data")["oms_orders"] == 0


# ----------------------------------------------------------------- stubbed paths


def test_hold_consensus_has_no_execution_intent(stub_client, monkeypatch):
    async def fake_analyze(self, symbol, **kwargs):
        assert kwargs["publish_trade_intent"] is False
        return _stub_result(symbol, action="hold")

    monkeypatch.setattr(AnalyzeService, "analyze", fake_analyze)
    body = stub_client.get("/api/decision/pipeline/analyze?symbol=BTC/USDT").json()
    analysis = body["analysis"]
    assert body["success"] is True
    assert analysis["consensusDirection"] == "HOLD"
    assert analysis["executionIntent"] is None
    assert analysis["consensusScore"] == pytest.approx(0.04)
    assert analysis["consensusScoreSource"] == "portfolio_manager"
    assert analysis["regime"] == "LOW_VOLATILITY_RANGE"
    assert analysis["grossEdgeBps"] is None


def test_directional_consensus_maps_advisory_intent_and_real_edge(stub_client, monkeypatch):
    async def fake_analyze(self, symbol, **kwargs):
        return _stub_result(symbol, action="open_long", edge_bps=30.0)

    monkeypatch.setattr(AnalyzeService, "analyze", fake_analyze)
    analysis = stub_client.get(
        "/api/decision/pipeline/analyze?symbol=ETHUSDT&targetAccountBalance=20000"
    ).json()["analysis"]
    assert analysis["consensusDirection"] == "BUY"
    assert analysis["consensusStrength"] == "NORMAL"
    assert analysis["consensusScore"] == pytest.approx(0.3)
    intent = analysis["executionIntent"]
    assert intent["side"] == "BUY"
    assert intent["symbol"] == "ETHUSDT"
    assert intent["notionalUsdt"] == pytest.approx(1000.0)  # 20000 * 0.05
    assert intent["stopLossPrice"] == pytest.approx(115 * 0.98)
    assert intent["takeProfitPrice"] == pytest.approx(115 * 1.06)
    assert intent["stepSize"] is None and intent["tickSize"] is None
    assert analysis["grossEdgeBps"] == 30.0
    assert analysis["grossEdgeSource"] == "decision_provenance.expected_edge_bps"
    assert analysis["estimatedProfitUsdt"] == pytest.approx(3.0)


def test_analyze_requires_key_for_get_and_post(stub_client, monkeypatch):
    async def fake_analyze(self, symbol, **kwargs):
        return _stub_result(symbol, action="hold")

    monkeypatch.setattr(AnalyzeService, "analyze", fake_analyze)
    payload = {"symbol": "BTCUSDT", "timeframe": "1h"}
    keyless = TestClient(stub_client.app)
    assert keyless.post("/api/decision/pipeline/analyze", json=payload).status_code == 401
    assert keyless.get("/api/decision/pipeline/analyze", params=payload).status_code == 401
    assert keyless.get("/api/decision/pipeline/analyze-all").status_code == 401
    resp = stub_client.post("/api/decision/pipeline/analyze", json=payload)
    assert resp.status_code == 200
    assert resp.json()["success"] is True


def test_analyze_rejects_invalid_input(stub_client):
    resp = stub_client.get("/api/decision/pipeline/analyze?symbol=../etc")
    assert resp.status_code == 422
    assert resp.json()["success"] is False
    resp = stub_client.get("/api/decision/pipeline/analyze?timeframe=7h")
    assert resp.status_code == 422


def test_analyze_failure_is_reported_not_fabricated(stub_client, monkeypatch):
    async def boom(self, symbol, **kwargs):
        raise RuntimeError("market data unavailable")

    monkeypatch.setattr(AnalyzeService, "analyze", boom)
    resp = stub_client.get("/api/decision/pipeline/analyze?symbol=BTCUSDT")
    assert resp.status_code == 500
    assert resp.json() == {
        "success": False,
        "error": "DECISION_PIPELINE_FAILED: market data unavailable",
    }


def _stub_universe(monkeypatch, symbols):
    calls = []

    def fake_list(self, *, search="", limit=50, offset=0, mode=None):
        calls.append(limit)
        return UniverseListResult(symbols=symbols[:limit], total=len(symbols), limit=limit)

    monkeypatch.setattr(UniverseService, "list_symbols", fake_list)
    return calls


def test_analyze_all_limit_errors_and_sorting(stub_client, monkeypatch):
    calls = _stub_universe(
        monkeypatch, ["BTC/USDT:USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]
    )
    seen: list[str] = []

    async def fake_analyze(self, symbol, **kwargs):
        seen.append(symbol)
        assert kwargs["publish_trade_intent"] is False
        if symbol == "ETH/USDT":
            raise RuntimeError("no klines")
        return _stub_result(symbol, action="open_long", edge_bps=40.0 if symbol == "SOL/USDT" else None)

    monkeypatch.setattr(AnalyzeService, "analyze", fake_analyze)
    resp = stub_client.get("/api/decision/pipeline/analyze-all?timeframe=1h&limit=3")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["success"] is True
    assert calls == [3]
    assert sorted(seen) == ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
    assert body["requestedSymbols"] == 3
    assert body["totalScanned"] == 2
    assert [r["symbol"] for r in body["results"]] == ["SOLUSDT", "BTCUSDT"]
    assert body["results"][0]["grossEdgeBps"] == 40.0
    assert body["results"][1]["grossEdgeBps"] is None
    assert body["errors"] == [{"symbol": "ETHUSDT", "error": "RuntimeError: no klines"}]
    assert body["timedOut"] is False
    assert "timestampUtc" in body


def test_analyze_all_clamps_limit_and_enforces_time_budget(stub_client, monkeypatch):
    calls = _stub_universe(monkeypatch, ["BTC/USDT", "ETH/USDT"])

    async def slow_analyze(self, symbol, **kwargs):
        if symbol == "ETH/USDT":
            await asyncio.sleep(5)
        return _stub_result(symbol, action="hold")

    monkeypatch.setattr(AnalyzeService, "analyze", slow_analyze)
    body = stub_client.get(
        "/api/decision/pipeline/analyze-all?limit=500&timeBudgetSec=0.5"
    ).json()
    assert calls == [bridge_pipeline.SCAN_MAX_LIMIT]
    assert body["limit"] == bridge_pipeline.SCAN_MAX_LIMIT
    assert body["timedOut"] is True
    assert [r["symbol"] for r in body["results"]] == ["BTCUSDT"]
    assert body["errors"][0]["symbol"] == "ETHUSDT"
    assert body["errors"][0]["error"].startswith("TIME_BUDGET_EXCEEDED")
    assert bridge_pipeline._SCAN_STATE["running"] is False


def test_analyze_all_rejects_bad_limit(stub_client):
    assert stub_client.get("/api/decision/pipeline/analyze-all?limit=0").status_code == 422


# ------------------------------------------------------------------- indicators


def test_indicators_follow_standard_conventions():
    bars = _bars(80)
    ind = bridge_pipeline.compute_indicator_metrics(bars, "1h")
    closes = [b.close for b in bars]
    ema12 = bridge_pipeline._ema_series(closes, 12)
    ema26 = bridge_pipeline._ema_series(closes, 26)
    # SMA seed, warm-up undefined.
    assert ema12[10] is None and ema12[11] == pytest.approx(sum(closes[:12]) / 12)
    dif = [a - b for a, b in zip(ema12[25:], ema26[25:])]
    dea = bridge_pipeline._ema_series(dif, 9)[-1]
    assert ind["macd"]["macdLine"] == pytest.approx(dif[-1], abs=1e-4)
    assert ind["macd"]["signalLine"] == pytest.approx(dea, abs=1e-4)
    assert ind["macd"]["histogram"] == pytest.approx(dif[-1] - dea, abs=1e-4)
    assert 0 <= ind["rsi14"] <= 100
    assert 0 <= ind["volatilityPercentile"] <= 100
    assert bridge_pipeline.advisory_leverage(80) == 2
    assert bridge_pipeline.advisory_leverage(60) == 3
    assert bridge_pipeline.advisory_leverage(40) == 5
    assert bridge_pipeline.advisory_leverage(10) == 6
    assert bridge_pipeline.advisory_leverage(None) is None
    assert bridge_pipeline.compute_indicator_metrics([], "1h") is None

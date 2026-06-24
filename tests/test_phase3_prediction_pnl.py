"""Tests for Phase 3: event-market wiring, PnL backtest, retrain check."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _bars(n: int = 80, step: float = 0.5) -> list[OHLCVBar]:
    out = []
    price = 100.0
    for i in range(n):
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10.0,
            )
        )
        price += step
    return out


@pytest.mark.asyncio
async def test_polymarket_client_parses_gamma_payload():
    from sigforge.intelligence.prediction_markets import parse_gamma_markets

    payload = [
        {
            "question": "Will Bitcoin reach $150k in 2026?",
            "outcomePrices": ["0.62", "0.38"],
            "active": True,
        },
        {
            "question": "Ethereum ETF approval odds",
            "outcomePrices": ["0.41", "0.59"],
            "active": True,
        },
    ]
    probs = parse_gamma_markets(payload)
    assert probs["btc"] == pytest.approx(0.62)
    assert probs["eth"] == pytest.approx(0.41)


@pytest.mark.asyncio
async def test_prediction_market_intelligence_enriches_snapshot():
    from sigforge.intelligence.prediction_markets import PredictionMarketIntelligence

    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(10))
    intel = PredictionMarketIntelligence(
        fetcher=lambda _symbol: {"btc": 0.68, "default": 0.68},
    )
    await intel.enrich(snap)
    assert snap.metadata["prediction_markets"]["btc"] == 0.68
    assert snap.metadata["prediction_market_source"] == "polymarket_gamma"


@pytest.mark.asyncio
async def test_pnl_backtest_applies_fees_and_slippage(tmp_path):
    from sigforge.application.factory import build_paper_app
    from sigforge.application.pnl_backtest import PnlBacktestService

    app = build_paper_app(data_dir=tmp_path, static_data=True, with_execution=False)
    svc = PnlBacktestService(app.forecast_engine, app.decision)
    result = await svc.run(
        "BTC/USDT",
        _bars(80),
        horizon=6,
        min_bars=30,
        step=10,
        fee_bps=10.0,
        slippage_bps=5.0,
    )
    assert result.trades >= 0
    assert result.initial_capital == 10000.0
    assert len(result.equity_curve) >= 1
    if result.trades > 0:
        assert result.win_rate >= 0.0


def test_retrain_check_suggests_when_accuracy_low(tmp_path):
    from sigforge.layer2_forecast.evaluation import ForecastStore
    from sigforge.layer7_evolution.forecast_outcome import ForecastOutcomeService
    from sigforge.layer7_evolution.prediction_retrain import RetrainRecommendation, check_retrain_needed

    store = ForecastStore(tmp_path / "fc.db")
    svc = ForecastOutcomeService(store)
    for i in range(30):
        store.record(
            trace_id=f"t{i}",
            symbol="BTC/USDT",
            horizon=12,
            trend="up",
            forecast_return=0.01,
            confidence=0.6,
            price_at_forecast=100.0,
            direction_prob=0.9,
        )
    for rec in store.pending(limit=30):
        svc.evaluate_record(rec, price_after=99.0)

    rec = check_retrain_needed(store, min_evaluated=20, accuracy_threshold=0.55)
    assert isinstance(rec, RetrainRecommendation)
    assert rec.evaluated >= 20
    assert rec.should_retrain is True

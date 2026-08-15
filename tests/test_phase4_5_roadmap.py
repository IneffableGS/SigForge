"""Phase 4 / 4.5 / 5 tests."""

import pytest

from sigforge.application.factory import build_paper_app
from sigforge.application.freqtrade_export import export_freqtrade_signals
from sigforge.application.notebook_export import build_notebook_payload
from sigforge.layer1_data.models import DataKind, DataQuery, MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer1_data.providers.openbb_macro import OpenBBMacroProvider
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.event_market import EventMarketModel
from sigforge.layer2_forecast.regime_router import RegimeRouter
from sigforge.layer2_forecast.regime_engine_v2 import detect_regime
from sigforge.layer2_forecast.walkforward import ForecastWalkForward
from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.rl.experiment import PositionSizingExperiment


def _bars(n: int, step: float = 1.0):
    out = []
    price = 100.0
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


def test_regime_router_picks_subset():
    router = RegimeRouter(
        {
            "trending": ["heuristic", "kronos-small"],
            "default": ["heuristic", "macro-timesfm"],
        }
    )
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(60, step=2.0))
    regime, models = router.route(snap, available=["heuristic", "macro-timesfm", "kronos-small"])
    assert regime in {"trending", "ranging", "high_volatility"}
    assert models
    assert all(m in {"heuristic", "macro-timesfm", "kronos-small"} for m in models)


def test_detect_regime_is_state_only():
    snap = MarketSnapshot(symbol="BTC/USDT", fear_greed_index=5, ohlcv=_bars(30))
    assert detect_regime(snap) in {"trending", "ranging", "high_volatility"}


@pytest.mark.asyncio
async def test_event_market_model_uses_prediction_metadata():
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(20))
    snap.metadata["prediction_markets"] = {"btc": 0.72}
    model = EventMarketModel()
    raw = await model.predict(snap, 6)
    assert raw.direction_prob == 0.72
    assert raw.trend == "up"


@pytest.mark.asyncio
async def test_openbb_macro_provider_standardizes():
    provider = OpenBBMacroProvider()
    payload = await provider.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.MACRO))
    assert payload["provider"] == "openbb_macro"


def test_evaluation_ledger_append_and_query(tmp_path):
    ledger = EvaluationLedger(tmp_path / "ledger.db")
    ledger.append(trace_id="t1", symbol="BTC/USDT", kind="forecast", payload={"trend": "up"})
    rows = ledger.by_trace("t1")
    assert len(rows) == 1
    assert rows[0]["kind"] == "forecast"


def test_freqtrade_export_payload():
    payload = export_freqtrade_signals(
        symbol="BTC/USDT",
        trace_id="abc",
        intent=None,
        decision_action="hold",
        regime="ranging",
    )
    assert payload["format"] == "sigforge-freqtrade-v1"
    assert payload["pair"] == "BTCUSDT"


def test_notebook_export_structure():
    nb = build_notebook_payload(
        trace_id="t",
        symbol="BTC/USDT",
        regime="ranging",
        report_markdown="# report",
    )
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 2


def test_scenario_entity_extraction():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        news=[NewsItem(title="SEC approves new ETF inflow", source="t")],
    )
    engine = ScenarioEngine(run_only_when_news=False, extract_entities=True)
    scenario = engine._rules_simulate("BTC/USDT", snap)
    assert "SEC" in scenario.entities or "ETF" in scenario.entities


@pytest.mark.asyncio
async def test_finrl_experiment_skips_when_insufficient_data(tmp_path):
    app = build_paper_app(data_dir=tmp_path, static_data=True, with_execution=False)
    exp = PositionSizingExperiment(app.forecast_store, min_forecasts=100)
    result = await exp.run()
    assert result["status"] == "skipped"


@pytest.mark.asyncio
async def test_walkforward_ensemble_beats_or_matches_buyhold_on_uptrend():
    bars = _bars(80, step=0.8)
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    wf = ForecastWalkForward(engine)
    result = await wf.run("BTC/USDT", bars, horizon=6, min_bars=30, step=10, models=["heuristic"])
    ens_acc = result.direction_accuracy
    buy_acc = result.baselines["buy_hold"]["direction_accuracy"]
    assert ens_acc is not None
    assert ens_acc >= buy_acc - 0.05


@pytest.mark.asyncio
async def test_analyze_writes_evaluation_ledger(tmp_path):
    app = build_paper_app(data_dir=tmp_path, static_data=True, with_execution=False)
    from sigforge.application.factory import AnalyzeService

    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert app.evaluation_ledger is not None
    rows = app.evaluation_ledger.by_trace(result.trace_id)
    kinds = {r["kind"] for r in rows}
    assert "forecast" in kinds
    assert "signal" in kinds

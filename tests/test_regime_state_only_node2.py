"""Node 2: runtime regime / Router / PIT are state-only (news/FGI-free)."""

from __future__ import annotations

from sigforge.application.decision_pipeline import maybe_stash_regime_v2
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.regime_engine_v2 import (
    detect_regime,
    detect_training_regime,
)
from sigforge.layer2_forecast.regime_engine_v3 import RegimeEngineV3
from sigforge.layer2_forecast.regime_router import RegimeRouter
from sigforge.layer7_evolution.alpha.regime_label import (
    DEFAULT_LABEL_VERSION,
    label_regime_from_bars,
)


def _bars(closes):
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=float(c),
            high=float(c) * 1.001,
            low=float(c) * 0.999,
            close=float(c),
            volume=10.0,
        )
        for i, c in enumerate(closes)
    ]


def _snapshot_with_extreme_news():
    return MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=_bars([100.0 + i * 0.5 for i in range(40)]),
        fear_greed_index=5,
        metadata={
            "news_intelligence": {
                "urgency": 1.0,
                "engine": "llm",
                "news_signal": -0.9,
                "news_available": True,
                "headline_count": 5,
            }
        },
    )


def test_detect_regime_never_returns_event_risk() -> None:
    snap = _snapshot_with_extreme_news()
    regime = detect_regime(snap)
    assert regime in {"trending", "ranging", "high_volatility"}


def test_detect_training_regime_state_only() -> None:
    bars = _bars([100.0 + i * 0.5 for i in range(40)])
    assert detect_training_regime(bars) in {"trending", "ranging", "high_volatility"}


def test_pit_label_matches_runtime_state() -> None:
    bars = _bars([100.0 + i * 0.5 for i in range(40)])
    snap = MarketSnapshot(symbol="SOL/USDT", ohlcv=bars, fear_greed_index=5)
    label = label_regime_from_bars(bars, fear_greed_index=5)
    assert label == RegimeEngineV3().assess(snap).dominant
    assert label != "event_risk"
    # AR-01 Stage 3: new PIT labels default to the V3 contract version.
    assert DEFAULT_LABEL_VERSION == "pit_v3"


def test_regime_router_excludes_event_risk_and_defaults() -> None:
    router = RegimeRouter(
        mapping={
            "trending": ["heuristic", "structural"],
            "ranging": ["heuristic", "ml-direction"],
            "high_volatility": ["heuristic"],
            "event_risk": ["kronos-small"],
            "default": ["heuristic"],
        }
    )
    assert "event_risk" not in router._mapping
    # State regime selects its own model set; a stale event_risk key falls back.
    assert router.models_for("event_risk") == ["heuristic"]


def test_regime_router_route_is_state_only() -> None:
    router = RegimeRouter(mapping={"default": ["heuristic"]})
    regime, models = router.route(_snapshot_with_extreme_news())
    assert regime in {"trending", "ranging", "high_volatility"}
    assert models == ["heuristic"]


def test_regime_router_probabilities_are_three_class() -> None:
    router = RegimeRouter(mapping={"default": ["heuristic"]})
    probs, models = router.route_with_probabilities(_snapshot_with_extreme_news())
    assert set(probs) == {"trending", "ranging", "high_volatility"}
    assert "event_risk" not in probs


def test_maybe_stash_regime_v2_stores_state_only() -> None:
    snap = _snapshot_with_extreme_news()
    maybe_stash_regime_v2(snap, enabled=True, k2=200.0, k3=350.0)
    assert set(snap.metadata["regime_v2"]) == {
        "trending",
        "ranging",
        "high_volatility",
    }

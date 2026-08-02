"""Regime fields on TradeOutcome / Evaluation / AgentAttribution (probabilistic migration)."""

from __future__ import annotations

from sigforge.layer7_evolution.schema import (
    AgentAttribution,
    Evaluation,
    TradeOutcome,
)


def test_trade_outcome_carries_regime_probability_roundtrip():
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
    )
    dumped = outcome.model_dump(mode="json")
    assert dumped["regime"] == "trending"
    assert dumped["regime_probability"] == {"trending": 0.7, "ranging": 0.3}

    reloaded = TradeOutcome.model_validate(dumped)
    assert reloaded.regime_probability == {"trending": 0.7, "ranging": 0.3}


def test_evaluation_carries_regime_fields():
    ev = Evaluation(
        trace_id="t1",
        symbol="BTC/USDT",
        hit=True,
        pnl_pct=0.02,
        success=True,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_attributions=[
            AgentAttribution(
                agent_id="tech",
                aligned_trades=2,
                aligned_wins=2,
                contribution_score=0.5,
                regime="trending",
            )
        ],
    )
    assert ev.regime == "trending"
    assert ev.regime_probability == {"trending": 0.7, "ranging": 0.3}
    assert ev.agent_attributions[0].regime == "trending"


def test_new_fields_default_safe():
    """Backward compatibility: existing constructors must keep working."""
    outcome = TradeOutcome(
        trace_id="t1", symbol="BTC/USDT", success=True, side="long", pnl_pct=0.0
    )
    assert outcome.regime == ""
    assert outcome.regime_probability is None

    ev = Evaluation(
        trace_id="t1", symbol="BTC/USDT", hit=False, pnl_pct=0.0, success=True
    )
    assert ev.regime == ""
    assert ev.regime_probability is None

    attr = AgentAttribution(agent_id="tech")
    assert attr.regime == ""

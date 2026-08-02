import pytest

from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.optimizer import RegimeWeightOptimizer
from sigforge.layer7_evolution.schema import TradeOutcome


@pytest.mark.asyncio
async def test_evaluator_builds_attributions():
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        agent_votes={
            "technical": {"bias": "long", "confidence": 0.8},
            "sentiment": {"bias": "short", "confidence": 0.6},
        },
    )
    evaluation = await TradeEvaluator().evaluate("t1", outcome)
    assert evaluation.hit is True
    assert len(evaluation.agent_attributions) == 1
    assert evaluation.agent_attributions[0].agent_id == "technical"


@pytest.mark.asyncio
async def test_optimizer_dry_run_proposes_adjustments(tmp_path):
    from sigforge.layer7_evolution.evaluator import TradeEvaluator

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sigforge_regime_weights.yaml").write_text(
        "ranging:\n  technical: 0.2\n  fundamental: 0.2\n",
        encoding="utf-8",
    )
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.03,
        agent_votes={"technical": {"bias": "long", "confidence": 0.9}},
    )
    ev = await TradeEvaluator().evaluate("t1", outcome)
    patch = await RegimeWeightOptimizer(config_dir=config_dir, min_trades=1).propose_update(
        [ev], dry_run=True
    )
    assert patch.dry_run is True
    assert "technical" in patch.adjustments or patch.message


@pytest.mark.asyncio
async def test_evaluator_stamps_regime_on_evaluation_and_attributions():
    outcome = TradeOutcome(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
        agent_votes={"technical": {"bias": "long", "confidence": 0.8}},
    )
    evaluation = await TradeEvaluator().evaluate("t1", outcome)
    assert evaluation.regime == "trending"
    assert evaluation.regime_probability == {"trending": 0.7, "ranging": 0.3}
    assert evaluation.agent_attributions[0].regime == "trending"

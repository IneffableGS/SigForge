"""WP-M5.5: Agent EvaluationRecord + Evolution input metrics (Design §5.3)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.outcome import Outcome
from sigforge.layer7_evolution.evaluation_record import (
    EvaluationRecord,
    evaluation_meets_production_gate,
)
from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.schema import TradeOutcome


def _outcome(**kwargs) -> TradeOutcome:
    base = dict(
        trace_id="t1",
        symbol="BTC/USDT",
        success=True,
        side="long",
        pnl_pct=0.02,
        agent_votes={"tech": {"bias": "long", "confidence": 0.8}},
        regime="trending",
    )
    base.update(kwargs)
    return TradeOutcome(**base)


@pytest.mark.asyncio
async def test_evaluation_record_has_four_metric_families():
    ev = TradeEvaluator()
    spine = Outcome(
        outcome_id="o1",
        correlation_id="t1",
        pnl_pct=Decimal("0.02"),
        success=True,
        prediction_accuracy=0.7,
        risk_decision_quality=0.6,
        execution_quality=0.5,
        alpha_quality=0.55,
    )
    record = await ev.evaluate_record(
        correlation_id="t1",
        symbol="BTC/USDT",
        outcome=_outcome(),
        spine_outcome=spine,
        cost={"llm_tokens_in": 100, "llm_tokens_out": 50, "tool_calls": 2},
        governance={"promoted_to_l3": True, "supervisor_rejected": False, "aborted": False},
    )
    assert isinstance(record, EvaluationRecord)
    m = record.metrics
    # Evidence Quality
    assert m.evidence_quality is not None
    # Recommendation Contribution
    assert record.agent_attributions
    # Outcome Correlation
    assert m.hit is True
    assert m.pnl_pct == pytest.approx(0.02)
    assert m.prediction_accuracy == pytest.approx(0.7)
    # Cost Efficiency
    assert m.tool_calls == 2
    assert m.tokens_in == 100
    assert m.cost_per_decision is not None
    # Risk / Execution quality refs (not recomputed Hard Verdict)
    assert m.risk_decision_quality == pytest.approx(0.6)
    assert m.execution_quality == pytest.approx(0.5)
    # Governance
    assert m.promoted_to_l3 is True
    assert m.aborted is False
    assert record.outcome_ref == "o1"
    assert record.schema_version.startswith("m5")


@pytest.mark.asyncio
async def test_legacy_evaluate_still_works_flag_off_compat():
    ev = TradeEvaluator()
    evaluation = await ev.evaluate("t1", _outcome())
    assert evaluation.hit is True
    assert evaluation.pnl_pct == pytest.approx(0.02)


def test_evaluation_gate_blocks_production_without_minimum_quality():
    from sigforge.layer7_evolution.evaluation_record import EvaluationMetrics

    empty = EvaluationRecord(
        evaluation_id="e1",
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(),
        summary="empty",
    )
    assert evaluation_meets_production_gate(empty) is False

    aborted = EvaluationRecord(
        evaluation_id="e2",
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(hit=True, evidence_quality=0.9, aborted=True),
        summary="aborted",
    )
    assert evaluation_meets_production_gate(aborted) is False

    ok = EvaluationRecord(
        evaluation_id="e3",
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(hit=True, evidence_quality=0.5, aborted=False),
        summary="ok",
    )
    assert evaluation_meets_production_gate(ok) is True


def test_evaluator_does_not_treat_memory_as_trade_fact():
    """C-M5-9: evaluate_record signature must not require Memory as fact source."""
    import inspect

    sig = inspect.signature(TradeEvaluator.evaluate_record)
    params = set(sig.parameters)
    assert "memory" not in params
    assert "memory_docs" not in params

"""Wave G2: alpha runtime score adapter (advisory, fail-closed)."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput
from sigforge.layer7_evolution.alpha.runtime_score import AlphaRuntimeScoreAdapter


def _input(alpha_ref: str, edge: float | None, factor: float | None) -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol="BTC/USDT",
        horizon=6,
        expected_edge_bps=edge,
        composite_factor_score=factor,
        regime="trending",
        source="orderbook",
        evidence_fingerprints={},
        model_id="model_a",
        hypothesis_id="H01",
    )


def test_gate_ready_filters_edge_missing() -> None:
    adapter = AlphaRuntimeScoreAdapter()
    ready = adapter.gate_ready(
        [_input("ob_1", 2.5, 1.2), _input("ob_2", None, 0.8)]
    )
    assert [i.alpha_ref for i in ready] == ["ob_1"]


def test_composite_score_deterministic() -> None:
    adapter = AlphaRuntimeScoreAdapter()
    scores = adapter.composite_score(
        [_input("ob_1", 2.5, 1.2), _input("ob_2", None, 0.8)],
        regime_weight=0.8,
    )
    assert len(scores) == 2
    by_ref = {s["alpha_ref"]: s for s in scores}
    assert by_ref["ob_1"]["score"] == round(2.5 * 0.8 + 1.2, 4)
    assert by_ref["ob_2"]["score"] == round(0.0 * 0.8 + 0.8, 4)


def test_composite_score_fail_closed_empty() -> None:
    adapter = AlphaRuntimeScoreAdapter()
    assert adapter.composite_score([], regime_weight=1.0) == []
    assert adapter.gate_ready([]) == []

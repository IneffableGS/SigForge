"""Wave M Phase 4 - Shadow vs Combined read-only comparison.

Same-alpha-inputs comparison between baseline (no combination) and
AlphaCombination. Mirrors the Wave K authority comparison pattern. Read-only;
never produces expected_edge_bps; blocked/insufficient inputs never claim a
combined advantage.
"""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.combination import (
    AlphaCombination,
    combine_alpha_signals,
)
from sigforge.layer7_evolution.alpha.combination_comparison import (
    CombinationComparison,
    compare_combination,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput


def _signal(
    alpha_ref: str,
    *,
    composite_factor_score: float | None = 1.0,
) -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol="BTC/USDT",
        horizon=12,
        expected_edge_bps=None,
        composite_factor_score=composite_factor_score,
        regime="",
        source="orderbook",
        evidence_fingerprints={"ic_envelope": "fp"},
        model_id="",
        hypothesis_id="ob_alpha_v1",
    )


def test_empty_signals_fail_closed() -> None:
    result = compare_combination(signals=[])
    assert result.available is False
    assert result.changed is False
    assert any("alpha" in r for r in result.reasons)


def test_no_combination_no_advantage() -> None:
    signals = [_signal("ob_1"), _signal("ob_2")]
    result = compare_combination(signals=signals, combination=None)
    assert result.available is True
    assert result.changed is False
    assert any("not active" in r for r in result.reasons)


def test_blocked_combination_no_advantage() -> None:
    signals = [_signal("ob_1"), _signal("ob_2", )]
    blocked = combine_alpha_signals(
        signals=[
            _signal("ob_1", composite_factor_score=1.0),
            _signal("ob_2", composite_factor_score=2.0),
        ],
        weights={"ob_1": 1.0},  # does not cover -> blocked
    )
    result = compare_combination(signals=signals, combination=blocked)
    assert result.changed is False
    assert result.combined["state"] == "blocked"


def test_combined_changed_vs_no_combination() -> None:
    signals = [
        _signal("ob_1", composite_factor_score=1.0),
        _signal("ob_2", composite_factor_score=3.0),
    ]
    combined = combine_alpha_signals(signals=signals, regime="trending")
    result = compare_combination(signals=signals, combination=combined)
    assert result.available is True
    assert result.changed is True
    assert result.refs_after == ("ob_1", "ob_2")
    assert result.refs_changed is False
    assert result.weights_after == combined.weights
    assert result.score_after == pytest.approx(2.0)
    assert result.score_before is None
    assert result.score_delta is None


def test_combined_with_baseline_weights_score_delta() -> None:
    signals = [
        _signal("ob_1", composite_factor_score=1.0),
        _signal("ob_2", composite_factor_score=3.0),
    ]
    combined = combine_alpha_signals(
        signals=signals,
        weights={"ob_1": 1.0, "ob_2": 3.0},
    )
    result = compare_combination(
        signals=signals,
        combination=combined,
        baseline_weights={"ob_1": 1.0, "ob_2": 1.0},
    )
    assert result.available is True
    assert result.weights_before == {"ob_1": 0.5, "ob_2": 0.5}
    assert result.weights_changed is True
    assert result.score_before == pytest.approx(2.0)
    assert result.score_after == pytest.approx(0.25 * 1.0 + 0.75 * 3.0)
    assert result.score_delta == pytest.approx(
        result.score_after - result.score_before
    )


def test_invalid_baseline_weights_fail_closed() -> None:
    signals = [_signal("ob_1"), _signal("ob_2")]
    combined = combine_alpha_signals(signals=signals)
    result = compare_combination(
        signals=signals,
        combination=combined,
        baseline_weights={"ob_1": 1.0},  # does not cover -> invalid
    )
    assert result.available is False
    assert result.changed is False


def test_combination_dict_form_supported() -> None:
    signals = [
        _signal("ob_1", composite_factor_score=1.0),
        _signal("ob_2", composite_factor_score=3.0),
    ]
    combined = combine_alpha_signals(signals=signals)
    result = compare_combination(signals=signals, combination=combined.to_dict())
    assert result.available is True
    assert result.changed is True


def test_refs_changed_when_combination_subset() -> None:
    signals = [_signal("ob_1"), _signal("ob_2")]
    subset = AlphaCombination(
        state="combined",
        selected_alpha_refs=("ob_1",),
        weights={"ob_1": 1.0},
        combined_score=1.0,
        regime="trending",
    )
    result = compare_combination(signals=signals, combination=subset)
    assert result.refs_before == ("ob_1", "ob_2")
    assert result.refs_after == ("ob_1",)
    assert result.refs_changed is True


def test_no_expected_edge_bps_in_output() -> None:
    signals = [_signal("ob_1"), _signal("ob_2")]
    combined = combine_alpha_signals(signals=signals)
    result = compare_combination(signals=signals, combination=combined)
    payload = result.to_dict()
    assert "expected_edge_bps" not in payload
    assert "edge_bps" not in payload


def test_to_dict_serializable() -> None:
    signals = [_signal("ob_1")]
    combined = combine_alpha_signals(signals=signals)
    result = compare_combination(signals=signals, combination=combined)
    payload = result.to_dict()
    assert payload["available"] is True
    assert payload["changed"] is True
    assert payload["refs_after"] == ["ob_1"]


@pytest.mark.asyncio
async def test_production_path_comparison_available(tmp_path) -> None:
    """Real analyze with provider: state combination -> comparison works."""
    from sigforge.application.factory import AnalyzeService, build_paper_app
    from sigforge.layer7_evolution.alpha.signal_production import (
        ProductionAlphaSignal,
    )

    data_dir = tmp_path / "data"
    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    record = registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
    )
    registry.append_event(
        alpha_ref=record.alpha_ref,
        from_state="research",
        to_state="shadow",
        reason="promotion",
        operator="test",
        human_approved=True,
        evidence_refs={"ic_envelope": "fp_abc"},
    )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    eval_ledger.append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": "ob_alpha_v1",
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )

    def provider(_symbol: str, _horizon: int, _regime: str) -> list:
        return [
            ProductionAlphaSignal(
                alpha_ref=alpha_ref,
                symbol="BTC/USDT",
                horizon=12,
                bias="long",
                confidence=0.7,
                composite_score=2.0,
                expected_edge_bps=None,
                factors={"ob_imbalance": 0.5},
                factor_ids=("ob_imbalance",),
                config_fingerprint="cfp",
                hypothesis_id="ob_alpha_v1",
                model_id="",
                data_provenance={"exchange": "binance_futures"},
                evidence_fingerprints={"ic_envelope": "fp_abc"},
                produced_at="2026-08-10T00:00:00Z",
            )
        ]

    app = build_paper_app(
        data_dir=data_dir,
        with_execution=False,
        static_data=True,
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        alpha_provider=provider,
    )
    combo = result.state.get("alpha_combination")
    signals = result.state.get("alpha_signals")
    assert combo is not None
    assert signals
    comparison = compare_combination(signals=signals, combination=combo)
    assert comparison.available is True
    assert comparison.changed is True
    assert comparison.score_after == pytest.approx(2.0)
    assert "expected_edge_bps" not in comparison.to_dict()

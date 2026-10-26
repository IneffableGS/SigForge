"""Wave M Phase 2 - Decision Context seam for AlphaCombination.

Advisory-only: state["alpha_combination"] appears only when resolver-eligible
signals exist; blocked -> None; default path untouched. Never derives
expected_edge_bps; never touches AlphaGate / execution layer / portfolio / execution.
"""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.combination import (
    attach_combination_to_state,
    combine_alpha_signals,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput


def _signal(
    alpha_ref: str,
    *,
    symbol: str = "BTC/USDT",
    horizon: int = 12,
    regime: str = "",
    composite_factor_score: float | None = 1.0,
) -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol=symbol,
        horizon=horizon,
        expected_edge_bps=None,
        composite_factor_score=composite_factor_score,
        regime=regime,
        source="orderbook",
        evidence_fingerprints={"ic_envelope": "fp"},
        model_id="",
        hypothesis_id="ob_alpha_v1",
    )


def test_no_signals_state_unchanged() -> None:
    state: dict = {"symbol": "BTC/USDT", "regime": "trending"}
    out = attach_combination_to_state(state, regime="trending")
    assert "alpha_combination" not in out
    assert out == {"symbol": "BTC/USDT", "regime": "trending"}


def test_combined_attached_no_edge_fields() -> None:
    state: dict = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": [
            _signal("ob_1", composite_factor_score=1.0),
            _signal("ob_2", composite_factor_score=3.0),
        ],
    }
    out = attach_combination_to_state(state, regime="trending")
    combo = out["alpha_combination"]
    assert combo["state"] == "combined"
    assert set(combo["selected_alpha_refs"]) == {"ob_1", "ob_2"}
    assert "expected_edge_bps" not in combo
    assert "edge_bps" not in combo
    assert combo["combined_score"] == pytest.approx(2.0)


def test_blocked_attaches_none() -> None:
    state: dict = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": [
            _signal("ob_1", horizon=12),
            _signal("ob_2", horizon=6),
        ],
    }
    out = attach_combination_to_state(state, regime="trending")
    assert out["alpha_combination"] is None
    # fail-closed: other state fields untouched
    assert out["symbol"] == "BTC/USDT"
    assert len(out["alpha_signals"]) == 2


def test_helper_matches_pure_function() -> None:
    signals = [
        _signal("ob_1", composite_factor_score=2.0),
        _signal("ob_2", composite_factor_score=4.0),
    ]
    pure = combine_alpha_signals(signals=signals, regime="trending")
    state: dict = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": signals,
    }
    out = attach_combination_to_state(state, regime="trending")
    assert out["alpha_combination"] == pure.to_dict()


@pytest.mark.asyncio
async def test_production_path_combination_attached(tmp_path) -> None:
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
    assert combo is not None
    assert combo["state"] == "combined"
    assert combo["selected_alpha_refs"] == [alpha_ref]
    assert "expected_edge_bps" not in combo
    # advisory only: intent fields unchanged (single alpha_ref from C1)
    if result.intent is not None:
        assert result.intent.symbol == "BTC/USDT"
        assert result.intent.alpha_ref == alpha_ref


@pytest.mark.asyncio
async def test_production_path_default_no_combination(tmp_path) -> None:
    from sigforge.application.factory import AnalyzeService, build_paper_app

    app = build_paper_app(
        data_dir=tmp_path / "data",
        with_execution=False,
        static_data=True,
    )
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert "alpha_combination" not in result.state
    assert "alpha_signals" not in result.state

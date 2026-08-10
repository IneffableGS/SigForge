"""Wave N P2 - Production Shadow Runtime (profile-flag wired analyze path).

Enabled profile -> real production provider -> resolver -> shadow + combination
context in real analyze runs. Default path (flag off / no provider) untouched.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.core.config.settings import (
    AnalysisProfileSettings,
    AnalysisSettings,
    SigForgeSettings,
)


def test_flag_default_false() -> None:
    assert AnalysisProfileSettings().alpha_runtime_enabled is False


def _seed_shadow_profile(data_dir: Path) -> str:
    """Registry (shadow) + healthy validation + factor panel; returns alpha_ref."""
    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.alpha.production_provider import (
        _profile_config_fingerprint,
    )
    from sigforge.layer7_evolution.alpha.signal_production import (
        build_alpha_ref,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    factor_sets = ["technical", "derivatives", "orderbook"]
    alpha_ref = build_alpha_ref(
        hypothesis_id="ob_alpha_v1",
        symbol="BTC/USDT",
        horizon=12,
        config_fingerprint=_profile_config_fingerprint(factor_sets),
    )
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
        reason="production pipeline promotion",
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
    store = FactorPanelStore(data_dir / "factor_panel.db")
    store.upsert_factors(
        ts="2026-08-10T00:00:00Z",
        exchange="binance_futures",
        symbol="BTC/USDT",
        factors={
            "ob_imbalance": 0.5,
            "ob_microprice_dev": 20.0,
            "ob_spread_bps": -2.0,
            "ob_depth_slope": 0.6,
            "ob_tob_concentration": 0.3,
        },
    )
    return alpha_ref


def _enabled_settings() -> SigForgeSettings:
    return SigForgeSettings(
        analysis=AnalysisSettings(
            default_profile="alpha_research",
            profiles={
                "alpha_research": AnalysisProfileSettings(
                    alpha_runtime_enabled=True,
                    factor_sets=["technical", "derivatives", "orderbook"],
                )
            },
        )
    )


@pytest.mark.asyncio
async def test_production_shadow_runtime_enabled(tmp_path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_shadow_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=False,
        static_data=True,
        settings=_enabled_settings(),
    )
    result = await AnalyzeService(app).analyze(
        "BTC/USDT",
        profile="alpha_research",
    )
    assert result.state.get("alpha_signals")
    assert result.state.get("alpha_shadow") is not None
    combo = result.state.get("alpha_combination")
    assert combo is not None
    assert combo["state"] == "combined"
    assert combo["selected_alpha_refs"] == [alpha_ref]
    if result.intent is not None:
        assert result.intent.alpha_ref == alpha_ref


@pytest.mark.asyncio
async def test_production_shadow_runtime_default_off(tmp_path) -> None:
    """No profile flag: default analyze path has no alpha context."""
    data_dir = tmp_path / "data"
    _seed_shadow_profile(data_dir)
    app = build_paper_app(
        data_dir=data_dir,
        with_execution=False,
        static_data=True,
    )
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert "alpha_signals" not in result.state
    assert "alpha_shadow" not in result.state
    assert "alpha_combination" not in result.state

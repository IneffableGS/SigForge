"""Phase B2 - Production Alpha Signal Pipeline: resolver wiring.

``build_alpha_runtime_resolver`` production path against real profile stores:
registry/health/decay/evidence gating; rejected signals never reach the
decision shadow.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest


def _seed_profile(tmp_path: Path, *, state: str = "shadow", health_ok: bool = True):
    """Seed a real profile data dir: registry + validation evidence."""
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    gov = tmp_path / "model_governance"
    registry = AlphaLifecycleRegistry(gov / "alpha_registry.db")
    record = registry.register(
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        hypothesis_id="ob_alpha_v1",
        model_id="",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
        generation_run_id="gen_x",
        closure_receipt="fc_y",
    )
    if state == "shadow":
        registry.append_event(
            alpha_ref=record.alpha_ref,
            from_state="research",
            to_state="shadow",
            reason="production pipeline promotion",
            operator="test",
            human_approved=True,
            evidence_refs={"ic_envelope": "fp_abc"},
        )
    eval_ledger = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    eval_ledger.append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": "ob_alpha_v1",
            "ic_mean": 0.08 if health_ok else -0.05,
            "ic_ir": 0.9 if health_ok else -0.4,
            "stability": 0.8 if health_ok else 0.2,
            "walk_forward_passed": health_ok,
            "decay": 0.1 if health_ok else 0.9,
            "timestamp": "2026-08-10T00:00:00Z",
        },
    )
    return record


def _signal(alpha_ref: str) -> SimpleNamespace:
    from sigforge.layer7_evolution.alpha.signal_production import (
        ProductionAlphaSignal,
    )

    return ProductionAlphaSignal(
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


def test_build_resolver_eligible_signal_attaches_shadow(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
        attach_resolved_alpha,
    )
    from sigforge.layer7_evolution.alpha.runtime_factory import (
        build_alpha_runtime_resolver,
    )

    record = _seed_profile(tmp_path)
    app = SimpleNamespace(data_dir=str(tmp_path))
    resolver = build_alpha_runtime_resolver(
        app,
        lambda _symbol, _horizon, _regime: [_signal(record.alpha_ref)],
        symbol="BTC/USDT",
        horizon=12,
        mode="shadow",
    )
    resolved = resolver("BTC/USDT", "trending")
    assert resolved.eligible
    assert resolved.eligible[0]["alpha_ref"] == record.alpha_ref
    state: dict = {"symbol": "BTC/USDT", "regime": "trending"}
    attach_resolved_alpha(state, resolved)
    assert state["alpha_signals"]
    assert state["alpha_shadow"] is not None


@pytest.mark.parametrize(
    ("state", "health_ok"),
    [
        ("research", True),
        ("shadow", False),
    ],
)
def test_build_resolver_fail_closed(tmp_path: Path, state: str, health_ok: bool) -> None:
    from sigforge.layer7_evolution.alpha.runtime_factory import (
        build_alpha_runtime_resolver,
    )

    record = _seed_profile(tmp_path, state=state, health_ok=health_ok)
    app = SimpleNamespace(data_dir=str(tmp_path))
    resolver = build_alpha_runtime_resolver(
        app,
        lambda _symbol, _horizon, _regime: [_signal(record.alpha_ref)],
        symbol="BTC/USDT",
        horizon=12,
        mode="shadow",
    )
    resolved = resolver("BTC/USDT", "trending")
    assert not resolved.eligible
    assert any(
        entry["alpha_ref"] == record.alpha_ref for entry in resolved.rejected
    )


def test_build_resolver_symbol_mismatch_rejected(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.runtime_factory import (
        build_alpha_runtime_resolver,
    )

    record = _seed_profile(tmp_path)
    app = SimpleNamespace(data_dir=str(tmp_path))
    resolver = build_alpha_runtime_resolver(
        app,
        lambda _symbol, _horizon, _regime: [_signal(record.alpha_ref)],
        symbol="BTC/USDT",
        horizon=12,
        mode="shadow",
    )
    resolved = resolver("ETH/USDT", "trending")
    assert not resolved.eligible
    assert any(
        entry["alpha_ref"] == record.alpha_ref for entry in resolved.rejected
    )


def test_build_resolver_missing_registry_fail_closed(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.runtime_factory import (
        build_alpha_runtime_resolver,
    )

    app = SimpleNamespace(data_dir=str(tmp_path / "empty"))
    resolver = build_alpha_runtime_resolver(
        app,
        lambda _symbol, _horizon, _regime: [_signal("ob_any")],
        symbol="BTC/USDT",
        horizon=12,
        mode="shadow",
    )
    resolved = resolver("BTC/USDT", "trending")
    assert not resolved.eligible
    assert any("registry" in str(r) for entry in resolved.rejected for r in entry["reasons"])

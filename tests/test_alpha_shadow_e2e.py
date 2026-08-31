"""C3.5 — Alpha Runtime Shadow E2E: authority→resolver→gate→evaluation→evidence→telemetry.

Reuses the real profile seeding from the resolver wiring tests; no execution,
no synthetic evidence, no Frozen Zone change.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from tests.test_alpha_runtime_resolver_wiring import _seed_profile, _signal


def test_shadow_chain_reaches_telemetry(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
        attach_resolved_alpha,
    )
    from sigforge.layer7_evolution.alpha.runtime_factory import (
        build_alpha_runtime_resolver,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.observability.ledger_metrics import latest_validation_stats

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
    assert state["alpha_shadow"] is not None

    # Telemetry reads the same real evidence the gate consumed (no synthetic).
    ledger = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    stats = latest_validation_stats(ledger)
    assert stats["ic"] == 0.08
    assert stats["ic_ir"] == 0.9
    assert stats["decay_halflife_days"] == 0.1


def test_shadow_gate_rejects_unhealthy_evidence(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.runtime_factory import (
        build_alpha_runtime_resolver,
    )

    record = _seed_profile(tmp_path, health_ok=False)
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
    assert resolved.rejected

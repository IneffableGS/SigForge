"""Wave I P1: alpha runtime resolver - governance filtering, no signal invention."""

from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
    assess_alpha_decay,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
    build_alpha_health,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
    AlphaRuntimeResolver,
    ResolvedAlphaSignals,
    alpha_passes_gate,
    attach_resolved_alpha,
    is_live_eligible,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput


def _signal(alpha_ref: str) -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol="BTC/USDT",
        horizon=6,
        expected_edge_bps=2.5,
        composite_factor_score=1.2,
        regime="trending",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
        model_id="model_a",
        hypothesis_id="H01",
    )


def _registry(tmp_path: Path) -> AlphaLifecycleRegistry:
    registry = AlphaLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    registry.append_event(
        alpha_ref="ob_1",
        from_state="research",
        to_state="shadow",
        reason="r",
        operator="ops",
        human_approved=True,
    )
    registry.append_event(
        alpha_ref="ob_1",
        from_state="shadow",
        to_state="live",
        reason="healthy",
        operator="ops",
        human_approved=True,
    )
    return registry


def _healthy() -> object:
    return build_alpha_health(
        alpha_ref="ob_1",
        validation={
            "ic_mean": 0.05,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
        },
        runtime={"win_rate": 0.6, "avg_pnl": 0.01, "coverage_ratio": 0.8},
        decay=0.1,
    )


def _no_breach() -> object:
    return assess_alpha_decay(alpha_ref="ob_1", decay=0.1, threshold=0.5)


def test_resolver_returns_provider_signal_identity(tmp_path) -> None:
    registry = _registry(tmp_path)
    signal = _signal("ob_1")
    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=lambda ref: _healthy(),
        decay_provider=lambda ref: _no_breach(),
        signal_provider=lambda ref: signal,
    )
    resolved = resolver.resolve(["ob_1"], symbol="BTC/USDT", regime="trending")
    assert len(resolved.eligible) == 1
    assert resolved.eligible[0]["alpha_ref"] == "ob_1"
    assert resolved.eligible[0]["signal"] is signal  # identity preserved, not rebuilt
    assert len(resolved.rejected) == 0


def test_resolver_rejects_non_live_state(tmp_path) -> None:
    registry = _registry(tmp_path)
    # register a second alpha that stays in research
    registry.register(
        alpha_ref="ob_2",
        hypothesis_id="H02",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=lambda ref: _healthy(),
        decay_provider=lambda ref: _no_breach(),
        signal_provider=lambda ref: _signal(ref),
    )
    resolved = resolver.resolve(["ob_2"], symbol="BTC/USDT", regime="trending")
    assert len(resolved.eligible) == 0
    assert resolved.rejected[0]["alpha_ref"] == "ob_2"
    assert any("state" in r for r in resolved.rejected[0]["reasons"])


def test_resolver_rejects_unhealthy_breach_and_missing_signal(tmp_path) -> None:
    registry = _registry(tmp_path)
    unhealthy = build_alpha_health(
        alpha_ref="ob_1",
        validation={
            "ic_mean": -0.01,
            "ic_ir": 0.1,
            "stability": 0.1,
            "walk_forward_passed": False,
        },
        runtime={"win_rate": 0.4, "avg_pnl": -0.02, "coverage_ratio": 0.3},
        decay=0.6,
    )
    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=lambda ref: unhealthy,
        decay_provider=lambda ref: assess_alpha_decay(alpha_ref="ob_1", decay=0.8),
        signal_provider=lambda ref: None,
    )
    resolved = resolver.resolve(["ob_1"], symbol="BTC/USDT", regime="trending")
    assert len(resolved.eligible) == 0
    reasons = " ".join(resolved.rejected[0]["reasons"])
    assert "health" in reasons
    assert "decay" in reasons


def test_resolver_rejects_missing_signal_from_production_chain(tmp_path) -> None:
    registry = _registry(tmp_path)
    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=lambda ref: _healthy(),
        decay_provider=lambda ref: _no_breach(),
        signal_provider=lambda ref: None,
    )
    resolved = resolver.resolve(["ob_1"], symbol="BTC/USDT", regime="trending")
    assert len(resolved.eligible) == 0
    assert "no signal from production chain" in resolved.rejected[0]["reasons"]


def test_resolver_mode_shadow_allows_shadow(tmp_path) -> None:
    registry = _registry(tmp_path)
    # move ob_1 back? instead add a shadow-only alpha
    registry.register(
        alpha_ref="ob_shadow",
        hypothesis_id="H03",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    registry.append_event(
        alpha_ref="ob_shadow",
        from_state="research",
        to_state="shadow",
        reason="r",
        operator="ops",
        human_approved=True,
    )
    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=lambda ref: _healthy(),
        decay_provider=lambda ref: _no_breach(),
        signal_provider=lambda ref: _signal(ref),
    )
    live_resolved = resolver.resolve(
        ["ob_shadow"], symbol="BTC/USDT", regime="trending", mode="live"
    )
    assert len(live_resolved.eligible) == 0
    shadow_resolved = resolver.resolve(
        ["ob_shadow"], symbol="BTC/USDT", regime="trending", mode="shadow"
    )
    assert len(shadow_resolved.eligible) == 1


def test_resolver_empty_candidates_fail_closed(tmp_path) -> None:
    registry = _registry(tmp_path)
    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=lambda ref: _healthy(),
        decay_provider=lambda ref: _no_breach(),
        signal_provider=lambda ref: _signal(ref),
    )
    resolved = resolver.resolve([], symbol="BTC/USDT", regime="trending")
    assert len(resolved.eligible) == 0
    assert len(resolved.rejected) == 0


def test_live_eligibility_and_gate() -> None:
    el = is_live_eligible(
        "ob_1", state="live", health=_healthy(), decay=_no_breach(), evidence_present=True
    )
    assert el.eligible is True
    blocked = is_live_eligible(
        "ob_1", state="live", health=_healthy(), decay=_no_breach(), evidence_present=False
    )
    assert blocked.eligible is False
    assert any("evidence" in r for r in blocked.reasons)
    assert alpha_passes_gate(_healthy(), _no_breach()) is True


def test_attach_resolved_alpha_eligible() -> None:
    signal = _signal("ob_1")
    resolved = ResolvedAlphaSignals(
        symbol="BTC/USDT",
        regime="trending",
        mode="live",
        eligible=({"alpha_ref": "ob_1", "signal": signal},),
        rejected=(),
    )
    state = {"symbol": "BTC/USDT", "regime": "trending"}
    attach_resolved_alpha(state, resolved)
    assert state["alpha_signals"] == [signal]
    assert "alpha_shadow" in state
    assert state["alpha_resolved"]["eligible"][0]["alpha_ref"] == "ob_1"


def test_attach_resolved_alpha_empty_eligible_advisory_only() -> None:
    resolved = ResolvedAlphaSignals(
        symbol="BTC/USDT",
        regime="trending",
        mode="live",
        eligible=(),
        rejected=({"alpha_ref": "ob_2", "reasons": ["state not live"]},),
    )
    state = {"symbol": "BTC/USDT", "regime": "trending"}
    attach_resolved_alpha(state, resolved)
    assert "alpha_resolved" in state
    assert "alpha_signals" not in state  # no eligible -> no signals (fail-closed)
    assert "alpha_shadow" not in state


def test_cli_alpha_runtime_resolve(tmp_path, capsys) -> None:
    import json

    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    registry = _registry(tmp_path)
    db = data_dir / "model_governance" / "alpha_registry.db"
    assert db.exists()
    before = db.read_bytes()
    signal = _signal("ob_1")
    rc = cli_main(
        [
            "admin",
            "alpha-runtime-resolve",
            "--candidate-refs",
            "ob_1",
            "--mode",
            "live",
            "--symbol",
            "BTC/USDT",
            "--regime",
            "trending",
            "--signals-json",
            json.dumps({"ob_1": signal.to_dict()}),
            "--health-json",
            json.dumps(
                {
                    "ob_1": {
                        "validation": {
                            "ic_mean": 0.05,
                            "ic_ir": 0.9,
                            "stability": 0.8,
                            "walk_forward_passed": True,
                        },
                        "runtime": {
                            "win_rate": 0.6,
                            "avg_pnl": 0.01,
                            "coverage_ratio": 0.8,
                        },
                        "decay": 0.1,
                    }
                }
            ),
            "--decay-json",
            json.dumps({"ob_1": {"decay": 0.1, "threshold": 0.5}}),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["eligible"][0]["alpha_ref"] == "ob_1"
    assert db.read_bytes() == before  # read-only
    assert not (Path("data") / "model_governance").exists()

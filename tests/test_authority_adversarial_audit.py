"""P3-4: repo-wide authority/bypass adversarial audit (static, read-only)."""

from __future__ import annotations

from pathlib import Path


def _read(rel: str) -> str:
    return (Path(rel)).read_text(encoding="utf-8")


def test_no_force_open_bypass_anywhere_in_application() -> None:
    trade_src = _read("src/sigforge/application/trade_service.py")
    assert "force_open" not in trade_src
    assert "_force_open_intent" not in trade_src
    for path in Path("src/sigforge/application").rglob("*.py"):
        if "first_live_probe" in path.read_text(encoding="utf-8"):
            raise AssertionError(f"application imports first_live_probe: {path}")


def test_candidate_gate_is_unconditional_and_single_authority() -> None:
    trade_src = _read("src/sigforge/application/trade_service.py")
    assert "candidate_mainline_blocks_execution(\n            authorization_verdict=" in trade_src
    assert "universe_to_candidate_v0" not in trade_src
    lifecycle_src = _read("src/sigforge/application/candidate_lifecycle.py")
    assert "authorization_verdict != \"READY\"" in lifecycle_src


def test_strategy_engine_is_sole_intent_producer_when_certified() -> None:
    trade_src = _read("src/sigforge/application/trade_service.py")
    assert "StrategyIntentResolver" in trade_src
    assert "strategy_decision_to_intent" in _read(
        "src/sigforge/application/strategy_engine/strategy_intent_resolver.py"
    )


def test_sizing_is_risk_budget_single_authority() -> None:
    engine_src = _read("src/sigforge/layer5_execution/portfolio/engine.py")
    assert "risk_budget_position_size" in engine_src
    assert "equity_pct_v0" in engine_src  # backtest-only explicit path
    assert "method == \"equity_pct_v0\"" in engine_src


def test_position_manager_is_sole_lifecycle_and_exit_authority() -> None:
    controller = _read("src/sigforge/application/strategy_engine/exit_controller.py")
    triggers = _read("src/sigforge/application/strategy_engine/exit_triggers.py")
    assert "request_exit" in controller
    assert "execute_reduce_only_close" in controller
    assert "run_exit_checks" in triggers
    assert "lifecycle_observer" in _read("src/sigforge/layer5_execution/protector.py")
    assert "run_periodic_lifecycle_exit_checks" in _read(
        "src/sigforge/application/trading_runtime.py"
    )


def test_research_governance_wired_into_runners() -> None:
    validation = _read("src/sigforge/layer7_evolution/research/validation.py")
    assert "governance_meta" in validation
    assert "dataset_fingerprint" in validation
    for wave in ("mean_reversion_cost_sensitivity.py", "funding_rank_carry.py", "regime_threshold_calibration.py"):
        src = _read(f"src/sigforge/layer7_evolution/research/{wave}")
        assert "append_governance(" in src

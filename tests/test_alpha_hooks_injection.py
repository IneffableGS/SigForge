"""OI-13: the decision layer orchestrator reaches the layer7 alpha runtime only through injected hooks."""

import ast
from pathlib import Path

import pytest

from sigforge.application.alpha_hooks import Layer7AlphaHooks, load_offline_sizing_multiplier
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.alpha_hooks import AlphaHooksMissing, require_alpha_hooks
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from tests.test_decision_orchestrator import _bullish_inputs

SRC = Path(__file__).resolve().parents[1] / "src" / "sigforge"


class _RecordingHooks:
    def __init__(self):
        self.calls = []

    def propagate_alpha_ref(self, intent, *, symbol, alpha_signals, resolved):
        self.calls.append("propagate")
        return intent

    def attach_alpha_shadow(self, state, alpha_signals):
        self.calls.append("shadow")
        state["alpha_shadow"] = "x"

    def attach_resolved_alpha(self, state, resolved):
        self.calls.append("resolved")

    def attach_routed_combination_to_state(self, state, *, regime):
        self.calls.append("combination")


def test_missing_hooks_fail_closed():
    with pytest.raises(AlphaHooksMissing):
        require_alpha_hooks(None)
    hooks = _RecordingHooks()
    assert require_alpha_hooks(hooks) is hooks


@pytest.mark.asyncio
async def test_alpha_signals_without_hooks_raise_instead_of_being_dropped():
    snapshot, forecast, research = _bullish_inputs()
    with pytest.raises(AlphaHooksMissing):
        await DecisionOrchestrator().analyze("BTC/USDT", snapshot, forecast, research, publish=False,
                                             alpha_signals=["sig"])


@pytest.mark.asyncio
async def test_injected_hooks_receive_the_alpha_context():
    snapshot, forecast, research = _bullish_inputs()
    hooks = _RecordingHooks()
    state, _ = await DecisionOrchestrator(alpha_hooks=hooks).analyze(
        "BTC/USDT", snapshot, forecast, research, publish=False, alpha_signals=["sig"])
    assert "shadow" in hooks.calls and "combination" in hooks.calls
    assert state["alpha_shadow"] == "x"


@pytest.mark.asyncio
async def test_no_alpha_context_needs_no_hooks():
    snapshot, forecast, research = _bullish_inputs()
    state, _ = await DecisionOrchestrator().analyze("BTC/USDT", snapshot, forecast, research, publish=False)
    assert "alpha_signals" not in state


def test_offline_sizing_requires_a_loader(tmp_path):
    with pytest.raises(ValueError, match="offline_sizing_loader"):
        PortfolioManagerAgent(offline_sizing_enabled=True)
    pm = PortfolioManagerAgent(offline_sizing_enabled=True, offline_sizing_path=str(tmp_path / "p.json"),
                               offline_sizing_loader=lambda path: 0.5)
    assert pm._offline_size_multiplier() == 0.5
    assert PortfolioManagerAgent()._offline_size_multiplier() == 1.0


def test_layer7_hooks_delegate_to_the_alpha_runtime(monkeypatch):
    import sigforge.layer7_evolution.alpha.combination as combination
    import sigforge.layer7_evolution.alpha.shadow_comparison as shadow
    import sigforge.layer7_evolution.rl.offline_sizing as offline

    seen = []
    monkeypatch.setattr(shadow, "attach_alpha_shadow", lambda state, signals: seen.append(("shadow", signals)))
    monkeypatch.setattr(combination, "attach_routed_combination_to_state",
                        lambda state, *, regime: seen.append(("combination", regime)))
    monkeypatch.setattr(offline, "load_offline_sizing_multiplier", lambda path: 0.7)
    hooks = Layer7AlphaHooks()
    hooks.attach_alpha_shadow({}, ["s"])
    hooks.attach_routed_combination_to_state({}, regime="trending")
    assert seen == [("shadow", ["s"]), ("combination", "trending")]
    assert load_offline_sizing_multiplier("p") == 0.7


def test_the_composition_root_injects_the_layer7_hooks():
    tree = ast.parse((SRC / "application" / "factory_cognitive.py").read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "DecisionOrchestrator"]
    assert len(calls) == 1
    kwargs = {k.arg: ast.unparse(k.value) for k in calls[0].keywords}
    assert kwargs["alpha_hooks"] == "Layer7AlphaHooks()"
    assert kwargs["offline_sizing_loader"] == "load_offline_sizing_multiplier"

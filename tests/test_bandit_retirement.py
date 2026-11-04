"""HG-EVOLVE-1103 D5 / OI-45: the contextual bandit no longer recommends or records.

What stays: the arm ids (evaluation ledgers reference them), the policy state model
that ``outcome_replay`` rebuilds from historical ``bandit_settled`` / ``bandit_state``
records, and the read / void / reward paths over those records.
"""
import argparse
import importlib
from types import SimpleNamespace

import pytest

import sigforge.application.decision_pipeline as decision_pipeline
from sigforge.application.factory import SigForgeApp
from sigforge.core.config.settings import ForecastSettings
from sigforge.layer7_evolution.bandit import context, policy


@pytest.mark.parametrize("module", ["recorder", "replay"])
def test_recording_and_recommending_modules_are_gone(module):
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(f"sigforge.layer7_evolution.bandit.{module}")


def test_policy_keeps_only_the_replay_state_model():
    assert not hasattr(policy.DiscountedLinUCB, "recommend")
    assert not hasattr(policy, "Recommendation")
    assert not hasattr(context, "ContextV1Provider")
    assert context.CONTEXT_DIM == 11  # dimension of historical settlement contexts


def test_runtime_recording_hooks_are_gone():
    for name in ("record_bandit_observation", "maybe_stash_bandit"):
        assert not hasattr(decision_pipeline, name)
    assert "bandit_recorder" not in SigForgeApp.__dataclass_fields__


def test_bandit_runtime_settings_are_gone():
    fields = ForecastSettings.model_fields
    for name in ("bandit_enabled", "bandit_runtime", "bandit_alpha", "bandit_gamma",
                 "bandit_lambda_return", "bandit_lambda_drawdown", "bandit_lambda_volatility",
                 "bandit_lambda_cost", "bandit_horizon_bars"):
        assert name not in fields
    # Old keys in frozen configs are ignored, not rejected.
    assert ForecastSettings(bandit_runtime={"enabled": True}, bandit_alpha=2.0).bandit_scorecard_decay == 0.9


def test_feedback_loop_scorecard_still_uses_the_configured_decay():
    from sigforge.application.factory_alpha import _build_alpha_feedback_loop

    settings = SimpleNamespace(forecast=ForecastSettings(bandit_scorecard_decay=0.5))
    loop = _build_alpha_feedback_loop(object(), settings)
    assert loop._scorecard.decay == 0.5
    assert _build_alpha_feedback_loop(None, settings) is None


def test_outcome_settle_command_is_gone():
    from sigforge.cli import alpha

    parser = argparse.ArgumentParser()
    alpha.register_parsers(parser.add_subparsers(dest="command", required=True))
    with pytest.raises(SystemExit):
        parser.parse_args(["alpha", "outcome", "settle", "--trace", "t1", "--arm", "school_livermore"])
    assert not hasattr(alpha, "cmd_alpha_outcome_settle")

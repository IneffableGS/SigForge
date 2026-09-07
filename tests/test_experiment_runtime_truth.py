"""8.4A-20: experiment-scoped runtime truth gatherer/evaluator tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.experiments.runtime_truth import (
    evaluate_runtime_truth,
    gather_experiment_runtime_truth,
)


def test_all_true_is_ok() -> None:
    result = evaluate_runtime_truth(
        account_truth=True,
        risk_truth=True,
        i1=True,
        i2=True,
        i3=True,
    )
    assert result.ok is True
    assert result.fingerprint


@pytest.mark.parametrize(
    "override",
    [
        {"account_truth": False},
        {"risk_truth": None},
        {"i1": None},
        {"i1": False},
        {"i2": None},
        {"i3": None},
    ],
)
def test_any_false_or_unknown_fails_closed(override) -> None:
    kwargs = dict(
        account_truth=True,
        risk_truth=True,
        i1=True,
        i2=True,
        i3=True,
    )
    kwargs.update(override)
    result = evaluate_runtime_truth(**kwargs)
    assert result.ok is False


def test_fingerprint_is_deterministic() -> None:
    kwargs = dict(
        account_truth=True,
        risk_truth=True,
        i1=True,
        i2=True,
        i3=True,
    )
    assert evaluate_runtime_truth(**kwargs).fingerprint == evaluate_runtime_truth(
        **kwargs
    ).fingerprint


def _pipeline() -> SimpleNamespace:
    return SimpleNamespace(
        mode="live",
        trading_context=SimpleNamespace(trading_state="normal"),
        submission_ledger=SimpleNamespace(states=lambda: []),
        position_sync=SimpleNamespace(
            recovery_state="synced", opens_blocked=False
        ),
    )


def _recovery_ok() -> dict:
    return {"phase": "ready", "truth_verified": True}


async def _risk_ok(_app) -> dict:
    return {"kind": "noop"}


@pytest.mark.asyncio
async def test_gather_uses_real_sources() -> None:
    app = SimpleNamespace(pipeline=_pipeline())
    result = await gather_experiment_runtime_truth(
        app,
        recovery_fn=lambda _a: _recovery_ok(),
        risk_fn=_risk_ok,
    )
    assert result.ok is True
    assert result.account_truth is True
    assert result.i1 is True
    assert result.i2 is True
    assert result.i3 is True


@pytest.mark.asyncio
async def test_gather_unknown_when_truth_missing() -> None:
    app = SimpleNamespace(pipeline=_pipeline())
    result = await gather_experiment_runtime_truth(
        app,
        recovery_fn=lambda _a: {"phase": "blocked", "truth_verified": False},
        risk_fn=_risk_ok,
    )
    assert result.ok is False
    assert result.account_truth is False

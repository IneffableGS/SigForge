"""Emergency gate blocks promote when promotion_locked."""

import pytest

from sigforge.application.emergency_gate import activate_emergency
from sigforge.application.mode_runtime import ModeRuntime, PromoteRejected
from sigforge.contracts.trading_context import TradingMode
from sigforge.core.config.settings import EnvSettings, ExecutionSettings, SigForgeSettings


def _runtime(mode: str = "paper") -> ModeRuntime:
    settings = SigForgeSettings(
        execution=ExecutionSettings(mode_runtime_v0=True),
    )
    env = EnvSettings(api_key="k", api_secret="s")
    return ModeRuntime(settings=settings, env=env, mode=mode)


def test_promote_rejected_when_promotion_locked():
    runtime = _runtime("paper")
    ctx = runtime.context
    activate_emergency(ctx, reason="test emergency")
    runtime._sync_pipeline(ctx)

    with pytest.raises(PromoteRejected, match="promotion_locked"):
        runtime.promote(TradingMode.TESTNET, confirm="PROMOTE_TO_TESTNET")

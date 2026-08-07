"""Phase 2b: ModeRuntime readiness enforces environment consistency."""

from __future__ import annotations

import pytest

from sigforge.application.mode_runtime import ModeRuntime
from sigforge.contracts.trading_context import TradingMode
from sigforge.core.config.binance_env import BinanceEnvironment
from sigforge.core.config.settings import EnvSettings, ExecutionSettings, SigForgeSettings


def _runtime(*, environment: BinanceEnvironment | None) -> ModeRuntime:
    return ModeRuntime(
        settings=SigForgeSettings(
            execution=ExecutionSettings(mode_runtime_v0=True),
            live_capital_min_usdt=100.0,
            live_capital_max_usdt=2000.0,
        ),
        env=EnvSettings(api_key="k", api_secret="s", testnet=True),
        mode=TradingMode.PAPER,
        environment=environment,
    )


def test_demo_environment_allows_testnet_promote():
    rt = _runtime(environment=BinanceEnvironment.DEMO)
    report = rt.check_readiness(TradingMode.TESTNET)
    env_checks = [c for c in report.checks if c.name == "environment"]
    assert env_checks and env_checks[0].ok


def test_demo_environment_blocks_live_promote():
    rt = _runtime(environment=BinanceEnvironment.DEMO)
    report = rt.check_readiness(TradingMode.LIVE)
    env_checks = [c for c in report.checks if c.name == "environment"]
    assert env_checks and not env_checks[0].ok
    assert "demo" in env_checks[0].message


def test_mainnet_environment_allows_live_promote():
    rt = _runtime(environment=BinanceEnvironment.MAINNET)
    report = rt.check_readiness(TradingMode.LIVE)
    env_checks = [c for c in report.checks if c.name == "environment"]
    assert env_checks and env_checks[0].ok


def test_no_environment_keeps_legacy_behavior():
    rt = _runtime(environment=None)
    report = rt.check_readiness(TradingMode.TESTNET)
    env_checks = [c for c in report.checks if c.name == "environment"]
    # Legacy callers have no environment check (backward compatible).
    assert not env_checks

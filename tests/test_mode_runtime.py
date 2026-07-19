"""WP-06: ModeRuntime — assemble TradingContext; promote/demote gates."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.mode_runtime import (
    ModeRuntime,
    ModeTransitionError,
    PromoteRejected,
    confirm_token_for,
)
from sigforge.contracts.trading_context import TradingMode
from sigforge.contracts.trading_state import TradingState
from sigforge.core.config.settings import EnvSettings, ExecutionSettings, SigForgeSettings
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.event_store import SQLiteEventStore
from sigforge.persistence.repository import Repository
from tests.integration.spine_fixtures import make_limits


def _settings(*, mode_runtime_v0: bool = True, **exec_overrides) -> SigForgeSettings:
    execution = ExecutionSettings(mode_runtime_v0=mode_runtime_v0, **exec_overrides)
    return SigForgeSettings(
        execution=execution,
        live_capital_min_usdt=100.0,
        live_capital_max_usdt=500.0,
    )


def _env(*, configured: bool = True) -> EnvSettings:
    if configured:
        return EnvSettings(api_key="k", api_secret="s", testnet=True)
    return EnvSettings(api_key="", api_secret="", testnet=True)


def test_mode_runtime_flag_default_off() -> None:
    assert ExecutionSettings().mode_runtime_v0 is False


def test_build_context_paper_matrix() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.PAPER)
    ctx = rt.build_context()
    assert ctx.mode == TradingMode.PAPER
    assert ctx.venue == "fake"
    assert ctx.allow_real_order is False
    assert ctx.kill_switch is False
    assert ctx.trading_state == TradingState.NORMAL
    assert ctx.risk_profile == "paper_default"
    assert ctx.approval_policy == "paper_auto"
    assert ctx.execution_backend.value == "native"


def test_build_context_testnet_matrix() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.TESTNET)
    ctx = rt.build_context()
    assert ctx.mode == TradingMode.TESTNET
    assert ctx.venue == "binance_testnet"
    assert ctx.allow_real_order is True
    assert ctx.risk_profile == "testnet_default"
    assert ctx.approval_policy == "testnet_hitl"
    assert ctx.capital_limit.min_usdt == Decimal("100")
    assert ctx.capital_limit.max_usdt == Decimal("500")


def test_build_context_live_matrix() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.LIVE)
    ctx = rt.build_context()
    assert ctx.mode == TradingMode.LIVE
    assert ctx.venue == "binance_live"
    assert ctx.allow_real_order is True
    assert ctx.risk_profile == "live_default"
    assert ctx.approval_policy == "live_hitl"


def test_promote_requires_explicit_confirm() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.PAPER)
    with pytest.raises(PromoteRejected, match="confirm"):
        rt.promote(TradingMode.TESTNET, confirm="yes")


def test_promote_rejects_without_api_keys() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(configured=False), mode=TradingMode.PAPER)
    with pytest.raises(PromoteRejected, match="api.?key|keys"):
        rt.promote(
            TradingMode.TESTNET,
            confirm=confirm_token_for(TradingMode.TESTNET),
        )


def test_promote_rejects_when_kill_switch_on() -> None:
    rt = ModeRuntime(
        settings=_settings(),
        env=_env(),
        mode=TradingMode.PAPER,
        kill_switch=True,
    )
    with pytest.raises(PromoteRejected, match="kill_switch"):
        rt.promote(
            TradingMode.TESTNET,
            confirm=confirm_token_for(TradingMode.TESTNET),
        )


def test_promote_paper_to_testnet_ok() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.PAPER)
    ctx = rt.promote(
        TradingMode.TESTNET,
        confirm=confirm_token_for(TradingMode.TESTNET),
    )
    assert rt.mode == TradingMode.TESTNET
    assert ctx.mode == TradingMode.TESTNET
    assert ctx.venue == "binance_testnet"
    assert ctx.allow_real_order is True


def test_promote_skips_levels() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.PAPER)
    with pytest.raises(ModeTransitionError, match="step|adjacent|skip"):
        rt.promote(
            TradingMode.LIVE,
            confirm=confirm_token_for(TradingMode.LIVE),
        )


def test_demote_never_deletes_fills_or_ledger(tmp_path: Path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    assert repo.record_fill(
        fill_id="fill-wp06-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.01"),
        price=Decimal("100"),
        intent_type="OPEN_LONG",
        trace_id="trace-wp06",
    )
    assert len(repo.list_fills()) == 1

    ledger = DecisionLedger(tmp_path / "ledger.db")
    ledger.append(
        correlation_id="corr-wp06",
        stage="trade_intent",
        payload={"symbol": "BTC/USDT"},
    )
    store = SQLiteEventStore(tmp_path / "events.db")
    asyncio.run(
        store.append(
            Event(
                event_type=EventType.TRADE_INTENT,
                trace_id="trace-wp06",
                source="wp06",
                payload={"symbol": "BTC/USDT"},
            )
        )
    )

    rt = ModeRuntime(
        settings=_settings(),
        env=_env(),
        mode=TradingMode.TESTNET,
        repository=repo,
        decision_ledger=ledger,
        event_store=store,
    )
    ctx = rt.demote(TradingMode.PAPER)
    assert ctx.mode == TradingMode.PAPER
    assert ctx.allow_real_order is False

    fills_after = repo.list_fills()
    assert len(fills_after) == 1
    assert fills_after[0]["fill_id"] == "fill-wp06-1"

    stages = ledger.get_chain("corr-wp06")
    assert any(s.get("stage") == "trade_intent" for s in stages)

    events = asyncio.run(store.by_trace("trace-wp06"))
    assert len(events) >= 1


def test_demote_cannot_promote() -> None:
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.PAPER)
    with pytest.raises(ModeTransitionError):
        rt.demote(TradingMode.TESTNET)


def test_bind_pipeline_injects_context(tmp_path: Path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    pipe = ExecutionPipeline(
        FakeExchange(),
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        mode="paper",
    )
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.PAPER)
    ctx = rt.bind_pipeline(pipe)
    assert pipe.trading_context is ctx
    assert pipe.mode == "paper"
    assert pipe.trading_context.venue == "fake"


def test_paper_app_mode_runtime_passes_keys_readiness_for_testnet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """build_paper_app must bind ModeRuntime with env so promote keys check can pass."""
    from sigforge.application.factory import build_paper_app

    monkeypatch.setattr(
        "sigforge.application.factory.load_env_settings",
        lambda: _env(configured=True),
    )
    app = build_paper_app(
        data_dir=tmp_path / "paper-keys",
        with_execution=True,
        static_data=True,
        settings=_settings(mode_runtime_v0=True),
    )
    assert app.mode_runtime is not None
    report = app.mode_runtime.check_readiness(TradingMode.TESTNET)
    assert report.ok, [c for c in report.checks if not c.ok]
    keys = next(c for c in report.checks if c.name == "api_keys")
    assert keys.ok

    ctx = app.mode_runtime.promote(
        TradingMode.TESTNET,
        confirm=confirm_token_for(TradingMode.TESTNET),
    )
    assert ctx.mode == TradingMode.TESTNET
    assert ctx.venue == "binance_testnet"
    # WP-07: no Fake→Binance hot-swap on promote.
    assert isinstance(app.pipeline.exchange, FakeExchange)

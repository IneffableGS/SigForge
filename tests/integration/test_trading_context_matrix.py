"""T2: TradingContext matrix — paper Fake / testnet mock (WP-06)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.factory import build_paper_app
from sigforge.application.mode_runtime import ModeRuntime, confirm_token_for
from sigforge.contracts.intent import IntentType
from sigforge.contracts.trading_context import TradingMode
from sigforge.core.config.settings import EnvSettings, ExecutionSettings, SigForgeSettings
from sigforge.layer5_execution.approval_policy import requires_approval, should_auto_confirm
from sigforge.layer5_execution.exchange.fake import FakeExchange


def _settings(**exec_kw) -> SigForgeSettings:
    return SigForgeSettings(
        execution=ExecutionSettings(
            mode_runtime_v0=True,
            approval_expired_v0=True,
            auto_confirm_modes=["paper"],
            **exec_kw,
        ),
        live_capital_min_usdt=100.0,
        live_capital_max_usdt=500.0,
    )


def _env() -> EnvSettings:
    return EnvSettings(api_key="k", api_secret="s", testnet=True)


@pytest.mark.m1_m5_integration
def test_t2_paper_context_uses_fake_exchange(tmp_path: Path) -> None:
    settings = _settings()
    app = build_paper_app(
        data_dir=tmp_path / "paper",
        with_execution=True,
        static_data=True,
        settings=settings,
        balance_usdt=Decimal("10000"),
        prices={"BTC/USDT": Decimal("160")},
    )
    assert app.pipeline is not None
    assert isinstance(app.pipeline.exchange, FakeExchange)
    ctx = app.pipeline.trading_context
    assert ctx is not None
    assert ctx.mode == TradingMode.PAPER
    assert ctx.venue == "fake"
    assert ctx.allow_real_order is False
    assert app.pipeline.mode == "paper"
    assert app.mode == "paper"


@pytest.mark.m1_m5_integration
def test_t2_testnet_context_mock_hitl_matrix() -> None:
    """Testnet context without live Binance — ModeRuntime mock assembly + HITL."""
    rt = ModeRuntime(settings=_settings(), env=_env(), mode=TradingMode.TESTNET)
    ctx = rt.build_context()
    assert ctx.mode == TradingMode.TESTNET
    assert ctx.venue == "binance_testnet"
    assert ctx.allow_real_order is True
    assert ctx.approval_policy == "testnet_hitl"

    assert requires_approval(
        IntentType.OPEN_LONG,
        mode=ctx.mode.value,
        approval_expired_v0=True,
    )
    assert not should_auto_confirm(
        IntentType.OPEN_LONG,
        mode=ctx.mode.value,
        auto_confirm_modes=["paper", "testnet"],
        approval_expired_v0=True,
    )


@pytest.mark.m1_m5_integration
def test_t2_factory_flag_off_skips_context_injection(tmp_path: Path) -> None:
    settings = SigForgeSettings(execution=ExecutionSettings(mode_runtime_v0=False))
    app = build_paper_app(
        data_dir=tmp_path / "off",
        with_execution=True,
        static_data=True,
        settings=settings,
    )
    assert app.pipeline is not None
    assert app.pipeline.trading_context is None
    assert app.pipeline.mode == "paper"


@pytest.mark.m1_m5_integration
def test_t2_demote_preserves_fills_after_promote(tmp_path: Path) -> None:
    settings = _settings()
    app = build_paper_app(
        data_dir=tmp_path / "demote",
        with_execution=True,
        static_data=True,
        settings=settings,
        balance_usdt=Decimal("10000"),
        prices={"BTC/USDT": Decimal("160")},
    )
    assert app.pipeline is not None
    assert app.repository is not None

    app.repository.record_fill(
        fill_id="fill-t2-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.01"),
        price=Decimal("160"),
        intent_type="OPEN_LONG",
        trace_id="t2-trace",
    )

    rt = ModeRuntime(
        settings=settings,
        env=_env(),
        mode=TradingMode.PAPER,
        repository=app.repository,
        event_store=app.event_store,
        decision_ledger=app.decision_ledger,
        evaluation_ledger=app.evaluation_ledger,
    )
    rt.bind_pipeline(app.pipeline)
    rt.promote(TradingMode.TESTNET, confirm=confirm_token_for(TradingMode.TESTNET))
    assert app.pipeline.mode == "testnet"
    assert app.pipeline.trading_context is not None
    assert app.pipeline.trading_context.venue == "binance_testnet"

    rt.demote(TradingMode.PAPER)
    assert app.pipeline.mode == "paper"
    assert app.pipeline.trading_context.allow_real_order is False

    fills = app.repository.list_fills()
    assert len(fills) == 1
    assert fills[0]["fill_id"] == "fill-t2-1"
    # Exchange stays Fake — no second spine / no adapter wipe on demote.
    assert isinstance(app.pipeline.exchange, FakeExchange)

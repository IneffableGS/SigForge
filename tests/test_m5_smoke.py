"""M5 smoke: paper analyze/trade under progressive flag enablement.

Default-off must match Legacy. Legal flag closures must not crash the main path.
Note: first analyze may load L2 model weights (~30–60s); keep cases few.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.factory import AnalyzeService, build_paper_app
from sigforge.application.trade_service import TradeService
from sigforge.core.config.settings import (
    AiRuntimeSettings,
    ExecutionSettings,
    SigForgeSettings,
)
from sigforge.core.events.catalog import EventType
from sigforge.layer4_decision.runtime.flags import resolve_m5_flags


def _uptrend_bars(n: int = 60) -> list[dict]:
    bars = []
    price = 100.0
    for i in range(n):
        price += 1.2
        bars.append(
            {
                "timestamp": 1_700_000_000_000 + i * 3_600_000,
                "open": price - 0.5,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price,
                "volume": 50.0,
            }
        )
    return bars


def _settings_with_ai(**ai_kwargs) -> SigForgeSettings:
    base = SigForgeSettings(
        execution=ExecutionSettings(risk_guard_v0=True, policy_spine_v1=True)
    )
    ai = AiRuntimeSettings(**ai_kwargs)
    return base.model_copy(update={"ai": ai})


def _paper_app(tmp_path, *, settings: SigForgeSettings, with_execution: bool = False):
    bars = _uptrend_bars()
    return build_paper_app(
        data_dir=tmp_path / "data",
        ohlcv_bars=bars,
        balance_usdt=Decimal("5000"),
        prices={"BTC/USDT": Decimal(str(bars[-1]["close"]))},
        with_execution=with_execution,
        static_data=True,
        settings=settings,
    )


@pytest.mark.asyncio
async def test_smoke_flags_off_analyze(tmp_path):
    """Baseline: all M5 flags off — analyze completes (Legacy path)."""
    settings = _settings_with_ai()
    flags = resolve_m5_flags(settings.ai, environ={})
    assert flags.agent_runtime is False
    app = _paper_app(tmp_path, settings=settings, with_execution=False)
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert result.trace_id
    assert result.report is not None
    assert result.report.core_conclusion.one_liner
    assert result.forecast.symbol == "BTC/USDT"


@pytest.mark.asyncio
async def test_smoke_flags_off_paper_trade(tmp_path):
    """Baseline: flags off — paper trade path must not crash."""
    settings = _settings_with_ai()
    app = _paper_app(tmp_path, settings=settings, with_execution=True)
    result = await TradeService(app).trade("BTC/USDT", auto_confirm=True)
    assert result.trace_id
    assert result.order is None
    assert "NO_CERTIFIED_CANDIDATE" in (result.message or "")
    replayed = await app.bus.replay(result.trace_id)
    # Advisory intent events may exist; no order command may ever be issued.
    assert EventType.ORDER_COMMAND_ISSUED not in {e.event_type for e in replayed}


@pytest.mark.asyncio
async def test_smoke_runtime_and_governance_analyze(tmp_path):
    settings = _settings_with_ai(
        runtime_enabled=True,
        ai_output_governance=True,
    )
    flags = resolve_m5_flags(settings.ai, environ={})
    assert flags.agent_runtime and flags.ai_output_governance
    app = _paper_app(tmp_path, settings=settings, with_execution=False)
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert result.trace_id
    assert result.report is not None
    assert app.decision._runtime_enabled() is True
    assert app.decision._ai_output_governance_on() is True


@pytest.mark.asyncio
async def test_smoke_runtime_governance_paper_trade(tmp_path):
    settings = _settings_with_ai(
        runtime_enabled=True,
        ai_output_governance=True,
    )
    app = _paper_app(tmp_path, settings=settings, with_execution=True)
    result = await TradeService(app).trade("BTC/USDT", auto_confirm=True)
    assert result.trace_id
    assert result.proposal is None
    assert "NO_CERTIFIED_CANDIDATE" in (result.message or "")


@pytest.mark.asyncio
async def test_smoke_full_legal_cognitive_stack_analyze(tmp_path):
    """Max legal cognitive stack (no Production Activate) — analyze OK."""
    settings = _settings_with_ai(
        runtime_enabled=True,
        ai_output_governance=True,
        memory_layers_enabled=True,
        agent_evaluation=True,
        evolution_propose=True,
        replay_engine=True,
    )
    flags = resolve_m5_flags(settings.ai, environ={})
    assert flags.agent_runtime
    assert flags.memory_layers
    assert flags.agent_evaluation
    assert flags.evolution_propose
    assert flags.replay_engine
    assert flags.evolution_production_activate is False
    assert flags.forced_off == ()
    app = _paper_app(tmp_path, settings=settings, with_execution=False)
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert result.trace_id
    assert result.report is not None
    assert app.decision._memory_layers_on() is True


@pytest.mark.asyncio
async def test_smoke_activate_alone_forced_off_still_analyzes(tmp_path):
    """Illegal Activate-without-Propose must force OFF and still analyze."""
    settings = _settings_with_ai(evolution_production_activate=True)
    flags = resolve_m5_flags(settings.ai, environ={})
    assert flags.evolution_production_activate is False
    assert "evolution_production_activate" in flags.forced_off
    app = _paper_app(tmp_path, settings=settings, with_execution=False)
    result = await AnalyzeService(app).analyze("BTC/USDT")
    assert result.trace_id

"""P3: exit-trigger polling wired into runtime and watchdog."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.exit_triggers import ExitTriggerEvaluator
from sigforge.application.trading_runtime import (
    build_lifecycle_authority,
    run_periodic_lifecycle_exit_checks,
)
from sigforge.application.watchdog import run_watchdog_once
from sigforge.application.watchdog import resolve_watchdog_exit_evaluator
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


class _FakeOrder:
    success = True
    order_id = "ord-1"
    amount = Decimal("5")
    fill_price = Decimal("100")
    message = "ok"


class _FakeOms:
    def __init__(self) -> None:
        self.closes: list[dict] = []

    def execute_reduce_only_close(self, **kwargs):
        self.closes.append(kwargs)
        return _FakeOrder()


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05"), risk_budget_pct=Decimal("0.01")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="x",
        strategy_source={"horizon": 1},
    )


def _evaluator_with_open(oms: _FakeOms) -> ExitTriggerEvaluator:
    ctl = ExitController(oms=oms)
    ctl.register_open_from_fill(
        position_id="p1",
        symbol="BTC/USDT",
        side="long",
        intent=_intent(),
        order_result=_FakeOrder(),
    )
    return ExitTriggerEvaluator(
        ctl,
        now_provider=lambda: datetime.now(timezone.utc) + timedelta(hours=2),
    )


def test_periodic_exit_checks_runs_and_closes() -> None:
    oms = _FakeOms()
    evaluator = _evaluator_with_open(oms)

    async def _run() -> None:
        called = {"n": 0}

        async def _sleep(_sec: int) -> None:
            called["n"] += 1
            if called["n"] >= 2:
                raise asyncio.CancelledError()

        await run_periodic_lifecycle_exit_checks(evaluator, interval_sec=60, sleep=_sleep)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_run())
    assert len(oms.closes) == 1


def test_watchdog_once_invokes_exit_checks(tmp_path) -> None:
    oms = _FakeOms()
    evaluator = _evaluator_with_open(oms)
    hb = tmp_path / "heartbeat.json"
    hb.write_text("{}", encoding="utf-8")
    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=tmp_path / "state.json",
        exit_trigger_evaluator=evaluator,
    )
    assert result.exit_checks is not None
    assert len(result.exit_checks.get("time_stops", [])) == 1
    assert len(oms.closes) == 1


def test_build_lifecycle_authority_attaches_bridge() -> None:
    protector = SimpleNamespace(emergency_flatten=SimpleNamespace())
    sf = SimpleNamespace(pipeline=SimpleNamespace(oms=_FakeOms(), protector=protector))
    _controller, evaluator = build_lifecycle_authority(sf)
    assert evaluator is not None
    assert protector.lifecycle_observer is not None


def test_watchdog_exit_evaluator_unconfigured_returns_none() -> None:
    assert resolve_watchdog_exit_evaluator(None) is None
    assert resolve_watchdog_exit_evaluator("") is None


def test_watchdog_exit_evaluator_requires_module_function() -> None:
    with pytest.raises(ValueError):
        resolve_watchdog_exit_evaluator("not-a-factory")

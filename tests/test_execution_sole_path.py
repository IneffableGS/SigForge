"""C1 U2-R (C1-FZ-002): sole execution seam contract.

Locks the target architecture: Policy Spine is the only Pipeline execution
entry; legacy native routing (_route_execution / _execute_via_order_command /
use_order_command routing) no longer exists; freqtrade bridge and native
fallback dispatch happen inside the seam; OMS.execute_intent remains an OMS
internal primitive.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _intent(intent_id: str = "u2r-1") -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="u2r",
    )


def _pipeline(
    tmp_path, *, guard: bool = True, spine: bool = True, ledger: bool = False, **kw
):  # noqa: ANN001, ANN202
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        data_dir=tmp_path,
        mode="paper",
        risk_guard_v0=guard,
        policy_spine_v1=spine,
        submission_ledger_v0=ledger,
        trading_context=make_paper_trading_context(),
        **kw,
    )
    return pipe, ex, repo


def _buys(ex: FakeExchange) -> int:
    return len([o for o in ex._orders.values() if o.get("side") == "buy"])  # noqa: SLF001


def test_legacy_route_methods_do_not_exist(tmp_path) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path)
    assert not hasattr(pipe, "_route_execution")
    assert not hasattr(pipe, "_execute_via_order_command")


def test_no_guard_no_spine_propose_fails_closed(tmp_path) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path, guard=False, spine=False)
    with pytest.raises(RuntimeError, match="no execution path configured"):
        pipe.propose(_intent())


def test_guard_without_spine_confirm_fails_closed(tmp_path) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path, guard=True, spine=False)
    prop = pipe.propose(_intent())
    assert prop.approval is not None
    res = pipe.confirm_and_execute(prop.approval.approval_id)
    assert res.success is False
    assert "policy spine required" in res.message


def test_use_order_command_no_longer_routes(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    for name, flag in (("on", True), ("off", False)):
        pipe, _, _ = _pipeline(tmp_path / name, spine=True, use_order_command=flag)
        captured: list[int] = []
        original = pipe.oms.execute_command
        monkeypatch.setattr(
            pipe.oms,
            "execute_command",
            lambda *a, **kw: (captured.append(1), original(*a, **kw))[1],
        )
        prop = pipe.propose(_intent(intent_id=f"u2r-{name}"))
        res = pipe.confirm_and_execute(prop.approval.approval_id)
        assert res.success is True
        assert len(captured) == 1


def test_native_spine_single_flight(tmp_path) -> None:  # noqa: ANN001
    pipe, ex, _ = _pipeline(tmp_path, ledger=True)
    intent = _intent(intent_id="u2r-sf")
    first_prop = pipe.propose(intent)
    first = pipe.confirm_and_execute(first_prop.approval.approval_id)
    assert first.success is True
    assert _buys(ex) == 1
    second_prop = pipe.propose(intent)
    second = pipe.confirm_and_execute(second_prop.approval.approval_id)
    assert second.success is False
    assert "[SINGLE_FLIGHT]" in second.message
    assert _buys(ex) == 1


def test_oms_execute_intent_primitive_preserved() -> None:
    from sigforge.layer5_execution.oms import OrderManagementSystem

    assert callable(OrderManagementSystem.execute_intent)

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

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


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="parity-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _pipeline(tmp_path, *, spine: bool, live_trading: bool = False):  # noqa: ANN001, ANN202
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        mode="paper",
        risk_guard_v0=True,
        policy_spine_v1=spine,
        live_trading=live_trading,
        trading_context=make_paper_trading_context(),
    )
    return pipe, ex, repo


def test_propose_parity_approval_and_risk_pre(tmp_path) -> None:  # noqa: ANN001
    guard, _, _ = _pipeline(tmp_path, spine=False)
    spine, _, _ = _pipeline(tmp_path / "spine", spine=True)
    g = guard.propose(_intent())
    s = spine.propose(_intent())
    assert g.risk_passed is True and s.risk_passed is True
    assert g.approval is not None and s.approval is not None
    assert guard._last_risk_pre.passed is spine._last_risk_pre.passed  # noqa: SLF001
    assert (  # noqa: SLF001
        guard._last_risk_pre.reason_codes == spine._last_risk_pre.reason_codes
    )


def test_confirm_parity_execution_outcome(tmp_path) -> None:  # noqa: ANN001
    guard, _, g_repo = _pipeline(tmp_path, spine=False)
    spine, _, s_repo = _pipeline(tmp_path / "spine", spine=True)
    g_prop = guard.propose(_intent())
    s_prop = spine.propose(_intent())
    g_res = guard.confirm_and_execute(g_prop.approval.approval_id)
    s_res = spine.confirm_and_execute(s_prop.approval.approval_id)
    assert g_res.success is True and s_res.success is True
    assert g_res.fill_price == s_res.fill_price
    assert g_res.amount == s_res.amount
    assert g_repo.count_open_positions() == 1
    assert s_repo.count_open_positions() == 1


def test_spine_policy_verdict_observable_fields(tmp_path) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path, spine=True)
    guard, _, _ = _pipeline(tmp_path / "guard", spine=False)
    intent = _intent()
    spine_prop = pipe.propose(intent)
    guard_prop = guard.propose(intent)
    pipe.confirm_and_execute(spine_prop.approval.approval_id)
    guard.confirm_and_execute(guard_prop.approval.approval_id)
    verdict = pipe.last_policy_verdict
    assert verdict is not None
    assert verdict.intent_id == intent.intent_id
    assert verdict.allowed is True
    assert verdict.approval_status == "confirmed"
    assert verdict.risk_pre.passed is True
    assert verdict.risk_post is not None and verdict.risk_post.passed is True
    assert verdict.sizing is not None
    # Parity: spine PolicyVerdict.sizing 必须与 guard 路径同一 guard 序列的可观察
    # sizing 结果一致（当前 fake 上下文两者均为 method='rejected'/target=None；
    # 绝对 sizing 语义属风险面，不在 G1 parity 范围内断言）。
    assert guard._last_sizing is not None  # noqa: SLF001
    assert verdict.sizing.method == guard._last_sizing.method  # noqa: SLF001
    assert verdict.sizing.target_size_pct == guard._last_sizing.target_size_pct  # noqa: SLF001


def test_spine_order_command_observable_fields(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    pipe, _, _ = _pipeline(tmp_path, spine=True)
    captured: list[object] = []
    original = pipe.oms.execute_command
    monkeypatch.setattr(
        pipe.oms,
        "execute_command",
        lambda *a, **kw: (captured.append(a[0]), original(*a, **kw))[1],
    )
    intent = _intent()
    prop = pipe.propose(intent)
    res = pipe.confirm_and_execute(prop.approval.approval_id)
    assert res.success is True
    assert len(captured) == 1
    command = captured[0]
    assert command.intent_id == intent.intent_id
    assert command.symbol == "BTC/USDT"
    assert command.side == "long"
    assert command.order_type == "market"
    assert command.requested_size_pct == Decimal("0.05")
    assert command.authorized_size_pct is not None
    assert command.policy_verdict_ref
    assert command.exit is not None


def test_guard_path_has_no_policy_verdict(tmp_path) -> None:  # noqa: ANN001
    guard, _, _ = _pipeline(tmp_path, spine=False)
    prop = guard.propose(_intent())
    guard.confirm_and_execute(prop.approval.approval_id)
    assert guard.last_policy_verdict is None


def test_production_combo_live_executes_via_order_command(
    tmp_path, monkeypatch
) -> None:  # noqa: ANN001
    """C1 U1: production combo (risk_guard_v0 + policy_spine_v1) under live_trading
    must reach PolicyVerdict → OrderCommand → OMS.execute_command (C1-FZ-001)."""
    pipe, _, _ = _pipeline(tmp_path, spine=True, live_trading=True)
    captured: list[object] = []
    original = pipe.oms.execute_command
    monkeypatch.setattr(
        pipe.oms,
        "execute_command",
        lambda *a, **kw: (captured.append(a[0]), original(*a, **kw))[1],
    )
    intent = _intent()
    prop = pipe.propose(intent)
    assert prop.approval is not None
    res = pipe.confirm_and_execute(prop.approval.approval_id)
    assert res.success is True
    assert len(captured) == 1
    command = captured[0]
    assert command.intent_id == intent.intent_id
    assert pipe.last_policy_verdict is not None
    assert pipe.last_policy_verdict.allowed is True
    assert pipe.last_policy_verdict.approval_status == "confirmed"

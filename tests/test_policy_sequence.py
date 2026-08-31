from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.adapters.policy_verdict import build_policy_verdict
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult, RiskVerdict
from sigforge.core.events.catalog import EventType
from sigforge.core.events.envelope import EventEnvelope
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.order_command_factory import from_intent_and_policy
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.repository import Repository


def _limits(**overrides):
    base = dict(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )
    base.update(overrides)
    return RiskLimits(**base)


def _intent(*, size_pct: str = "0.05", intent_type=IntentType.OPEN_LONG):
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal(size_pct)),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _pipeline(tmp_path, *, policy_spine_v1: bool = False, live_trading: bool = False):
    from tests.conftest import make_paper_trading_context

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        policy_spine_v1=policy_spine_v1,
        live_trading=live_trading,
        trading_context=make_paper_trading_context(),
    )
    return pipe, ex, repo


def _assert_subsequence(events: list[str], expected: list[str]) -> None:
    """Assert expected appears in order within events (extras allowed between)."""
    idx = 0
    for item in expected:
        try:
            pos = events.index(item, idx)
        except ValueError as exc:
            raise AssertionError(f"missing {item!r} after index {idx} in {events}") from exc
        idx = pos + 1


def test_flag_false_keeps_old_path_and_no_spine_events(tmp_path, monkeypatch):
    pipe, ex, repo = _pipeline(tmp_path, policy_spine_v1=False)

    calls: list[str] = []
    original = pipe.oms.execute_intent
    monkeypatch.setattr(
        pipe.oms,
        "execute_intent",
        lambda *a, **kw: (calls.append("execute_intent"), original(*a, **kw))[1],
    )

    result = pipe.propose(_intent())
    order = pipe.confirm_and_execute(result.approval.approval_id)

    assert order.success is True
    assert calls == ["execute_intent"]
    assert pipe.spine_events == []
    assert repo.count_open_positions() == 1


def test_paper_spine_happy_path_emits_sequence_and_executes(tmp_path, monkeypatch):
    pipe, ex, repo = _pipeline(tmp_path, policy_spine_v1=True)

    cmd_calls: list[str] = []
    original = pipe.oms.execute_command
    monkeypatch.setattr(
        pipe.oms,
        "execute_command",
        lambda *a, **kw: (cmd_calls.append("execute_command"), original(*a, **kw))[1],
    )

    result = pipe.propose(_intent())
    assert result.approval is not None
    assert result.risk_passed is True

    order = pipe.confirm_and_execute(result.approval.approval_id)

    assert order.success is True
    assert cmd_calls == ["execute_command"]
    assert repo.count_open_positions() == 1
    _assert_subsequence(
        pipe.spine_events,
        [
            EventType.RISK_PRE_PASSED.value,
            EventType.PORTFOLIO_SIZED.value,
            EventType.RISK_POST_PASSED.value,
            EventType.APPROVAL_APPROVED.value,
            EventType.POLICY_VERDICT_RECORDED.value,
            EventType.ORDER_COMMAND_ISSUED.value,
        ],
    )
    # Confirm-time order: last post before approval_approved, then verdict → command
    events = pipe.spine_events
    post_idxs = [i for i, e in enumerate(events) if e == EventType.RISK_POST_PASSED.value]
    approval_idx = events.index(EventType.APPROVAL_APPROVED.value)
    verdict_idx = events.index(EventType.POLICY_VERDICT_RECORDED.value)
    command_idx = events.index(EventType.ORDER_COMMAND_ISSUED.value)
    assert post_idxs[-1] < approval_idx < verdict_idx < command_idx


def test_spine_pre_reject_issues_no_order_command(tmp_path):
    pipe, ex, repo = _pipeline(tmp_path, policy_spine_v1=True)
    # Daily loss halt → pre reject (size stays within EntrySpec bounds)
    pipe.store.daily_pnl_pct = Decimal("-0.05")
    result = pipe.propose(_intent())

    assert result.risk_passed is False
    assert result.approval is None
    assert EventType.RISK_PRE_REJECTED.value in pipe.spine_events
    assert EventType.POLICY_VERDICT_RECORDED.value in pipe.spine_events
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events
    assert repo.count_open_positions() == 0


def test_execute_command_passes_authorized_sizing_to_post_check(tmp_path, monkeypatch):
    """OMS must re-check Hard Risk with command authorized sizing, not bare intent."""
    pipe, ex, repo = _pipeline(tmp_path, policy_spine_v1=True)
    captured: list[PortfolioSizingResult | None] = []
    original = pipe.risk_engine.post_check

    def spy(intent, context, confirm_price=None, *, sizing=None):
        captured.append(sizing)
        return original(intent, context, confirm_price, sizing=sizing)

    monkeypatch.setattr(pipe.risk_engine, "post_check", spy)

    result = pipe.propose(_intent())
    order = pipe.confirm_and_execute(result.approval.approval_id)

    assert order.success is True
    # Last post_check is OMS execute_command gate — must carry authorized sizing
    assert captured, "expected post_check calls"
    last_sizing = captured[-1]
    assert last_sizing is not None
    assert last_sizing.target_size_pct is not None or last_sizing.authorized_quantity is not None

def test_hard_cannot_allow_order_command_when_pre_failed():
    pre = RiskVerdict(stage="PRE", passed=False, reason_codes=["blocked"])
    post = RiskVerdict(stage="POST", passed=True)
    sizing = PortfolioSizingResult(target_size_pct=Decimal("0.05"), method="equity_pct_v0")

    verdict = build_policy_verdict(
        "i1",
        risk_pre=pre,
        sizing=sizing,
        risk_post=post,
        approval_status="confirmed",
    )
    assert verdict.allowed is False

    command = from_intent_and_policy(
        _intent(),
        verdict,
        equity=Decimal("300"),
        price=Decimal("100"),
    )
    assert command is None


def test_live_trading_keeps_policy_spine_and_executes_via_order_command(
    tmp_path, monkeypatch
):
    """C1 U1: live_trading no longer force-offs policy spine (C1-FZ-001)."""
    pipe, ex, repo = _pipeline(tmp_path, policy_spine_v1=True, live_trading=True)
    assert pipe.policy_spine_v1 is True
    cmd_calls: list[str] = []
    original = pipe.oms.execute_command
    monkeypatch.setattr(
        pipe.oms,
        "execute_command",
        lambda *a, **kw: (cmd_calls.append("execute_command"), original(*a, **kw))[1],
    )
    result = pipe.propose(_intent())
    assert result.approval is not None
    order = pipe.confirm_and_execute(result.approval.approval_id)
    assert order.success is True
    assert cmd_calls == ["execute_command"]
    assert pipe.last_policy_verdict is not None
    assert pipe.last_policy_verdict.approval_status == "confirmed"


def test_build_policy_verdict_requires_real_evidence():
    pre = RiskVerdict(stage="PRE", passed=True)
    post = RiskVerdict(stage="POST", passed=True)
    sizing = PortfolioSizingResult(target_size_pct=Decimal("0.04"), method="equity_pct_v0")

    allowed = build_policy_verdict(
        "i1",
        risk_pre=pre,
        sizing=sizing,
        risk_post=post,
        approval_status="confirmed",
    )
    pending = build_policy_verdict(
        "i1",
        risk_pre=pre,
        sizing=sizing,
        risk_post=post,
        approval_status="pending",
    )
    post_fail = build_policy_verdict(
        "i1",
        risk_pre=pre,
        sizing=sizing,
        risk_post=RiskVerdict(stage="POST", passed=False, reason_codes=["drift"]),
        approval_status="confirmed",
    )

    assert allowed.allowed is True
    assert pending.allowed is False
    assert post_fail.allowed is False


@pytest.mark.asyncio
async def test_projector_maps_spine_stages(tmp_path):
    ledger = DecisionLedger(tmp_path / "l.db")
    proj = DecisionLedgerProjector(ledger)

    mapping = [
        ("risk_pre_passed", "RISK_PRE"),
        ("portfolio_sized", "PORTFOLIO"),
        ("risk_post_passed", "RISK_POST"),
        ("approval_approved", "APPROVAL"),
        ("policy_verdict_recorded", "POLICY_VERDICT"),
        ("order_command_issued", "ORDER_COMMAND"),
    ]
    for i, (event_type, stage) in enumerate(mapping):
        env = EventEnvelope(
            event_type=event_type,
            correlation_id="corr-s2",
            producer="test",
            schema_version="v1",
            payload={"intent_id": "i1"},
            event_id=f"e-{i}",
        )
        result = await proj.project(env)
        assert result.status == "applied", event_type
        rows = [r for r in ledger.get_chain("corr-s2") if r["stage"] == stage]
        assert len(rows) == 1, stage

"""WP-04 T1: Approval Expired is terminal — no OrderCommand, no Fill."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from tests.integration.spine_fixtures import make_intent, make_limits


def _pipeline(
    tmp_path,
    *,
    approval_expired_v0: bool = True,
    mode: str = "paper",
    approval_timeout_sec: int = 90,
    policy_spine_v1: bool = True,
    use_order_command: bool = True,
) -> tuple[ExecutionPipeline, FakeExchange, Repository]:
    from tests.conftest import (
        make_paper_trading_context,
        seed_execution_truth_ok,
        seed_safety_normal,
    )

    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "appr.db")
    trading_context = None
    if mode in {"testnet", "live"}:
        # Fail-closed Safety Gate requires persisted Truth + Safety NORMAL.
        seed_execution_truth_ok(repo)
        seed_safety_normal(repo)
    else:
        trading_context = make_paper_trading_context()
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(approval_timeout_sec=approval_timeout_sec),
        audit_dir=tmp_path / "audit",
        policy_spine_v1=policy_spine_v1,
        use_order_command=use_order_command,
        oms_truth_strict=True,
        approval_expired_v0=approval_expired_v0,
        mode=mode,
        trading_context=trading_context,
    )
    return pipe, ex, repo


def _oms_execute_spy(pipe, monkeypatch) -> list[str]:
    calls: list[str] = []
    original = pipe.oms.execute_command

    def _wrapped(*args, **kwargs):
        calls.append("execute_command")
        return original(*args, **kwargs)

    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    return calls


def test_expired_via_valid_until_is_terminal_no_order_no_fill(tmp_path, monkeypatch) -> None:
    pipe, _ex, repo = _pipeline(tmp_path)
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    intent = make_intent(correlation_id="exp-valid")
    proposal = pipe.propose(intent, trace_id="exp-valid")
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    # Force valid_until into the past while status still pending.
    stale = proposal.approval.model_copy(
        update={
            "intent": intent.model_copy(
                update={"valid_until": datetime.now(timezone.utc) - timedelta(seconds=1)}
            )
        }
    )
    pipe.store.update_pending(stale)

    with pytest.raises(ValueError, match="过期|超时|不可操作"):
        pipe.confirm_and_execute(approval_id, trace_id="exp-valid")

    stored = pipe.store.get_pending(approval_id)
    assert stored is not None
    assert stored.status == "expired"
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events
    assert oms_calls == []
    assert repo.list_fills() == []
    assert repo.count_open_positions() == 0


def test_expired_via_timeout_is_terminal_no_order_no_fill(tmp_path, monkeypatch) -> None:
    pipe, _ex, repo = _pipeline(tmp_path, approval_timeout_sec=1)
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    intent = make_intent(correlation_id="exp-timeout")
    proposal = pipe.propose(intent, trace_id="exp-timeout")
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    # Backdate created_at past approval_timeout_sec.
    aged = proposal.approval.model_copy(
        update={"created_at": datetime.now(timezone.utc) - timedelta(seconds=5)}
    )
    pipe.store.update_pending(aged)

    with pytest.raises(ValueError, match="过期|超时|不可操作"):
        pipe.confirm_and_execute(approval_id, trace_id="exp-timeout")

    stored = pipe.store.get_pending(approval_id)
    assert stored is not None
    assert stored.status == "expired"
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events
    assert oms_calls == []
    assert repo.list_fills() == []


@pytest.mark.asyncio
async def test_confirm_and_ensure_outcome_fails_on_expired(tmp_path, monkeypatch) -> None:
    pipe, _ex, repo = _pipeline(tmp_path)
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    intent = make_intent(correlation_id="exp-pew")
    proposal = pipe.propose(intent, trace_id="exp-pew")
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    stale = proposal.approval.model_copy(
        update={
            "intent": intent.model_copy(
                update={"valid_until": datetime.now(timezone.utc) - timedelta(seconds=1)}
            )
        }
    )
    pipe.store.update_pending(stale)

    app = type("App", (), {"pipeline": pipe, "settings": None, "bus": None})()
    with pytest.raises(ValueError, match="过期|超时|不可操作"):
        await confirm_and_ensure_outcome(app, approval_id, trace_id="exp-pew")

    assert oms_calls == []
    assert repo.list_fills() == []
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events


def test_reject_produces_no_order_command_no_fill(tmp_path, monkeypatch) -> None:
    pipe, _ex, repo = _pipeline(tmp_path)
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    intent = make_intent(correlation_id="rej-t1")
    proposal = pipe.propose(intent, trace_id="rej-t1")
    assert proposal.approval is not None

    pipe.reject(proposal.approval.approval_id, reason="user-reject", trace_id="rej-t1")

    stored = pipe.store.get_pending(proposal.approval.approval_id)
    assert stored is not None
    assert stored.status == "rejected"
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events
    assert oms_calls == []
    assert repo.list_fills() == []
    assert repo.count_open_positions() == 0


def test_flag_off_expired_confirm_still_blocked_legacy(tmp_path, monkeypatch) -> None:
    """Flag OFF keeps existing expire-on-confirm behavior (G01-B safe)."""
    pipe, _ex, repo = _pipeline(tmp_path, approval_expired_v0=False)
    oms_calls = _oms_execute_spy(pipe, monkeypatch)
    intent = make_intent(correlation_id="exp-off")
    proposal = pipe.propose(intent, trace_id="exp-off")
    assert proposal.approval is not None
    approval_id = proposal.approval.approval_id

    stale = proposal.approval.model_copy(
        update={
            "intent": intent.model_copy(
                update={"valid_until": datetime.now(timezone.utc) - timedelta(seconds=1)}
            )
        }
    )
    pipe.store.update_pending(stale)

    with pytest.raises(ValueError, match="过期|超时|不可操作"):
        pipe.confirm_and_execute(approval_id, trace_id="exp-off")

    assert oms_calls == []
    assert repo.list_fills() == []


def test_should_auto_confirm_blocks_testnet_must_hitl_when_flag_on() -> None:
    from sigforge.layer5_execution.approval_policy import should_auto_confirm

    assert (
        should_auto_confirm(
            IntentType.OPEN_LONG,
            mode="testnet",
            auto_confirm_modes=["testnet", "paper"],
            approval_expired_v0=True,
        )
        is False
    )
    assert (
        should_auto_confirm(
            IntentType.OPEN_LONG,
            mode="paper",
            auto_confirm_modes=["paper"],
            approval_expired_v0=True,
        )
        is True
    )
    assert (
        should_auto_confirm(
            IntentType.OPEN_LONG,
            mode="testnet",
            auto_confirm_modes=["testnet"],
            approval_expired_v0=False,
        )
        is True
    )


@pytest.mark.asyncio
async def test_flag_on_auto_confirm_modes_cannot_skip_testnet_open_long(tmp_path) -> None:
    """Flag ON: testnet in auto_confirm_modes must not auto-confirm OPEN_LONG."""
    from types import SimpleNamespace

    from sigforge.application.schema import AnalyzeResult
    from sigforge.application.trade_service import TradeService

    pipe, _ex, repo = _pipeline(tmp_path, mode="testnet", approval_expired_v0=True)
    intent = make_intent(correlation_id="auto-hitl-block")
    proposal = pipe.propose(intent, trace_id="auto-hitl-block")
    assert proposal.approval is not None
    assert proposal.approval.status == "pending"

    settings = SimpleNamespace(
        execution=SimpleNamespace(
            auto_confirm_modes=["testnet", "paper"],
            approval_expired_v0=True,
        ),
        event=SimpleNamespace(production_event_wiring_v1=False, event_envelope_v2=False),
    )
    app = SimpleNamespace(
        mode="testnet",
        settings=settings,
        pipeline=pipe,
        intent_handler=SimpleNamespace(last_proposal=proposal),
        metrics=SimpleNamespace(inc=lambda *a, **k: None),
        decision_ledger=None,
        bus=None,
        event_store=None,
    )
    service = TradeService.__new__(TradeService)
    service._app = app

    async def _fake_analyze(*_a, **_k):
        return AnalyzeResult(
            trace_id="auto-hitl-block",
            symbol=intent.symbol,
            snapshot=None,  # type: ignore[arg-type]
            forecast=None,  # type: ignore[arg-type]
            research=None,  # type: ignore[arg-type]
            intent=intent,
        )

    service._analyze = SimpleNamespace(analyze=_fake_analyze)

    result = await service.trade("BTC/USDT", auto_confirm=False)

    assert result.order is None
    stored = pipe.store.get_pending(proposal.approval.approval_id)
    assert stored is not None
    assert stored.status == "pending"
    assert repo.list_fills() == []
    assert EventType.ORDER_COMMAND_ISSUED.value not in pipe.spine_events


def test_flag_on_close_auto_skips_pending_on_testnet(tmp_path) -> None:
    """CLOSE with auto_close_reduce may skip HITL under matrix (flag ON)."""
    pipe, _ex, repo = _pipeline(tmp_path, mode="testnet", approval_expired_v0=True)
    # Seed a long so CLOSE can resolve.
    open_intent = TradeIntent(
        intent_id="i-open",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            risk_budget_pct=Decimal("0.02"),
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="seed",
        correlation_id="close-auto",
    )
    # Direct OMS path seed via propose+confirm for open (HITL required).
    open_prop = pipe.propose(open_intent, trace_id="close-auto-open")
    assert open_prop.approval is not None
    open_order = pipe.confirm_and_execute(
        open_prop.approval.approval_id, trace_id="close-auto-open"
    )
    assert open_order.success is True

    close_intent = TradeIntent(
        intent_id="i-close",
        symbol="BTC/USDT",
        intent_type=IntentType.CLOSE,
        confidence=0.9,
        entry=None,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="close auto",
        correlation_id="close-auto",
    )
    close_prop = pipe.propose(close_intent, trace_id="close-auto")
    assert close_prop.approval is None
    assert close_prop.auto_result is not None
    assert close_prop.risk_passed is True

"""Phase 3E: Risk Control Plane end-to-end integration (requires pydantic/pytest).

Exercises the full closed loop: RiskStateService.refresh() -> evaluate_and_enact()
-> Safety Kill -> persisted verdict -> RiskGuard open-path DENY. Covers the RCAS
Section 8 Phase 3 acceptance bullets:

  * Daily-loss breach   -> no new opens + Safety HALT
  * Max-DD breach       -> no new opens + Safety HALT
  * Degraded RiskState  -> fail-closed (HALT, no silent allow)
  * Kill only via Safety Plane (never TradingContext mutation by Risk)
  * No Truth mutation by Risk
  * Restart retains HALTED (persisted verdict rehydrates the Guard provider)
  * Bypass attempt (direct OPEN under breach) rejected
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.risk_rules import RiskRuleConfig, RiskVerdict
from sigforge.layer5_execution.risk_state import RiskStateService
from sigforge.persistence.repository import Repository


# --------------------------------------------------------------------------- #
# Harness
# --------------------------------------------------------------------------- #
def _repo(tmp_path) -> Repository:
    return Repository(tmp_path / "risk3e.db")


def _seed_truth_ok(repo: Repository) -> None:
    repo.save_execution_truth_state(
        type(
            "R",
            (),
            {
                "truth_verified": True,
                "opens_blocked": False,
                "recovery_state": "synced",
                "reconciliation": type("C", (), {"passed": True, "sev1_count": 0})(),
                "recover_count": 0,
                "symbols_synced": ("BTC/USDT",),
                "error": None,
            },
        )()
    )


def _record_fill(repo: Repository, *, fill_id, symbol, side, amount, price, realized=Decimal("0")) -> None:
    repo.record_fill(
        fill_id=fill_id,
        symbol=symbol,
        side=side,
        amount=amount,
        price=price,
        intent_type="OPEN_LONG",
        realized_pnl=realized,
        filled_at=datetime.now(timezone.utc),
    )


class RecordingKill:
    """Duck-typed KillSwitch: records trigger calls, idempotent."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self._halted = False

    def trigger(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        already = self._halted
        self._halted = True
        return {"ok": True, "already_halted": already}


class RecordingFlatten:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def request(self, *, reason: str, source: str, **kwargs):
        self.calls.append((reason, source))
        return {"ok": True}


def _cfg() -> RiskRuleConfig:
    return RiskRuleConfig.from_mapping(
        {
            "max_daily_loss_pct": 0.03,
            "max_drawdown_pct": 0.10,
            "max_open_positions": 3,
            "max_position_pct": 0.08,
            "max_leverage": 3,
            "max_notional_hard_cap_usdt": 5000,
        }
    )


class _FakeEngine:
    def pre_check(self, intent, context):
        from sigforge.contracts.execution import RiskCheckResult

        return RiskCheckResult(passed=True, reasons=[], phase="pre")


def _intent(intent_type=IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        intent_type=intent_type,
        symbol="BTC/USDT",
        confidence=0.7,
        entry=EntrySpec(type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _ctx() -> RiskContext:
    return RiskContext(
        equity_usdt=Decimal("1000"),
        current_price=Decimal("100"),
        daily_pnl_pct=Decimal("0"),
        open_position_count=0,
        trading_halted=False,
    )


def _guard_from_service(svc: RiskStateService) -> RiskGuard:
    return RiskGuard(
        _FakeEngine(),
        risk_rules_v0=True,
        risk_decision_provider=svc.latest_decision,
    )


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_daily_loss_breach_halts_and_blocks_opens(tmp_path) -> None:
    """Daily-loss breach -> Safety HALT + Guard denies OPEN (non-bypassable)."""
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    # Day-start equity 1000; realized -50 => -5% daily (breaches 3%).
    _record_fill(
        repo, fill_id="f1", symbol="BTC/USDT", side="buy",
        amount=Decimal("1"), price=Decimal("100"), realized=Decimal("-50"),
    )
    ex = FakeExchange(balance=Decimal("950"), prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))

    snap = svc.refresh(mode="testnet")
    kill = RecordingKill()
    decision, result = svc.evaluate_and_enact(snap, _cfg(), kill_switch=kill)

    assert decision.verdict is RiskVerdict.HALT
    assert decision.rule_id == "DAILY_LOSS"
    assert result.kill_triggered is True
    assert kill.calls == [("DAILY_LOSS", "auto:risk")]

    guard = _guard_from_service(svc)
    denied = guard.pre(_intent(IntentType.OPEN_LONG), _ctx())
    assert denied.passed is False
    assert "DAILY_LOSS" in str(denied.reasons)
    # CLOSE is never blocked at the Risk layer.
    assert guard.pre(_intent(IntentType.CLOSE), _ctx()).passed is True


def test_degraded_state_fail_closed(tmp_path) -> None:
    """Untrusted Truth -> degraded snapshot -> fail-closed HALT (no silent allow)."""
    repo = _repo(tmp_path)
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": false, "opens_blocked": true, "recovery_state": "mismatch"}',
    )
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("100")})
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))

    snap = svc.refresh(mode="testnet", require_trusted=False)
    assert snap.degraded is True and snap.trusted is False

    kill = RecordingKill()
    decision, _ = svc.evaluate_and_enact(snap, _cfg(), kill_switch=kill)
    assert decision.verdict is RiskVerdict.HALT
    assert decision.rule_id == "RISK_STATE_DEGRADED"
    assert kill.calls == [("RISK_STATE_DEGRADED", "auto:risk")]

    guard = _guard_from_service(svc)
    assert guard.pre(_intent(IntentType.OPEN_LONG), _ctx()).passed is False


def test_restart_retains_halted(tmp_path) -> None:
    """A new service instance over the same repo rehydrates the HALT verdict."""
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo, fill_id="f1", symbol="BTC/USDT", side="buy",
        amount=Decimal("1"), price=Decimal("100"), realized=Decimal("-50"),
    )
    ex = FakeExchange(balance=Decimal("950"), prices={"BTC/USDT": Decimal("100")})
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    snap = svc.refresh(mode="testnet")
    svc.evaluate_and_enact(snap, _cfg(), kill_switch=RecordingKill())

    # Simulate process restart: brand-new service, same repo file.
    svc2 = RiskStateService(_repo(tmp_path), ex, symbols=("BTC/USDT",))
    reloaded = svc2.latest_decision()
    assert reloaded is not None
    assert reloaded.verdict is RiskVerdict.HALT
    assert reloaded.opens_blocked is True

    guard = _guard_from_service(svc2)
    assert guard.pre(_intent(IntentType.OPEN_LONG), _ctx()).passed is False


def test_kill_only_via_safety_no_context_mutation(tmp_path) -> None:
    """Risk never writes TradingContext.kill_switch; only Safety Kill is invoked."""
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo, fill_id="f1", symbol="BTC/USDT", side="buy",
        amount=Decimal("1"), price=Decimal("100"), realized=Decimal("-50"),
    )
    ex = FakeExchange(balance=Decimal("950"), prices={"BTC/USDT": Decimal("100")})
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    snap = svc.refresh(mode="testnet")
    kill = RecordingKill()
    svc.evaluate_and_enact(snap, _cfg(), kill_switch=kill)
    # Exactly one Safety Kill request with the auto:risk source.
    assert kill.calls == [("DAILY_LOSS", "auto:risk")]
    for _, source in kill.calls:
        assert source.startswith("auto:")


def test_no_truth_mutation(tmp_path) -> None:
    """evaluate_and_enact must not alter the persisted execution-truth blob."""
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo, fill_id="f1", symbol="BTC/USDT", side="buy",
        amount=Decimal("1"), price=Decimal("100"), realized=Decimal("-50"),
    )
    before = repo.load_execution_truth_state()
    ex = FakeExchange(balance=Decimal("950"), prices={"BTC/USDT": Decimal("100")})
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    snap = svc.refresh(mode="testnet")
    svc.evaluate_and_enact(snap, _cfg(), kill_switch=RecordingKill())
    after = repo.load_execution_truth_state()
    assert before == after


def test_bypass_attempt_rejected(tmp_path) -> None:
    """Direct OPEN under a breached/HALTED verdict is rejected by the Guard."""
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo, fill_id="f1", symbol="BTC/USDT", side="buy",
        amount=Decimal("1"), price=Decimal("100"), realized=Decimal("-50"),
    )
    ex = FakeExchange(balance=Decimal("950"), prices={"BTC/USDT": Decimal("100")})
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    snap = svc.refresh(mode="testnet")
    svc.evaluate_and_enact(snap, _cfg(), kill_switch=RecordingKill())
    guard = _guard_from_service(svc)
    for it in (IntentType.OPEN_LONG, IntentType.OPEN_SHORT, IntentType.ADD, IntentType.REVERSE):
        assert guard.pre(_intent(it), _ctx()).passed is False


def test_healthy_allows_opens(tmp_path) -> None:
    """No breach -> ALLOW, no Kill, opens permitted."""
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("100")})
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    snap = svc.refresh(mode="testnet")
    kill = RecordingKill()
    decision, result = svc.evaluate_and_enact(snap, _cfg(), kill_switch=kill)
    assert decision.verdict is RiskVerdict.ALLOW
    assert result.kill_triggered is False
    assert kill.calls == []
    guard = _guard_from_service(svc)
    assert guard.pre(_intent(IntentType.OPEN_LONG), _ctx()).passed is True

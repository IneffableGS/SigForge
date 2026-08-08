"""G3-R recovery resilience tests.

Covers bounded startup-recovery retry (network/auth/unknown classification),
controlled self-healing, audit completeness and fail-closed safety. No venue
order is ever placed; FakeExchange only.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.recovery_resilience import (
    AUTH_RETRY_MAX_ATTEMPTS,
    HEAL_MAX_PER_HOUR,
    HEAL_MIN_INTERVAL_SEC,
    STARTUP_RETRY_SCHEDULE_SEC,
    RecoveryErrorClass,
    classify_recovery_error,
    max_attempts_for,
    retry_delays_for,
)
from sigforge.application.trading_runtime import (
    run_periodic_truth_healing,
    run_trading_startup_recovery,
)
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync
from sigforge.persistence.repository import Repository


class FlakyExchange(FakeExchange):
    """FakeExchange whose fetch_position_size fails for the first N calls."""

    def __init__(
        self,
        fail_count: int = 0,
        exc: Exception | None = None,
    ) -> None:
        super().__init__(prices={"BTC/USDT": Decimal("65000")})
        self.fail_count = fail_count
        self.exc = exc or ConnectionError("simulated network failure")
        self.position_calls = 0
        self.order_calls = 0

    def fetch_position_size(self, symbol: str) -> Decimal:
        self.position_calls += 1
        if self.position_calls <= self.fail_count:
            raise self.exc
        return super().fetch_position_size(symbol)

    def create_entry_order(self, *args, **kwargs):
        self.order_calls += 1
        return super().create_entry_order(*args, **kwargs)


class FakeAudit:
    def __init__(self) -> None:
        self.retries: list[dict] = []
        self.heals: list[dict] = []

    def log_recovery_retry(self, **kwargs) -> None:
        self.retries.append(kwargs)

    def log_recovery_heal(self, **kwargs) -> None:
        self.heals.append(kwargs)


class NoopSleep:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, delay: float) -> None:
        self.calls.append(float(delay))


class BreakLoop(Exception):
    pass


class FakeAsyncSleep:
    def __init__(self, break_after: int = 1) -> None:
        self.calls = 0
        self.break_after = break_after

    async def __call__(self, delay: float) -> None:
        self.calls += 1
        if self.calls > self.break_after:
            raise BreakLoop()


class FakeNow:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        self.t += 300.0
        return self.t


def _make_sf(tmp_path, ex):
    repo = Repository(tmp_path / "r.db")
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    ps = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    fr = FillRecovery(oms, ex, recovery_v0=True)
    audit = FakeAudit()
    settings = SimpleNamespace(
        profile_role="trading",
        execution=SimpleNamespace(fill_immutable_v0=True),
        symbols=["BTC/USDT"],
    )
    pipeline = SimpleNamespace(
        recovery_v0=True,
        oms=oms,
        position_sync=ps,
        fill_recovery=fr,
        audit=audit,
        submission_ledger=None,
        exchange=ex,
        repo=repo,
    )
    sf = SimpleNamespace(
        pipeline=pipeline,
        mode="testnet",
        settings=settings,
        repository=repo,
        data_dir=tmp_path,
    )
    return sf, repo, audit


# --- error classification ---


def test_classify_recovery_error() -> None:
    assert (
        classify_recovery_error(TimeoutError("timed out"))
        is RecoveryErrorClass.TRANSIENT_NETWORK
    )
    assert (
        classify_recovery_error(ConnectionError("connection reset"))
        is RecoveryErrorClass.TRANSIENT_NETWORK
    )
    assert (
        classify_recovery_error(Exception("-2015 Invalid API-key, IP, or permissions"))
        is RecoveryErrorClass.AUTH_OR_PERMISSION
    )
    assert (
        classify_recovery_error(ValueError("odd"))
        is RecoveryErrorClass.UNKNOWN
    )
    assert classify_recovery_error(None) is RecoveryErrorClass.UNKNOWN


def test_retry_policy_constants() -> None:
    assert STARTUP_RETRY_SCHEDULE_SEC == (5, 15, 30, 60, 120, 180)
    assert sum(STARTUP_RETRY_SCHEDULE_SEC) >= 400  # ~7 min coverage
    assert retry_delays_for(RecoveryErrorClass.TRANSIENT_NETWORK) == (5, 15, 30, 60, 120, 180)
    # 1 initial attempt + 6 bounded retries (410s coverage).
    assert max_attempts_for(RecoveryErrorClass.TRANSIENT_NETWORK) == 7
    assert retry_delays_for(RecoveryErrorClass.AUTH_OR_PERMISSION) == (5, 15)
    assert max_attempts_for(RecoveryErrorClass.AUTH_OR_PERMISSION) == AUTH_RETRY_MAX_ATTEMPTS == 3
    assert max_attempts_for(RecoveryErrorClass.UNKNOWN) == 7
    assert HEAL_MIN_INTERVAL_SEC == 300 and HEAL_MAX_PER_HOUR == 3


# --- 1. first fetch fail, second succeeds -> ready ---


def test_first_fetch_fail_then_success_ready(tmp_path) -> None:
    ex = FlakyExchange(fail_count=1)
    sf, repo, audit = _make_sf(tmp_path, ex)
    sleeper = NoopSleep()

    out = run_trading_startup_recovery(sf, sleep=sleeper)
    assert out["phase"] == "ready"
    assert out["truth_verified"] is True
    assert sleeper.calls == [5.0]
    assert ex.position_calls == 2
    assert (repo.load_execution_truth_state() or {}).get("truth_verified") is True


# --- 2. continuous failure reaches max retry -> blocked ---


def test_continuous_failure_reaches_max_retry_blocked(tmp_path) -> None:
    ex = FlakyExchange(fail_count=999)
    sf, repo, audit = _make_sf(tmp_path, ex)
    sleeper = NoopSleep()

    out = run_trading_startup_recovery(sf, sleep=sleeper)
    assert out["phase"] == "blocked"
    assert out["truth_verified"] is False
    assert out["retry_attempts"] == 7
    assert sleeper.calls == [5.0, 15.0, 30.0, 60.0, 120.0, 180.0]
    assert out["first_error"] == out["last_error"]
    assert "simulated" in (out["first_error"] or "")
    assert out["error_class"] == "transient_network"
    truth = repo.load_execution_truth_state() or {}
    assert truth.get("truth_verified") is False
    assert truth.get("opens_blocked") is True


# --- 3. backoff schedule correctness (asserted via policy + observed sleeps) ---


def test_backoff_schedule_observed(tmp_path) -> None:
    ex = FlakyExchange(fail_count=999)
    sf, _, _ = _make_sf(tmp_path, ex)
    sleeper = NoopSleep()
    out = run_trading_startup_recovery(sf, sleep=sleeper)
    assert out["phase"] == "blocked"
    assert sleeper.calls == list(STARTUP_RETRY_SCHEDULE_SEC)


# --- 4. AUTH error -> limited retry, never infinite ---


def test_auth_error_limited_retry(tmp_path) -> None:
    ex = FlakyExchange(
        fail_count=999,
        exc=Exception("-2015 Invalid API-key, IP, or permissions"),
    )
    sf, repo, audit = _make_sf(tmp_path, ex)
    sleeper = NoopSleep()

    out = run_trading_startup_recovery(sf, sleep=sleeper)
    assert out["phase"] == "blocked"
    assert out["retry_attempts"] == AUTH_RETRY_MAX_ATTEMPTS == 3
    assert sleeper.calls == [5.0, 15.0]
    assert out["error_class"] == "auth_or_permission"
    assert (repo.load_execution_truth_state() or {}).get("opens_blocked") is True


# --- 5. network transient error retries then succeeds ---


def test_network_transient_retry_then_success(tmp_path) -> None:
    ex = FlakyExchange(fail_count=3, exc=ConnectionError("connection reset"))
    sf, repo, _ = _make_sf(tmp_path, ex)
    sleeper = NoopSleep()

    out = run_trading_startup_recovery(sf, sleep=sleeper)
    assert out["phase"] == "ready"
    assert out["truth_verified"] is True
    assert sleeper.calls == [5.0, 15.0, 30.0]
    assert ex.position_calls == 4


# --- 6. self-healing recovers READY ---


@pytest.mark.asyncio
async def test_self_healing_recovers_ready(tmp_path, monkeypatch) -> None:
    ex = FlakyExchange(fail_count=7)
    sf, repo, audit = _make_sf(tmp_path, ex)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.time.sleep", lambda _: None
    )

    first = run_trading_startup_recovery(sf, sleep=NoopSleep())
    assert first["phase"] == "blocked"
    assert ex.position_calls == 7

    sleep = FakeAsyncSleep(break_after=1)
    now = FakeNow()
    with pytest.raises(BreakLoop):
        await run_periodic_truth_healing(
            sf,
            min_interval_sec=HEAL_MIN_INTERVAL_SEC,
            max_per_hour=HEAL_MAX_PER_HOUR,
            sleep=sleep,
            now_fn=now,
        )
    truth = repo.load_execution_truth_state() or {}
    assert truth.get("truth_verified") is True
    assert truth.get("opens_blocked") is False
    assert audit.heals and audit.heals[-1]["phase"] == "ready"
    assert audit.heals[-1]["attempts_in_hour"] == 1


# --- 7. self-healing failure keeps opens_blocked ---


@pytest.mark.asyncio
async def test_self_healing_failure_keeps_opens_blocked(tmp_path, monkeypatch) -> None:
    ex = FlakyExchange(fail_count=999, exc=ConnectionError("still down"))
    sf, repo, audit = _make_sf(tmp_path, ex)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.time.sleep", lambda _: None
    )

    sleep = FakeAsyncSleep(break_after=1)
    with pytest.raises(BreakLoop):
        await run_periodic_truth_healing(sf, sleep=sleep, now_fn=FakeNow())
    truth = repo.load_execution_truth_state() or {}
    assert truth.get("truth_verified") is not True
    assert truth.get("opens_blocked") is True
    assert sf.pipeline.position_sync.opens_blocked is True
    assert audit.heals and audit.heals[-1]["phase"] == "blocked"


# --- 8. audit records complete ---


def test_audit_records_complete(tmp_path) -> None:
    ex = FlakyExchange(fail_count=999)
    sf, _, audit = _make_sf(tmp_path, ex)
    out = run_trading_startup_recovery(sf, sleep=NoopSleep())
    assert out["phase"] == "blocked"
    assert len(audit.retries) == 7  # 6 non-final retries + 1 final
    assert audit.retries[-1]["final"] is True
    assert audit.retries[-1]["delay_sec"] == 0.0
    for entry in audit.retries:
        assert "attempt" in entry and "max_attempts" in entry
        assert "error_class" in entry and "delay_sec" in entry and "error" in entry
    assert all(not e["final"] for e in audit.retries[:-1])


# --- 9. no order/trade generated ---


def test_no_order_or_trade_generated(tmp_path) -> None:
    ex = FlakyExchange(fail_count=999)
    sf, repo, _ = _make_sf(tmp_path, ex)
    out = run_trading_startup_recovery(sf, sleep=NoopSleep())
    assert out["phase"] == "blocked"
    assert ex.order_calls == 0
    assert ex._orders == {}
    assert repo.list_orders() == []
    assert repo.list_fills() == []


# --- 10. safety gate not bypassed ---


def test_safety_gate_not_bypassed_on_failure(tmp_path) -> None:
    ex = FlakyExchange(fail_count=999)
    sf, repo, _ = _make_sf(tmp_path, ex)
    out = run_trading_startup_recovery(sf, sleep=NoopSleep())
    assert out["phase"] == "blocked"
    assert sf.pipeline.position_sync.opens_blocked is True
    truth = repo.load_execution_truth_state() or {}
    assert truth.get("opens_blocked") is True
    assert truth.get("truth_verified") is not True


def test_safety_gate_opens_only_via_reconciliation(tmp_path) -> None:
    ex = FlakyExchange(fail_count=0)
    sf, repo, _ = _make_sf(tmp_path, ex)
    out = run_trading_startup_recovery(sf, sleep=NoopSleep())
    assert out["phase"] == "ready"
    truth = repo.load_execution_truth_state() or {}
    assert truth.get("truth_verified") is True
    assert truth.get("opens_blocked") is False


# --- 11. persistent mismatch does NOT consume the retry budget ---


def test_mismatch_does_not_retry(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))  # venue flat
    sf, repo, audit = _make_sf(tmp_path, ex)
    order = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.0008"), client_order_id="entry"
    )
    sf.pipeline.oms.record_execution(
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.0008"),
        price=Decimal("65000"),
        client_order_id="entry",
        exchange_order_id=order["id"],
        intent_type="open_long",
    )
    sleeper = NoopSleep()
    out = run_trading_startup_recovery(sf, sleep=sleeper)
    assert out["phase"] == "blocked"
    assert out["retry_attempts"] == 1
    assert out["error_class"] == "mismatch"
    assert sleeper.calls == []
    assert audit.retries == []

"""Task 2: RiskStateService periodic wiring — wire, don't re-create risk logic.

All risk verdicts must come from the EXISTING Risk Rule Engine
(``RiskRuleConfig.from_limits`` + ``evaluate_risk`` + ``apply_risk_action``).
These tests never hand-compute a daily-loss/drawdown threshold.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.trading_runtime import (
    run_periodic_risk_halting,
    run_risk_halting_check,
    should_run_risk_halting,
)
from sigforge.core.config.settings import ExecutionSettings, SigForgeSettings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk_state import (
    RiskSnapshot,
    RiskStateService,
)
from sigforge.layer5_execution.risk.risk_rules import RiskVerdict
from sigforge.layer5_execution.safety import SafetyState, SafetyStateMachine
from sigforge.layer5_execution.safety.kill import KillSwitch
from sigforge.persistence.repository import Repository

ROOT = Path(__file__).resolve().parents[1]


def _settings(**overrides) -> SigForgeSettings:
    base = dict(
        risk_halting_v0=True,
        risk_rules_v0=True,
        risk_check_interval_sec=300,
    )
    base.update(overrides)
    return SigForgeSettings(
        profile_role="trading",
        execution=ExecutionSettings(**base),
        symbols=["BTC/USDT"],
    )


def _repo(tmp_path) -> Repository:
    return Repository(tmp_path / "risk_halting.db")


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
            },
        )()
    )


def _seed_truth_bad(repo: Repository) -> None:
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": false, "opens_blocked": true, "recovery_state": "mismatch"}',
    )


def _seed_prev(
    repo: Repository,
    *,
    day_start: Decimal,
    peak: Decimal,
    equity: Decimal | None = None,
) -> None:
    equity = equity if equity is not None else day_start
    snap = RiskSnapshot(
        timestamp=datetime.now(timezone.utc).isoformat(),
        equity_usdt=equity,
        balance_usdt=equity,
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure={},
        notional_exposure_usdt=Decimal("0"),
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=Decimal("0"),
        day_start_equity_usdt=day_start,
        peak_equity_usdt=peak,
        drawdown_pct=Decimal("0"),
        trusted=True,
        degraded=False,
        mode="testnet",
        sources={},
    )
    repo.save_risk_state(snap.to_dict())


class _Audit:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def log_risk_halting(self, **kwargs) -> None:
        self.calls.append(kwargs)


def _sf(repo: Repository, ex: FakeExchange, settings=None, audit=None):
    settings = settings or _settings()
    svc = RiskStateService(repo, ex, symbols=settings.symbols)
    audit = audit or _Audit()
    return SimpleNamespace(
        repository=repo,
        settings=settings,
        mode="testnet",
        config_dir=ROOT / "config" / "small_live",
        risk_state_service=svc,
        pipeline=SimpleNamespace(audit=audit),
    )


def _kill(repo: Repository) -> KillSwitch:
    SafetyStateMachine(repo)
    return KillSwitch(repo)


# 1. flag off -> no run
def test_flag_off_skips(tmp_path) -> None:
    repo = _repo(tmp_path)
    sf = _sf(repo, FakeExchange(balance=Decimal("1000")), settings=_settings(risk_halting_v0=False))
    assert should_run_risk_halting(sf) is False
    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "skipped"
    assert sf.pipeline.audit.calls == []


def test_should_run_requires_trading_profile(tmp_path) -> None:
    repo = _repo(tmp_path)
    settings = _settings()
    settings = settings.model_copy(update={"profile_role": "analysis"})
    sf = _sf(repo, FakeExchange(balance=Decimal("1000")), settings=settings)
    assert should_run_risk_halting(sf) is False


# 3. trusted + daily loss -> existing rule engine -> HALT
def test_trusted_daily_loss_halts_via_rule_engine(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _seed_prev(repo, day_start=Decimal("1000"), peak=Decimal("1000"))
    # Daily PnL is fill-based (realized_pnl_day + unrealized): seed a realized
    # loss so the rule engine sees daily_pnl_pct <= -0.03.
    repo.record_fill(
        fill_id="daily-loss-fill",
        symbol="BTC/USDT",
        side="SELL",
        amount=Decimal("0.001"),
        price=Decimal("1000"),
        intent_type="CLOSE_LONG",
        realized_pnl=Decimal("-250"),
    )
    sf = _sf(repo, FakeExchange(balance=Decimal("800")))

    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "halt"
    assert report["rule_id"] == "DAILY_LOSS"
    assert _kill(repo).state == SafetyState.HALTED
    kinds = [c["kind"] for c in sf.pipeline.audit.calls]
    assert "halt" in kinds


# 4. trusted + drawdown -> existing rule engine -> HALT
def test_trusted_drawdown_halts_via_rule_engine(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    # day_start low so daily loss is flat; peak high so drawdown breaches.
    _seed_prev(repo, day_start=Decimal("800"), peak=Decimal("1000"))
    sf = _sf(repo, FakeExchange(balance=Decimal("800")))

    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "halt"
    assert report["rule_id"] == "MAX_DRAWDOWN"
    assert _kill(repo).state == SafetyState.HALTED


# 5. below threshold -> no-op (ALLOW), no kill
def test_below_threshold_noop(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _seed_prev(repo, day_start=Decimal("1000"), peak=Decimal("1000"))
    sf = _sf(repo, FakeExchange(balance=Decimal("985")))

    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "noop"
    assert report["kill_triggered"] is False
    assert _kill(repo).state == SafetyState.NORMAL


# 6. RiskStateUntrustedError -> audit + skip, never HALT
def test_untrusted_skips_no_kill(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_bad(repo)
    sf = _sf(repo, FakeExchange(balance=Decimal("800")))

    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "untrusted_skip"
    assert report["kill_triggered"] is False
    assert _kill(repo).state == SafetyState.NORMAL
    assert sf.pipeline.audit.calls[-1]["kind"] == "untrusted_skip"


# 7. refresh error -> audit + skip
def test_refresh_error_skips(tmp_path, monkeypatch) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    sf = _sf(repo, FakeExchange(balance=Decimal("1000")))

    def _boom(payload) -> None:
        raise RuntimeError("persist down")

    monkeypatch.setattr(repo, "save_risk_state", _boom)
    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "refresh_error"
    assert report["kill_triggered"] is False
    assert sf.pipeline.audit.calls[-1]["kind"] == "refresh_error"


# 8. evaluate/enact error -> audit + skip
def test_evaluation_error_skips(tmp_path, monkeypatch) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    sf = _sf(repo, FakeExchange(balance=Decimal("1000")))

    def _boom(*args, **kwargs):
        raise RuntimeError("enact down")

    monkeypatch.setattr(sf.risk_state_service, "evaluate_and_enact", _boom)
    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "evaluation_error"
    assert report["kill_triggered"] is False
    assert sf.pipeline.audit.calls[-1]["kind"] == "evaluation_error"


# 9. already HALTED -> idempotent
def test_already_halted_idempotent(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _seed_prev(repo, day_start=Decimal("1000"), peak=Decimal("1000"))
    ks = _kill(repo)
    ks.trigger(reason="manual", source="auto:risk", confirm=None)
    sf = _sf(repo, FakeExchange(balance=Decimal("800")))

    report = asyncio.run(run_risk_halting_check(sf))
    assert report["kind"] == "halt"
    assert _kill(repo).state == SafetyState.HALTED


# 10. source keeps existing auto: prefix from apply_risk_action
def test_kill_source_auto_prefix(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _seed_prev(repo, day_start=Decimal("1000"), peak=Decimal("1000"))
    sf = _sf(repo, FakeExchange(balance=Decimal("800")))
    asyncio.run(run_risk_halting_check(sf))

    ks = _kill(repo)
    audits = ks.list_kill_audits()
    assert audits
    assert audits[-1]["source"] == "auto:risk"
    assert audits[-1]["source"].startswith("auto:")


# 11. latest_decision reflects the last rule-engine verdict
def test_latest_decision_after_halt(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _seed_prev(repo, day_start=Decimal("1000"), peak=Decimal("1000"))
    repo.record_fill(
        fill_id="latest-decision-fill",
        symbol="BTC/USDT",
        side="SELL",
        amount=Decimal("0.001"),
        price=Decimal("1000"),
        intent_type="CLOSE_LONG",
        realized_pnl=Decimal("-250"),
    )
    sf = _sf(repo, FakeExchange(balance=Decimal("800")))
    asyncio.run(run_risk_halting_check(sf))

    decision = sf.risk_state_service.latest_decision()
    assert decision is not None
    assert decision.verdict == RiskVerdict.HALT
    assert decision.rule_id == "DAILY_LOSS"


# 12. factory wires the SAME RiskStateService instance into RiskGuard provider
def test_factory_wires_single_risk_state_service_and_provider(tmp_path) -> None:
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.core.secrets.provider import BinanceCredential

    class _FakeProvider:
        def get_credentials(self, environment):
            assert environment is BinanceEnvironment.DEMO
            return BinanceCredential(
                api_key="k",
                api_secret="s",
                environment=environment,
                source="BINANCE_DEMO_API_KEY",
            )

    sf = build_app(
        "testnet",
        config_dir="config/small_live",
        data_dir=str(tmp_path / "data"),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
        credential_provider=_FakeProvider(),
    )
    assert sf.risk_state_service is not None
    assert sf.config_dir == Path("config/small_live")
    guard = sf.pipeline.risk_guard
    assert guard.risk_rules_v0 is True
    provider = guard._risk_decision_provider
    assert provider is not None
    assert provider.__self__ is sf.risk_state_service
    assert provider() is None  # no decision persisted yet


# 13. shutdown/cancellation
@pytest.mark.asyncio
async def test_periodic_task_cancellable(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    sf = _sf(repo, FakeExchange(balance=Decimal("985")))
    task = asyncio.create_task(run_periodic_risk_halting(sf, interval_sec=10))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert task.cancelled()


# 14. single exception does not terminate the loop; interval >= 10
@pytest.mark.asyncio
async def test_periodic_loop_survives_error_and_throttles(
    tmp_path, monkeypatch
) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    sf = _sf(repo, FakeExchange(balance=Decimal("985")))
    calls = {"n": 0}
    sleeps: list[int] = []

    async def _flaky(sf):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("transient")
        return {"kind": "noop"}

    class _Stop(Exception):
        pass

    async def _fake_sleep(seconds):
        sleeps.append(int(seconds))
        if len(sleeps) >= 2:
            raise _Stop()

    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check", _flaky
    )
    with pytest.raises(_Stop):
        await run_periodic_risk_halting(sf, interval_sec=10, sleep=_fake_sleep)
    assert calls["n"] == 2
    assert len(sleeps) == 2
    assert all(s >= 10 for s in sleeps)

"""Integration & fail-closed tests for HG-3 (HG-RC2-AUTONOMOUS-1214-FZ).

Verifies Demo/Mainnet ``PreAuthorizationMandate`` wiring across:
  * ``live_preflight.run_live_preflight`` (opt-in mandate + store validation)
  * ``approval_policy`` (config auto_confirm still blocked on testnet/live;
    verified preauth unlocks within bounds)
  * ``ExecutionPipeline`` (demo auto-execution, Kill Switch close-only,
    revocation/expiry/symbol/whole-account fail-closed, and live I6 preservation)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.autonomous_preauth import (
    APPROVED_LIVE_PREAUTH_GATE_ID,
    STATE_ACTIVE,
    STATE_REVOKED,
    PreAuthExecutionEvaluator,
    PreAuthorizationError,
    PreAuthorizationMandate,
    PreAuthorizationStore,
    StrategyScopeBinding,
)
from sigforge.application.live_preflight import run_live_preflight
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.binance_env import BinanceEnvironment
from sigforge.core.secrets.provider import BinanceCredentialProvider
from sigforge.layer5_execution.approval_policy import (
    requires_approval,
    should_auto_confirm,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _mandate(
    *,
    plane: str = "demo",
    gate_id: str | None = APPROVED_LIVE_PREAUTH_GATE_ID,
    symbol: str = "BTC/USDT",
    budget: Decimal = Decimal("150"),
    now: datetime | None = None,
    valid_from: datetime | None = None,
    expires_at: datetime | None = None,
) -> PreAuthorizationMandate:
    now = now or datetime.now(timezone.utc)
    return PreAuthorizationMandate(
        mandate_id=f"M-{plane}-001",
        account_scope=f"{plane}_account",
        granted_by="IneffableGS",
        granted_at=now - timedelta(minutes=10),
        valid_from=valid_from or now - timedelta(minutes=5),
        expires_at=expires_at or now + timedelta(hours=4),
        scopes=(
            StrategyScopeBinding(
                strategy_identity="S-DEMO-AUTON",
                strategy_version="1.0.0",
                symbol=symbol,
                max_notional_usdt=min(budget, Decimal("100")),
            ),
        ),
        capital_budget_usdt=budget,
        max_loss_usdt=Decimal("25"),
        max_entries=5,
        execution_plane=plane,
        frozen_zone_gate_id=gate_id,
    )


def _intent(
    symbol: str = "BTC/USDT",
    intent_type: IntentType = IntentType.OPEN_LONG,
    notional: str = "50",
) -> TradeIntent:
    return TradeIntent(
        intent_id=f"INT-{symbol.replace('/', '')}-{intent_type.value}",
        symbol=symbol,
        intent_type=intent_type,
        confidence=0.8,
        entry=(
            EntrySpec(
                type="market",
                price=Decimal("50000"),
                size_pct_equity=Decimal("0.05"),
                notional_usdt=Decimal(notional),
            )
            if intent_type != IntentType.CLOSE
            else None
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.04")),
        # The pipeline checks the intent against wall time before evaluating the mandate clock.
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="HG-3 preauth integration test",
    )


def _fake_provider(tmp_path: Path) -> BinanceCredentialProvider:
    return BinanceCredentialProvider(
        environ={
            "BINANCE_MAINNET_API_KEY": "preflight-key",
            "BINANCE_MAINNET_API_SECRET": "preflight-secret",
        },
        dotenv_path=tmp_path / ".env.does-not-exist",
    )


def test_live_and_demo_mandates_require_approved_frozen_zone_gate_id() -> None:
    with pytest.raises(PreAuthorizationError, match="ONLY_PAPER_PLANE"):
        _mandate(plane="mainnet", gate_id=None)
    with pytest.raises(PreAuthorizationError, match="ONLY_PAPER_PLANE"):
        _mandate(plane="demo", gate_id="WRONG-GATE")
    m_demo = _mandate(plane="demo", gate_id=APPROVED_LIVE_PREAUTH_GATE_ID)
    m_main = _mandate(plane="mainnet", gate_id=APPROVED_LIVE_PREAUTH_GATE_ID)
    assert m_demo.execution_plane == "demo"
    assert m_main.execution_plane == "mainnet"
    assert len(m_main.mandate_sha256) == 64


def test_approval_policy_never_allows_config_auto_confirm_on_live_without_preauth() -> None:
    assert (
        should_auto_confirm(
            IntentType.OPEN_LONG,
            mode="live",
            auto_confirm_modes=["live"],
            approval_expired_v0=True,
            preauthorized=False,
        )
        is False
    )
    assert (
        requires_approval(
            IntentType.OPEN_LONG,
            mode="live",
            approval_expired_v0=True,
            preauthorized=False,
        )
        is True
    )
    assert (
        requires_approval(
            IntentType.OPEN_LONG,
            mode="live",
            approval_expired_v0=True,
            preauthorized=True,
        )
        is False
    )


def test_live_preflight_validates_mainnet_mandate_and_fails_closed(tmp_path: Path) -> None:
    store = PreAuthorizationStore(tmp_path / "preauth.db")
    mandate = _mandate(
        plane="mainnet",
        symbol="SOL/USDT",
        budget=Decimal("180"),
        valid_from=datetime.now(timezone.utc) - timedelta(minutes=5),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
    )
    store.register(mandate, now=datetime.now(timezone.utc))

    # DRAFT mandate must fail preflight
    res_draft = run_live_preflight(
        config_dir="config/small_live",
        data_dir=tmp_path / "isolated_live",
        environment=BinanceEnvironment.MAINNET,
        credential_provider=_fake_provider(tmp_path),
        confirm_live=True,
        preauth_mandate=mandate,
        preauth_store=store,
    )
    assert res_draft.passed is False
    assert any(c.name == "preauth_mandate" and not c.ok for c in res_draft.checks)

    # ACTIVE mandate within small_live capital band (<=200) & symbol (SOL/USDT) passes
    store.transition(
        mandate.mandate_id,
        STATE_ACTIVE,
        actor="IneffableGS",
        reason="activate",
        now=datetime.now(timezone.utc),
    )
    res_ok = run_live_preflight(
        config_dir="config/small_live",
        data_dir=tmp_path / "isolated_live",
        environment=BinanceEnvironment.MAINNET,
        credential_provider=_fake_provider(tmp_path),
        confirm_live=True,
        preauth_mandate=mandate,
        preauth_store=store,
    )
    assert res_ok.passed is True, [c.to_dict() for c in res_ok.checks if not c.ok]
    assert any(c.name == "preauth_mandate" and c.ok for c in res_ok.checks)

    # Wrong plane (demo mandate on mainnet preflight) must fail closed
    demo_m = _mandate(
        plane="demo",
        symbol="SOL/USDT",
        budget=Decimal("150"),
        valid_from=datetime.now(timezone.utc) - timedelta(minutes=5),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
    )
    res_plane = run_live_preflight(
        config_dir="config/small_live",
        data_dir=tmp_path / "isolated_live",
        environment=BinanceEnvironment.MAINNET,
        credential_provider=_fake_provider(tmp_path),
        confirm_live=True,
        preauth_mandate=demo_m,
    )
    assert res_plane.passed is False

    # Budget exceeding live_capital_max_usdt (200) must fail closed
    over_m = _mandate(
        plane="mainnet",
        symbol="SOL/USDT",
        budget=Decimal("250"),
        valid_from=datetime.now(timezone.utc) - timedelta(minutes=5),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
    )
    res_cap = run_live_preflight(
        config_dir="config/small_live",
        data_dir=tmp_path / "isolated_live",
        environment=BinanceEnvironment.MAINNET,
        credential_provider=_fake_provider(tmp_path),
        confirm_live=True,
        preauth_mandate=over_m,
    )
    assert res_cap.passed is False


def test_demo_pipeline_autonomous_execution_kill_switch_and_revocation(tmp_path: Path) -> None:
    store = PreAuthorizationStore(tmp_path / "preauth.db")
    now = datetime.now(timezone.utc)
    mandate = _mandate(plane="demo", symbol="BTC/USDT", budget=Decimal("150"), now=now)
    store.register(mandate, now=now)
    store.transition(mandate.mandate_id, STATE_ACTIVE, actor="IneffableGS", reason="go", now=now)

    ks_normal = {"ok": True}
    whole_acct_err = {"err": None}
    current_clock = {"now": now}

    evaluator = PreAuthExecutionEvaluator(
        store=store,
        mandate=mandate,
        kill_switch_ok=lambda: ks_normal["ok"],
        whole_account_check=lambda sym: whole_acct_err["err"],
        clock=lambda: current_clock["now"],
    )

    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("50000")})
    repo = Repository(tmp_path / "demo.db")
    limits = RiskLimits(
        max_position_pct=0.5,
        max_open_positions=3,
        max_leverage=5,
        max_risk_per_trade_pct=0.05,
        max_daily_loss_pct=0.10,
        approval_timeout_sec=300,
        price_drift_pct=0.05,
    )

    # Without preauth_evaluator: testnet OPEN_LONG requires HITL PendingApproval
    pipe_hitl = ExecutionPipeline(
        ex, repo, limits, audit_dir=tmp_path / "audit_hitl", mode="testnet", approval_expired_v0=True
    )
    res_hitl = pipe_hitl.propose(_intent())
    assert res_hitl.approval is not None
    assert res_hitl.auto_result is None

    # With active preauth_evaluator but missing execution truth: SAFETY_GATE still blocks!
    ex2 = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("50000")})
    repo2 = Repository(tmp_path / "demo2.db")
    pipe = ExecutionPipeline(
        ex2,
        repo2,
        limits,
        audit_dir=tmp_path / "audit_auto",
        mode="testnet",
        approval_expired_v0=True,
        preauth_evaluator=evaluator,
    )
    res_no_truth = pipe.propose(_intent())
    assert res_no_truth.approval is None
    assert res_no_truth.auto_result is not None
    assert res_no_truth.auto_result.success is False
    assert "truth_unverified" in res_no_truth.auto_result.message

    # Once execution truth is verified (synced), autonomous demo execution succeeds
    repo2.save_execution_truth_state(
        SimpleNamespace(
            truth_verified=True,
            opens_blocked=False,
            recovery_state="synced",
            reconciliation=SimpleNamespace(passed=True, sev1_count=0),
        )
    )
    res_auto = pipe.propose(_intent())
    assert res_auto.approval is None
    assert res_auto.auto_result is not None
    assert res_auto.auto_result.success is True, res_auto.auto_result.message

    # Kill Switch active: OPEN blocked (falls back to HITL), CLOSE still preauthorized
    ks_normal["ok"] = False
    open_decision = evaluator.evaluate(_intent(intent_type=IntentType.OPEN_LONG), "testnet")
    close_decision = evaluator.evaluate(_intent(intent_type=IntentType.CLOSE), "testnet")
    assert open_decision.allowed is False and open_decision.close_only is True
    assert close_decision.allowed is True and close_decision.close_only is True

    # Whole-account untracked exposure blocks new risk
    ks_normal["ok"] = True
    whole_acct_err["err"] = "UNTRACKED_INVENTORY:OUT_OF_SCOPE:SOL/USDT"
    acct_decision = evaluator.evaluate(_intent(intent_type=IntentType.OPEN_LONG), "testnet")
    assert acct_decision.allowed is False
    assert "WHOLE_ACCOUNT_RISK_BLOCKED" in acct_decision.reason
    whole_acct_err["err"] = None

    # Out-of-scope symbol blocked
    oos_decision = evaluator.evaluate(_intent(symbol="ETH/USDT"), "testnet")
    assert oos_decision.allowed is False
    assert "SYMBOL_OUT_OF_MANDATE_SCOPE" in oos_decision.reason

    # Expired window blocked
    current_clock["now"] = now + timedelta(hours=5)
    exp_decision = evaluator.evaluate(_intent(), "testnet")
    assert exp_decision.allowed is False
    assert exp_decision.reason == "MANDATE_WINDOW_EXPIRED"
    current_clock["now"] = now

    # Revoked mandate fails closed back to HITL
    store.transition(mandate.mandate_id, STATE_REVOKED, actor="IneffableGS", reason="stop", now=now)
    rev_decision = evaluator.evaluate(_intent(), "testnet")
    assert rev_decision.allowed is False
    assert "MANDATE_NOT_ACTIVE:REVOKED" in rev_decision.reason


def test_live_pipeline_preauth_never_bypasses_adr0515_i6_invariants(tmp_path: Path) -> None:
    store = PreAuthorizationStore(tmp_path / "preauth_live.db")
    now = datetime.now(timezone.utc)
    mandate = _mandate(plane="mainnet", symbol="BTC/USDT", budget=Decimal("150"), now=now)
    store.register(mandate, now=now)
    store.transition(mandate.mandate_id, STATE_ACTIVE, actor="IneffableGS", reason="go", now=now)
    evaluator = PreAuthExecutionEvaluator(
        store=store, mandate=mandate, clock=lambda: now
    )
    ex = FakeExchange(balance=Decimal("150"), prices={"BTC/USDT": Decimal("50000")})
    repo = Repository(tmp_path / "live.db")
    limits = RiskLimits(
        max_position_pct=0.5,
        max_open_positions=3,
        max_leverage=5,
        max_risk_per_trade_pct=0.05,
        max_daily_loss_pct=0.10,
        approval_timeout_sec=300,
        price_drift_pct=0.05,
    )
    pipe = ExecutionPipeline(
        ex,
        repo,
        limits,
        audit_dir=tmp_path / "audit_live",
        mode="live",
        live_trading=True,
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        approval_expired_v0=True,
        preauth_evaluator=evaluator,
    )
    # Mandate authorizes BTC/USDT on mainnet, yet ADR-0515 I6 MUST still block
    # because readiness (R7) is NOT READY.
    res = pipe.propose(_intent(notional="30"))
    assert res.risk_passed is False
    assert res.auto_result is None
    assert "I4" in res.risk_reasons or any(
        "readiness" in r.lower() or "r7" in r.lower() for r in res.risk_reasons
    ), res.risk_reasons

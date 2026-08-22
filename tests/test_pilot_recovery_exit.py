"""Venue-only recovery exit: OMS None + venue position -> sanctioned close."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.evidence import PilotEvidenceStore
from sigforge.pilot.harness import PilotExecutionGuard, PilotHarness, PilotRuntime
from sigforge.pilot.state import PilotStateMachine


def _pipeline(tmp_path, exchange: FakeExchange) -> tuple[ExecutionPipeline, Repository]:
    repo = Repository(tmp_path / "sigforge.db")
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        RiskLimits(
            max_position_pct=0.10,
            max_risk_per_trade_pct=0.02,
            max_daily_loss_pct=0.03,
            max_open_positions=1,
            approval_timeout_sec=600,
            price_drift_pct=0.005,
            max_leverage=1,
            liquidation_buffer_pct=0.2,
        ),
        audit_dir=tmp_path / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=TradingContext(
            mode=TradingMode.PAPER,
            venue="fake",
            execution_backend=ExecutionBackend.NATIVE,
            risk_profile="pilot",
            approval_policy="hitl",
            capital_limit=CapitalLimit(
                min_usdt=Decimal("100"), max_usdt=Decimal("200")
            ),
            allow_real_order=False,
        ),
    )
    return pipeline, repo


def _harness(tmp_path, exchange: FakeExchange, *, mode: str = "paper") -> PilotHarness:
    pipeline, repo = _pipeline(tmp_path, exchange)
    runtime = PilotRuntime(
        pipeline=pipeline,
        repository=repo,
        settings=load_sigforge_settings("config/pilot"),
        data_dir=Path(tmp_path),
        mode=mode,
        config_dir=Path("config/pilot"),
    )
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER, run_id="run-rec-exit")
    return PilotHarness(
        config,
        runtime,
        consent=False,
        state=PilotStateMachine(initial=PilotPhase.P1_PAPER),
        evidence=PilotEvidenceStore(tmp_path),
    )


def _seed_venue_only(exchange: FakeExchange, pipeline: ExecutionPipeline) -> dict:
    """Simulate a fail-closed entry: venue filled, OMS order SUBMITTED, no fill."""
    order = exchange.create_entry_order(
        "SOL/USDT", "buy", "market", Decimal("0.55"), None,
        client_order_id="cli-venue-only",
    )
    exchange.set_position_size("SOL/USDT", Decimal("0.55"))
    oms = pipeline.oms
    oid = "oms-venue-only"
    oms.create_order(
        order_id=oid,
        symbol="SOL/USDT",
        client_order_id="cli-venue-only",
        internal_order_id=oid,
    )
    oms.transition_order(oid, OrderStatus.ACCEPTED)
    oms.bind_exchange_order_id(oid, str(order["id"]))
    oms.transition_order(oid, OrderStatus.SUBMITTED)
    return order


def _exchange() -> FakeExchange:
    return FakeExchange(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )


def test_venue_only_recovery_exit_succeeds(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    assert harness.runtime.repository.get_open_position_for_symbol("SOL/USDT") is None
    outcome = harness.exit_replay(symbol="SOL/USDT")
    assert outcome.accepted is True
    assert outcome.action == "closed"
    assert getattr(outcome.order, "close_execution_verified", False) is True
    assert ex.fetch_position_size("SOL/USDT") == 0
    assert harness.runtime.repository.get_open_position_for_symbol("SOL/USDT") is None
    assert harness.runtime.pipeline.approval_manager.list_pending() == []


def test_venue_only_recovery_with_no_venue_position_fails_closed(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    with pytest.raises(PilotExecutionGuard):
        harness.exit_replay(symbol="SOL/USDT")
    assert harness.runtime.repository.list_fills() == []


def test_recovery_quantity_exceeding_venue_rejected(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex, mode="live")
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    ex.set_position_size("SOL/USDT", Decimal("0.30"))  # venue smaller than OMS recovery
    with pytest.raises(PilotExecutionGuard):
        harness.exit_replay(symbol="SOL/USDT")


def test_recovery_close_never_opens_reverse_position(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    outcome = harness.exit_replay(symbol="SOL/USDT")
    assert outcome.action == "closed"
    assert ex.fetch_position_size("SOL/USDT") == 0
    pos = harness.runtime.repository.get_open_position_for_symbol("SOL/USDT")
    assert pos is None


def test_reduce_only_close_failure_fails_closed(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    ex.fail_entry = True  # fail the recovery close, not the seed entry
    with pytest.raises(PilotExecutionGuard):
        harness.exit_replay(symbol="SOL/USDT")


class _NoReduceFake(FakeExchange):
    """Simulates a venue that does not reduce the position on close."""

    def create_entry_order(
        self, symbol, side, order_type, amount, price=None, client_order_id=None, **kw
    ):
        if kw.get("reduce_only"):
            return self._new_order(
                symbol, side, amount, "closed", price or self.fetch_ticker_price(symbol)
            )
        return super().create_entry_order(
            symbol, side, order_type, amount, price,
            client_order_id=client_order_id, **kw,
        )


def test_close_unverified_fails(tmp_path):
    ex = _NoReduceFake(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    with pytest.raises(PilotExecutionGuard):
        harness.exit_replay(symbol="SOL/USDT")


def test_reconciliation_fail_blocks_recovery_exit(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex, mode="live")
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.runtime.repository.set_state(
        "execution_truth_state",
        json.dumps(
            {
                "truth_verified": True,
                "reconciliation_pass": False,
                "recovery_state": "recon_failed",
            }
        ),
    )
    with pytest.raises(PilotExecutionGuard):
        harness.exit_replay(symbol="SOL/USDT")


def test_kill_switch_still_allows_emergency_flatten_semantics(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.runtime.repository.save_safety_state(
        {"state": "halted", "kill_switch": True}
    )
    outcome = harness.exit_replay(symbol="SOL/USDT")
    assert outcome.action == "closed"
    assert ex.fetch_position_size("SOL/USDT") == 0


def test_recovery_exit_no_cert_promotion_evidence(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.exit_replay(symbol="SOL/USDT")
    records = harness.evidence_records()
    assert records
    for r in records:
        assert r["candidate_id"] is None
        assert r["evidence_id"] is None
        assert r["dataset_fingerprint"] is None
        assert r["snapshot_manifest_id"] is None
        assert r["certification_status"] is None
        assert "promotion_stage" not in r
        assert "real_trading_eligible" not in r


def test_recovery_exit_does_not_change_real_trading_eligible(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.exit_replay(symbol="SOL/USDT")
    payload = harness.state.snapshot()
    assert "real_trading_eligible" not in payload
    assert "certified_candidate" not in payload


def test_recovery_exit_no_new_approval_no_candidate(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.exit_replay(symbol="SOL/USDT")
    assert harness.runtime.pipeline.approval_manager.list_pending() == []
    records = harness.evidence_records()
    for r in records:
        assert "candidate_id" in r and r["candidate_id"] is None


def test_recovery_exit_evidence_no_secrets(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.exit_replay(symbol="SOL/USDT")
    secret_hints = ("api_key", "api_secret", "authorization", "credential", "token")
    for r in harness.evidence_records():
        text = json.dumps(r).lower()
        assert not any(h in text for h in secret_hints)


def test_recovery_exit_uses_human_source_only(tmp_path):
    ex = _exchange()
    harness = _harness(tmp_path, ex)
    pipeline = harness.runtime.pipeline
    _seed_venue_only(ex, pipeline)
    harness.exit_replay(symbol="SOL/USDT")
    records = harness.evidence_records()
    assert all(r.get("intent_source") == "HUMAN" for r in records)

"""Audited fill correction (VOID) tests (G6 recovery).

Original fills are immutable; a VOID correction excludes a fill from OMS
position projection; reconciliation still runs through ExecutionTruthStartup
(no safety-gate bypass). No venue order is placed.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_correction import FillCorrectionService
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup
from sigforge.persistence.repository import Repository


def _make(tmp_path, ex):
    repo = Repository(tmp_path / "fc.db")
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    return oms, repo


def _seed_g6_like_fills(oms) -> None:
    """G6-shaped fill history: entry + false close + real close -> short 0.0008."""

    oms.record_execution(
        fill_id="28531120445:1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.0008"),
        price=Decimal("64995.1"),
        client_order_id="g6-entry",
        exchange_order_id="28531120445",
        intent_type="open_long",
    )
    oms.record_execution(
        fill_id="28529624801:1",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("0.0008"),
        price=Decimal("65183.5"),
        client_order_id="f1-cleanup-reduce",
        exchange_order_id="28529624801",
        intent_type="close",
    )
    oms.record_execution(
        fill_id="28531153265:1",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("0.0008"),
        price=Decimal("64984.9"),
        client_order_id="g6-recovery-close",
        exchange_order_id="28531153265",
        intent_type="close",
    )


def _truth_startup(oms, ex) -> ExecutionTruthStartup:
    return ExecutionTruthStartup(
        oms=oms,
        position_sync=PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET),
        fill_recovery=FillRecovery(oms, ex, recovery_v0=True),
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )


# --- 1. immutable fill preserved ---


def test_immutable_fill_preserved(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)
    before = repo.get_fill("28529624801:1")

    svc = FillCorrectionService(repo)
    svc.void_fill(
        original_fill_id="28529624801:1",
        reason="idempotency collision historical order reused",
        source="g6-recovery",
        evidence="g6 RCA",
    )
    after = repo.get_fill("28529624801:1")
    assert before == after  # raw row untouched
    assert len(repo.list_fills()) == 3


# --- 2. VOID correction changes projection ---


def test_void_correction_changes_projection(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)

    pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None and pos.side == "short" and pos.size == Decimal("0.0008")

    svc = FillCorrectionService(repo, oms=oms)
    result = svc.void_fill(
        original_fill_id="28529624801:1",
        reason="idempotency collision historical order reused",
        source="g6-recovery",
        evidence="g6 RCA",
    )
    # entry (+0.0008) + real close (-0.0008) -> flat once the false fill is voided
    assert result["recompute_position"] is None
    assert repo.get_open_position_for_symbol("BTC/USDT") is None
    # effective fills exclude the voided fill; raw ledger unchanged
    assert len(repo.effective_fills_for_symbol("BTC/USDT")) == 2
    assert len(repo.list_fills_for_symbol("BTC/USDT")) == 3


# --- 3. no correction -> projection unchanged ---


def test_no_correction_projection_unchanged(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)
    assert repo.list_fill_corrections() == []
    pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None and pos.side == "short" and pos.size == Decimal("0.0008")


# --- 4. correction audit complete ---


def test_correction_audit_complete(tmp_path) -> None:
    from sigforge.audit.logger import AuditLogger

    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)
    audit_dir = tmp_path / "audit"
    audit = AuditLogger(audit_dir)

    svc = FillCorrectionService(repo, audit=audit)
    svc.void_fill(
        original_fill_id="28529624801:1",
        reason="idempotency collision historical order reused",
        source="g6-recovery",
        evidence="g6 RCA",
    )
    files = list(audit_dir.glob("audit-*.jsonl"))
    assert files
    import json

    events = [
        json.loads(line)
        for f in files
        for line in f.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    created = [e for e in events if e["event"] == "fill_correction_created"]
    assert len(created) == 1
    ev = created[0]
    assert ev["correction_id"]
    assert ev["original_fill_id"] == "28529624801:1"
    assert ev["correction_type"] == "VOID"
    assert ev["reason"] == "idempotency collision historical order reused"
    assert ev["source"] == "g6-recovery"
    assert ev["evidence"] == "g6 RCA"


# --- 5. reconciliation recovers truth_verified after VOID ---


def test_reconciliation_recovers_truth_verified(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))  # venue flat
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)

    svc = FillCorrectionService(repo, oms=oms)
    svc.void_fill(
        original_fill_id="28529624801:1",
        reason="idempotency collision historical order reused",
        source="g6-recovery",
        evidence="g6 RCA",
    )
    assert repo.get_open_position_for_symbol("BTC/USDT") is None  # flat after VOID

    result = _truth_startup(oms, ex).run(
        configured_universe=["BTC/USDT"], venue_connected=True
    )
    assert result.truth_verified is True
    assert result.opens_blocked is False
    assert result.recovery_state.value == "synced"


# --- 6. original fill never deleted ---


def test_original_fill_never_deleted(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)
    svc = FillCorrectionService(repo, oms=oms)
    svc.void_fill(
        original_fill_id="28529624801:1",
        reason="idempotency collision historical order reused",
        source="g6-recovery",
        evidence="g6 RCA",
    )
    assert repo.get_fill("28529624801:1") is not None
    corrections = repo.list_fill_corrections()
    assert len(corrections) == 1
    assert corrections[0]["original_fill_id"] == "28529624801:1"


def test_double_void_rejected(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)
    svc = FillCorrectionService(repo)
    svc.void_fill(
        original_fill_id="28529624801:1",
        reason="r",
        source="s",
        evidence="e",
    )
    with pytest.raises(ValueError, match="already has a VOID correction"):
        svc.void_fill(
            original_fill_id="28529624801:1",
            reason="r2",
            source="s2",
            evidence="e2",
        )


def test_void_unknown_fill_rejected(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make(tmp_path, ex)
    svc = FillCorrectionService(repo)
    with pytest.raises(ValueError, match="unknown fill_id"):
        svc.void_fill(original_fill_id="nope:1", reason="r", source="s")


# --- 7. no safety-gate bypass ---


def test_correction_alone_does_not_unlock_truth(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    oms, repo = _make(tmp_path, ex)
    _seed_g6_like_fills(oms)

    svc = FillCorrectionService(repo, oms=oms)  # no reconciliation_fn
    result = svc.void_fill(
        original_fill_id="28529624801:1",
        reason="r",
        source="s",
        evidence="e",
    )
    # truth untouched by the correction itself
    assert result["reconciliation"] is None
    assert repo.load_execution_truth_state() is None

    # and a genuine mismatch still blocks through the normal path
    startup = _truth_startup(oms, ex)
    out = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert out.truth_verified is True  # venue 0 == local 0 after VOID


def test_mismatch_without_correction_still_blocks(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    oms, repo = _make(tmp_path, ex)
    # local long 0.0008 vs venue flat -> mismatch, NO correction
    oms.record_execution(
        fill_id="e1:1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.0008"),
        price=Decimal("65000"),
        client_order_id="e1",
        exchange_order_id="e1",
        intent_type="open_long",
    )
    out = _truth_startup(oms, ex).run(
        configured_universe=["BTC/USDT"], venue_connected=True
    )
    assert out.truth_verified is False
    assert out.opens_blocked is True
    assert out.recovery_state.value == "mismatch"

"""WP-08F execution-truth blind-spot regression tests.

Covers the ledger-visibility contract that eliminates the F1 cleanup blind
spot: adapter-level executions that change a venue position must always be
recorded in the OMS/execution ledger (order row + fill + position projection),
so "exchange succeeded" is never "ledger unaware". No venue order is placed by
these tests (FakeExchange only).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.position import Position
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync
from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
)
from sigforge.layer5_execution.safety.kill import CONFIRM_KILL, KillSwitch
from sigforge.layer5_execution.safety.machine import SafetyStateMachine
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup
from sigforge.persistence.repository import Repository


def _load_drill():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "f1_demo_order_drill.py"
    spec = importlib.util.spec_from_file_location("f1_demo_order_drill", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


drill = _load_drill()


def _oms(tmp_path, *, fill_immutable_v0: bool = True, oms_lifecycle_v0: bool = True):
    repo = Repository(tmp_path / "ledger.db")
    ex = FakeExchange(
        balance=Decimal("1000"),
        prices={"BTC/USDT": Decimal("65183.5")},
    )
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=oms_lifecycle_v0,
        fill_immutable_v0=fill_immutable_v0,
    )
    return oms, repo, ex


def _seed_entry(oms, ex, *, amount: str, price: str = "65189") -> None:
    """Simulate a real venue entry that the OMS path records."""
    order = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal(amount), client_order_id="entry"
    )
    ex.set_position_size("BTC/USDT", Decimal(amount))
    oms.record_execution(
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal(amount),
        price=Decimal(price),
        client_order_id="entry",
        exchange_order_id=order["id"],
        intent_type="open_long",
    )
    return order


def _truth_startup(oms, ex) -> ExecutionTruthStartup:
    position_sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    fill_recovery = FillRecovery(oms, ex, recovery_v0=True)
    return ExecutionTruthStartup(
        oms=oms,
        position_sync=position_sync,
        fill_recovery=fill_recovery,
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )


def _seed_flatten(repo) -> None:
    SafetyStateMachine(repo)
    KillSwitch(repo).trigger(
        reason="pre_flatten",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )


def _position(repo, **overrides) -> Position:
    base = dict(
        position_id="p1",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0.1"),
        entry_price=Decimal("100"),
        signal_id="i1",
        opened_at=datetime.now(timezone.utc),
        stop_loss_price=Decimal("98"),
        take_profit_price=Decimal("106"),
        leverage=3,
        liquidation_price=Decimal("70"),
    )
    base.update(overrides)
    pos = Position(**base)
    repo.save_position(pos)
    return pos


# --- 1. entry -> venue fill -> OMS fill ---


def test_entry_fill_recorded_via_oms(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.0008")

    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert len(fills) == 1
    assert fills[0]["side"] == "buy" and fills[0]["amount"] == "0.0008"
    pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None and pos.size == Decimal("0.0008") and pos.side == "long"


# --- 2. close/reduce -> venue fill -> OMS fill ---


def test_execute_reduce_only_close_records_ledger(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.0008")

    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id="f1-cleanup-reduce",
    )
    assert result.success is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert repo.get_open_position_for_symbol("BTC/USDT") is None
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert len(fills) == 2
    assert any(f["side"] == "sell" and f["amount"] == "0.0008" for f in fills)
    row = repo.get_order(result.internal_order_id)
    assert row is not None
    assert row["exchange_order_id"] == result.exchange_order_id
    assert row["status"] == "filled"
    assert row["client_order_id"] == "f1-cleanup-reduce"


# --- 3. venue flat -> OMS flat (no-op close) ---


def test_execute_reduce_only_close_flat_venue_noop(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    before = len(repo.list_fills())
    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id="noop",
    )
    assert result.success is True
    assert result.message == "no_venue_position_to_close"
    assert len(repo.list_fills()) == before
    assert len(repo.list_orders()) == before


# --- 4. cleanup execution -> no truth mismatch ---


def test_cleanup_execution_no_truth_mismatch(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.0008")

    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id="f1-cleanup-reduce",
    )
    assert result.success is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert repo.get_open_position_for_symbol("BTC/USDT") is None

    startup = _truth_startup(oms, ex)
    out = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert out.truth_verified is True
    assert out.reconciliation.passed is True
    assert out.reconciliation.sev1_count == 0


# --- 5. duplicate fill -> idempotent ---


def test_duplicate_fill_idempotent(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    order = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.0008"), client_order_id="dup"
    )
    rec1 = oms.record_execution(
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.0008"),
        price=Decimal("65189"),
        client_order_id="dup",
        exchange_order_id=order["id"],
        intent_type="open_long",
    )
    rec2 = oms.record_execution(
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.0008"),
        price=Decimal("65189"),
        client_order_id="dup",
        exchange_order_id=order["id"],
        intent_type="open_long",
    )
    assert rec1["fill_written"] is True
    assert rec2["fill_written"] is False
    assert len(repo.list_fills_for_symbol("BTC/USDT")) == 1


# --- 6. startup reconciliation after close ---


def test_startup_reconciliation_after_close(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.0008")
    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id="close",
    )
    assert result.success is True

    startup = _truth_startup(oms, ex)
    out = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert out.truth_verified is True
    assert out.recovery_state.value == "synced"
    assert out.opens_blocked is False


# --- 7a. emergency flatten ledger visibility (OMS wired) ---


def test_emergency_flatten_ledger_visibility(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.5")
    _seed_flatten(repo)

    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",), oms=oms)
    result = eng.request(
        reason="ops_flatten",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert len(fills) == 2
    assert any(f["side"] == "sell" for f in fills)
    assert repo.get_open_position_for_symbol("BTC/USDT") is None

    startup = _truth_startup(oms, ex)
    out = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert out.truth_verified is True
    assert out.reconciliation.sev1_count == 0


# --- 7b. emergency flatten legacy path still records fills ---


def test_emergency_flatten_legacy_still_records_fills(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.5")
    _seed_flatten(repo)

    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    result = eng.request(
        reason="ops_flatten",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is True
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert len(fills) == 2
    assert any(f["side"] == "sell" for f in fills)
    assert repo.get_open_position_for_symbol("BTC/USDT") is None


# --- 7c. protector liquidation force-close ledger visibility ---


def test_protector_liquidation_force_close_ledger_visible(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    ex.set_price("BTC/USDT", Decimal("72"))
    _seed_entry(oms, ex, amount="0.1", price="100")
    ex.set_position_size("BTC/USDT", Decimal("0.1"))

    protector = Protector(
        ex,
        repo,
        liquidation_warn_pct=0.05,
        oms=oms,
    )
    _position(repo)
    report = protector.run_once()
    assert "p1" in report["force_reduced"]
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert any(f["side"] == "sell" for f in fills)
    assert repo.get_open_position_for_symbol("BTC/USDT") is None


# --- 7d. force_reduce ledger visibility (OMS fill writer) ---


def test_force_reduce_ledger_visibility(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.5")

    oms.record_fill(
        fill_id="reduce:1",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("0.25"),
        price=Decimal("65183.5"),
        intent_type="force_reduce",
        trace_id="force-reduce",
    )
    oms.recompute_position("BTC/USDT")
    pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None and pos.size == Decimal("0.25")
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert any(f["intent_type"] == "force_reduce" for f in fills)


# --- 8. F1 drill cleanup now goes through the OMS-visible path ---


def test_f1_drill_cleanup_goes_through_oms(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    _seed_entry(oms, ex, amount="0.0008")

    class _Pipeline:
        pass

    class _SF:
        pass

    sf = _SF()
    sf.pipeline = _Pipeline()
    sf.pipeline.oms = oms
    sf.pipeline.exchange = ex

    result = drill._cleanup_position(
        sf,
        "BTC/USDT",
        Decimal("0"),
        {"normalized_amount": Decimal("0.0008")},
    )
    assert result is not None
    assert result["closed"] == Decimal("0.0008")
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    fills = repo.list_fills_for_symbol("BTC/USDT")
    assert len(fills) == 2
    assert any(f["side"] == "sell" for f in fills)
    assert repo.get_open_position_for_symbol("BTC/USDT") is None

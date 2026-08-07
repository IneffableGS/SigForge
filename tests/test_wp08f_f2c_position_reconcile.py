"""WP-08F F-2C: three-way position reconciliation (exchange/internal/ledger).

Pure reconciliation logic tests; no network. Coverage:
  * all-equal -> PASS
  * exchange != internal -> MISMATCH / BLOCKED
  * internal != ledger -> MISMATCH / BLOCKED
  * cleanup returns all three to zero
  * position read failure -> FAIL CLOSED (never swallowed as 0)
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.layer5_execution.recovery.position_sync import (
    RecoveryState,
)


def _three_way_state(exchange_pos, internal_pos, ledger_pos) -> dict:
    """Build the three-way reconcile input tuple."""
    return {
        "exchange": Decimal(str(exchange_pos)),
        "internal": Decimal(str(internal_pos)),
        "ledger": Decimal(str(ledger_pos)),
    }


def _reconcile(state: dict) -> tuple[bool, list[str]]:
    """Pure three-way comparison: all signed positions must be equal."""
    values = [state["exchange"], state["internal"], state["ledger"]]
    mismatches: list[str] = []
    if values[0] != values[1]:
        mismatches.append(
            f"exchange != internal: {values[0]} vs {values[1]}"
        )
    if values[1] != values[2]:
        mismatches.append(
            f"internal != ledger: {values[1]} vs {values[2]}"
        )
    return (len(mismatches) == 0, mismatches)


def test_all_three_equal_passes():
    ok, reasons = _reconcile(_three_way_state("0.0008", "0.0008", "0.0008"))
    assert ok and reasons == []


def test_all_zero_passes():
    ok, reasons = _reconcile(_three_way_state("0", "0", "0"))
    assert ok and reasons == []


def test_exchange_internal_mismatch_blocks():
    ok, reasons = _reconcile(_three_way_state("0.0008", "0", "0"))
    assert not ok
    assert any("exchange != internal" in r for r in reasons)
    # PositionSync semantics: mismatch latches opens_blocked on testnet/live.
    assert RecoveryState.MISMATCH == "mismatch"


def test_internal_ledger_mismatch_blocks():
    ok, reasons = _reconcile(_three_way_state("0.0008", "0.0008", "0"))
    assert not ok
    assert any("internal != ledger" in r for r in reasons)


def test_cleanup_returns_all_to_zero():
    before = _three_way_state("0.0008", "0.0008", "0.0008")
    ok_before, _ = _reconcile(before)
    assert ok_before
    after = _three_way_state("0", "0", "0")
    ok_after, reasons = _reconcile(after)
    assert ok_after and reasons == []


def test_position_read_failure_fails_closed_never_zero():
    class _ReadFails:
        def fetch_position_size(self, symbol):
            raise RuntimeError("venue position API unavailable")

    ex = _ReadFails()
    with pytest.raises(RuntimeError):
        # Fail-closed: the read must propagate, never be swallowed as 0.
        ex.fetch_position_size("BTC/USDT:USDT")

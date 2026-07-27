"""Phase 1B — Execution Truth Verified predicate (ETAS §3.2a)."""

from __future__ import annotations

from sigforge.layer5_execution.recovery.position_sync import RecoveryState
from sigforge.layer5_execution.truth.verified import (
    TruthSnapshot,
    is_truth_verified,
    trading_opens_allowed,
)


def test_truth_verified_requires_all_predicates() -> None:
    ok = TruthSnapshot(
        recovery_state=RecoveryState.SYNCED,
        opens_blocked=False,
        reconciliation_pass=True,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
        venue_connected=True,
    )
    assert is_truth_verified(ok) is True


def test_truth_verified_false_when_opens_blocked() -> None:
    snap = TruthSnapshot(
        recovery_state=RecoveryState.SYNCED,
        opens_blocked=True,
        reconciliation_pass=True,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
        venue_connected=True,
    )
    assert is_truth_verified(snap) is False


def test_truth_verified_false_when_immutable_off() -> None:
    snap = TruthSnapshot(
        recovery_state=RecoveryState.SYNCED,
        opens_blocked=False,
        reconciliation_pass=True,
        immutable_fills_enabled=False,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
        venue_connected=True,
    )
    assert is_truth_verified(snap) is False


def test_truth_verified_false_on_wallet_fetch_mode() -> None:
    snap = TruthSnapshot(
        recovery_state=RecoveryState.SYNCED,
        opens_blocked=False,
        reconciliation_pass=True,
        immutable_fills_enabled=True,
        position_fetch_mode="wallet",
        position_mode="net_one_way",
        venue_connected=True,
    )
    assert is_truth_verified(snap) is False


def test_truth_verified_false_on_hedge_mode() -> None:
    snap = TruthSnapshot(
        recovery_state=RecoveryState.SYNCED,
        opens_blocked=False,
        reconciliation_pass=True,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="hedge",
        venue_connected=True,
    )
    assert is_truth_verified(snap) is False


def test_trading_opens_allowed_paper_bypasses_truth() -> None:
    bad = TruthSnapshot(
        recovery_state=RecoveryState.INIT_REQUIRED,
        opens_blocked=True,
        reconciliation_pass=False,
        immutable_fills_enabled=False,
        position_fetch_mode="unknown",
        position_mode="unknown",
        venue_connected=False,
    )
    assert trading_opens_allowed(mode="paper", snap=bad) is True


def test_trading_opens_allowed_testnet_requires_truth() -> None:
    bad = TruthSnapshot(
        recovery_state=RecoveryState.MISMATCH,
        opens_blocked=True,
        reconciliation_pass=False,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
        venue_connected=True,
    )
    assert trading_opens_allowed(mode="testnet", snap=bad) is False

    good = TruthSnapshot(
        recovery_state=RecoveryState.SYNCED,
        opens_blocked=False,
        reconciliation_pass=True,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
        venue_connected=True,
    )
    assert trading_opens_allowed(mode="testnet", snap=good) is True

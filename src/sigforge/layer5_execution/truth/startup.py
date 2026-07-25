"""Execution Truth startup orchestrator — ETAS §3."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.recovery.position_sync import RecoveryState
from sigforge.layer5_execution.truth.reconciliation import (
    ReconciliationReport,
    reconcile_positions,
)
from sigforge.layer5_execution.truth.sync_universe import build_sync_universe
from sigforge.layer5_execution.truth.verified import TruthSnapshot, is_truth_verified

if TYPE_CHECKING:
    from sigforge.layer5_execution.oms import OrderManagementSystem
    from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
    from sigforge.layer5_execution.recovery.position_sync import PositionSync

_RECOVERABLE = frozenset({OrderStatus.SUBMITTED, OrderStatus.PARTIAL_FILLED})


@dataclass(frozen=True)
class TruthStartupResult:
    truth_verified: bool
    opens_blocked: bool
    recovery_state: RecoveryState
    reconciliation: ReconciliationReport
    recover_count: int
    symbols_synced: tuple[str, ...]
    snapshot: TruthSnapshot
    error: str | None = None


class ExecutionTruthStartup:
    """Mandatory startup recovery path for testnet/live Truth Plane."""

    def __init__(
        self,
        *,
        oms: OrderManagementSystem,
        position_sync: PositionSync,
        fill_recovery: FillRecovery,
        mode: TradingMode | str,
        immutable_fills_enabled: bool,
        position_fetch_mode: str = "futures_position",
        position_mode: str = "net_one_way",
    ) -> None:
        self.oms = oms
        self.position_sync = position_sync
        self.fill_recovery = fill_recovery
        self.mode = mode if isinstance(mode, TradingMode) else TradingMode(str(mode))
        self.immutable_fills_enabled = bool(immutable_fills_enabled)
        self.position_fetch_mode = position_fetch_mode
        self.position_mode = position_mode

    def run(
        self,
        *,
        configured_universe: list[str] | tuple[str, ...] | None = None,
        venue_connected: bool = True,
        skip_recover: bool = False,
        skip_sync: bool = False,
    ) -> TruthStartupResult:
        if self.oms.repository is None:
            raise RuntimeError("ExecutionTruthStartup requires OMS.repository")

        recover_count = 0
        error: str | None = None
        if not skip_recover:
            try:
                recover_count = self.fill_recovery.recover_open_orders()
            except Exception as exc:  # noqa: BLE001 — fail-closed boundary
                self.position_sync.mark_failed(f"fill_recovery_failed: {exc}")
                error = str(exc)
                return self._finalize(
                    recover_count=0,
                    symbols_synced=(),
                    venue_connected=venue_connected,
                    error=error,
                    local_sizes={},
                    venue_sizes={},
                )

        configured = list(configured_universe or [])
        local_open = [
            p.symbol
            for p in self.oms.repository.list_open_positions()
            if p.size != 0
        ]
        recoverable = [
            row["symbol"]
            for row in self.oms.repository.list_orders(statuses=_RECOVERABLE)
        ]
        universe = build_sync_universe(
            local_open_symbols=local_open,
            recoverable_order_symbols=recoverable,
            configured_universe=configured,
        )

        # Recompute projection for entire sync universe.
        for symbol in universe:
            self.oms.recompute_position(symbol)

        local_sizes: dict[str, Decimal] = {}
        venue_sizes: dict[str, Decimal] = {}
        synced: list[str] = []

        if skip_sync:
            pass
        elif not universe:
            self.position_sync.mark_empty_exposure_synced()
        else:
            for symbol in universe:
                try:
                    venue_size = Decimal(
                        str(self.oms.exchange.fetch_position_size(symbol))
                    )
                except Exception as exc:  # noqa: BLE001
                    self.position_sync.mark_failed(
                        f"venue_fetch_failed:{symbol}:{exc}"
                    )
                    error = str(exc)
                    break
                result = self.position_sync.sync(
                    symbol,
                    venue_size=venue_size,
                    mode=self.mode,
                )
                local_sizes[symbol] = result.oms_size
                venue_sizes[symbol] = result.venue_size
                synced.append(symbol)
                if not result.matched:
                    break

        return self._finalize(
            recover_count=recover_count,
            symbols_synced=tuple(synced),
            venue_connected=venue_connected and error is None,
            error=error,
            local_sizes=local_sizes,
            venue_sizes=venue_sizes,
        )

    def _finalize(
        self,
        *,
        recover_count: int,
        symbols_synced: tuple[str, ...],
        venue_connected: bool,
        error: str | None,
        local_sizes: dict[str, Decimal],
        venue_sizes: dict[str, Decimal],
    ) -> TruthStartupResult:
        report = reconcile_positions(
            local_sizes=local_sizes,
            venue_sizes=venue_sizes,
        )
        if not report.passed:
            # Sev-1 must keep opens blocked on mandatory modes.
            if self.mode in {TradingMode.TESTNET, TradingMode.LIVE}:
                if not self.position_sync.opens_blocked:
                    # Force latch via failed mark if sync somehow cleared.
                    self.position_sync.mark_failed(
                        report.findings[0].message if report.findings else "recon_sev1"
                    )

        snap = TruthSnapshot(
            recovery_state=self.position_sync.recovery_state,
            opens_blocked=self.position_sync.opens_blocked,
            reconciliation_pass=report.reconciliation_pass,
            immutable_fills_enabled=self.immutable_fills_enabled,
            position_fetch_mode=self.position_fetch_mode,
            position_mode=self.position_mode,
            venue_connected=venue_connected,
        )
        verified = is_truth_verified(snap) and error is None
        result = TruthStartupResult(
            truth_verified=verified,
            opens_blocked=self.position_sync.opens_blocked,
            recovery_state=self.position_sync.recovery_state,
            reconciliation=report,
            recover_count=recover_count,
            symbols_synced=symbols_synced,
            snapshot=snap,
            error=error,
        )
        self.oms.repository.save_execution_truth_state(result)
        return result

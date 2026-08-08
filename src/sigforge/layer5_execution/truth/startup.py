"""Execution Truth startup orchestrator — ETAS §3 / Phase 1D hardened."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.recovery.position_sync import RecoveryState
from sigforge.layer5_execution.truth.reconciliation import (
    ReconciliationReport,
    reconcile_execution,
)
from sigforge.layer5_execution.truth.skip_policy import assert_skip_flags_allowed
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
    error_exc: BaseException | None = None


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

        # BLK-1: hard fail — do not warn-and-continue
        assert_skip_flags_allowed(
            mode=str(self.mode.value if isinstance(self.mode, TradingMode) else self.mode),
            skip_recover=skip_recover,
            skip_sync=skip_sync,
        )

        recover_count = 0
        error: str | None = None
        error_exc: BaseException | None = None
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
                    error_exc=exc,
                    local_sizes={},
                    venue_sizes={},
                    local_orders={},
                    venue_orders={},
                    local_fills={},
                    venue_fills={},
                )

        configured = list(configured_universe or [])
        local_open = [
            p.symbol
            for p in self.oms.repository.list_open_positions()
            if p.size != 0
        ]
        recoverable_rows = list(
            self.oms.repository.list_orders(statuses=_RECOVERABLE)
        )
        recoverable = [row["symbol"] for row in recoverable_rows]
        universe = build_sync_universe(
            local_open_symbols=local_open,
            recoverable_order_symbols=recoverable,
            configured_universe=configured,
        )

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
                    error_exc = exc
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

        local_orders, venue_orders, local_fills, venue_fills = self._collect_order_fill_maps(
            universe=universe,
            recoverable_rows=recoverable_rows,
        )

        return self._finalize(
            recover_count=recover_count,
            symbols_synced=tuple(synced),
            venue_connected=venue_connected and error is None,
            error=error,
            error_exc=error_exc,
            local_sizes=local_sizes,
            venue_sizes=venue_sizes,
            local_orders=local_orders,
            venue_orders=venue_orders,
            local_fills=local_fills,
            venue_fills=venue_fills,
        )

    def _collect_order_fill_maps(
        self,
        *,
        universe: list[str],
        recoverable_rows: list[dict],
    ) -> tuple[dict[str, str], dict[str, str], dict[str, dict], dict[str, dict]]:
        local_orders: dict[str, str] = {}
        for row in recoverable_rows:
            key = (
                row.get("exchange_order_id")
                or row.get("client_order_id")
                or row.get("order_id")
            )
            if key:
                local_orders[str(key)] = str(row.get("status") or "")

        venue_orders: dict[str, str] = {}
        for symbol in universe:
            try:
                raw = self.oms.exchange.fetch_open_orders(symbol)
            except Exception:
                continue
            if not isinstance(raw, (list, tuple)):
                continue
            for order in raw:
                if not isinstance(order, dict):
                    continue
                oid = str(
                    order.get("id")
                    or order.get("order_id")
                    or order.get("clientOrderId")
                    or ""
                )
                if not oid:
                    continue
                venue_orders[oid] = str(order.get("status") or "open")

        local_fills: dict[str, dict] = {}
        venue_fills: dict[str, dict] = {}

        def _local_fills_for(symbol: str) -> list[dict]:
            list_fn = getattr(self.oms.repository, "list_fills_for_symbol", None)
            if list_fn is None:
                return []
            try:
                return list(list_fn(symbol) or [])
            except Exception:
                return []

        for row in recoverable_rows:
            symbol = str(row["symbol"])
            for fill in _local_fills_for(symbol):
                fid = str(fill.get("fill_id") or "")
                if fid:
                    local_fills[fid] = {
                        "amount": fill.get("amount"),
                        "price": fill.get("price"),
                        "symbol": symbol,
                    }
            try:
                stream = self.oms.exchange.fill_stream(
                    symbol,
                    order_id=row.get("exchange_order_id") or None,
                    client_order_id=row.get("client_order_id") or None,
                )
                if not hasattr(stream, "__iter__") or isinstance(stream, (str, bytes)):
                    continue
                for fill in stream:
                    if not isinstance(fill, dict):
                        continue
                    trade_id = fill.get("trade_id") or fill.get("fill_id") or fill.get("id")
                    if not trade_id:
                        continue
                    order_id = str(row.get("order_id") or "")
                    payload = {
                        "amount": str(fill.get("amount") or 0),
                        "price": str(fill.get("price") or 0),
                        "symbol": symbol,
                    }
                    recovery_key = f"recovery:{order_id}:{trade_id}"
                    venue_fills[recovery_key] = payload
                    raw_key = str(trade_id)
                    if raw_key in local_fills:
                        venue_fills[raw_key] = payload
            except Exception:
                continue

        for symbol in universe:
            for fill in _local_fills_for(symbol):
                fid = str(fill.get("fill_id") or "")
                if fid and fid not in local_fills:
                    local_fills[fid] = {
                        "amount": fill.get("amount"),
                        "price": fill.get("price"),
                        "symbol": symbol,
                    }

        return local_orders, venue_orders, local_fills, venue_fills

    def _finalize(
        self,
        *,
        recover_count: int,
        symbols_synced: tuple[str, ...],
        venue_connected: bool,
        error: str | None,
        error_exc: BaseException | None = None,
        local_sizes: dict[str, Decimal],
        venue_sizes: dict[str, Decimal],
        local_orders: dict[str, str],
        venue_orders: dict[str, str],
        local_fills: dict[str, dict],
        venue_fills: dict[str, dict],
    ) -> TruthStartupResult:
        report = reconcile_execution(
            local_sizes=local_sizes,
            venue_sizes=venue_sizes,
            local_orders=local_orders,
            venue_orders=venue_orders,
            local_fills=local_fills,
            venue_fills=venue_fills,
        )
        if not report.passed:
            if self.mode in {TradingMode.TESTNET, TradingMode.LIVE}:
                if not self.position_sync.opens_blocked:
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
            error_exc=error_exc,
        )
        self.oms.repository.save_execution_truth_state(result)
        return result

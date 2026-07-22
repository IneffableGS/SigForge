"""WP-08 Position Sync — OMS vs venue; mismatch alerts and blocks opens."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sigforge.contracts.trading_context import TradingMode

if TYPE_CHECKING:
    from sigforge.layer5_execution.oms import OrderManagementSystem

_BLOCK_MODES = frozenset({TradingMode.TESTNET, TradingMode.LIVE})


class RecoveryState(StrEnum):
    INIT_REQUIRED = "init_required"
    SYNCED = "synced"
    MISMATCH = "mismatch"
    FAILED = "failed"


@dataclass(frozen=True)
class PositionSyncResult:
    matched: bool
    oms_size: Decimal
    venue_size: Decimal
    alert: str | None
    opens_blocked: bool


class PositionSync:
    """Compare OMS projected position to venue size.

    On mismatch: alert and block new opens on testnet/live. Never invents fills.
    """

    def __init__(
        self,
        oms: OrderManagementSystem,
        *,
        recovery_v0: bool = False,
        mode: str | TradingMode = "paper",
    ) -> None:
        self.oms = oms
        self.recovery_v0 = bool(recovery_v0)
        mode_enum = mode if isinstance(mode, TradingMode) else TradingMode(str(mode))
        self._mode = mode_enum
        self._last_alert: str | None = None
        if self.recovery_v0 and mode_enum in _BLOCK_MODES:
            self._opens_blocked = True
            self._recovery_state = RecoveryState.INIT_REQUIRED
        else:
            self._opens_blocked = False
            self._recovery_state = RecoveryState.SYNCED

    @property
    def opens_blocked(self) -> bool:
        return self._opens_blocked

    @property
    def recovery_state(self) -> RecoveryState:
        return self._recovery_state

    @property
    def last_alert(self) -> str | None:
        return self._last_alert

    def clear_open_block(self) -> None:
        """Clear the opens_blocked latch (e.g. after rematch)."""
        self._opens_blocked = False

    def mark_failed(self, reason: str) -> None:
        """Record recovery failure; keep opens blocked on mandatory modes."""
        self._last_alert = reason
        self._recovery_state = RecoveryState.FAILED
        if self.recovery_v0 and self._mode in _BLOCK_MODES:
            self._opens_blocked = True

    def mark_empty_exposure_synced(self) -> None:
        """OMS has no open exposure after recover; clear mandatory restart latch."""
        if not self.recovery_v0:
            return
        self.clear_open_block()
        self._recovery_state = RecoveryState.SYNCED

    def sync(
        self,
        symbol: str,
        *,
        venue_size: Decimal,
        mode: TradingMode,
    ) -> PositionSyncResult:
        if not self.recovery_v0:
            return PositionSyncResult(
                matched=True,
                oms_size=Decimal("0"),
                venue_size=venue_size,
                alert=None,
                opens_blocked=False,
            )

        if self.oms.repository is None:
            raise RuntimeError("PositionSync requires OMS.repository")

        oms_pos = self.oms.repository.get_open_position_for_symbol(symbol)
        oms_size = oms_pos.size if oms_pos is not None else Decimal("0")
        # Signed size: long positive, short negative (venue_size may be signed).
        if oms_pos is not None and oms_pos.side == "short":
            oms_size = -abs(oms_size)
        else:
            oms_size = abs(oms_size) if oms_pos is not None else Decimal("0")

        venue = Decimal(str(venue_size))
        matched = oms_size == venue
        alert: str | None = None
        if matched:
            # Rematch must clear latch so RiskGuard can allow opens again.
            self.clear_open_block()
            self._recovery_state = RecoveryState.SYNCED
        else:
            alert = (
                f"position mismatch for {symbol}: oms_size={oms_size} "
                f"venue_size={venue}"
            )
            self._last_alert = alert
            self._recovery_state = RecoveryState.MISMATCH
            if mode in _BLOCK_MODES:
                self._opens_blocked = True

        return PositionSyncResult(
            matched=matched,
            oms_size=oms_size,
            venue_size=venue,
            alert=alert,
            opens_blocked=self._opens_blocked,
        )

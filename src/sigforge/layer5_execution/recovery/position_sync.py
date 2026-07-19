"""WP-08 Position Sync — OMS vs venue; mismatch alerts and blocks opens."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.contracts.trading_context import TradingMode

if TYPE_CHECKING:
    from sigforge.layer5_execution.oms import OrderManagementSystem

_BLOCK_MODES = frozenset({TradingMode.TESTNET, TradingMode.LIVE})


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
    ) -> None:
        self.oms = oms
        self.recovery_v0 = bool(recovery_v0)
        self._opens_blocked = False
        self._last_alert: str | None = None

    @property
    def opens_blocked(self) -> bool:
        return self._opens_blocked

    @property
    def last_alert(self) -> str | None:
        return self._last_alert

    def clear_open_block(self) -> None:
        """Clear the opens_blocked latch (e.g. after rematch)."""
        self._opens_blocked = False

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
        else:
            alert = (
                f"position mismatch for {symbol}: oms_size={oms_size} "
                f"venue_size={venue}"
            )
            self._last_alert = alert
            if mode in _BLOCK_MODES:
                self._opens_blocked = True

        return PositionSyncResult(
            matched=matched,
            oms_size=oms_size,
            venue_size=venue,
            alert=alert,
            opens_blocked=self._opens_blocked,
        )

"""EquityEngine — balance + unrealized from venue + Truth fills (Phase 3B)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sigforge.layer5_execution.exchange.base import ExchangeClient
    from sigforge.persistence.repository import Repository


@dataclass
class EquityComputeResult:
    balance_usdt: Decimal
    unrealized_pnl_usdt: Decimal
    equity_usdt: Decimal
    realized_pnl_day_usdt: Decimal
    realized_pnl_usdt: Decimal
    exposure: dict[str, Decimal] = field(default_factory=dict)
    notional_exposure_usdt: Decimal = Decimal("0")
    position_summary: list[dict[str, str]] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class EquityEngine:
    """Compute equity from venue balance + mark-to-market on venue sizes.

    Entry prices come from Truth fill projection (``recompute_position``),
    never from local open-position cache size.
    """

    def __init__(
        self,
        repository: Repository,
        exchange: ExchangeClient,
        *,
        symbols: tuple[str, ...] | list[str] = (),
    ) -> None:
        self._repository = repository
        self._exchange = exchange
        self._symbols = tuple(s for s in symbols if str(s).strip())

    def compute(self) -> EquityComputeResult:
        errors: list[str] = []
        sources = {
            "balance": "venue",
            "positions": "venue+truth_fills",
            "realized": "truth_fills",
        }

        try:
            balance = Decimal(str(self._exchange.fetch_balance_usdt()))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"balance_fetch_failed: {exc}")
            return EquityComputeResult(
                balance_usdt=Decimal("0"),
                unrealized_pnl_usdt=Decimal("0"),
                equity_usdt=Decimal("0"),
                realized_pnl_day_usdt=Decimal("0"),
                realized_pnl_usdt=Decimal("0"),
                sources=sources,
                errors=errors,
            )

        exposure: dict[str, Decimal] = {}
        unrealized = Decimal("0")
        notional = Decimal("0")
        summary: list[dict[str, str]] = []

        for symbol in self._symbols:
            try:
                venue_size = Decimal(str(self._exchange.fetch_position_size(symbol)))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"position_fetch_failed:{symbol}:{exc}")
                continue

            exposure[symbol] = venue_size
            if venue_size == 0:
                summary.append(
                    {
                        "symbol": symbol,
                        "venue_size": "0",
                        "entry": "",
                        "mark": "",
                        "u_pnl": "0",
                    }
                )
                continue

            projected = self._repository.recompute_position(symbol)
            if projected is None or projected.size == 0:
                errors.append(
                    f"venue_position_without_truth_entry:{symbol}:size={venue_size}"
                )
                continue

            # Size authority = venue; entry = Truth projection
            entry = Decimal(str(projected.entry_price))
            try:
                mark = Decimal(str(self._exchange.fetch_ticker_price(symbol)))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"mark_fetch_failed:{symbol}:{exc}")
                continue

            if mark <= 0:
                errors.append(f"invalid_mark:{symbol}:{mark}")
                continue

            u_pnl = venue_size * (mark - entry)
            # For short (negative size): size*(mark-entry) already correct
            unrealized += u_pnl
            notional += abs(venue_size) * mark
            summary.append(
                {
                    "symbol": symbol,
                    "venue_size": str(venue_size),
                    "entry": str(entry),
                    "mark": str(mark),
                    "u_pnl": str(u_pnl),
                }
            )

        realized_day, realized_all = self._sum_realized_from_fills()
        equity = balance + unrealized

        return EquityComputeResult(
            balance_usdt=balance,
            unrealized_pnl_usdt=unrealized,
            equity_usdt=equity,
            realized_pnl_day_usdt=realized_day,
            realized_pnl_usdt=realized_all,
            exposure=exposure,
            notional_exposure_usdt=notional,
            position_summary=summary,
            sources=sources,
            errors=errors,
        )

    def _sum_realized_from_fills(self) -> tuple[Decimal, Decimal]:
        day_start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        fills = self._repository.list_fills(limit=10_000)
        day_total = Decimal("0")
        all_total = Decimal("0")
        for fill in fills:
            raw = fill.get("realized_pnl")
            if raw is None or raw == "":
                continue
            pnl = Decimal(str(raw))
            all_total += pnl
            filled_at = fill.get("filled_at")
            if not filled_at:
                continue
            try:
                ts = datetime.fromisoformat(str(filled_at))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if ts >= day_start:
                day_total += pnl
        return day_total, all_total

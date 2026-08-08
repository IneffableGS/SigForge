"""Shadow Trading Framework (Adaptive Alpha C).

Virtual positions driven by REAL market prices (read-only price source), with
hypothetical PnL and alpha-evaluation records. Never touches OMS / exchange
orders / truth / safety: the only interactions are ``price_fn(symbol)`` and
optional EvaluationLedger writes (kind ``shadow_alpha``). No auto-trade.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4


@dataclass
class ShadowPosition:
    symbol: str
    side: str  # "long"
    qty: float
    entry_price: float
    opened_at: str
    family: str = "shadow"
    unrealized_pnl: float = 0.0


@dataclass(frozen=True)
class ShadowTradeConfig:
    default_family: str = "shadow"


class ShadowTradingService:
    """Virtual-position bookkeeper for shadow alpha evaluation (read-only)."""

    def __init__(
        self,
        *,
        ledger: Any | None = None,
        price_fn: Callable[[str], float] | None = None,
        config: ShadowTradeConfig | None = None,
    ) -> None:
        self._positions: dict[str, ShadowPosition] = {}
        self._ledger = ledger
        self._price_fn = price_fn
        self._config = config or ShadowTradeConfig()

    def _resolve_price(self, symbol: str, price: float | None) -> float:
        if price is not None:
            return float(price)
        if self._price_fn is not None:
            return float(self._price_fn(symbol))
        raise ValueError(f"no price for {symbol} (pass price or price_fn)")

    def open(
        self,
        symbol: str,
        *,
        price: float | None = None,
        qty: float,
        family: str | None = None,
    ) -> ShadowPosition:
        if symbol in self._positions:
            raise ValueError(f"shadow position already open for {symbol}")
        px = self._resolve_price(symbol, price)
        pos = ShadowPosition(
            symbol=symbol,
            side="long",
            qty=float(qty),
            entry_price=px,
            opened_at=datetime.now(timezone.utc).isoformat(),
            family=family or self._config.default_family,
        )
        self._positions[symbol] = pos
        return pos

    def mark(self, symbol: str, price: float | None = None) -> float | None:
        pos = self._positions.get(symbol)
        if pos is None:
            return None
        px = self._resolve_price(symbol, price)
        pos.unrealized_pnl = (px - pos.entry_price) * pos.qty
        return pos.unrealized_pnl

    def close(
        self,
        symbol: str,
        *,
        price: float | None = None,
        regime: str = "",
    ) -> dict | None:
        pos = self._positions.pop(symbol, None)
        if pos is None:
            return None
        px = self._resolve_price(symbol, price)
        pnl = (px - pos.entry_price) * pos.qty
        ret = (px - pos.entry_price) / pos.entry_price if pos.entry_price else 0.0
        if self._ledger is not None:
            try:
                self._ledger.append(
                    trace_id=f"shadow-{uuid4().hex[:12]}",
                    symbol=symbol,
                    kind="shadow_alpha",
                    regime=regime,
                    payload={
                        "symbol": symbol,
                        "family": pos.family,
                        "pnl": pnl,
                        "return_pct": ret,
                        "qty": pos.qty,
                        "entry_price": pos.entry_price,
                        "exit_price": px,
                        "opened_at": pos.opened_at,
                    },
                )
            except Exception:  # noqa: BLE001 - shadow record failure must not raise
                pass
        return {
            "symbol": symbol,
            "family": pos.family,
            "pnl": pnl,
            "return_pct": ret,
            "qty": pos.qty,
        }

    def snapshot(self) -> list[dict]:
        return [
            {
                "symbol": p.symbol,
                "side": p.side,
                "qty": p.qty,
                "entry_price": p.entry_price,
                "unrealized_pnl": p.unrealized_pnl,
                "family": p.family,
                "opened_at": p.opened_at,
            }
            for p in self._positions.values()
        ]

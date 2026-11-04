"""The trading book of the H-LOWVOL-1W rule (低波动组合的交易簿; owner 2026-11-04).

One book for the three ways the rule is traded - the paper account (route A, paper), the Binance
demo exchange (route A, demo) and the 120 USDT experimental live account (route B) - so they
can be compared with each other and with the frozen unit:

- ``target_legs``: the legs formed on a rebalance ``day`` from daily closes before ``day``
  (``vol_28d_at`` is ``pit_price_panel``'s ``vol_28d``; legs are ``low_vol_unit``'s rule; both
  tested equal), so a rebalance does not wait for the research panel's next update;
- ``book_notionals``: signed USDT notionals at ``BOOK`` (equity 120 USDT, gross 2x equity, per-symbol
  exchange leverage 3, BTC excluded because its 50 USDT minimum order does not fit; positions below
  the exchange minimum are dropped, never rounded up).

The sizing comes from the owner-approved leverage analysis of 2026-11-04. The book never places
an order: callers submit to the paper account, or through the experimental authority channel.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sigforge.layer7_evolution.alpha.measure import risk_balanced_leg_weights
from sigforge.layer7_evolution.research.low_vol_unit import MIN_SYMBOLS, QUANTILE


@dataclass(frozen=True)
class BookSpec:
    equity_usdt: float = 120.0
    gross_leverage: float = 2.0  # sum of |notional| / equity
    symbol_leverage: int = 3  # exchange leverage setting per symbol (<= the small-live cap of 3)
    excluded: tuple[str, ...] = ("BTCUSDT",)
    default_min_notional_usdt: float = 5.0


BOOK = BookSpec()


def _stamp(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).isoformat()


def vol_28d_at(closes: Mapping[str, float], day: date) -> float | None:
    """Sample stdev of the 28 daily log returns ending at ``day - 1`` (needs the 29 closes before ``day``)."""
    back = [_stamp(day - timedelta(days=k)) for k in range(30)]
    if not all(b in closes for b in back[1:30]):
        return None
    return statistics.stdev(math.log(closes[back[k]] / closes[back[k + 1]]) for k in range(1, 29))


def target_legs(symbols: Iterable[str], closes: Mapping[str, Mapping[str, float]],
                day: date) -> tuple[dict[str, float], dict[str, float]]:
    """(long, short) weights formed on ``day``: the calmest 30% long, the most volatile 30% short, risk balanced."""
    vols = {s: v for s in symbols if (v := vol_28d_at(closes.get(s, {}), day)) is not None and v > 0}
    if len(vols) < MIN_SYMBOLS:
        return {}, {}
    top, bottom = risk_balanced_leg_weights(vols, vols, QUANTILE)
    return bottom, top


def _norm(symbol: str) -> str:
    return symbol.replace("/", "").split(":")[0].upper()


def book_notionals(legs: tuple[Mapping[str, float], Mapping[str, float]], spec: BookSpec = BOOK, *,
                   min_notional: Mapping[str, float] | None = None) -> dict[str, float]:
    """Signed USDT notional per symbol (> 0 long); excluded symbols removed before scaling to
    ``equity x gross_leverage``, positions below the exchange minimum dropped after it."""
    long_w, short_w = ({_norm(s): w for s, w in leg.items() if _norm(s) not in spec.excluded} for leg in legs)
    total = sum(long_w.values()) + sum(short_w.values())
    if total <= 0:
        return {}
    scale = spec.equity_usdt * spec.gross_leverage / total
    minimum = dict(min_notional or {})
    out: dict[str, float] = {}
    for sign, leg in ((1.0, long_w), (-1.0, short_w)):
        for sym, w in leg.items():
            notional = sign * w * scale
            if abs(notional) >= minimum.get(sym, spec.default_min_notional_usdt):
                out[sym] = notional
    return out

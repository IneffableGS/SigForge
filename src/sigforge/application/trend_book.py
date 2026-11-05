"""The trading book of S2-TSMOM-VT-1W (趋势跟踪交易簿; staged-capital ladder, CHG-2026-11-032).

- signal and weights are the research rule's (``layer7_evolution/research/trend_following.target_weights``: the
  mean direction of the 4- and 12-week returns, inverse 28-day volatility, gross 1);
- the whole book is sized to ``target_annual_vol`` x equity with the strategy's own calibrated risk multiplier
  (``layer2_factor/portfolio_risk``; S2's realized / ex-ante weekly volatility was 1.32 on the tradable form,
  ``data/research/incubation/s2-tsmom-vt-1w_evidence.json``), never above ``max_gross_usdt``;
- positions below the exchange minimum are dropped, never rounded up; no volatility history gives an empty book.

Closes are keyed like the crypto-index daily bars (``YYYY-MM-DDT00:00:00+00:00``). The book never places an order.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from sigforge.layer2_factor.portfolio_risk import ex_ante_annual_vol
from sigforge.layer7_evolution.research.trend_following import target_weights


@dataclass(frozen=True)
class TrendSpec:
    equity_usdt: float
    target_annual_vol: float
    risk_multiplier: float
    max_gross_usdt: float
    excluded: tuple[str, ...] = ()
    default_min_notional_usdt: float = 5.0


def _stamp(d: date) -> str:
    return f"{d.isoformat()}T00:00:00+00:00"


def trend_notionals(members: Iterable[str], closes: Mapping[str, Mapping[str, float]], day: date, spec: TrendSpec, *,
                    min_notional: Mapping[str, float] | None = None) -> dict[str, float]:
    """Signed USDT notionals of the book formed on ``day`` from the closes before it."""
    members = list(members)
    iso = {s: {k[:10]: v for k, v in closes[s].items()} for s in members if s in closes}
    weights = target_weights(iso, members, day, excluded=spec.excluded)
    if not weights:
        return {}
    vol = ex_ante_annual_vol(weights, closes, day, key=_stamp)  # per USDT of gross
    if not vol:
        return {}
    gross = min(spec.max_gross_usdt, spec.target_annual_vol * spec.equity_usdt / (spec.risk_multiplier * vol))
    mins = min_notional or {}
    book = {s: w * gross for s, w in weights.items()}
    return {s: n for s, n in book.items() if abs(n) >= mins.get(s, spec.default_min_notional_usdt)}

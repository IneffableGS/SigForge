"""H-LOWVOL-1W: weekly risk-balanced low-volatility long-short on the crypto 20 index (owner 2026-11-04;
低波动周度多空前瞻单元).

Frozen with ``docs/research/2026-11-04-h-lowvol-1w-preregistration.md``. The construction screened
in DISCOVERY-B3-1103 (``vol_28d``, hold the calmest 30% long and the most volatile 30% short,
inverse-volatility weights so both legs carry equal risk, re-formed every 7 scored days), on the
crypto 20 index daily panel (``data/research/crypto_index/factor_panel_index20_1d.db``: point-in-time
index membership, ``vol_28d`` from closes before ``ts``, forward = the 1d bar starting at ``ts``).

Forward from ``FORWARD_START`` (a Monday, so rebalances fall on Mondays), one period per day, net of
``2 x PRODUCTION_CONSERVATIVE_TCA_BPS x turnover``. Judged group-sequentially at ``LOOKS`` with
``research_gate.evaluate_sequential_research_gate`` (Sharpe > 1.0, HG-GATE-1104).

The book is computed here from ``measure`` primitives (the same rule as
``factor_screen.long_short_periods``, tested equal) so that later edits of the exploratory screen
cannot change a frozen unit.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.alpha.measure import leg_turnover, risk_balanced_leg_weights
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.research_gate import evaluate_sequential_research_gate
from sigforge.layer7_evolution.research.sequential_evaluation import obrien_fleming_boundaries

UNIT_ID = "H-LOWVOL-1W"
FACTOR_ID = "vol_28d"
DIRECTION = "short"  # hold the factor's low end long
QUANTILE = 0.3
REBALANCE_EVERY = 7
MIN_SYMBOLS = 5
FORWARD_START = datetime(2026, 11, 9, tzinfo=timezone.utc)
LOOKS = (90, 180, 270, 365)
ONE_SIDED_ALPHA = 0.025
PERIOD_HOURS = 24.0
BLOCK_SIZE = 7
PANEL_RELPATH = Path("research") / "crypto_index" / "factor_panel_index20_1d.db"

Panel = dict[str, dict[str, float]]


def load_panels(db: Path | str) -> tuple[Panel, Panel]:
    """(vol_28d, 1d forward return) per ISO timestamp and symbol."""
    factors: Panel = {}
    forwards: Panel = {}
    with sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True) as conn:
        for ts, sym, value in conn.execute("SELECT ts, symbol, value FROM factor_values WHERE factor_id = ?",
                                           (FACTOR_ID,)):
            if value is not None:
                factors.setdefault(ts, {})[sym] = float(value)
        for ts, sym, ret in conn.execute("SELECT ts, symbol, return_pct FROM forward_returns WHERE horizon = '1d'"):
            if ret is not None:
                forwards.setdefault(ts, {})[sym] = float(ret)
    return factors, forwards


def _scorable(factors: Panel, forwards: Panel, ts: str) -> list[str] | None:
    fwd = forwards.get(ts, {})
    syms = sorted(s for s, v in factors[ts].items() if s in fwd and v > 0)
    if len(syms) < MIN_SYMBOLS or len({factors[ts][s] for s in syms}) < 2:
        return None
    return syms


def _legs(values: dict[str, float]) -> tuple[dict[str, float], dict[str, float]]:
    top, bottom = risk_balanced_leg_weights(values, values, QUANTILE)
    return (bottom, top)  # direction short: the calmest held long, the most volatile short


def target_weights(db: Path | str, ts: str) -> tuple[dict[str, float], dict[str, float]]:
    """(long, short) leg weights formed at ``ts`` (each leg sums to 1); empty if ``ts`` is not scorable."""
    factors, forwards = load_panels(db)
    if ts not in factors:
        return {}, {}
    vals = {s: v for s, v in factors[ts].items() if v > 0}
    if len(vals) < MIN_SYMBOLS:
        return {}, {}
    return _legs(vals)


def build_periods(db: Path | str, *, start: datetime = FORWARD_START) -> list[PanelTrade]:
    factors, forwards = load_panels(db)
    rows: list[tuple[str, float, float]] = []
    prev: tuple[dict[str, float], dict[str, float]] | None = None
    for ts in sorted(t for t in factors if datetime.fromisoformat(t) >= start):
        syms = _scorable(factors, forwards, ts)
        if syms is None:
            continue
        fwd = forwards[ts]
        if prev is None or len(rows) % REBALANCE_EVERY == 0:
            legs = _legs({s: factors[ts][s] for s in syms})
            turnover = leg_turnover(legs, prev)
            prev = legs
        else:
            legs, turnover = prev, 0.0
        long_w, short_w = legs
        gross = sum(w * fwd.get(s, 0.0) for s, w in long_w.items()) - sum(w * fwd.get(s, 0.0) for s, w in short_w.items())
        rows.append((ts, gross * 1e4, turnover))
    return [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                       regime="all", gross_bps=g, net_bps=g - 2 * PRODUCTION_CONSERVATIVE_TCA_BPS * t, mae_bps=None)
            for ts, g, t in rows]


def evaluate(db: Path | str) -> dict[str, Any]:
    periods = build_periods(db)
    result = evaluate_sequential_research_gate(periods, looks=LOOKS,
                                               boundaries=obrien_fleming_boundaries(LOOKS, ONE_SIDED_ALPHA),
                                               period_hours=PERIOD_HOURS, block_size=BLOCK_SIZE)
    return {"unit_id": UNIT_ID, **result}

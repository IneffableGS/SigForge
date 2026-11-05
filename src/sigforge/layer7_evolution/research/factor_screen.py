"""Exploratory factor screen (HG-EVOLVE-1103 D2; naming: docs/architecture/naming-conventions.md §3.4).

Answers one question before a preregistration is written: is a factor worth one of
the scarce prospective windows? It is NOT evidence and feeds no gate; every run is
written to the exploration ledger (``exploration_accounting``) so the number of
attempts stays countable, and the DSR uses the declared number of trials.

Input is point-in-time by construction: ``factors[ts][symbol]`` must only use data
known at ``ts`` and ``forwards[ts][symbol]`` is the return over the following bar
(the v2 panels' contract). Per timestamp with at least ``MIN_SYMBOLS`` symbols:

- rank IC (Spearman of factor and forward return), raw and signed by ``direction``;
- the factor long-short portfolio of ``measure.long_short_leg_weights`` (ties held
  fractionally), gross, net of full turnover (``2 x cost_bps``) and net of the
  turnover actually traded (``cost_bps`` per leg-notional replaced), with a time
  block bootstrap interval of the latter; ``rebalance_every = n`` re-forms the
  portfolio every n scored periods and holds its weights in between (07 DP-6);
- ``weighting="inverse_vol"`` weights each held position by inverse trailing
  volatility so the two legs carry equal risk (07 R-B, risk-balanced low volatility);
- incremental rank IC: the factor's centered ranks residualized on the baselines'
  ranks before the Spearman, i.e. what the baselines do not already explain
  (the idea of Numerai's contribution scoring).

A timestamp whose factor has fewer than two distinct values is degenerate and is
not scored; mostly degenerate input returns ``INSUFFICIENT``.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer2_factor.ic import average_ranks, spearman
from sigforge.layer7_evolution.alpha.measure import (
    LONG_SHORT_QUANTILE,
    leg_turnover,
    long_short_leg_weights,
    risk_balanced_leg_weights,
)
from sigforge.layer7_evolution.research.deflated_sharpe import DeflatedSharpeError, evaluate_deflated_sharpe
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord, append_exploration
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_mean_ci
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

Panel = Mapping[str, Mapping[str, float]]  # ts -> symbol -> value

STATUS_OK = "OK"
STATUS_INSUFFICIENT = "INSUFFICIENT"
MIN_SYMBOLS = 5
MIN_PERIODS = 30
MAX_DEGENERATE_SHARE = 0.5
WEIGHTING_EQUAL = "equal"
WEIGHTING_INVERSE_VOL = "inverse_vol"
WEIGHTINGS = (WEIGHTING_EQUAL, WEIGHTING_INVERSE_VOL)


def load_panel_factor(db: str | Path, factor_id: str, horizon: str) -> tuple[dict, dict]:
    """(factors, forwards) of one factor from a FactorPanelStore database, opened read-only."""
    factors: dict[str, dict[str, float]] = {}
    forwards: dict[str, dict[str, float]] = {}
    with sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True) as conn:
        for ts, sym, value in conn.execute(
                "SELECT ts, symbol, value FROM factor_values WHERE factor_id = ?", (factor_id,)):
            if value is not None:
                factors.setdefault(ts, {})[sym] = float(value)
        for ts, sym, ret in conn.execute(
                "SELECT ts, symbol, return_pct FROM forward_returns WHERE horizon = ?", (horizon,)):
            if ret is not None:
                forwards.setdefault(ts, {})[sym] = float(ret)
    return factors, forwards


def _t_stat(values: list[float]) -> float | None:
    if len(values) < 3:
        return None
    sd = float(np.std(values, ddof=1))
    return float(np.mean(values) / sd * math.sqrt(len(values))) if sd > 0 else None


def _residual(x: list[float], basis: list[list[float]]) -> list[float] | None:
    """x minus its least-squares projection on the basis columns (all centered ranks)."""
    a = np.array(basis, dtype=float).T
    vec = np.array(x, dtype=float)
    coef, *_ = np.linalg.lstsq(a, vec, rcond=None)
    res = vec - a @ coef
    return None if float(np.std(res)) < 1e-9 * max(1.0, float(np.std(vec))) else res.tolist()


def _centered_ranks(values: list[float]) -> list[float]:
    ranks = average_ranks(values)
    mean = sum(ranks) / len(ranks)
    return [r - mean for r in ranks]


def scored_timestamps(factors: Panel, forwards: Panel, *, baselines: Mapping[str, Panel],
                       risk: Panel | None) -> tuple[list[tuple[str, list[str]]], int]:
    """(ts, symbols) of every scored timestamp, and the number of degenerate ones.

    A timestamp is scored with the symbols that have a factor value, a forward return, every
    baseline value and (with ``risk``) a positive risk value, if there are ``MIN_SYMBOLS`` of
    them and the factor takes at least two distinct values among them.
    """
    scored: list[tuple[str, list[str]]] = []
    degenerate = 0
    for ts in sorted(factors):
        fwd = forwards.get(ts, {})
        syms = sorted(s for s in factors[ts] if s in fwd and all(s in b.get(ts, {}) for b in baselines.values())
                      and (risk is None or risk.get(ts, {}).get(s, 0.0) > 0))
        if len(syms) < MIN_SYMBOLS:
            continue
        if len({factors[ts][s] for s in syms}) < 2:
            degenerate += 1
            continue
        scored.append((ts, syms))
    return scored, degenerate


def long_short_periods(
    factors: Panel,
    forwards: Panel,
    *,
    direction: str,
    quantile: float = LONG_SHORT_QUANTILE,
    rebalance_every: int = 1,
    weighting: str = WEIGHTING_EQUAL,
    risk: Panel | None = None,
    baselines: Mapping[str, Panel] | None = None,
) -> tuple[list[tuple[str, float, float]], int]:
    """``(ts, gross_bps, turnover)`` of the factor long-short portfolio per scored timestamp, and
    the number of degenerate timestamps (the portfolio ``screen_factor`` judges; also the
    holdout units' construction, ``holdout_units``).

    ``turnover`` is the leg-notional replaced at that timestamp (``measure.leg_turnover``), so
    the net of a round-trip cost ``c`` is ``gross_bps - 2 * c * turnover``.
    """
    if direction not in ("long", "short"):
        raise ValueError(f"direction must be long or short: {direction!r}")
    if rebalance_every < 1:
        raise ValueError(f"rebalance_every must be >= 1: {rebalance_every}")
    if weighting not in WEIGHTINGS:
        raise ValueError(f"weighting must be one of {WEIGHTINGS}: {weighting!r}")
    if weighting == WEIGHTING_INVERSE_VOL and risk is None:
        raise ValueError("inverse_vol weighting needs a risk panel")
    sign = -1.0 if direction == "short" else 1.0
    scored, degenerate = scored_timestamps(factors, forwards, baselines=dict(baselines or {}), risk=risk)
    rows: list[tuple[str, float, float]] = []
    prev: tuple[dict[str, float], dict[str, float]] | None = None
    for ts, syms in scored:
        fwd = forwards[ts]
        x = [factors[ts][s] for s in syms]
        if prev is None or len(rows) % rebalance_every == 0:
            if weighting == WEIGHTING_INVERSE_VOL:
                top, bottom = risk_balanced_leg_weights(dict(zip(syms, x)), dict(risk[ts]), quantile)
            else:
                top, bottom = long_short_leg_weights(dict(zip(syms, x)), quantile)
            long_w, short_w = (top, bottom) if sign > 0 else (bottom, top)
            turnover = leg_turnover((long_w, short_w), prev)
            prev = (long_w, short_w)
        else:
            long_w, short_w = prev  # held between rebalances; a held symbol without a return adds 0
            turnover = 0.0
        gross = (sum(w * fwd.get(s, 0.0) for s, w in long_w.items())
                 - sum(w * fwd.get(s, 0.0) for s, w in short_w.items()))
        rows.append((ts, gross * 1e4, turnover))
    return rows, degenerate


def screen_factor(
    factors: Panel,
    forwards: Panel,
    *,
    direction: str,
    cost_bps: float,
    block_size: int,
    quantile: float = LONG_SHORT_QUANTILE,
    baselines: Mapping[str, Panel] | None = None,
    number_of_trials: int = 1,
    min_periods: int = MIN_PERIODS,
    rebalance_every: int = 1,
    weighting: str = WEIGHTING_EQUAL,
    risk: Panel | None = None,
) -> dict[str, Any]:
    """Exploration card of one factor; ``cost_bps`` is the round-trip cost per leg-notional replaced.

    ``weighting="inverse_vol"`` holds ``measure.risk_balanced_leg_weights`` with ``risk``
    (e.g. the ``vol_28d`` panel) instead of equal weights; symbols without a positive
    risk value are not scored.
    """
    sign = -1.0 if direction == "short" else 1.0
    baselines = dict(baselines or {})
    rows, degenerate = long_short_periods(factors, forwards, direction=direction, quantile=quantile,
                                          rebalance_every=rebalance_every, weighting=weighting, risk=risk,
                                          baselines=baselines)
    ics: list[float] = []
    incremental: list[float] = []
    for ts, syms in scored_timestamps(factors, forwards, baselines=baselines, risk=risk)[0]:
        x = [factors[ts][s] for s in syms]
        y = [forwards[ts][s] for s in syms]
        ic = spearman(x, y)
        if ic is not None:
            ics.append(ic)
        if baselines:
            basis = [_centered_ranks([b[ts][s] for s in syms]) for b in baselines.values()]
            res = _residual(_centered_ranks(x), basis)
            inc = spearman(res, y) if res is not None else None
            if inc is not None:
                incremental.append(inc)

    base: dict[str, Any] = {"stat_kind": "EXPLORATORY", "direction": direction, "quantile": quantile,
                            "cost_bps_round_trip": cost_bps, "rebalance_every": rebalance_every,
                            "weighting": weighting, "n_periods": len(rows),
                            "degenerate_periods": degenerate, "number_of_trials": number_of_trials}
    total = len(rows) + degenerate
    if total and degenerate / total > MAX_DEGENERATE_SHARE:
        return {**base, "status": STATUS_INSUFFICIENT, "reason": "DEGENERATE_SIGNAL"}
    if len(rows) < min_periods:
        return {**base, "status": STATUS_INSUFFICIENT, "reason": f"{len(rows)} of {min_periods} periods"}

    gross = np.array([g for _, g, _ in rows])
    turn = np.array([t for _, _, t in rows])
    scaled = gross - 2 * cost_bps * turn
    trades = [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(ts).timestamp()), direction=1,
                         regime="all", gross_bps=g, net_bps=n, mae_bps=None)
              for (ts, g, _), n in zip(rows, scaled)]
    lo, _, hi = time_block_bootstrap_mean_ci(trades, block_size=block_size, seed=0, n_boot=2000)
    try:
        dsr = evaluate_deflated_sharpe(scaled.tolist(), number_of_trials=number_of_trials).deflated_sharpe_ratio
    except DeflatedSharpeError:
        dsr = None
    ic_mean = float(np.mean(ics)) if ics else None
    return {
        **base, "status": STATUS_OK, "first_ts": rows[0][0], "last_ts": rows[-1][0],
        "rank_ic_mean": ic_mean, "rank_ic_t": _t_stat(ics),
        "direction_rank_ic_mean": sign * ic_mean if ic_mean is not None else None,
        "incremental_rank_ic_mean": float(np.mean(incremental)) if incremental else None,
        "incremental_rank_ic_t": _t_stat(incremental), "baselines": sorted(baselines),
        "gross_bps": float(gross.mean()), "mean_turnover": float(turn.mean()),
        "net_full_turnover_bps": float(gross.mean() - 2 * cost_bps),
        "net_turnover_scaled_bps": float(scaled.mean()),
        "scaled_net_boot_lo_bps": lo, "scaled_net_boot_hi_bps": hi,
        "deflated_sharpe_probability": dsr,
    }


def record_screen(card: Mapping[str, Any], ledger_path: str | Path, *, unit_id: str, description: str,
                  parameters: Mapping[str, Any]) -> Path:
    """Append one screen to the exploration ledger (every attempt counts, whatever the outcome)."""
    stat = {k: v for k, v in card.items() if not isinstance(v, (list, dict))}
    record = ExplorationRecord(
        exploration_id=f"{unit_id}:{description}:{card.get('first_ts')}:{card.get('direction')}",
        unit_id=unit_id, utc_day=datetime.now(timezone.utc).date().isoformat(), description=description,
        outcome="RECORDED", parameters=dict(parameters), exploratory_stat=stat)
    return append_exploration(record, ledger_path)


SPEC_SOURCES = ("pit_price", "vision", "index_panel", "research_panel")
SPEC_UNIVERSES = ("pit_top20", "v2", "index20", "u100")
# index_panel: data/research/crypto_index/factor_panel_index20_<panel>.db (CHG-2026-11-013)
INDEX_PANELS = ("1d", "1w")
# research_panel: data/research/universe100/factor_panel_u100_<panel>.db (CHG-2026-11-023); each candidate
# declares its own period, since price and derivative factors have different windows (weekly_discovery)
RESEARCH_PANELS = ("1d", "1w")


def load_screen_spec(path: str | Path) -> dict[str, Any]:
    """A batch declared before it runs (07 DP-7): candidates with direction, source, universe, rationale.

    Returns the spec plus ``spec_sha256`` (LF-normalized file bytes), which every ledger
    record of the batch carries, so the declared batch can be checked after the fact.
    """
    raw = Path(path).read_bytes()
    spec = json.loads(raw)
    if not spec.get("batch_id") or not spec.get("candidates"):
        raise ValueError("spec needs a batch_id and at least one candidate")
    for c in spec["candidates"]:
        if c.get("direction") not in ("long", "short"):
            raise ValueError(f"direction must be long or short: {c}")
        if c.get("source") not in SPEC_SOURCES or c.get("universe") not in SPEC_UNIVERSES:
            raise ValueError(f"unknown source / universe: {c}")
        if not c.get("factor") or not str(c.get("rationale", "")).strip():
            raise ValueError(f"factor and rationale are required: {c}")
        if (c["source"] == "index_panel") != (c["universe"] == "index20") or (
                c["source"] == "index_panel" and c.get("panel") not in INDEX_PANELS):
            raise ValueError(f"index_panel candidates use universe index20 and a panel in {INDEX_PANELS}: {c}")
        if (c["source"] == "research_panel") != (c["universe"] == "u100") or (
                c["source"] == "research_panel" and c.get("panel") not in RESEARCH_PANELS):
            raise ValueError(f"research_panel candidates use universe u100 and a panel in {RESEARCH_PANELS}: {c}")
        if c["source"] == "research_panel":
            period = c.get("period")
            if not (isinstance(period, list) and len(period) == 2 and all(isinstance(p, str) for p in period)
                    and datetime.fromisoformat(period[0]) < datetime.fromisoformat(period[1])):
                raise ValueError(f"research_panel candidates declare a period [start, end) with start < end: {c}")
        if int(c.get("rebalance_every", 1)) < 1:
            raise ValueError(f"rebalance_every must be >= 1: {c}")
        weighting = c.get("weighting", WEIGHTING_EQUAL)
        if weighting not in WEIGHTINGS:
            raise ValueError(f"weighting must be one of {WEIGHTINGS}: {c}")
        if weighting == WEIGHTING_INVERSE_VOL and c["source"] != "pit_price":
            raise ValueError(f"inverse_vol weighting uses the pit_price vol_28d panel: {c}")
        if "window_hours" in c and (c["source"] != "vision" or not isinstance(c["window_hours"], int)
                                    or isinstance(c["window_hours"], bool) or c["window_hours"] < 1):
            raise ValueError(f"window_hours is a positive integer for vision candidates only: {c}")
    spec["spec_sha256"] = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    return spec

"""Factor mining run (挖掘运行; HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071). Exploration evidence only.

A bounded, pre-committed search over the expression language. Its output is an evidence package, not a factor:
how many expressions were scored, how many of them are independent, how far the best one stands from what the
same search finds when there is nothing to find, and how likely the selection is overfit. The default answer is
"nothing distinguishable from noise".

Fixed before a run (``check_spec``; the spec is hashed and approved by the owner, and the search space is part of
this file):

- **Space.** ``search_space``: every expression the templates below produce on operator set ``v1`` with the
  price fields only (``close``, ``quote_volume``) and the windows ``WINDOWS``. Funding and derivative metrics are
  not searched: their history is about one year. The space has a hash (``space_sha256``).
- **Budget.** ``budget`` expressions drawn from the space without replacement by ``seed`` (a random search; a
  cleverer searcher must come with a random search of the same budget as its control).
- **Score.** Per Monday the expression's cross-sectional rank is regressed on the ranks of the price factors
  already in the library (``LIBRARY_CONTROLS``) and the residual is correlated with the rank of next week's
  return: an increment over the library, not a stand-alone IC. The first third of the weeks sets the direction;
  the statistic is the t value of the directional IC on the other two thirds.
- **Placebo.** ``placebo_repeats`` times the returns are permuted across the names of each week (one permutation
  per repeat for all expressions, so their dependence is kept) and the whole search is scored again; the best t
  of each repeat is the distribution of "the best of this search when nothing is predictable".
- **Survivors.** At most ``MAX_SURVIVORS``: a t above every placebo best but a share ``SURVIVOR_P``, a rank
  correlation below ``CORRELATION_CAP`` with every library factor and with the survivors already taken. Each
  survivor gets one weekly backtest net of costs (``weekly_backtest``), counted as a trial.

Counted: every scored expression and every survivor backtest (one ledger record with ``tests_conducted``); the
per-expression log is kept in the run directory. A survivor is a candidate for a factor proposal and the forward
path, nothing more: the only true out-of-sample is the weeks that have not happened yet.
"""
from __future__ import annotations

import hashlib
import itertools
import math
import random
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor import expression_panels as xp
from sigforge.layer7_evolution.research import factor_proposal_validation as fpv
from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord

PROTOCOL = "factor_mining/1"
EXPRESSION_SET = "v1"
FIELDS = ("close", "quote_volume")
WINDOWS = (7, 14, 28, 56, 91, 182)
BUDGETS = (50, 100, 200)
PLACEBO_REPEATS = (20, 50, 100)
SEARCHERS = ("random",)
MAX_SEED = 999
MAX_SURVIVORS = 3
SURVIVOR_P = 0.05
CORRELATION_CAP = 0.7
CLUSTER_CORRELATION = 0.7
DIRECTION_SHARE = 1 / 3
MIN_SYMBOLS = 10
MIN_EVALUATION_WEEKS = 52
CSCV_BLOCKS = 8
SURVIVOR_QUANTILE = 0.3
LIBRARY_CONTROLS = ("ret_28d", "ret_7d", "vol_28d", "size_qv90", "amihud_28d")
_RETURN = "(close / delay(close, 1) - 1)"


class SpecError(ValueError):
    """A mining protocol that is not offered; ``code`` is stable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --- the search space ------------------------------------------------------------------------------------------------

def _singles(w: int) -> list[str]:
    r = _RETURN
    return [
        f"close / delay(close, {w}) - 1",
        f"quote_volume / delay(quote_volume, {w}) - 1",
        f"ts_std({r}, {w})",
        f"ts_max({r}, {w})",
        f"ts_min({r}, {w})",
        f"ts_median({r}, {w})",
        f"ts_mean({r}, {w}) / ts_std({r}, {w})",
        f"ts_rank(close, {w})",
        f"ts_rank(quote_volume, {w})",
        f"close / ts_max(close, {w})",
        f"close / ts_min(close, {w})",
        f"(close - ts_min(close, {w})) / (ts_max(close, {w}) - ts_min(close, {w}))",
        f"ts_mean(abs({r}) / quote_volume, {w})",
        f"ts_sum(sign({r}) * quote_volume, {w}) / ts_sum(quote_volume, {w})",
        f"ts_std(quote_volume, {w}) / ts_mean(quote_volume, {w})",
        f"log(ts_mean(quote_volume, {w}))",
    ]


def _pairs(short: int, long: int) -> list[str]:
    r = _RETURN
    return [
        f"ts_mean(close, {short}) / ts_mean(close, {long})",
        f"ts_mean(quote_volume, {short}) / ts_mean(quote_volume, {long})",
        f"ts_std({r}, {short}) / ts_std({r}, {long})",
        f"close / delay(close, {short}) - close / delay(close, {long})",
        f"ts_rank(ts_mean(quote_volume, {short}), {long})",
        f"delay(close, {short}) / delay(close, {long}) - 1",
    ]


def _core(w: int) -> list[str]:
    """The singles that are combined two by two (as cross-sectional ranks)."""
    return [f"close / delay(close, {w}) - 1", f"ts_std({_RETURN}, {w})",
            f"ts_mean(quote_volume, {w}) / ts_mean(quote_volume, {2 * w})", f"close / ts_max(close, {w})"]


def search_space() -> list[str]:
    """Every expression of the space, in canonical form, sorted; the same list on every call."""
    texts = [t for w in WINDOWS for t in _singles(w)]
    texts += [t for short, long in itertools.combinations(WINDOWS, 2) for t in _pairs(short, long)]
    core = [t for w in WINDOWS for t in _core(w)]
    for a, b in itertools.combinations(core, 2):
        texts += [f"cs_rank({a}) - cs_rank({b})", f"cs_rank({a}) * cs_rank({b})"]
    canonical: set[str] = set()
    for text in texts:
        try:
            canonical.add(ex.parse(text, set_version=EXPRESSION_SET).canonical)
        except ex.ExpressionError:
            continue  # outside the language's limits: not part of the space
    return sorted(canonical)


def space_sha256(space: Sequence[str]) -> str:
    return hashlib.sha256("\n".join(space).encode("utf-8")).hexdigest()


def draw(space: Sequence[str], budget: int, seed: int) -> list[str]:
    """``budget`` expressions of the space, without replacement, in the order the seed draws them."""
    return random.Random(seed).sample(list(space), min(budget, len(space)))


# --- the protocol ----------------------------------------------------------------------------------------------------

def check_spec(payload: Mapping[str, Any], *, today: date) -> dict[str, Any]:
    """The canonical protocol of ``payload``; ``SpecError`` names the first thing that is not offered."""
    if payload.get("searcher", "random") not in SEARCHERS:
        raise SpecError("PROTOCOL", f"searcher must be one of {', '.join(SEARCHERS)}")
    budget, repeats, seed = payload.get("budget"), payload.get("placebo_repeats", PLACEBO_REPEATS[0]), payload.get("seed", 0)
    if budget not in BUDGETS:
        raise SpecError("PROTOCOL", f"budget must be one of {BUDGETS}")
    if repeats not in PLACEBO_REPEATS:
        raise SpecError("PROTOCOL", f"placebo_repeats must be one of {PLACEBO_REPEATS}")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SEED:
        raise SpecError("PROTOCOL", f"seed must be a whole number from 0 to {MAX_SEED}")
    for fixed in ("fields", "windows", "start", "end", "survivors", "correlation_cap", "controls"):
        if payload.get(fixed) is not None:
            raise SpecError("PROTOCOL", f"{fixed} is fixed by the protocol and cannot be set")
    space = search_space()
    return {"protocol": PROTOCOL, "searcher": "random", "expression_set": EXPRESSION_SET, "fields": list(FIELDS),
            "windows": list(WINDOWS), "space_size": len(space), "space_sha256": space_sha256(space),
            "budget": int(budget), "seed": seed, "placebo_repeats": int(repeats), "universe": wbj.PANEL_UNIVERSE,
            "start": wd.PRICE_START.isoformat(), "end": wbj.last_complete_monday(today).isoformat(),
            "controls": list(LIBRARY_CONTROLS), "direction_share": DIRECTION_SHARE,
            "survivors": {"max": MAX_SURVIVORS, "p": SURVIVOR_P, "correlation_cap": CORRELATION_CAP,
                          "backtest": {"kind": "quantile_long_short", "quantile": SURVIVOR_QUANTILE},
                          "cost_bps_per_side": wb.COST_BPS_PER_SIDE}}


# --- scoring -----------------------------------------------------------------------------------------------------------

def _ranks(values: np.ndarray) -> np.ndarray:
    """Average ranks in (0, 1] of a 1-d array without missing values."""
    order = values.argsort(kind="mergesort")
    ranks = np.empty(len(values), dtype=float)
    ranks[order] = np.arange(1, len(values) + 1)
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    sums = np.bincount(inverse, weights=ranks)
    return (sums / counts)[inverse] / len(values)


def residual_ranks(candidate: np.ndarray, controls: Sequence[np.ndarray]) -> np.ndarray:
    """Per week (row), the candidate's rank with the library factors' ranks regressed out; NaN where it cannot be
    computed (a missing value, or fewer than ``MIN_SYMBOLS`` names)."""
    out = np.full(candidate.shape, np.nan)
    for w in range(candidate.shape[0]):
        ok = np.isfinite(candidate[w])
        for control in controls:
            ok &= np.isfinite(control[w])
        if ok.sum() < MIN_SYMBOLS:
            continue
        y = _ranks(candidate[w, ok])
        x = np.column_stack([np.ones(int(ok.sum())), *[_ranks(c[w, ok]) for c in controls]])
        beta, *_ = np.linalg.lstsq(x, y, rcond=None)
        out[w, ok] = y - x @ beta
    return out


def weekly_ic(residual: np.ndarray, returns: np.ndarray) -> np.ndarray:
    """Per week, the correlation of the residual's rank with the rank of the week's return (NaN if too few names)."""
    ic = np.full(residual.shape[0], np.nan)
    for w in range(residual.shape[0]):
        ok = np.isfinite(residual[w]) & np.isfinite(returns[w])
        if ok.sum() < MIN_SYMBOLS:
            continue
        a, b = _ranks(residual[w, ok]), _ranks(returns[w, ok])
        if a.std() > 0 and b.std() > 0:
            ic[w] = float(np.corrcoef(a, b)[0, 1])
    return ic


def split_weeks(n_weeks: int) -> int:
    """The number of leading weeks that only set the direction."""
    return int(n_weeks * DIRECTION_SHARE)


def directional_t(ic: np.ndarray, cut: int) -> tuple[int, float | None, np.ndarray]:
    """(direction from the first ``cut`` weeks, t of the directional IC on the rest, that directional series)."""
    head = ic[:cut][np.isfinite(ic[:cut])]
    direction = 1 if head.size == 0 or head.mean() >= 0 else -1
    tail = direction * ic[cut:]
    seen = tail[np.isfinite(tail)]
    if seen.size < MIN_EVALUATION_WEEKS or seen.std(ddof=1) == 0:
        return direction, None, tail
    return direction, float(seen.mean() / seen.std(ddof=1) * math.sqrt(seen.size)), tail


def permuted_returns(returns: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The week's returns dealt again to the names that have one: nothing is predictable, the rest is kept."""
    out = returns.copy()
    for w in range(returns.shape[0]):
        ok = np.flatnonzero(np.isfinite(returns[w]))
        out[w, ok] = returns[w, rng.permutation(ok)]
    return out


def effective_trials(series: Sequence[np.ndarray]) -> int:
    """Independent trials: connected groups of expressions whose directional IC series correlate at or above
    ``CLUSTER_CORRELATION`` (single linkage)."""
    n = len(series)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            ok = np.isfinite(series[i]) & np.isfinite(series[j])
            if ok.sum() < MIN_EVALUATION_WEEKS:
                continue
            a, b = series[i][ok], series[j][ok]
            if a.std() > 0 and b.std() > 0 and abs(float(np.corrcoef(a, b)[0, 1])) >= CLUSTER_CORRELATION:
                parent[find(i)] = find(j)
    return len({find(i) for i in range(n)})


def overfit_probability(series: Sequence[np.ndarray], blocks: int = CSCV_BLOCKS) -> float | None:
    """Probability of backtest overfitting by combinatorially symmetric cross-validation: over every split of the
    weeks' blocks into two halves, how often the best expression of one half ranks below the median in the other."""
    if len(series) < 2:
        return None
    matrix = np.vstack([np.nan_to_num(s, nan=0.0) for s in series])  # expressions x weeks
    edges = np.linspace(0, matrix.shape[1], blocks + 1).astype(int)
    parts = [matrix[:, edges[i]:edges[i + 1]] for i in range(blocks)]
    if any(p.shape[1] == 0 for p in parts):
        return None
    below = total = 0
    for chosen in itertools.combinations(range(blocks), blocks // 2):
        inside = np.hstack([parts[i] for i in chosen])
        outside = np.hstack([parts[i] for i in range(blocks) if i not in chosen])
        best = int(np.argmax(inside.mean(axis=1)))
        outside_means = outside.mean(axis=1)
        rank = float((outside_means < outside_means[best]).sum() + 0.5 * (outside_means == outside_means[best]).sum())
        below += rank / len(series) <= 0.5
        total += 1
    return below / total


def _matrix(panel: Mapping[str, Mapping[str, float]], stamps: Sequence[str], column: Mapping[str, int]) -> np.ndarray:
    out = np.full((len(stamps), len(column)), np.nan)
    for w, ts in enumerate(stamps):
        for sym, value in (panel.get(ts) or {}).items():
            if sym in column and value is not None and math.isfinite(value):
                out[w, column[sym]] = value
    return out


def forward_returns(closes: Mapping[str, Mapping[str, float]], mondays: Sequence[date], symbols: Sequence[str]) -> np.ndarray:
    """Weeks x symbols: the Sunday close before the Monday to the next Sunday close, as the weekly books hold."""
    out = np.full((len(mondays), len(symbols)), np.nan)
    for w, day in enumerate(mondays):
        entry_day = (day - timedelta(days=1)).isoformat()
        for j, sym in enumerate(symbols):
            series = closes.get(sym) or {}
            entry, exit_ = series.get(entry_day), tf._exit_close(series, day)
            if entry and exit_:
                out[w, j] = exit_ / entry - 1
    return out


def run_spec(data_dir: Path | str, record_id: str, name: str, spec: Mapping[str, Any], spec_sha256: str, *,
             now: datetime | None = None) -> tuple[dict[str, Any], list[ExplorationRecord], list[dict[str, Any]]]:
    """Run the search; the evidence package, its exploration record and the per-expression log."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    space = search_space()
    if spec.get("protocol") != PROTOCOL or spec.get("space_sha256") != space_sha256(space):
        raise SpecError("PROTOCOL", "the protocol or the search space changed since the spec was approved")
    start, end = date.fromisoformat(spec["start"]), date.fromisoformat(spec["end"])
    mondays = tf._mondays(start, end)
    stamps = [xp.ts_of(day) for day in mondays]
    members = wrd.load_members(data_dir, spec["universe"])
    closes, funding = wrd.load_closes(data_dir), wrd.load_funding(data_dir)
    inputs = xp.load_inputs(data_dir, members, end=end, set_version=spec["expression_set"], names=tuple(spec["fields"]))
    column = {sym: j for j, sym in enumerate(inputs.symbols)}
    returns = forward_returns(closes, mondays, inputs.symbols)
    library = wrd.load_panel_values(data_dir, [c for c in spec["controls"] if c in wrd.panel_factor_ids(data_dir)])
    library_panels = {f: {xp.ts_of(day): row for day, row in values.items()} for f, values in library.items()}
    controls = [_matrix(panel, stamps, column) for panel in library_panels.values()]
    entries = [{"id": f, "factor": f} for f in library_panels]
    cut = split_weeks(len(mondays))

    drawn = draw(space, int(spec["budget"]), int(spec["seed"]))
    scored: list[dict[str, Any]] = []
    residuals: list[np.ndarray] = []
    series: list[np.ndarray] = []
    panels: list[dict[str, dict[str, float]]] = []
    log: list[dict[str, Any]] = []
    for text in drawn:
        parsed = ex.parse(text, set_version=spec["expression_set"])
        panel = xp.factor_panel(parsed, inputs, stamps)
        residual = residual_ranks(_matrix(panel, stamps, column), controls)
        ic = weekly_ic(residual, returns)
        direction, t, tail = directional_t(ic, cut)
        row = {"expression": parsed.canonical, "expression_sha256": parsed.sha256, "lookback_days": parsed.lookback_days,
               "weeks_with_ic": int(np.isfinite(ic).sum()), "direction": "long" if direction > 0 else "short",
               "ic_mean_evaluation": float(np.nanmean(tail)) if np.isfinite(tail).any() else None, "t": t}
        if t is None:
            log.append({**row, "status": "NOT_SCORED", "reason": "too few weeks with enough names"})
            continue
        similarity = fpv.similarity(panel, library_panels, entries)
        row.update(status="SCORED", library_correlation=similarity["max_abs"])
        scored.append(row)
        residuals.append(residual)
        series.append(tail)
        panels.append(panel)
        log.append(row)

    rng = np.random.default_rng(int(spec["seed"]) + 1_000_003)
    placebo_best: list[float] = []
    for _ in range(int(spec["placebo_repeats"])):
        shuffled = permuted_returns(returns, rng)
        best = [t for t in (directional_t(weekly_ic(r, shuffled), cut)[1] for r in residuals) if t is not None]
        if best:
            placebo_best.append(max(best))
    order = sorted(range(len(scored)), key=lambda i: scored[i]["t"], reverse=True)
    for i in order:
        beaten_by = sum(1 for b in placebo_best if b >= scored[i]["t"])
        scored[i]["p_against_placebo_best"] = (1 + beaten_by) / (len(placebo_best) + 1) if placebo_best else None

    survivors: list[dict[str, Any]] = []
    taken: list[int] = []
    for i in order:
        row = scored[i]
        if len(survivors) >= MAX_SURVIVORS or row["p_against_placebo_best"] is None:
            break
        if row["p_against_placebo_best"] > SURVIVOR_P:
            break  # sorted by t: nothing further down clears the placebo either
        if row["library_correlation"] is not None and row["library_correlation"] >= CORRELATION_CAP:
            row["excluded"] = "too close to a library factor"
            continue
        close = False
        for j in taken:
            ok = np.isfinite(series[i]) & np.isfinite(series[j])
            close |= bool(ok.sum() >= MIN_EVALUATION_WEEKS and abs(float(np.corrcoef(series[i][ok], series[j][ok])[0, 1])) >= CORRELATION_CAP)
        if close:
            row["excluded"] = "too close to a survivor already taken"
            continue
        signal = {date.fromisoformat(ts[:10]): values for ts, values in panels[i].items()}
        periods = wb.run({"kind": "quantile_long_short", "direction": row["direction"], "quantile": SURVIVOR_QUANTILE},
                         members_by_month=members, closes_by_symbol=closes, funding=funding, start=mondays[cut],
                         end=end, signal=signal)
        survivors.append({**row, "backtest": wb.summarize(periods)})
        taken.append(i)

    best = scored[order[0]] if order else None
    quantile = (lambda q: float(np.quantile(placebo_best, q))) if placebo_best else (lambda q: None)
    result = {
        "record_id": record_id, "kind": "mining_run", "name": name, "spec": dict(spec), "spec_sha256": spec_sha256,
        "evaluated_at": now.isoformat(), "stat_kind": "EXPLORATORY",
        "weeks": {"total": len(mondays), "direction_setting": cut, "evaluation": len(mondays) - cut,
                  "first_evaluation_week": mondays[cut].isoformat() if cut < len(mondays) else None},
        "counts": {"space": len(space), "drawn": len(drawn), "scored": len(scored),
                   "not_scored": len(drawn) - len(scored), "effective": effective_trials(series) if series else 0,
                   "survivor_backtests": len(survivors)},
        "best": best,
        "placebo": {"repeats": len(placebo_best), "best_t_median": quantile(0.5), "best_t_p95": quantile(0.95),
                    "best_t_max": max(placebo_best) if placebo_best else None,
                    "p_of_best": best["p_against_placebo_best"] if best else None},
        "overfit_probability": overfit_probability(series) if series else None,
        "top": [scored[i] for i in order[:10]],
        "survivors": survivors,
        "verdict": "CANDIDATES_FOR_FORWARD" if survivors else "NO_CANDIDATE",
        "controls_used": list(library_panels),
    }
    result["summary"] = {  # what the list of runs shows without opening the result
        "verdict": result["verdict"], "scored": len(scored), "effective": result["counts"]["effective"],
        "best_t": best["t"] if best else None, "placebo_best_t_p95": result["placebo"]["best_t_p95"],
        "p_of_best": result["placebo"]["p_of_best"], "overfit_probability": result["overfit_probability"],
        "survivors": len(survivors), "evaluation_weeks": result["weeks"]["evaluation"]}
    trials = len(scored) + len(survivors)
    record = ExplorationRecord(
        exploration_id=f"{record_id}:{spec_sha256[:12]}", unit_id=record_id, utc_day=now.date().isoformat(),
        description=f"factor mining run: {name}", outcome="RECORDED", tests_conducted=max(trials, 1),
        parameters={"kind": "mining_run", "record_id": record_id, "spec_sha256": spec_sha256,
                    "quarter": wd.quarter_of(now.date()), "searcher": spec["searcher"], "budget": spec["budget"],
                    "seed": spec["seed"], "space_sha256": spec["space_sha256"]},
        exploratory_stat={"stat_kind": "EXPLORATORY", "scored": len(scored), "effective_trials": result["counts"]["effective"],
                          "best_t": best["t"] if best else None, "placebo_p_of_best": result["placebo"]["p_of_best"],
                          "overfit_probability": result["overfit_probability"], "survivors": len(survivors)})
    return result, [record], log

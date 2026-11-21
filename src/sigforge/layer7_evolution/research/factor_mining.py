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

import asyncio
import concurrent.futures
import hashlib
import itertools
import json
import math
import random
import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor import expression_panels as xp
from sigforge.layer2_factor.expression_sets import v2 as operator_set_v2
from sigforge.layer7_evolution.research import factor_proposal_validation as fpv
from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord

PROTOCOL = "factor_mining/1"
EXPRESSION_SET = "v1"
V2_EXPRESSION_SET = "v2"
FIELDS = ("close", "quote_volume")
V2_OHLC_FIELDS = ("open", "high", "low", "close", "volume", "quote_volume", "vwap")
WINDOWS = (7, 14, 28, 56, 91, 182)
BUDGETS = (50, 100, 200)
PLACEBO_REPEATS = (20, 50, 100)
SEARCHERS = ("random", "genetic", "llm_guided")
GENERATIONS_CHOICES = (3, 4, 6)
DEFAULT_GENERATIONS = 4
MIN_GENERATIONS = 2
MAX_GENERATIONS = 8
MAX_PROMPT_CHARS = 400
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


def available_v2_fields(data_dir: Path | str | None) -> tuple[str, ...]:
    """Price fields available for v2 mining: full OHLCV+VWAP when the bar DB exists, else close + quote_volume."""
    if data_dir is not None:
        ohlc_db = Path(data_dir) / xp.RESEARCH_RELDIR / operator_set_v2.OHLC_DB
        if ohlc_db.is_file():
            return V2_OHLC_FIELDS
    return FIELDS


def _v2_templates(w: int, has_ohlc: bool) -> list[str]:
    r = _RETURN
    vr = "(quote_volume / delay(quote_volume, 1) - 1)"
    out = [
        f"cs_zscore({r})",
        f"cs_zscore(close / delay(close, {w}) - 1)",
        f"ts_decay_linear({r}, {w})",
        f"ts_slope(close, {w}) / ts_mean(close, {w})",
        f"ts_rsquare(close, {w})",
        f"ts_resid(close, {w}) / ts_std(close, {w})",
        f"ts_skew({r}, {w})",
        f"(ts_argmax(close, {w}) - ts_argmin(close, {w})) / {w}",
        f"ts_corr(close, quote_volume, {w})",
        f"ts_corr({r}, {vr}, {w})",
        f"ts_cov({r}, {vr}, {w})",
        f"signed_power(cs_demean(close / delay(close, {w}) - 1), 0.5)",
        f"cs_demean(ts_rank(quote_volume, {w}))",
    ]
    if has_ohlc:
        out += [
            f"ts_mean((high - low) / close, {w})",
            f"ts_mean((close - open) / (high - low), {w})",
            f"ts_decay_linear((close - vwap) / vwap, {w})",
            f"ts_corr(vwap / close, volume, {w})",
            f"ts_corr(high - low, quote_volume, {w})",
            f"(close - ts_min(low, {w})) / (ts_max(high, {w}) - ts_min(low, {w}))",
            f"cs_zscore((close - vwap) / vwap) * cs_rank(ts_mean(volume, {w}))",
        ]
    return out


def v2_seed_space(fields: Sequence[str]) -> list[str]:
    """Canonical initial population of v2 expressions restricted to ``fields``."""
    allowed = set(fields)
    has_ohlc = {"open", "high", "low", "volume", "vwap"} <= allowed
    texts = [t for w in WINDOWS for t in _singles(w)]
    texts += [t for short, long in itertools.combinations(WINDOWS, 2) for t in _pairs(short, long)]
    texts += [t for w in WINDOWS for t in _v2_templates(w, has_ohlc)]
    canonical: set[str] = set()
    for text in texts:
        try:
            parsed = ex.parse(text, set_version=V2_EXPRESSION_SET)
        except ex.ExpressionError:
            continue
        if set(parsed.fields) <= allowed:
            canonical.add(parsed.canonical)
    return sorted(canonical)


# --- the protocol ----------------------------------------------------------------------------------------------------

def check_spec(payload: Mapping[str, Any], *, today: date, data_dir: Path | str | None = None) -> dict[str, Any]:
    """The canonical protocol of ``payload``; ``SpecError`` names the first thing that is not offered."""
    searcher = str(payload.get("searcher", "random") or "random")
    if searcher not in SEARCHERS:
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

    if searcher == "random":
        space = search_space()
        expr_set = EXPRESSION_SET
        fields = list(FIELDS)
        extra: dict[str, Any] = {}
    else:
        fields = list(available_v2_fields(data_dir))
        space = v2_seed_space(fields)
        expr_set = V2_EXPRESSION_SET
        extra = {}
        if searcher == "genetic":
            raw_gens = payload.get("generations")
            gens = DEFAULT_GENERATIONS if raw_gens is None else raw_gens
            if isinstance(gens, bool) or not isinstance(gens, int) or not MIN_GENERATIONS <= gens <= MAX_GENERATIONS:
                raise SpecError("PROTOCOL", f"generations must be a whole number from {MIN_GENERATIONS} to {MAX_GENERATIONS}")
            extra["generations"] = int(gens)
        elif searcher == "llm_guided":
            raw_prompt = payload.get("prompt")
            extra["prompt"] = str(raw_prompt).strip()[:MAX_PROMPT_CHARS] if isinstance(raw_prompt, str) else ""

    return {"protocol": PROTOCOL, "searcher": searcher, "expression_set": expr_set, "fields": fields,
            "windows": list(WINDOWS), "space_size": len(space), "space_sha256": space_sha256(space),
            "budget": int(budget), "seed": seed, "placebo_repeats": int(repeats), "universe": wbj.PANEL_UNIVERSE,
            "start": wd.PRICE_START.isoformat(), "end": wbj.last_complete_monday(today).isoformat(),
            "controls": list(LIBRARY_CONTROLS), "direction_share": DIRECTION_SHARE,
            "survivors": {"max": MAX_SURVIVORS, "p": SURVIVOR_P, "correlation_cap": CORRELATION_CAP,
                          "backtest": {"kind": "quantile_long_short", "quantile": SURVIVOR_QUANTILE},
                          "cost_bps_per_side": wb.COST_BPS_PER_SIDE},
            **extra}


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


_GP_UNARY_ELEM = ("log", "abs", "sign")
_GP_CROSS_SECTION = ("cs_rank", "cs_zscore", "cs_demean", "cs_scale")
_GP_WINDOW_1 = (
    "ts_sum", "ts_mean", "ts_std", "ts_median", "ts_min", "ts_max", "ts_rank",
    "ts_skew", "ts_argmax", "ts_argmin", "ts_decay_linear", "ts_slope", "ts_rsquare", "ts_resid",
)
_GP_WINDOW_2 = ("ts_cov", "ts_corr", "ts_beta", "ts_resid_std")
_GP_LAG = ("delay", "delta")
_GP_BINARY = ("+", "-", "*", "/")


def _collect_subtrees(node: tuple, path: tuple[int, ...] = ()) -> list[tuple[tuple[int, ...], tuple]]:
    items: list[tuple[tuple[int, ...], tuple]] = [(path, node)]
    kind = node[0]
    if kind == "neg":
        items.extend(_collect_subtrees(node[1], (*path, 0)))
    elif kind == "bin":
        items.extend(_collect_subtrees(node[2], (*path, 0)))
        items.extend(_collect_subtrees(node[3], (*path, 1)))
    elif kind == "call":
        for idx, arg in enumerate(node[2]):
            items.extend(_collect_subtrees(arg, (*path, idx)))
    return items


def _replace_subtree(node: tuple, path: tuple[int, ...], new_sub: tuple) -> tuple:
    if not path:
        return new_sub
    head, rest = path[0], path[1:]
    kind = node[0]
    if kind == "neg":
        return ("neg", _replace_subtree(node[1], rest, new_sub))
    if kind == "bin":
        if head == 0:
            return ("bin", node[1], _replace_subtree(node[2], rest, new_sub), node[3])
        return ("bin", node[1], node[2], _replace_subtree(node[3], rest, new_sub))
    if kind == "call":
        args = list(node[2])
        args[head] = _replace_subtree(args[head], rest, new_sub)
        return ("call", node[1], tuple(args), node[3])
    return node


def _parse_valid(text: str, set_version: str, allowed_fields: set[str]) -> ex.ParsedExpression | None:
    try:
        parsed = ex.parse(text, set_version=set_version)
    except ex.ExpressionError:
        return None
    if not parsed.fields or not set(parsed.fields) <= allowed_fields:
        return None
    return parsed


def _gp_crossover(tree_a: tuple, tree_b: tuple, rng: random.Random, set_version: str,
                  allowed_fields: set[str]) -> ex.ParsedExpression | None:
    subs_a = _collect_subtrees(tree_a)
    subs_b = _collect_subtrees(tree_b)
    if len(subs_a) < 2 or not subs_b:
        return None
    path_a, _ = rng.choice(subs_a[1:])
    _, sub_b = rng.choice(subs_b)
    child_tree = _replace_subtree(tree_a, path_a, sub_b)
    return _parse_valid(ex._bare(child_tree), set_version, allowed_fields)


def _gp_mutate_node(node: tuple, fields: Sequence[str], rng: random.Random) -> tuple:
    kind = node[0]
    if kind == "field":
        choices = [f for f in fields if f != node[1]] or list(fields)
        return ("field", rng.choice(choices))
    if kind == "bin":
        ops = [op for op in _GP_BINARY if op != node[1]]
        return ("bin", rng.choice(ops), node[2], node[3])
    if kind == "call":
        fn_name, args, nums = node[1], node[2], node[3]
        if nums and rng.random() < 0.65:
            win_choices = [w for w in WINDOWS if w != nums[0]] or list(WINDOWS)
            return ("call", fn_name, args, (rng.choice(win_choices),))
        if fn_name in _GP_WINDOW_1:
            pool = [f for f in _GP_WINDOW_1 if f != fn_name]
            return ("call", rng.choice(pool), args, nums)
        if fn_name in _GP_WINDOW_2:
            pool = [f for f in _GP_WINDOW_2 if f != fn_name]
            return ("call", rng.choice(pool), args, nums)
        if fn_name in _GP_CROSS_SECTION:
            pool = [f for f in _GP_CROSS_SECTION if f != fn_name]
            return ("call", rng.choice(pool), args, nums)
        if fn_name in _GP_UNARY_ELEM:
            pool = [f for f in _GP_UNARY_ELEM if f != fn_name]
            return ("call", rng.choice(pool), args, nums)
        if fn_name in _GP_LAG:
            pool = [f for f in _GP_LAG if f != fn_name]
            return ("call", rng.choice(pool), args, nums)
    return node


def _gp_mutate(tree: tuple, fields: Sequence[str], rng: random.Random, set_version: str,
               allowed_fields: set[str]) -> ex.ParsedExpression | None:
    roll = rng.random()
    if roll < 0.3:
        wrapper = rng.choice(("cs_rank", "cs_zscore", "cs_demean", "ts_decay_linear", "neg"))
        if wrapper == "neg":
            candidate = ("neg", tree)
        elif wrapper == "ts_decay_linear":
            candidate = ("call", wrapper, (tree,), (rng.choice(WINDOWS),))
        else:
            candidate = ("call", wrapper, (tree,), ())
        return _parse_valid(ex._bare(candidate), set_version, allowed_fields)
    subs = _collect_subtrees(tree)
    path, sub = rng.choice(subs)
    mutated = _gp_mutate_node(sub, fields, rng)
    if mutated == sub and len(subs) > 1:
        path, sub = rng.choice(subs[1:])
        mutated = _gp_mutate_node(sub, fields, rng)
    candidate = _replace_subtree(tree, path, mutated)
    return _parse_valid(ex._bare(candidate), set_version, allowed_fields)


def _head_fitness(ic: np.ndarray, cut: int, similarity_max_abs: float | None, nodes: int) -> float | None:
    """Selection fitness computed ONLY on the first ``cut`` weeks (never reads the evaluation tail ``[cut:]``)."""
    head = ic[:cut][np.isfinite(ic[:cut])]
    min_head = max(12, min(20, cut // 2))
    if head.size < min_head:
        return None
    std = float(head.std(ddof=1))
    if std <= 0 or not math.isfinite(std):
        return None
    icir = abs(float(head.mean())) / std * math.sqrt(head.size)
    sim_penalty = 0.35 * max(0.0, (similarity_max_abs or 0.0) - 0.4)
    complexity_penalty = 0.02 * nodes
    return icir - sim_penalty - complexity_penalty


def _score_candidate(
    parsed: ex.ParsedExpression,
    *,
    inputs: xp.Inputs,
    stamps: Sequence[str],
    column: Mapping[str, int],
    controls: Sequence[np.ndarray],
    returns: np.ndarray,
    cut: int,
    library_panels: Mapping[str, Mapping[str, dict[str, float]]],
    entries: Sequence[Mapping[str, str]],
    rationale: str | None = None,
) -> dict[str, Any]:
    """Evaluate one parsed expression against controls, computing both head fitness and evaluation statistics."""
    panel = xp.factor_panel(parsed, inputs, stamps)
    residual = residual_ranks(_matrix(panel, stamps, column), controls)
    ic = weekly_ic(residual, returns)
    direction, t, tail = directional_t(ic, cut)
    row: dict[str, Any] = {
        "expression": parsed.canonical,
        "expression_sha256": parsed.sha256,
        "lookback_days": parsed.lookback_days,
        "weeks_with_ic": int(np.isfinite(ic).sum()),
        "direction": "long" if direction > 0 else "short",
        "ic_mean_evaluation": float(np.nanmean(tail)) if np.isfinite(tail).any() else None,
        "t": t,
    }
    if rationale:
        row["rationale"] = rationale
    if t is None:
        return {"parsed": parsed, "row": {**row, "status": "NOT_SCORED", "reason": "too few weeks with enough names"},
                "scored": False, "fitness": None}
    similarity = fpv.similarity(panel, library_panels, entries)
    max_abs = similarity["max_abs"]
    row.update(status="SCORED", library_correlation=max_abs)
    fitness = _head_fitness(ic, cut, max_abs, parsed.nodes)
    return {
        "parsed": parsed,
        "row": row,
        "scored": True,
        "residual": residual,
        "series": tail,
        "panel": panel,
        "fitness": fitness if fitness is not None else -1.0,
    }


def _tournament_pick(population: Sequence[dict[str, Any]], rng: random.Random, k: int = 3) -> dict[str, Any]:
    pool = rng.sample(list(population), min(k, len(population)))
    return max(pool, key=lambda item: item.get("fitness") if item.get("fitness") is not None else -999.0)


def _run_genetic_search(
    *,
    seed_space: Sequence[str],
    fields: Sequence[str],
    budget: int,
    generations: int,
    seed: int,
    set_version: str,
    inputs: xp.Inputs,
    stamps: Sequence[str],
    column: Mapping[str, int],
    controls: Sequence[np.ndarray],
    returns: np.ndarray,
    cut: int,
    library_panels: Mapping[str, Mapping[str, dict[str, float]]],
    entries: Sequence[Mapping[str, str]],
    initial_evaluated: Sequence[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Evolutionary symbolic search bounded by ``budget`` and guided only by ``[:cut]`` training fitness."""
    rng = random.Random(seed)
    allowed_fields = set(fields)
    evaluated: list[dict[str, Any]] = list(initial_evaluated or [])
    seen_sha: set[str] = {item["parsed"].sha256 for item in evaluated}
    scored_pool: list[dict[str, Any]] = [item for item in evaluated if item["scored"]]
    generations_summary: list[dict[str, Any]] = []

    seed_pool = list(seed_space)
    rng.shuffle(seed_pool)
    remaining_budget = max(0, budget - len(evaluated))
    if remaining_budget == 0:
        return evaluated, generations_summary

    per_gen = max(4, math.ceil(remaining_budget / max(1, generations)))

    def _eval_one(parsed: ex.ParsedExpression, gen_bucket: list[dict[str, Any]]) -> bool:
        if len(evaluated) >= budget or parsed.sha256 in seen_sha:
            return False
        seen_sha.add(parsed.sha256)
        item = _score_candidate(
            parsed, inputs=inputs, stamps=stamps, column=column, controls=controls,
            returns=returns, cut=cut, library_panels=library_panels, entries=entries,
        )
        evaluated.append(item)
        gen_bucket.append(item)
        if item["scored"]:
            scored_pool.append(item)
        return True

    # Generation 0: sample diverse seeds (or continue from LLM warm-start)
    gen0: list[dict[str, Any]] = []
    for text in seed_pool:
        if len(gen0) >= per_gen or len(evaluated) >= budget:
            break
        parsed = _parse_valid(text, set_version, allowed_fields)
        if parsed is not None:
            _eval_one(parsed, gen0)
    if gen0:
        best0 = max(gen0, key=lambda x: x.get("fitness") if x.get("fitness") is not None else -999.0)
        generations_summary.append({
            "generation": 0, "evaluated": len(gen0),
            "best_train_fitness": best0.get("fitness"), "best_expression": best0["row"]["expression"],
        })

    # Generations 1..generations-1: tournament + crossover + mutation + random immigrants
    for gen in range(1, generations):
        if len(evaluated) >= budget:
            break
        target_new = min(per_gen, budget - len(evaluated))
        gen_items: list[dict[str, Any]] = []
        attempts = 0
        max_attempts = target_new * 16
        while len(gen_items) < target_new and len(evaluated) < budget and attempts < max_attempts:
            attempts += 1
            child: ex.ParsedExpression | None = None
            if len(scored_pool) >= 2 and rng.random() < 0.85:
                if rng.random() < 0.5:
                    p1 = _tournament_pick(scored_pool, rng)
                    p2 = _tournament_pick(scored_pool, rng)
                    child = _gp_crossover(p1["parsed"].tree, p2["parsed"].tree, rng, set_version, allowed_fields)
                else:
                    p1 = _tournament_pick(scored_pool, rng)
                    child = _gp_mutate(p1["parsed"].tree, fields, rng, set_version, allowed_fields)
            if child is None and seed_pool:
                text = seed_pool[rng.randrange(len(seed_pool))]
                child = _parse_valid(text, set_version, allowed_fields)
            if child is not None:
                _eval_one(child, gen_items)
        if gen_items:
            best_g = max(gen_items, key=lambda x: x.get("fitness") if x.get("fitness") is not None else -999.0)
            generations_summary.append({
                "generation": gen, "evaluated": len(gen_items),
                "best_train_fitness": best_g.get("fitness"), "best_expression": best_g["row"]["expression"],
            })

    # Top up remaining budget if genetic operators hit duplicates
    for text in seed_pool:
        if len(evaluated) >= budget:
            break
        parsed = _parse_valid(text, set_version, allowed_fields)
        if parsed is not None:
            _eval_one(parsed, [])

    return evaluated, generations_summary


def _strip_json_array(raw: str) -> str:
    txt = raw.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    a_start, a_end = txt.find("["), txt.rfind("]")
    o_start, o_end = txt.find("{"), txt.rfind("}")
    if a_start != -1 and a_end > a_start and (o_start == -1 or a_start < o_start):
        return txt[a_start:a_end + 1]
    if o_start != -1 and o_end > o_start:
        return txt[o_start:o_end + 1]
    return txt


def _call_chat_sync(client: Any, *, system: str, user: str) -> str:
    async def _ask() -> str:
        return await client.chat(system=system, user=user, max_tokens=2500, temperature=0.4)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_ask())
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, _ask()).result()


def _parse_llm_items(raw: str) -> list[tuple[str, str]]:
    cleaned = _strip_json_array(raw)
    data = json.loads(cleaned)
    rows = data.get("factors") if isinstance(data, Mapping) else data
    if not isinstance(rows, list):
        raise ValueError("LLM output must be a JSON array or {\"factors\": [...]}")
    out: list[tuple[str, str]] = []
    for item in rows:
        if isinstance(item, Mapping):
            expr = str(item.get("expression") or "").strip()
            rat = str(item.get("rationale") or "").strip()[:240]
            if expr:
                out.append((expr, rat))
        elif isinstance(item, str) and item.strip():
            out.append((item.strip(), ""))
    return out


def _run_llm_search(
    *,
    prompt_theme: str,
    seed_space: Sequence[str],
    fields: Sequence[str],
    budget: int,
    seed: int,
    set_version: str,
    controls_names: Sequence[str],
    inputs: xp.Inputs,
    stamps: Sequence[str],
    column: Mapping[str, int],
    controls: Sequence[np.ndarray],
    returns: np.ndarray,
    cut: int,
    library_panels: Mapping[str, Mapping[str, dict[str, float]]],
    entries: Sequence[Mapping[str, str]],
    chat_client: Any = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Iterative LLM factor ideation + training-slice feedback loop, falling back to GP when unconfigured/failed."""
    ops = ex.load_operator_set(set_version)
    allowed_fields = set(fields)
    llm_meta: dict[str, Any] = {
        "configured": False, "model": None, "rounds": [], "fallback": False, "reason": None,
    }
    owns_client = False
    client = chat_client
    if client is None:
        try:
            from sigforge.intelligence.llm_client import create_chat_client, llm_configured

            llm_meta["configured"] = bool(llm_configured())
            if llm_meta["configured"]:
                client = create_chat_client(temperature=0.4)
                owns_client = client is not None
        except Exception as exc:  # noqa: BLE001
            llm_meta["reason"] = str(exc)
            client = None
    else:
        llm_meta["configured"] = True

    if client is None:
        llm_meta["fallback"] = True
        llm_meta["reason"] = llm_meta["reason"] or "no LLM API key configured; fell back to GP evolution"
        evaluated, gp_summary = _run_genetic_search(
            seed_space=seed_space, fields=fields, budget=budget, generations=DEFAULT_GENERATIONS,
            seed=seed, set_version=set_version, inputs=inputs, stamps=stamps, column=column,
            controls=controls, returns=returns, cut=cut, library_panels=library_panels, entries=entries,
        )
        return evaluated, gp_summary, llm_meta

    llm_meta["model"] = getattr(client, "model", None)
    fn_list = ", ".join(f"{name}(series={fn.series}, {fn.kind})" for name, fn in ops.functions.items()
                        if name != "ts_quantile")
    system_prompt = (
        "You are an expert quantitative crypto factor researcher. Propose novel, economically grounded "
        "cross-sectional factor expressions in strict JSON.\n"
        f"Allowed fields ONLY: {list(fields)}\n"
        f"Allowed functions ONLY: {fn_list}\n"
        f"Limits: <= {ex.MAX_CHARS} chars, <= {ex.MAX_NODES} nodes, depth <= {ex.MAX_DEPTH}, window in [1, {ex.MAX_WINDOW}].\n"
        f"Existing library controls to differentiate from: {list(controls_names)}.\n"
        "Output ONLY a JSON array of objects: [{\"expression\": \"...\", \"rationale\": \"short economic reason\"}]"
    )

    evaluated: list[dict[str, Any]] = []
    seen_sha: set[str] = set()
    rounds = 3
    per_round = max(6, math.ceil(budget / rounds))
    feedback_lines: list[str] = []

    try:
        for r_idx in range(rounds):
            if len(evaluated) >= budget:
                break
            ask_n = min(per_round, budget - len(evaluated))
            theme = prompt_theme or "price-volume momentum, volatility compression, liquidity and microstructure anomalies"
            user_prompt = (
                f"Round {r_idx + 1}/{rounds}. Generate {ask_n} distinct valid expressions.\n"
                f"Research theme: {theme}\n"
            )
            if feedback_lines:
                user_prompt += "Feedback from earlier rounds (training slice only):\n" + "\n".join(feedback_lines[-12:])
            raw_reply = _call_chat_sync(client, system=system_prompt, user=user_prompt)
            candidates = _parse_llm_items(raw_reply)
            valid_count = 0
            syntax_errs: list[str] = []
            round_items: list[dict[str, Any]] = []
            for expr, rat in candidates:
                if len(evaluated) >= budget:
                    break
                try:
                    parsed = ex.parse(expr, set_version=set_version)
                except ex.ExpressionError as exc:
                    syntax_errs.append(f"{expr[:60]} -> {exc.code}")
                    continue
                if not parsed.fields or not set(parsed.fields) <= allowed_fields:
                    syntax_errs.append(f"{expr[:60]} -> disallowed field")
                    continue
                if parsed.sha256 in seen_sha:
                    continue
                seen_sha.add(parsed.sha256)
                item = _score_candidate(
                    parsed, inputs=inputs, stamps=stamps, column=column, controls=controls,
                    returns=returns, cut=cut, library_panels=library_panels, entries=entries,
                    rationale=rat or None,
                )
                evaluated.append(item)
                round_items.append(item)
                valid_count += 1
            best_r = max(round_items, key=lambda x: x.get("fitness") if x.get("fitness") is not None else -999.0) if round_items else None
            llm_meta["rounds"].append({
                "round": r_idx + 1, "proposed": len(candidates), "accepted": valid_count,
                "syntax_errors": len(syntax_errs),
                "best_train_fitness": best_r.get("fitness") if best_r else None,
            })
            scored_r = sorted([x for x in round_items if x["scored"]],
                              key=lambda x: x.get("fitness") or -999.0, reverse=True)
            feedback_lines = [
                f"TOP: {x['row']['expression']} (train_fitness={x['fitness']:.2f}, lib_corr={x['row']['library_correlation']})"
                for x in scored_r[:4]
            ] + [f"AVOID SYNTAX: {e}" for e in syntax_errs[:4]]
    except Exception as exc:  # noqa: BLE001
        llm_meta["fallback"] = True
        llm_meta["reason"] = f"LLM mining failed ({exc}); continued with GP evolution"
    finally:
        if owns_client and hasattr(client, "aclose"):
            try:
                asyncio.run(client.aclose())
            except Exception:  # noqa: BLE001
                pass

    gp_summary: list[dict[str, Any]] = []
    if len(evaluated) < budget:
        if not evaluated:
            llm_meta["fallback"] = True
            llm_meta["reason"] = llm_meta["reason"] or "LLM produced no valid expressions; fell back to GP evolution"
        evaluated, gp_summary = _run_genetic_search(
            seed_space=seed_space, fields=fields, budget=budget, generations=DEFAULT_GENERATIONS,
            seed=seed, set_version=set_version, inputs=inputs, stamps=stamps, column=column,
            controls=controls, returns=returns, cut=cut, library_panels=library_panels, entries=entries,
            initial_evaluated=evaluated,
        )
    return evaluated, gp_summary, llm_meta


def run_spec(data_dir: Path | str, record_id: str, name: str, spec: Mapping[str, Any], spec_sha256: str, *,
             now: datetime | None = None, chat_client: Any = None) -> tuple[dict[str, Any], list[ExplorationRecord], list[dict[str, Any]]]:
    """Run the search; the evidence package, its exploration record and the per-expression log."""
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    searcher = str(spec.get("searcher") or "random")
    if spec.get("protocol") != PROTOCOL or searcher not in SEARCHERS:
        raise SpecError("PROTOCOL", "the protocol or the search space changed since the spec was approved")
    if searcher == "random":
        space = search_space()
    else:
        space = v2_seed_space(spec["fields"])
    if spec.get("space_sha256") != space_sha256(space):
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

    evolution_summary: list[dict[str, Any]] = []
    llm_meta: dict[str, Any] | None = None
    allowed_fields = set(spec["fields"])
    if searcher == "random":
        drawn_texts = draw(space, int(spec["budget"]), int(spec["seed"]))
        evaluated = []
        for text in drawn_texts:
            parsed = ex.parse(text, set_version=spec["expression_set"])
            evaluated.append(_score_candidate(
                parsed, inputs=inputs, stamps=stamps, column=column, controls=controls,
                returns=returns, cut=cut, library_panels=library_panels, entries=entries,
            ))
    elif searcher == "genetic":
        evaluated, evolution_summary = _run_genetic_search(
            seed_space=space, fields=spec["fields"], budget=int(spec["budget"]),
            generations=int(spec.get("generations") or DEFAULT_GENERATIONS), seed=int(spec["seed"]),
            set_version=spec["expression_set"], inputs=inputs, stamps=stamps, column=column,
            controls=controls, returns=returns, cut=cut, library_panels=library_panels, entries=entries,
        )
    else:
        evaluated, evolution_summary, llm_meta = _run_llm_search(
            prompt_theme=str(spec.get("prompt") or ""), seed_space=space, fields=spec["fields"],
            budget=int(spec["budget"]), seed=int(spec["seed"]), set_version=spec["expression_set"],
            controls_names=list(library_panels), inputs=inputs, stamps=stamps, column=column,
            controls=controls, returns=returns, cut=cut, library_panels=library_panels, entries=entries,
            chat_client=chat_client,
        )
        # Validate every evaluated expression still uses allowed fields
        evaluated = [item for item in evaluated if set(item["parsed"].fields) <= allowed_fields]

    scored: list[dict[str, Any]] = []
    residuals: list[np.ndarray] = []
    series: list[np.ndarray] = []
    panels: list[dict[str, dict[str, float]]] = []
    log: list[dict[str, Any]] = []
    for item in evaluated:
        row = item["row"]
        log.append(row)
        if not item["scored"]:
            continue
        scored.append(row)
        residuals.append(item["residual"])
        series.append(item["series"])
        panels.append(item["panel"])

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
    drawn_count = len(evaluated)
    result = {
        "record_id": record_id, "kind": "mining_run", "name": name, "spec": dict(spec), "spec_sha256": spec_sha256,
        "evaluated_at": now.isoformat(), "stat_kind": "EXPLORATORY",
        "searcher": searcher,
        "weeks": {"total": len(mondays), "direction_setting": cut, "evaluation": len(mondays) - cut,
                  "first_evaluation_week": mondays[cut].isoformat() if cut < len(mondays) else None},
        "counts": {"space": len(space), "drawn": drawn_count, "scored": len(scored),
                   "not_scored": drawn_count - len(scored), "effective": effective_trials(series) if series else 0,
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
    if evolution_summary:
        result["evolution"] = evolution_summary
    if llm_meta is not None:
        result["llm"] = llm_meta
    result["summary"] = {  # what the list of runs shows without opening the result
        "verdict": result["verdict"], "searcher": searcher, "scored": len(scored),
        "effective": result["counts"]["effective"],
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

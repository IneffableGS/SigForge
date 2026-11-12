"""Checks of a proposed expression factor that read factor values only (HG-FACTOR-PROPOSAL-1111,
CHG-2026-11-069; research only, never a trading input).

A proposal is checked before the owner decides on it. **No forward return is read here**, so a check is not a
trial and is not recorded in the exploration ledger; screening stays with the weekly discovery. The checks:

- ``coverage``    on the Mondays of the weekly research panel from the family's window start: how many have at
                  least ``MIN_SYMBOLS`` symbols with a value, and the median number of such symbols. Fewer than
                  ``MIN_WEEKS`` is reported (the screen would answer INSUFFICIENT) and does not block.
- ``degenerate``  weeks whose symbols all share one value (the screen's rule, ``factor_screen.scored_timestamps``);
                  more than ``DEGENERATE_SHARE`` of the weeks blocks.
- ``similarity``  mean over the weeks of the cross-sectional rank correlation with every library entry's factor;
                  ``|r| >= REJECT_ABOVE`` blocks (the same factor again), ``>= WARN_ABOVE`` is a warning.
- ``truncation``  the values before a cut are the same whether or not the days after the cut exist, at
                  ``TRUNCATION_CUTS`` cuts. The language cannot express a look ahead; this checks the code.

The grid of (timestamp, symbol) pairs is where the weekly panel has ``GRID_FACTOR``: the panel build writes
that factor exactly where a symbol can be scored, so the grid needs no return either.
"""
from __future__ import annotations

import sqlite3
import statistics
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer2_factor import expression_panels as xp
from sigforge.layer2_factor.expression import ExpressionError, ParsedExpression, derive_family, parse
from sigforge.layer2_factor.ic import spearman
from sigforge.layer7_evolution.research import weekly_discovery as wd
from sigforge.layer7_evolution.research.factor_screen import MIN_SYMBOLS

_ROOT = Path(__file__).resolve().parents[4]
PANEL = "1w"
GRID_FACTOR = "ret_1d"
MIN_WEEKS = 30
DEGENERATE_SHARE = 0.5
REJECT_ABOVE = 0.98
WARN_ABOVE = 0.7
SIMILARITY_MIN_SYMBOLS = 10
SIMILARITY_SHOWN = 5
TRUNCATION_CUTS = 3
NOTE = "factor values only: no forward return is read, so this is not a trial and is not recorded in the ledger"

Panel = dict[str, dict[str, float]]


class ValidationUnavailable(RuntimeError):
    """The checks could not run (the research panel or the daily tables are missing)."""


def problem(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def static_facts(parsed: ParsedExpression) -> dict[str, Any]:
    family = derive_family(parsed.families)
    return {"canonical": parsed.canonical, "expression_set": parsed.set_version, "expression_sha256": parsed.sha256,
            "fields": list(parsed.fields), "families": list(parsed.families), "family": family,
            "lookback_days": parsed.lookback_days, "nodes": parsed.nodes,
            "window_start": wd.window_start(family).isoformat()}


def coverage(panel: Panel, timestamps: Sequence[str]) -> dict[str, Any]:
    counts = [len(panel.get(ts, {})) for ts in timestamps]
    scored = [ts for ts, n in zip(timestamps, counts) if n >= MIN_SYMBOLS]
    with_values = [n for n in counts if n]
    return {"weeks_total": len(timestamps), "weeks_scored": len(scored),
            "median_symbols": statistics.median(with_values) if with_values else None,
            "first_ts": scored[0] if scored else None, "last_ts": scored[-1] if scored else None,
            "min_symbols": MIN_SYMBOLS, "min_weeks": MIN_WEEKS, "insufficient": len(scored) < MIN_WEEKS}


def degenerate(panel: Panel) -> dict[str, Any]:
    weeks = [by_sym for by_sym in panel.values() if len(by_sym) >= MIN_SYMBOLS]
    flat = sum(len(set(by_sym.values())) < 2 for by_sym in weeks)
    share = flat / len(weeks) if weeks else None
    return {"weeks": flat, "of": len(weeks), "share": share, "limit": DEGENERATE_SHARE,
            "rejected": share is not None and share > DEGENERATE_SHARE}


def pair_correlation(a: Panel, b: Panel, *, min_symbols: int = SIMILARITY_MIN_SYMBOLS) -> tuple[float | None, int]:
    """(mean cross-sectional rank correlation over the common weeks, the number of weeks that counted)."""
    values = []
    for ts in sorted(set(a) & set(b)):
        syms = sorted(set(a[ts]) & set(b[ts]))
        if len(syms) < min_symbols:
            continue
        r = spearman([a[ts][s] for s in syms], [b[ts][s] for s in syms])
        if r is not None:
            values.append(r)
    return (sum(values) / len(values) if values else None), len(values)


def similarity(panel: Panel, others: Mapping[str, Panel], entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The proposal against every library entry's factor (``others``: factor id -> panel), most similar first."""
    rows = []
    for factor in dict.fromkeys(e["factor"] for e in entries):
        r, weeks = pair_correlation(panel, others.get(factor, {}))
        rows.append({"factor": factor, "entries": [e["id"] for e in entries if e["factor"] == factor],
                     "correlation": r, "weeks": weeks})
    rows.sort(key=lambda row: -abs(row["correlation"]) if row["correlation"] is not None else 1.0)
    known = [abs(row["correlation"]) for row in rows if row["correlation"] is not None]
    return {"rows": rows[:SIMILARITY_SHOWN], "compared": len(rows), "max_abs": max(known) if known else None,
            "reject_above": REJECT_ABOVE, "warn_above": WARN_ABOVE, "min_symbols": SIMILARITY_MIN_SYMBOLS}


def truncation(parsed: ParsedExpression, inputs: xp.Inputs, full: np.ndarray, *,
               cuts: int = TRUNCATION_CUTS) -> dict[str, Any]:
    """Re-evaluate on the days up to each cut: the rows before the cut must equal the full run's exactly."""
    valued = np.flatnonzero(np.isfinite(full).any(axis=1))
    if not len(valued):
        return {"cuts": [], "identical": None}
    first, last = int(valued[0]), len(inputs.days) - 1
    rows = sorted({first + (last - first) * k // (cuts + 1) for k in range(1, cuts + 1)})
    checked, same = [], True
    for row in rows:
        head = xp.evaluate_inputs(parsed, inputs, rows=row + 1)
        ok = bool(np.array_equal(head, full[:row + 1], equal_nan=True))
        checked.append({"day": inputs.days[row].isoformat(), "identical": ok})
        same &= ok
    return {"cuts": checked, "identical": same}


def _panel_factors(db: Path, factor_ids: Sequence[str]) -> dict[str, Panel]:
    """factor id -> ts -> symbol -> value from the weekly panel's ``factor_values`` table (no returns)."""
    out: dict[str, Panel] = {f: {} for f in factor_ids}
    marks = ", ".join("?" for _ in factor_ids)
    try:
        with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
            for ts, sym, fid, value in conn.execute(
                    f"SELECT ts, symbol, factor_id, value FROM factor_values WHERE factor_id IN ({marks})",  # noqa: S608
                    tuple(factor_ids)):
                if value is not None:
                    out[fid].setdefault(ts, {})[sym] = float(value)
    except sqlite3.Error as exc:
        raise ValidationUnavailable(f"research panel unreadable: {exc}") from exc
    return out


def judge(report: dict[str, Any]) -> dict[str, Any]:
    """Fill ``problems`` (block the proposal) and ``warnings`` from the measured parts of ``report``."""
    problems, warnings = list(report.get("problems") or []), list(report.get("warnings") or [])
    cov, deg, sim, cut = (report.get(k) or {} for k in ("coverage", "degenerate", "similarity", "truncation"))
    if cov and not cov.get("weeks_scored"):
        problems.append(problem("NO_VALUES", f"no week has {MIN_SYMBOLS} symbols with a value"))
    elif cov.get("insufficient"):
        warnings.append(problem("FEW_WEEKS", f"{cov['weeks_scored']} scored weeks, fewer than {MIN_WEEKS}: "
                                             "the screen would answer INSUFFICIENT"))
    if deg.get("rejected"):
        problems.append(problem("DEGENERATE", f"{deg['weeks']} of {deg['of']} weeks have one value for every symbol"))
    top = (sim.get("rows") or [{}])[0]
    if sim.get("max_abs") is not None and sim["max_abs"] >= REJECT_ABOVE:
        problems.append(problem("TOO_SIMILAR", f"rank correlation {top['correlation']:+.3f} with {top['factor']} "
                                               f"({', '.join(top['entries'])}): the same factor again"))
    elif sim.get("max_abs") is not None and sim["max_abs"] >= WARN_ABOVE:
        warnings.append(problem("SIMILAR", f"rank correlation {top['correlation']:+.3f} with {top['factor']} "
                                           f"({', '.join(top['entries'])})"))
    if cut.get("identical") is False:
        problems.append(problem("TRUNCATION_MISMATCH", "values before a cut change when later days are removed"))
    return {**report, "problems": problems, "warnings": warnings}


def validate(data_dir: Path | str, expression: str, *, set_version: str = "v1",
             root: Path | str = _ROOT) -> dict[str, Any]:
    """The full report for one expression; ``ValidationUnavailable`` when the research data is not there."""
    data_dir = Path(data_dir)
    report: dict[str, Any] = {"static": None, "coverage": None, "degenerate": None, "similarity": None,
                              "truncation": None, "problems": [], "warnings": [], "note": NOTE}
    try:
        parsed = parse(expression, set_version=set_version)
    except ExpressionError as exc:
        return {**report, "problems": [problem(exc.code, str(exc))]}
    facts = static_facts(parsed)
    report["static"] = facts
    library = wd.load_factor_library(root=root)
    entries = library["entries"]
    db = data_dir / xp.RESEARCH_RELDIR / f"factor_panel_u100_{PANEL}.db"
    contract_path = data_dir / RESEARCH_CONTRACT_RELPATH
    if not db.is_file() or not contract_path.is_file():
        raise ValidationUnavailable(f"research panel or universe contract missing under {data_dir.as_posix()}")
    stored = _panel_factors(db, list(dict.fromkeys([GRID_FACTOR, *(e["factor"] for e in entries)])))
    start = xp.ts_of(wd.window_start(facts["family"]))
    grid = {ts: set(by_sym) for ts, by_sym in stored[GRID_FACTOR].items() if ts >= start}
    if not grid:
        raise ValidationUnavailable("the weekly research panel has no timestamps in the factor's window")
    timestamps = sorted(grid)
    members = research_members(load_index_contract(contract_path))
    last = max(datetime.fromisoformat(ts).date() for ts in timestamps)
    needed = list(parsed.fields)
    pending = [e for e in xp.expression_entries(entries) if not stored[e["factor"]]]  # approved, panel not rebuilt
    for e in pending:
        needed += [n for n in parse(e["expression"], set_version=e["expression_set"]).fields if n not in needed]
    try:
        inputs = xp.load_inputs(data_dir, members, end=last, set_version=set_version, names=needed,
                                mask_before={f: wd.FAMILY_START[f] for f in ("funding", "derivative_metrics")})
    except (OSError, sqlite3.Error) as exc:
        raise ValidationUnavailable(f"daily tables unreadable: {exc}") from exc
    full = xp.evaluate_inputs(parsed, inputs)
    panel = {ts: {s: v for s, v in by_sym.items() if s in grid[ts]}
             for ts, by_sym in xp.values_panel(full, inputs, timestamps).items()}
    panel = {ts: by_sym for ts, by_sym in panel.items() if by_sym}
    for e in pending:
        if e["expression_set"] == set_version and not stored[e["factor"]]:
            stored[e["factor"]] = xp.factor_panel(parse(e["expression"], set_version=set_version), inputs, timestamps)
    report.update(coverage=coverage(panel, timestamps), degenerate=degenerate(panel),
                  similarity=similarity(panel, stored, entries), truncation=truncation(parsed, inputs, full))
    return judge(report)

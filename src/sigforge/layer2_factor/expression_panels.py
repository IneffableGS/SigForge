"""Expression factors on the research universe "加密 100" panels (HG-FACTOR-PROPOSAL-1111; research only).

A factor library entry with an ``expression`` is computed here from the daily tables its operator set reads
(``expression_sets/<version>.load_fields``) and written into the research panels under its factor id, next
to the factors the panel modules compute. From there it is an ordinary panel factor: screening, the
exploration ledger, diagnostics and a forward unit read it from the panel like any other.

The value at a timestamp ``ts`` (00:00 UTC of a day) is the expression's row of the day before ``ts`` and is
kept for the members of ``ts``'s month only; the cross-sectional functions see those members only. A field
of a data family with a recorded window (``mask_before``: funding, derivative metrics) is missing before
that window starts, so an expression cannot read the history the discovery rules leave unused.
"""
from __future__ import annotations

import importlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer2_factor.expression import ParsedExpression, evaluate, load_operator_set, parse

RESEARCH_RELDIR = Path("research") / "universe100"
CALENDAR_START = date(2019, 9, 1)  # before the first USDT-M perpetual; days without data are missing
FACTOR_ID = re.compile(r"^x_[a-z0-9_]{1,40}$")  # "x_": defined by an expression, never a panel module's factor
PANELS_RELPATH = "src/sigforge/layer2_factor/expression_panels.py"

Panel = dict[str, dict[str, float]]


@dataclass(frozen=True)
class Inputs:
    set_version: str
    symbols: tuple[str, ...]
    days: tuple[date, ...]
    data: Mapping[str, np.ndarray]
    universe: np.ndarray  # row D: the members at the timestamp D + 1 day


def ts_of(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).isoformat()


def calendar(first: date, last: date) -> tuple[date, ...]:
    return tuple(first + timedelta(days=i) for i in range((last - first).days + 1))


def universe_mask(members: Mapping[str, Sequence[str]], symbols: Sequence[str], days: Sequence[date]) -> np.ndarray:
    """Row ``D``: which symbols are members in the month of ``D + 1 day`` (the timestamp row ``D`` is the value of)."""
    column = {s: i for i, s in enumerate(symbols)}
    mask = np.zeros((len(days), len(symbols)), dtype=bool)
    for i, day in enumerate(days):
        for sym in members.get((day + timedelta(days=1)).strftime("%Y-%m"), ()):
            if sym in column:
                mask[i, column[sym]] = True
    return mask


def mask_windows(data: Mapping[str, np.ndarray], days: Sequence[date], families: Mapping[str, str],
                 mask_before: Mapping[str, date]) -> dict[str, np.ndarray]:
    """``data`` with every field of a family in ``mask_before`` set to missing on the days before that date."""
    out = {}
    for name, matrix in data.items():
        start = mask_before.get(families[name])
        if start is None:
            out[name] = matrix
            continue
        masked = np.array(matrix, dtype=float)
        masked[[day < start for day in days]] = np.nan
        out[name] = masked
    return out


def load_inputs(data_dir: Path | str, members: Mapping[str, Sequence[str]], *, end: date, set_version: str = "v1",
                names: Sequence[str] | None = None, mask_before: Mapping[str, date] | None = None) -> Inputs:
    """The set's fields for every symbol that is ever a member, on the calendar ``CALENDAR_START..end``."""
    ops = load_operator_set(set_version)
    symbols = tuple(sorted({s for syms in members.values() for s in syms}))
    days = calendar(CALENDAR_START, end)
    loader = importlib.import_module(ops.module).load_fields
    data = loader(Path(data_dir) / RESEARCH_RELDIR, symbols, days, names=names)
    families = {name: ops.fields[name].family for name in data}
    return Inputs(set_version=set_version, symbols=symbols, days=days,
                  data=mask_windows(data, days, families, mask_before or {}),
                  universe=universe_mask(members, symbols, days))


def evaluate_inputs(parsed: ParsedExpression, inputs: Inputs, *, rows: int | None = None) -> np.ndarray:
    """The expression over the inputs' calendar (``days x symbols``); ``rows`` keeps only the first rows."""
    if parsed.set_version != inputs.set_version:
        raise ValueError(f"the inputs are of set {inputs.set_version}, the expression of {parsed.set_version}")
    return evaluate(parsed, {name: inputs.data[name][:rows] for name in parsed.fields}, universe=inputs.universe[:rows])


def factor_panel(parsed: ParsedExpression, inputs: Inputs, timestamps: Iterable[str]) -> Panel:
    """ts -> symbol -> value at the given timestamps (ISO, 00:00 UTC), members with a value only."""
    return values_panel(evaluate_inputs(parsed, inputs), inputs, timestamps)


def values_panel(values: np.ndarray, inputs: Inputs, timestamps: Iterable[str]) -> Panel:
    """``factor_panel`` from an already evaluated ``days x symbols`` matrix."""
    row = {day: i for i, day in enumerate(inputs.days)}
    out: Panel = {}
    for ts in timestamps:
        i = row.get(datetime.fromisoformat(ts).date() - timedelta(days=1))
        if i is None:
            continue
        keep = inputs.universe[i] & np.isfinite(values[i])
        if keep.any():
            out[ts] = {inputs.symbols[j]: float(values[i, j]) for j in np.flatnonzero(keep)}
    return out


def expression_entries(entries: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [e for e in entries if e.get("expression") is not None]


def entry_fields(entries: Iterable[Mapping[str, Any]]) -> dict[str, tuple[str, ...]]:
    """set version -> the fields its expression entries read (what a panel build has to load)."""
    out: dict[str, list[str]] = {}
    for e in expression_entries(entries):
        parsed = parse(e["expression"], set_version=e["expression_set"])
        names = out.setdefault(parsed.set_version, [])
        names.extend(n for n in parsed.fields if n not in names)
    return {version: tuple(names) for version, names in out.items()}


def entry_panels(entries: Iterable[Mapping[str, Any]], inputs: Mapping[str, Inputs], timestamps: Sequence[str], *,
                 first_ts: Mapping[str, str]) -> dict[str, Panel]:
    """factor id -> ts -> symbol -> value for the expression entries, each from its family's window start
    (``first_ts``: family -> ISO timestamp) on. Entries sharing a factor id share one panel."""
    out: dict[str, Panel] = {}
    for e in expression_entries(entries):
        if e["factor"] in out:
            continue
        parsed = parse(e["expression"], set_version=e["expression_set"])
        start = first_ts[e["family"]]
        out[e["factor"]] = factor_panel(parsed, inputs[parsed.set_version], [ts for ts in timestamps if ts >= start])
    return out

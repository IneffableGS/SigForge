"""Read-only inputs of the weekly research runs (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071).

The stores the incubation evidence scripts read, opened the same way: the research universe membership, the
perpetual daily closes, the funding settlements and the weekly factor panel under
``<data>/research/universe100``. Nothing here writes; every connection is opened read-only.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import date
from pathlib import Path

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members

STORE = Path("research") / "universe100"
PANEL_1W = "factor_panel_u100_1w.db"
INDEX20_CONTRACT = Path("universe") / "binance_index20_v1.json"
UNIVERSES = ("u100", "index20")

Closes = dict[str, dict[str, float]]
Funding = dict[str, list[tuple[int, float]]]
Signal = dict[date, dict[str, float]]


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def load_members(data_dir: Path | str, universe: str = "u100") -> dict[str, list[str]]:
    """Month (``YYYY-MM``) -> perpetual symbols of the universe that month (delisted contracts included)."""
    data_dir = Path(data_dir)
    if universe == "u100":
        return research_members(load_index_contract(data_dir / RESEARCH_CONTRACT_RELPATH))
    if universe == "index20":
        contract = load_index_contract(data_dir / INDEX20_CONTRACT)
        perp = dict(contract.perp_symbols)
        return {m: [perp.get(s, s) for s in month.members] for m, month in contract.months.items()}
    raise ValueError(f"unknown universe {universe!r}; one of {UNIVERSES}")


def available_symbols(data_dir: Path | str, universe: str = "u100") -> list[str]:
    """Sorted distinct perpetual symbols ever present in ``universe`` (metadata only; reads no returns)."""
    members = load_members(data_dir, universe)
    return sorted({str(sym).strip().upper() for syms in members.values() for sym in syms if str(sym).strip()})


def load_closes(data_dir: Path | str) -> Closes:
    closes: Closes = {}
    with closing(_ro(Path(data_dir) / STORE / "perp_daily.db")) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[day] = float(close)
    return closes


def load_funding(data_dir: Path | str) -> Funding:
    funding: Funding = {}
    with closing(_ro(Path(data_dir) / STORE / "derivatives.db")) as conn:
        for sym, t, rate in conn.execute(
                "SELECT symbol, funding_time, rate FROM funding_rates ORDER BY symbol, funding_time"):
            funding.setdefault(sym, []).append((int(t), float(rate)))
    return funding


def panel_factor_ids(data_dir: Path | str) -> list[str]:
    """The factor ids the weekly panel holds (panel-module factors and approved expression factors)."""
    path = Path(data_dir) / STORE / PANEL_1W
    if not path.is_file():
        return []
    with closing(_ro(path)) as conn:
        return sorted(row[0] for row in conn.execute("SELECT DISTINCT factor_id FROM factor_values"))


def load_panel_values(data_dir: Path | str, factor_ids: Sequence[str]) -> dict[str, Signal]:
    """Factor id -> Monday -> symbol -> value, from the weekly panel (a value known before that Monday)."""
    values: dict[str, Signal] = {f: {} for f in factor_ids}
    if not factor_ids:
        return values
    with closing(_ro(Path(data_dir) / STORE / PANEL_1W)) as conn:
        marks = ",".join("?" * len(factor_ids))
        for ts, sym, fid, v in conn.execute(
                f"SELECT ts, symbol, factor_id, value FROM factor_values WHERE factor_id IN ({marks})",  # noqa: S608
                list(factor_ids)):
            if v is not None:
                values[fid].setdefault(date.fromisoformat(ts[:10]), {})[sym] = float(v)
    return values

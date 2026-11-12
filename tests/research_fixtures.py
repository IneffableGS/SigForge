"""A synthetic research store for tests of the research workbench: random-walk closes and volumes, funding
settlements, the research universe contract and a weekly factor panel, written the way the real stores are.

No market data: nothing a test computes on this store is a research result.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sigforge.layer0_universe.research_universe import (
    RESEARCH_CONTRACT_RELPATH,
    build_research_history,
    write_research_contract,
)
from sigforge.layer2_factor.store import FactorPanelStore

FIRST, LAST = date(2021, 6, 1), date(2023, 7, 2)  # the last day is a Sunday
SYMBOLS = tuple(f"SYN{i:02d}USDT" for i in range(40))
NOW = datetime(2023, 7, 12, 9, 0, tzinfo=timezone.utc)  # a Wednesday: the last complete Monday is 2023-07-03 - 7 days
PANEL_FACTORS = ("ret_28d", "ret_7d", "vol_28d")


def _ts(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).isoformat()


def build_research_store(data_dir: Path, *, seed: int = 20261111) -> dict[str, dict[str, float]]:
    """Write the stores under ``data_dir`` and return the closes (symbol -> day -> close)."""
    rng = np.random.default_rng(seed)
    days = [FIRST + timedelta(days=i) for i in range((LAST - FIRST).days + 1)]
    root = data_dir / "research" / "universe100"
    root.mkdir(parents=True, exist_ok=True)
    closes: dict[str, dict[str, float]] = {}
    volumes: dict[str, dict[str, float]] = {}
    for j, sym in enumerate(SYMBOLS):
        price, sigma = 10.0 * (j + 1), 0.02 + 0.002 * (j % 10)
        closes[sym], volumes[sym] = {}, {}
        for d in days:
            price *= float(np.exp(rng.normal(0, sigma)))
            closes[sym][d.isoformat()] = price
            volumes[sym][d.isoformat()] = float(1e6 * (j + 1) * np.exp(rng.normal(0, 0.5)))
    with closing(sqlite3.connect(root / "perp_daily.db")) as conn, conn:  # closed: Windows keeps an open file locked
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        conn.executemany("INSERT INTO daily_bars VALUES (?, ?, ?, ?)",
                         [(s, d, closes[s][d], volumes[s][d]) for s in SYMBOLS for d in closes[s]])
    with closing(sqlite3.connect(root / "derivatives.db")) as conn, conn:
        conn.execute("CREATE TABLE funding_rates (symbol TEXT, funding_time INTEGER, rate REAL)")
        rows = []
        for s in SYMBOLS:
            for d in days:
                midnight = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
                rows += [(s, midnight + h * 3_600_000, float(rng.normal(1e-4, 2e-4))) for h in (0, 8, 16)]
        conn.executemany("INSERT INTO funding_rates VALUES (?, ?, ?)", rows)
    months = sorted({d.strftime("%Y-%m") for d in days if d >= date(2021, 10, 1)})
    history = build_research_history(months, volumes, {s: FIRST.isoformat() for s in SYMBOLS}, closes)
    write_research_contract(data_dir / RESEARCH_CONTRACT_RELPATH, history, generated_at=NOW.isoformat(),
                            sources={"synthetic": "random walks, tests only"})

    def close(sym: str, day: date) -> float | None:
        return closes[sym].get(day.isoformat())

    factor_rows = []
    monday = date(2021, 10, 4)
    while monday <= LAST:
        sunday = monday - timedelta(days=1)
        for sym in SYMBOLS:
            c0, c7, c28 = close(sym, sunday), close(sym, sunday - timedelta(days=7)), close(sym, sunday - timedelta(days=28))
            window = [close(sym, sunday - timedelta(days=k)) for k in range(29)]
            if not (c0 and c7 and c28 and all(window)):
                continue
            logs = [float(np.log(window[k] / window[k + 1])) for k in range(28)]
            for fid, value in (("ret_28d", c0 / c28 - 1), ("ret_7d", c0 / c7 - 1), ("vol_28d", float(np.std(logs, ddof=1)))):
                factor_rows.append((_ts(monday), "binance", sym, fid, value, "slow"))
        monday += timedelta(days=7)
    FactorPanelStore(root / "factor_panel_u100_1w.db").upsert_many(factor_rows=factor_rows, forward_rows=[])
    import gc

    gc.collect()  # FactorPanelStore keeps its connection until collected
    return closes


def build_bar_store(data_dir: Path, closes: dict[str, dict[str, float]], *, seed: int = 7) -> None:
    """The daily bar store (open, high, low, volume) of the synthetic closes: each bar opens at the previous close
    and its quote volume is the close store's, so the two stores describe the same bars."""
    from sigforge.layer1_data.sources import vision_daily_ohlc as vo

    rng = np.random.default_rng(seed)
    root = data_dir / "research" / "universe100"
    with closing(sqlite3.connect(root / "perp_daily.db")) as conn:
        quotes = {(s, d): q for s, d, q in conn.execute("SELECT symbol, day, quote_volume FROM daily_bars")}
    rows = []
    for sym, series in closes.items():
        previous = None
        for day in sorted(series):
            close = series[day]
            open_ = previous if previous is not None else close
            high = max(open_, close) * (1 + float(rng.uniform(0, 0.02)))
            low = min(open_, close) * (1 - float(rng.uniform(0, 0.02)))
            quote = quotes[(sym, day)]
            volume = quote / ((high + low + close) / 3)
            rows.append((sym, day, open_, high, low, close, volume, quote, 1000, volume * 0.5, quote * 0.5))
            previous = close
    with closing(sqlite3.connect(root / vo.OHLC_DB)) as conn, conn:
        conn.executescript(vo.OHLC_SCHEMA)
        conn.executemany("INSERT INTO daily_ohlc VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)

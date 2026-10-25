"""Universe v2 factor panels (4h, 1h, 1d): backfill + incremental accumulation.

Bars come from Binance spot via ``backfill_ohlcv_history`` (fully closed bars
only, idempotent upsert) into one OHLCV store; each timeframe then gets its
own ``FactorPanelStore`` built by ``build_factor_panel`` (PIT factors and
1-bar forward returns). Bound to the ``binance_spot_v2`` contract (OI-17);
the retired v1 phase13 panel is never touched.

The first run fetches ``INITIAL_BARS`` per timeframe; later runs fetch only
what is missing since the newest stored bar (plus a small overlap), so a run
after the host was off for days still closes the gap. Only the 4h panel can
back a claim (the claim plane requires 4h); 1h and 1d are research panels.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer2_factor.backfill import _bar_ms, backfill_ohlcv_history, end_cutoff_ms
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.panel import build_factor_panel
from sigforge.layer2_factor.store import FactorPanelStore

UNIVERSE_VERSION = "binance_spot_v2"
PANEL_DIR = Path("panels_v2")
OHLCV_DB = "ohlcv_v2.db"
TIMEFRAMES = ("4h", "1h", "1d")
# ~1 year of 4h, ~2 years of 1h, ~4 years of 1d (younger listings return less).
INITIAL_BARS = {"4h": 2190, "1h": 17520, "1d": 1460}
OVERLAP_BARS = 2

Backfill = Callable[..., dict]


def panel_db_path(data_dir: str | Path, timeframe: str) -> Path:
    return Path(data_dir) / PANEL_DIR / f"factor_panel_v2_{timeframe}.db"


def load_universe(data_dir: str | Path) -> dict:
    path = Path(data_dir) / "universe" / f"{UNIVERSE_VERSION}.json"
    contract = json.loads(path.read_text(encoding="utf-8"))
    if contract.get("universe_version") != UNIVERSE_VERSION:
        raise ValueError(f"{path} is not {UNIVERSE_VERSION}")
    return contract


def _newest_ts(db: Path, symbols: list[str], timeframe: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {s: None for s in symbols}
    if not db.is_file():
        return out
    with sqlite3.connect(str(db)) as conn:
        for symbol in symbols:
            row = conn.execute(
                "SELECT MAX(ts) FROM ohlcv_history WHERE symbol = ? AND timeframe = ?",
                (symbol, timeframe),
            ).fetchone()
            out[symbol] = row[0] if row else None
    return out


def bars_to_fetch(newest: dict[str, str | None], timeframe: str, *, now: datetime) -> int:
    """Bars needed so every symbol reaches the last closed bar."""
    initial = INITIAL_BARS[timeframe]
    if not newest or any(ts is None for ts in newest.values()):
        return initial
    cutoff = end_cutoff_ms(now, timeframe=timeframe)
    bar = _bar_ms(timeframe)
    oldest_newest = min(
        int(datetime.fromisoformat(ts).timestamp() * 1000) for ts in newest.values() if ts
    )
    missing = max(0, (cutoff - oldest_newest) // bar)
    return int(min(initial, missing + 1 + OVERLAP_BARS))


def accumulate(
    data_dir: str | Path,
    *,
    timeframes: tuple[str, ...] = TIMEFRAMES,
    now: datetime | None = None,
    backfill: Backfill = backfill_ohlcv_history,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    data_dir = Path(data_dir)
    universe = load_universe(data_dir)
    symbols = list(universe.get("symbols", []))
    ohlcv_db = data_dir / PANEL_DIR / OHLCV_DB
    ohlcv_db.parent.mkdir(parents=True, exist_ok=True)
    ohlcv = OhlcvHistoryStore(ohlcv_db)

    results: dict[str, Any] = {}
    for timeframe in timeframes:
        row: dict[str, Any] = {"timeframe": timeframe}
        try:
            target = bars_to_fetch(_newest_ts(ohlcv_db, symbols, timeframe), timeframe, now=now)
            fetched = backfill(
                ohlcv, universe=universe, market_type=universe["market_type"],
                testnet=universe["testnet"], timeframe=timeframe, target_bars=target,
                end_cutoff_iso=now.isoformat(),
            )
            built = build_factor_panel(
                ohlcv, FactorPanelStore(panel_db_path(data_dir, timeframe)),
                universe=universe, timeframe=timeframe,
            )
            row.update(
                ok=True, target_bars=target, rows_written=fetched.get("rows_written"),
                symbols_with_data=built["symbols_with_data"], symbols_total=built["symbols_total"],
                factor_ts=built["total_factor_ts"], pit_violations=len(built["pit_violations"]),
                factors=built["factors"],
            )
        except Exception as exc:  # noqa: BLE001 - one timeframe failing must not stop the others
            row.update(ok=False, error=f"{type(exc).__name__}: {exc}")
        results[timeframe] = row
    return {
        "universe_version": UNIVERSE_VERSION,
        "fingerprint": universe.get("fingerprint"),
        "run_at": now.isoformat(),
        "timeframes": results,
    }

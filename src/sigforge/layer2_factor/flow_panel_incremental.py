"""Incremental build of the 1h order-flow panel (OI-34).

``derivative_panels.build_flow_panel`` is frozen with the H-NEWINFO
preregistration (byte hash in its lock) and recomputes every timestamp on
each run. This builder writes the same rows with the same frozen definition
(``flow_factor``, coverage rule, timestamps, forward returns), but only for
timestamps from ``LOOKBACK_HOURS`` before the newest one already written:

* the inputs of a written timestamp never change (closed stream seconds,
  closed forward bar), so recomputing it would rewrite identical rows;
* the lookback re-covers recent hours whose forward return or stream seconds
  were not yet complete on the previous run;
* every ``FULL_REBUILD_DAYS`` (and when the panel is empty or the state file is
  missing) it runs the frozen ``build_flow_panel`` itself, which also catches
  anything a late backfill of the base panel added to older timestamps.

Equivalence with the frozen builder is tested in
``tests/test_flow_panel_incremental.py``. State lives in a sidecar JSON next to
the panel; the panel schema is unchanged.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.layer2_factor.derivative_panels import (
    EXCHANGE,
    FLOW_1H_DB,
    _ms,
    _pair,
    build_flow_panel,
    flow_factor,
)
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.universe_factor_panels import PANEL_DIR, panel_db_path

LOOKBACK_HOURS = 48
FULL_REBUILD_DAYS = 7
STATE_FILE = "factor_panel_v2_1h_flow.state.json"


def _state_path(data_dir: Path) -> Path:
    return data_dir / PANEL_DIR / STATE_FILE


def _load_state(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def _build_since(data_dir: Path, since_ms: int) -> dict[str, Any]:
    """The frozen ``build_flow_panel`` loop restricted to timestamps >= ``since_ms``."""
    base = FactorPanelStore(panel_db_path(data_dir, "1h"))
    out = FactorPanelStore(data_dir / PANEL_DIR / FLOW_1H_DB)
    stream = data_dir / "market_streams" / "stream_1s.db"
    if not stream.is_file():
        return {"rows": 0}
    with sqlite3.connect(f"file:{stream.as_posix()}?mode=ro", uri=True) as conn:
        first = conn.execute("SELECT MIN(ts_s) FROM stream_1s").fetchone()[0]
        if first is None:
            return {"rows": 0}
        stamps = [s for s in base.list_timestamps(exchange=EXCHANGE, limit=1_000_000, ascending=True)
                  if _ms(s) // 1000 >= first + 3600 and _ms(s) >= since_ms]
        rows_written = 0
        for ts in stamps:
            t = _ms(ts) // 1000
            fwd = base.load_forward_returns(ts=ts, exchange=EXCHANGE, horizon="1h")
            factor_rows, forward_rows = [], []
            for symbol, ret in fwd.items():
                live = conn.execute("SELECT buy_qty, sell_qty, ts_s FROM stream_1s WHERE symbol = ? AND ts_s >= ? "
                                    "AND ts_s < ?", (_pair(symbol), t - 3600, t)).fetchall()
                value = flow_factor(live)
                if value is None:
                    continue
                factor_rows.append((ts, EXCHANGE, symbol, "flow_1h", float(value), "flow"))
                forward_rows.append((ts, EXCHANGE, symbol, "1h", float(ret)))
            if factor_rows:
                out.upsert_many(factor_rows=factor_rows, forward_rows=forward_rows)
                rows_written += len(factor_rows)
    return {"rows": rows_written, "timestamps": len(stamps)}


def build_flow_panel_incremental(data_dir: str | Path, *, now: datetime | None = None) -> dict[str, Any]:
    data_dir = Path(data_dir)
    now = now or datetime.now(timezone.utc)
    state_path = _state_path(data_dir)
    state = _load_state(state_path)
    out_db = data_dir / PANEL_DIR / FLOW_1H_DB
    newest = FactorPanelStore(out_db).list_timestamps(exchange=EXCHANGE, limit=1) if out_db.is_file() else []
    last_full = state.get("last_full_at")
    due = last_full is None or now - datetime.fromisoformat(last_full) >= timedelta(days=FULL_REBUILD_DAYS)
    if due or not newest:
        report = {**build_flow_panel(data_dir), "mode": "full"}
        _write_state(state_path, {"last_full_at": now.isoformat(), "last_run_at": now.isoformat()})
        return report
    since_ms = _ms(newest[0]) - LOOKBACK_HOURS * 3_600_000
    report = {**_build_since(data_dir, since_ms), "mode": "incremental",
              "since": datetime.fromtimestamp(since_ms / 1000, timezone.utc).isoformat()}
    _write_state(state_path, {**state, "last_run_at": now.isoformat()})
    return report

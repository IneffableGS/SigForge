"""Pure stdlib bridge helpers shared by SigForge worker and Freqtrade strategy.

Freqtrade standalone copy: ``freqtrade/user_data/strategies/sigforge_bridge_lib.py``.
Keep both files identical (see ``tests/test_bridge_lib_sync.py``).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ENGINE_TARGET_FREQTRADE = "freqtrade"

__all__ = [
    "ENGINE_TARGET_FREQTRADE",
    "insert_fill_event",
    "map_intent_to_signals",
    "stoploss_from_intent",
]


def map_intent_to_signals(intent_type: str) -> dict[str, bool]:
    """Map bridge intent_type to Freqtrade trend column flags."""
    return {
        "enter_long": intent_type in {"open_long", "add"},
        "enter_short": intent_type == "open_short",
        "exit_long": intent_type in {"close", "reduce", "force_reduce", "reverse"},
        "exit_short": intent_type in {"close", "reduce", "force_reduce", "reverse"},
    }


def stoploss_from_intent(intent: dict, default: float = -0.10) -> float:
    sl = intent.get("stop_loss_pct")
    if sl is not None and float(sl) > 0:
        return -float(sl)
    meta = intent.get("metadata") or {}
    meta_sl = meta.get("stop_loss_pct")
    if meta_sl is not None and float(meta_sl) > 0:
        return -float(meta_sl)
    return default


def insert_fill_event(
    db_path: str | Path,
    *,
    signal_intent_id: int,
    trace_id: str,
    engine: str = ENGINE_TARGET_FREQTRADE,
    fill_price: float,
    amount: float,
    fee_usdt: float = 0.0,
    slippage_bps: float = 0.0,
    success: bool = True,
    raw: dict[str, Any] | None = None,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO fill_events (
                signal_intent_id, trace_id, engine,
                fill_price, amount, fee_usdt, slippage_bps,
                success, raw, filled_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal_intent_id,
                trace_id,
                engine,
                fill_price,
                amount,
                fee_usdt,
                slippage_bps,
                int(success),
                json.dumps(raw or {}, ensure_ascii=False),
                now,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()

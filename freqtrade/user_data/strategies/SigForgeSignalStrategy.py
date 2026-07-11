"""
SigForgeSignalStrategy — consumes SignalBridge intents for Freqtrade live execution.

Standalone: no sigforge imports required when Freqtrade runs in a separate venv.
Bridge path: config key ``sigforge_signal_bridge`` or env ``SIGFORGE_SIGNAL_BRIDGE``
(default ``data/sigforge_signals.db``).
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pandas import DataFrame

from freqtrade.strategy import IStrategy

from sigforge_bridge_lib import (
    ENGINE_TARGET_FREQTRADE as ENGINE_TARGET,
    insert_fill_event,
    map_intent_to_signals,
    stoploss_from_intent,
)

INTENT_PENDING = "pending"
INTENT_CONSUMED = "consumed"


def _normalize_pair(pair: str) -> str:
    return pair.replace("/", "").upper()


def _pair_base(pair: str) -> str:
    normalized = _normalize_pair(pair)
    if ":" in normalized:
        return normalized.split(":", 1)[0]
    return normalized


def _pair_matches(intent: dict, ft_pair: str) -> bool:
    target = _normalize_pair(ft_pair)
    target_base = _pair_base(ft_pair)
    for key in ("pair", "symbol"):
        val = intent.get(key, "")
        if _normalize_pair(val) == target or _pair_base(val) == target_base:
            return True
    return False


def _row_to_dict(row: sqlite3.Row) -> dict:
    out = dict(row)
    if out.get("metadata") is not None:
        out["metadata"] = json.loads(out["metadata"])
    return out


def bridge_list_pending(db_path: str, *, pair: str | None = None) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT * FROM signal_intents
            WHERE status = ? AND engine_target = ?
            ORDER BY id
            """,
            (INTENT_PENDING, ENGINE_TARGET),
        ).fetchall()
    finally:
        conn.close()
    intents = [_row_to_dict(row) for row in rows]
    if pair is not None:
        intents = [intent for intent in intents if _pair_matches(intent, pair)]
    return intents


def bridge_consume(db_path: str, intent_id: int) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(
            """
            UPDATE signal_intents
            SET status = ?, consumed_at = ?
            WHERE id = ? AND status = ?
            """,
            (INTENT_CONSUMED, now, intent_id, INTENT_PENDING),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def bridge_insert_fill(
    db_path: str,
    *,
    signal_intent_id: int,
    trace_id: str,
    fill_price: float,
    amount: float,
    fee_usdt: float = 0.0,
    slippage_bps: float = 0.0,
    success: bool = True,
    raw: dict | None = None,
) -> int:
    return insert_fill_event(
        db_path,
        signal_intent_id=signal_intent_id,
        trace_id=trace_id,
        engine=ENGINE_TARGET,
        fill_price=fill_price,
        amount=amount,
        fee_usdt=fee_usdt,
        slippage_bps=slippage_bps,
        success=success,
        raw=raw,
    )


class SigForgeSignalStrategy(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "1h"
    process_only_new_candles = False
    can_short = True

    minimal_roi = {"0": 100}
    stoploss = -0.10
    trailing_stop = False

    startup_candle_count = 1

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self._bridge_path = self._resolve_bridge_path(config)
        self._pair_stoploss: dict[str, float] = {}

    @staticmethod
    def _resolve_bridge_path(config: dict) -> str:
        return (
            config.get("sigforge_signal_bridge")
            or os.getenv("SIGFORGE_SIGNAL_BRIDGE")
            or "data/sigforge_signals.db"
        )

    def _write_heartbeat(self) -> None:
        try:
            bridge = Path(self._bridge_path)
            hb = bridge.parent / "freqtrade_heartbeat.json"
            hb.parent.mkdir(parents=True, exist_ok=True)
            hb.write_text(
                json.dumps(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "pid": os.getpid(),
                        "source": "SigForgeSignalStrategy",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    def bot_loop_start(self, current_time: datetime, **kwargs) -> None:
        _ = (current_time, kwargs)
        self._pair_stoploss.clear()
        self._write_heartbeat()

    def _consume_and_record(
        self,
        intent: dict,
        *,
        fill_price: float,
        amount: float,
        action: str,
    ) -> None:
        if not bridge_consume(self._bridge_path, int(intent["id"])):
            return
        bridge_insert_fill(
            self._bridge_path,
            signal_intent_id=int(intent["id"]),
            trace_id=intent["trace_id"],
            fill_price=fill_price,
            amount=amount,
            raw={
                "pair": intent.get("pair"),
                "intent_type": intent.get("intent_type"),
                "action": action,
                "source": "SigForgeSignalStrategy",
            },
        )

    def _pending_context(
        self,
        dataframe: DataFrame,
        pair: str,
    ) -> tuple[dict, dict[str, bool], Any, float, float] | None:
        if len(dataframe) == 0:
            return None
        intents = bridge_list_pending(self._bridge_path, pair=pair)
        if not intents:
            return None
        intent = intents[0]
        signals = map_intent_to_signals(intent["intent_type"])
        last_idx = dataframe.index[-1]
        close_price = float(dataframe.loc[last_idx, "close"])
        amount = float(intent.get("size_pct_equity") or 0.0)
        return intent, signals, last_idx, close_price, amount

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[:, "enter_long"] = 0
        dataframe.loc[:, "enter_short"] = 0
        pair = metadata["pair"]
        ctx = self._pending_context(dataframe, pair)
        if ctx is None:
            return dataframe

        intent, signals, last_idx, close_price, amount = ctx
        if signals["enter_long"]:
            dataframe.loc[last_idx, "enter_long"] = 1
            self._pair_stoploss[pair] = stoploss_from_intent(intent, default=self.stoploss)
            self._consume_and_record(
                intent,
                fill_price=close_price,
                amount=amount,
                action="enter_long",
            )
        elif signals["enter_short"]:
            dataframe.loc[last_idx, "enter_short"] = 1
            self._pair_stoploss[pair] = stoploss_from_intent(intent, default=self.stoploss)
            self._consume_and_record(
                intent,
                fill_price=close_price,
                amount=amount,
                action="enter_short",
            )
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[:, "exit_long"] = 0
        dataframe.loc[:, "exit_short"] = 0
        pair = metadata["pair"]
        ctx = self._pending_context(dataframe, pair)
        if ctx is None:
            return dataframe

        intent, signals, last_idx, close_price, amount = ctx
        if not (signals["exit_long"] or signals["exit_short"]):
            return dataframe

        dataframe.loc[last_idx, "exit_long"] = 1
        dataframe.loc[last_idx, "exit_short"] = 1
        self._consume_and_record(
            intent,
            fill_price=close_price,
            amount=amount,
            action="exit",
        )
        return dataframe

    def custom_stoploss(
        self,
        pair: str,
        trade: Any,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        **kwargs,
    ) -> float:
        _ = (trade, current_time, current_rate, current_profit, kwargs)
        return self._pair_stoploss.get(pair, self.stoploss)

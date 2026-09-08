"""Experiment 0 candle-level evidence ledger (append-only JSONL).

Observation-plane only. Never imports execution/OMS/R7/Certification.
The ledger is the single source of truth for "has this candle been
processed"; no separate cursor file is used. A truncated or corrupt
final line is a fail-closed condition: evidence is never silently
deleted, repaired, or rewritten, and the operator must intervene.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

KIND = "experiment0_candle_evidence"
RESULT_HOLD = "HOLD"
RESULT_NO_DECISION = "NO_DECISION"
RESULT_LONG = "LONG"
RESULT_SHORT = "SHORT"
RESULT_FAIL = "FAIL"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"
APPROVAL_NOT_APPLICABLE = "NOT_APPLICABLE"
APPROVAL_STOPPED = "STOPPED"


def candle_id(symbol: str, timeframe: str, close_time_ms: int) -> str:
    return f"{symbol}|{timeframe}|{close_time_ms}"


class DuplicateCandleError(RuntimeError):
    """The candle already has an evidence record."""


class LedgerCorruptionError(RuntimeError):
    """Ledger cannot be trusted (missing/unreadable/truncated/corrupt)."""


class LedgerWriteError(RuntimeError):
    """Evidence could not be appended to the ledger."""


class CandleEvidenceLedger:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def _entries(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        try:
            out: list[dict[str, Any]] = []
            with self._path.open("r", encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        out.append(json.loads(line))
                    except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
                        raise LedgerCorruptionError(
                            f"ledger corrupt at {self._path}:{line_number}: "
                            f"{exc}; Human intervention required — evidence was "
                            "not deleted or repaired"
                        ) from exc
            return out
        except OSError as exc:
            raise LedgerCorruptionError(
                f"ledger unreadable: {self._path}: {exc}; "
                "Human intervention required"
            ) from exc

    def is_processed(self, candle: str) -> bool:
        return any(entry.get("candle_id") == candle for entry in self._entries())

    def evidence_for(self, candle: str) -> dict[str, Any] | None:
        for entry in self._entries():
            if entry.get("candle_id") == candle:
                return entry
        return None

    def latest_processed_close_ms(self) -> int | None:
        """Diagnostic/audit helper only — never a cursor or selection input."""
        closes = [
            int(entry["close_time_ms"])
            for entry in self._entries()
            if entry.get("close_time_ms") is not None
        ]
        return max(closes) if closes else None

    def append(self, record: dict[str, Any]) -> None:
        candle = record["candle_id"]
        if self.is_processed(candle):
            raise DuplicateCandleError(f"candle already processed: {candle}")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise LedgerWriteError(
                f"ledger append failed: {self._path}: {exc}"
            ) from exc

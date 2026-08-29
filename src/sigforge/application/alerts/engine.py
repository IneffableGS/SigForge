from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.core.config.settings import AlertSettings

_OPEN_ACTIONS = frozenset({"open_long", "open_short"})

# Operational monitoring/alerting contract: categories that must be wired for
# production runtime truth (heartbeat, reconciliation, flat, venue, safety,
# kill-state). Validation is additive; it does not change alert semantics.
REQUIRED_OPERATIONAL_ALERT_CATEGORIES = (
    "heartbeat",
    "reconciliation",
    "flat",
    "venue",
    "safety",
    "kill",
)


def validate_alert_contract(config: dict[str, Any]) -> list[str]:
    """Return the required alert categories missing from ``config``."""
    return [c for c in REQUIRED_OPERATIONAL_ALERT_CATEGORIES if not config.get(c)]


@dataclass(frozen=True)
class AlertCandidate:
    symbol: str
    timeframe: str
    action: str
    bias: str
    confidence: float
    risk_approved: bool
    trace_id: str


class AlertStateStore:
    def __init__(self, path: Path, *, history_path: Path | None = None) -> None:
        self._path = path
        self._history_path = history_path or path.parent / "alert_history.json"

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text(encoding="utf-8"))

    def _save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _key(symbol: str, timeframe: str) -> str:
        return f"{symbol}|{timeframe}"

    def get(self, symbol: str, timeframe: str) -> dict[str, Any]:
        return self._load().get(self._key(symbol, timeframe), {})

    def save(
        self,
        symbol: str,
        timeframe: str,
        *,
        action: str,
        bias: str,
        pushed_at: datetime | None,
    ) -> None:
        data = self._load()
        key = self._key(symbol, timeframe)
        row = data.get(key, {})
        row.update({"action": action, "bias": bias})
        if pushed_at is not None:
            row["pushed_at"] = pushed_at.isoformat()
        data[key] = row
        self._save(data)

    def _load_history(self) -> list[dict[str, Any]]:
        if not self._history_path.exists():
            return []
        return json.loads(self._history_path.read_text(encoding="utf-8"))

    def _save_history(self, rows: list[dict[str, Any]]) -> None:
        self._history_path.parent.mkdir(parents=True, exist_ok=True)
        self._history_path.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def append_history(
        self,
        *,
        symbol: str,
        timeframe: str,
        action: str,
        bias: str,
        trace_id: str,
        pushed_at: datetime,
    ) -> None:
        rows = self._load_history()
        rows.append(
            {
                "symbol": symbol,
                "timeframe": timeframe,
                "action": action,
                "bias": bias,
                "trace_id": trace_id,
                "pushed_at": pushed_at.isoformat(),
            }
        )
        self._save_history(rows[-200:])

    def list_history(self, *, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._load_history()
        return list(reversed(rows[-limit:]))


class AlertEngine:
    def __init__(self, settings: AlertSettings, store: AlertStateStore) -> None:
        self._settings = settings
        self._store = store

    def should_push(self, candidate: AlertCandidate, *, force: bool = False) -> bool:
        if force:
            return True
        if not self._settings.enabled:
            return False
        if candidate.action not in _OPEN_ACTIONS:
            return False
        if not candidate.risk_approved:
            return False
        if candidate.confidence < self._settings.min_confidence:
            return False

        prev = self._store.get(candidate.symbol, candidate.timeframe)
        prev_action = prev.get("action", "hold")
        if prev_action in _OPEN_ACTIONS and prev_action == candidate.action:
            return False

        pushed_raw = prev.get("pushed_at")
        if pushed_raw:
            pushed_at = datetime.fromisoformat(pushed_raw)
            if pushed_at.tzinfo is None:
                pushed_at = pushed_at.replace(tzinfo=timezone.utc)
            cooldown = timedelta(minutes=self._settings.cooldown_minutes)
            if datetime.now(timezone.utc) - pushed_at < cooldown:
                return False
        return True

    def record_push(self, candidate: AlertCandidate) -> None:
        now = datetime.now(timezone.utc)
        self._store.save(
            candidate.symbol,
            candidate.timeframe,
            action=candidate.action,
            bias=candidate.bias,
            pushed_at=now,
        )
        self._store.append_history(
            symbol=candidate.symbol,
            timeframe=candidate.timeframe,
            action=candidate.action,
            bias=candidate.bias,
            trace_id=candidate.trace_id,
            pushed_at=now,
        )

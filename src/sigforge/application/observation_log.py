from __future__ import annotations

"""Phase 6 Observation Window 鈥?Truth/Risk incident log.

Events are appended to a JSONL file (one JSON object per line).
Each event has type 'open' or 'resolve'; the log is append-only.
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

EventType = Literal["open", "resolve"]
Category = Literal["truth", "risk", "ops", "other"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class ObsEvent:
    event_id: str
    event_type: EventType
    category: Category
    description: str
    timestamp: str
    # only for 'resolve'
    explanation: str = ""
    resolves_id: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ObsEvent":
        return cls(
            event_id=str(d["event_id"]),
            event_type=d["event_type"],
            category=d.get("category", "other"),
            description=str(d.get("description", "")),
            timestamp=str(d.get("timestamp", "")),
            explanation=str(d.get("explanation", "")),
            resolves_id=str(d.get("resolves_id", "")),
        )


class ObservationLog:
    """Append-only JSONL observation window log for Phase 6."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def open_event(
        self,
        category: Category,
        description: str,
        *,
        event_id: str | None = None,
    ) -> ObsEvent:
        evt = ObsEvent(
            event_id=event_id or str(uuid4())[:8],
            event_type="open",
            category=category,
            description=description,
            timestamp=_now_iso(),
        )
        self._append(evt)
        return evt

    def resolve_event(
        self,
        resolves_id: str,
        explanation: str,
        *,
        event_id: str | None = None,
    ) -> ObsEvent:
        evt = ObsEvent(
            event_id=event_id or str(uuid4())[:8],
            event_type="resolve",
            category="other",
            description=f"resolved: {resolves_id}",
            timestamp=_now_iso(),
            explanation=explanation,
            resolves_id=resolves_id,
        )
        self._append(evt)
        return evt

    def _append(self, evt: ObsEvent) -> None:
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(evt.to_dict(), ensure_ascii=False) + "\n")

    def load(self) -> list[ObsEvent]:
        if not self._path.exists():
            return []
        events: list[ObsEvent] = []
        with self._path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        events.append(ObsEvent.from_dict(json.loads(line)))
                    except Exception:
                        continue
        return events

    def open_incidents(self) -> list[ObsEvent]:
        """Return open events that have no corresponding resolve."""
        events = self.load()
        resolved_ids = {e.resolves_id for e in events if e.event_type == "resolve" and e.resolves_id}
        return [e for e in events if e.event_type == "open" and e.event_id not in resolved_ids]

    def summary(self) -> dict:
        events = self.load()
        open_evts = self.open_incidents()
        return {
            "total": len(events),
            "open": len(open_evts),
            "resolved": len([e for e in events if e.event_type == "resolve"]),
            "observation_window_clear": len(open_evts) == 0,
        }

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class Alert:
    alert_type: str
    severity: str  # SEV1 | SEV2 | SEV3
    message: str
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "alert_type": self.alert_type,
            "severity": self.severity,
            "message": self.message,
            **self.payload,
        }


@runtime_checkable
class Notifier(Protocol):
    def notify(self, alert: Alert) -> bool: ...


class NullNotifier:
    """Default sink: does nothing, always reports success."""

    def notify(self, alert: Alert) -> bool:  # noqa: ARG002
        return True


class FileNotifier:
    """Appends alerts as JSONL. Failures are swallowed and reported as False."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def notify(self, alert: Alert) -> bool:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with io.open(self._path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(alert.to_dict(), ensure_ascii=False) + "\n")
            return True
        except OSError:
            return False

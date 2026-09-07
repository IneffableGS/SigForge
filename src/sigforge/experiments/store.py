"""Append-only admission/definition store for Experiment instances.

File-backed JSONL (advisory proposal store pattern). Never updated in place;
state is rebuilt from the append-only log. This is NOT a certification or
candidate store.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.experiments.contracts import ExperimentalStrategyDefinition

ALLOWED_EXPERIMENT_SYMBOLS = frozenset({"SOLUSDT"})


class ExperimentalStore:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, entry: dict[str, Any]) -> None:
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _entries(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        out = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out

    def add_definition(self, definition: ExperimentalStrategyDefinition) -> None:
        if definition.symbol not in ALLOWED_EXPERIMENT_SYMBOLS:
            raise ValueError(
                f"experiment symbol must be one of "
                f"{sorted(ALLOWED_EXPERIMENT_SYMBOLS)}, "
                f"got {definition.symbol!r}"
            )
        existing = [
            e
            for e in self._entries()
            if e.get("kind") == "definition"
            and e.get("experiment_id") == definition.experiment_id
        ]
        if existing:
            raise FileExistsError(
                f"definition already exists for {definition.experiment_id}"
            )
        self._append(
            {
                "kind": "definition",
                "experiment_id": definition.experiment_id,
                "strategy_id": definition.strategy_id,
                "strategy_version": definition.strategy_version,
                "definition": {
                    k: (str(v) if hasattr(v, "to_eng_string") else v)
                    for k, v in definition.__dict__.items()
                },
                "definition_fingerprint": definition.fingerprint(),
                "created_at_utc": self._now(),
            }
        )

    def approve(
        self,
        definition: ExperimentalStrategyDefinition,
        *,
        approver: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        entry = {
            "kind": "admission",
            "experiment_id": definition.experiment_id,
            "strategy_id": definition.strategy_id,
            "strategy_fingerprint": definition.fingerprint(),
            "definition_fingerprint": definition.fingerprint(),
            "status": "APPROVED",
            "approver": approver,
            "approved_at_utc": (now or datetime.now(timezone.utc)).isoformat(),
        }
        self._append(entry)
        return entry

    def admission_for(self, experiment_id: str) -> dict[str, Any] | None:
        rows = [
            e
            for e in self._entries()
            if e.get("kind") == "admission"
            and e.get("experiment_id") == experiment_id
        ]
        return rows[-1] if rows else None

    def consume_signal(self, experiment_id: str, signal_identity: str) -> None:
        self._append(
            {
                "kind": "signal_consumed",
                "experiment_id": experiment_id,
                "signal_identity": signal_identity,
                "consumed_at_utc": self._now(),
            }
        )

    def is_signal_consumed(self, experiment_id: str, signal_identity: str) -> bool:
        return any(
            e.get("kind") == "signal_consumed"
            and e.get("experiment_id") == experiment_id
            and e.get("signal_identity") == signal_identity
            for e in self._entries()
        )

    def set_status(self, experiment_id: str, status: str) -> None:
        self._append(
            {
                "kind": "status",
                "experiment_id": experiment_id,
                "status": status,
                "recorded_at_utc": self._now(),
            }
        )

    def current_status(self, experiment_id: str) -> str | None:
        rows = [
            e
            for e in self._entries()
            if e.get("kind") == "status"
            and e.get("experiment_id") == experiment_id
        ]
        return rows[-1].get("status") if rows else None

    def state_for(self, experiment_id: str) -> dict[str, Any]:
        definitions = [
            e
            for e in self._entries()
            if e.get("kind") == "definition"
            and e.get("experiment_id") == experiment_id
        ]
        signals = [
            e.get("signal_identity")
            for e in self._entries()
            if e.get("kind") == "signal_consumed"
            and e.get("experiment_id") == experiment_id
        ]
        return {
            "definition": definitions[-1] if definitions else None,
            "admission": self.admission_for(experiment_id),
            "signals": signals,
            "status": self.current_status(experiment_id),
        }

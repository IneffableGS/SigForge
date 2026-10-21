"""File-backed copilot sessions (P3): one JSON file per session, atomic writes."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

_SESSION_ID_RE = re.compile(r"^[0-9a-f]{32}$")
INTERRUPTED_BY_RESTART = "INTERRUPTED_BY_RESTART"


class Turn(BaseModel):
    role: Literal["user", "assistant", "tool", "note"]
    content: str
    tool: str | None = None
    args: dict | None = None
    status: str | None = None
    at: datetime


class PendingConfirmation(BaseModel):
    confirmation_id: str
    tool: str
    args: dict
    description: str
    expires_at: datetime


class CopilotSession(BaseModel):
    session_id: str
    created_at: datetime
    skill: str | None
    status: Literal["running", "awaiting_confirmation", "completed", "failed"]
    turns: list[Turn]
    pending: PendingConfirmation | None = None
    failure: str | None = None


class SessionStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, session_id: str) -> Path:
        return self.root / f"{session_id}.json"

    def save(self, s: CopilotSession) -> None:
        if not _SESSION_ID_RE.fullmatch(s.session_id):
            raise ValueError(f"invalid session id: {s.session_id!r}")
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(s.session_id)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(s.model_dump_json(), encoding="utf-8")
        os.replace(tmp, path)

    def load(self, session_id: str) -> CopilotSession | None:
        if not isinstance(session_id, str) or not _SESSION_ID_RE.fullmatch(session_id):
            return None
        try:
            return CopilotSession.model_validate_json(self._path(session_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _all(self) -> list[CopilotSession]:
        if not self.root.is_dir():
            return []
        found: list[CopilotSession] = []
        for path in self.root.glob("*.json"):
            if _SESSION_ID_RE.fullmatch(path.stem):
                session = self.load(path.stem)
                if session is not None:
                    found.append(session)
        return found

    def list_recent(self, limit: int = 20) -> list[CopilotSession]:
        found = self._all()
        found.sort(key=lambda x: x.created_at, reverse=True)
        return found[:limit]

    def recover_interrupted(self, now: datetime) -> int:
        """Fail sessions left ``running`` by a previous process; return how many.

        Call once at startup. A ``running`` session has no live loop after a
        restart, so it can never finish; ``awaiting_confirmation`` sessions are
        left alone (they resume through ``confirm``).
        """
        recovered = 0
        for session in self._all():
            if session.status != "running":
                continue
            session.status = "failed"
            session.failure = INTERRUPTED_BY_RESTART
            session.pending = None
            session.turns.append(Turn(role="note", content=INTERRUPTED_BY_RESTART, at=now))
            self.save(session)
            recovered += 1
        return recovered

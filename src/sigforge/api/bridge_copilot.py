"""Research copilot bridge (P3): HTTP access to the confirmation-gated copilot.

Routes (all need the API key, GET included -- ``/api/copilot`` is a sensitive
read prefix in ``api/auth.py``):

* ``GET  /api/copilot/skills`` -- ``{"skills": [{name, description}]}``; lists
  skill files only, so it works without an LLM.
* ``POST /api/copilot/sessions`` -- start a session (``message`` 1..4000 chars,
  optional ``skill``); ``422 UNKNOWN_SKILL`` for a skill that does not exist.
* ``GET  /api/copilot/sessions/{session_id}`` -- the persisted session, or
  ``404 SESSION_NOT_FOUND``.
* ``POST /api/copilot/sessions/{session_id}/confirm`` -- approve or reject the
  pending draft-write tool call; ``operator`` (1..64 chars) is required either
  way. ``404 SESSION_NOT_FOUND`` / ``409 CONFIRMATION_MISMATCH`` (stale,
  duplicate or replayed confirmation id).

No LLM configured -> ``503 {"detail": "LLM_NOT_CONFIGURED"}``; there is never a
canned answer. No ``data_dir`` on the runtime -> ``501``.

The copilot only reads research data and writes PENDING drafts; it never
authorizes, promotes or trades, and draft approval stays human-only
(``sf alpha``).

Process model:

* Confirmation claims are single-process: the engine claims a confirmation by
  rewriting the session file, with no cross-process lock. Run exactly one
  ``serve`` process against a data dir.
* The engine is built on first use and cached on ``app.state`` per data dir, so
  the per-tool circuit breaker spans requests but resets on process restart
  (as does the chat client: a changed LLM config needs a restart).
* On startup (this router's lifespan, merged into the app's by
  ``include_router``) sessions left ``running`` by a previous process are
  marked ``failed`` / ``INTERRUPTED_BY_RESTART``; sessions awaiting
  confirmation are kept.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints
from starlette.responses import Response

from sigforge.application.copilot.engine import ConfirmationMismatch, CopilotEngine, SessionNotFound
from sigforge.application.copilot.session import SessionStore
from sigforge.application.copilot.skills import load_skills, skill_text
from sigforge.application.copilot.tools import CopilotContext, build_tool_registry

logger = logging.getLogger(__name__)

LLM_NOT_CONFIGURED = "LLM_NOT_CONFIGURED"
SESSION_NOT_FOUND = "SESSION_NOT_FOUND"
CONFIRMATION_MISMATCH = "CONFIRMATION_MISMATCH"
UNKNOWN_SKILL = "UNKNOWN_SKILL"
_ENGINE_STATE_ATTR = "copilot_engine"


class LLMNotConfigured(RuntimeError):
    """No chat client is configured; the copilot cannot answer."""


class _CopilotRoute(APIRoute):
    """Maps copilot errors (raised by the endpoint or its dependencies) to HTTP."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def guarded(request: Request) -> Response:
            try:
                return await handler(request)
            except LLMNotConfigured:
                raise HTTPException(status_code=503, detail=LLM_NOT_CONFIGURED) from None
            except SessionNotFound:
                raise HTTPException(status_code=404, detail=SESSION_NOT_FOUND) from None
            except ConfirmationMismatch:
                raise HTTPException(status_code=409, detail=CONFIRMATION_MISMATCH) from None

        return guarded


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _data_dir(app: Any) -> Path | None:
    sf = getattr(app.state, "sf", None)
    data_dir = getattr(sf, "data_dir", None)
    return Path(data_dir) if data_dir is not None else None


def _sessions_root(data_dir: Path) -> Path:
    return data_dir / "copilot" / "sessions"


def _require_data_dir(request: Request) -> Path:
    data_dir = _data_dir(request.app)
    if data_dir is None:
        raise HTTPException(status_code=501, detail="COPILOT_DATA_DIR_MISSING: server runtime has no data_dir")
    return data_dir


def get_session_store(request: Request) -> SessionStore:
    return SessionStore(_sessions_root(_require_data_dir(request)))


def get_engine(request: Request) -> CopilotEngine:
    """Engine factory (a dependency, so tests can override it)."""
    data_dir = _require_data_dir(request)
    cached = getattr(request.app.state, _ENGINE_STATE_ATTR, None)
    if cached is not None and cached[0] == data_dir:
        return cached[1]

    from sigforge.intelligence import llm_client

    chat = llm_client.create_chat_client()
    if chat is None:
        raise LLMNotConfigured()
    engine = CopilotEngine(
        tools=build_tool_registry(),
        store=SessionStore(_sessions_root(data_dir)),
        # The engine's client lives on the server loop; draft batches build
        # (and close) their own client inside their worker-thread loop.
        ctx=CopilotContext(data_dir=data_dir, llm_client_factory=llm_client.create_chat_client),
        chat=chat,
        clock=lambda: _utc_now(),
        skills=skill_text,
    )
    setattr(request.app.state, _ENGINE_STATE_ATTR, (data_dir, engine))
    return engine


@asynccontextmanager
async def _lifespan(app: Any) -> AsyncIterator[None]:
    data_dir = _data_dir(app)
    if data_dir is not None:
        try:
            recovered = SessionStore(_sessions_root(data_dir)).recover_interrupted(_utc_now())
        except Exception:  # noqa: BLE001 - a recovery failure must not stop the API
            logger.exception("copilot: startup recovery of interrupted sessions failed")
        else:
            if recovered:
                logger.warning("copilot: marked %s interrupted session(s) as failed", recovered)
    yield


router = APIRouter(
    prefix="/api/copilot",
    tags=["frontend-bridge-copilot"],
    route_class=_CopilotRoute,
    lifespan=_lifespan,
)

_Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
_Operator = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
_ConfirmationId = Annotated[str, StringConstraints(min_length=1, max_length=64)]


class StartSessionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: _Message
    skill: str | None = None


class ConfirmBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: _ConfirmationId
    approve: StrictBool
    operator: _Operator


@router.get("/skills")
async def copilot_skills() -> dict[str, Any]:
    skills = load_skills()
    return {
        "skills": [
            {"name": name, "description": skills[name].description} for name in sorted(skills)
        ]
    }


@router.post("/sessions")
async def copilot_start_session(
    body: StartSessionBody, engine: CopilotEngine = Depends(get_engine)
) -> dict[str, Any]:
    if body.skill is not None and body.skill not in load_skills():
        raise HTTPException(status_code=422, detail=UNKNOWN_SKILL)
    session = await engine.start(body.message, skill=body.skill)
    return session.model_dump(mode="json")


@router.get("/sessions/{session_id}")
async def copilot_get_session(
    session_id: str, store: SessionStore = Depends(get_session_store)
) -> dict[str, Any]:
    session = store.load(session_id)
    if session is None:
        raise SessionNotFound(session_id)
    return session.model_dump(mode="json")


@router.post("/sessions/{session_id}/confirm")
async def copilot_confirm(
    session_id: str, body: ConfirmBody, engine: CopilotEngine = Depends(get_engine)
) -> dict[str, Any]:
    session = await engine.confirm(
        session_id, body.confirmation_id, approve=body.approve, operator=body.operator
    )
    return session.model_dump(mode="json")

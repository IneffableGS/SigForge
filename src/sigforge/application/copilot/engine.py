"""Copilot engine (P3): a confirmation-gated JSON tool loop over a plain chat client.

* ``READONLY`` tools run directly.
* ``DRAFT_WRITE`` tools pause the session (``awaiting_confirmation``) until a
  human confirms within ``CONFIRMATION_TTL_SECONDS``; expiry or rejection means
  the tool is NOT executed. An approval runs exactly the pending args.
* A tool call with a sensitive-looking arg name (``mask_args`` would change
  it) is refused as ``domain_error``: it is neither run nor paused.
* A contract failure gets one corrective re-ask; a second consecutive one fails
  the session. A per-tool circuit breaker stops tools that keep failing.
* Every turn is persisted, so a session survives an engine restart. An
  unexpected error or cancellation mid-loop marks the session ``failed``
  (``INTERRUPTED: <ExcType>``) instead of leaving it ``running``.

The chat client is duck-typed (anything with
``async chat(*, system, user, max_tokens, temperature) -> str``); the engine
never imports a concrete LLM client. Tools run in a worker thread because the
draft path drives its own event loop (``run_draft_batch`` uses ``asyncio.run``).
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from sigforge.application.copilot.harness import (
    ContractFail,
    FailureTracker,
    FinalAnswer,
    describe_confirmation,
    mask_args,
    parse_action,
)
from sigforge.application.copilot.prompt import build_prompt
from sigforge.application.copilot.session import (
    CopilotSession,
    PendingConfirmation,
    SessionStore,
    Turn,
)
from sigforge.application.copilot.tools import CopilotContext, CopilotTool, RiskTier, ToolResult

logger = logging.getLogger(__name__)

CONFIRMATION_TTL_SECONDS = 300
MAX_STEPS = 12
_MAX_TOKENS = 1200
_TEMPERATURE = 0.2
_SENSITIVE_ARGS_MESSAGE = "sensitive argument names are not accepted"


class SessionNotFound(LookupError):
    """No persisted session with this id."""


class ConfirmationMismatch(Exception):
    """Stale / duplicate confirmation id, or the session is not awaiting one."""


def _result_json(result: ToolResult, **extra: str) -> str:
    payload = {"status": result.status, "data": result.data, "message": result.message, **extra}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)


class CopilotEngine:
    def __init__(
        self,
        *,
        tools: dict[str, CopilotTool],
        store: SessionStore,
        ctx: CopilotContext,
        chat: object,
        clock: Callable[[], datetime],
        skills: Callable[[str], str | None] = lambda _: None,
        max_steps: int = MAX_STEPS,
    ) -> None:
        self._tools = dict(tools)
        self._store = store
        # Tools see the engine's clock, so draft batches are stamped deterministically.
        self._ctx = dataclasses.replace(ctx, clock=clock)
        self._chat = chat
        self._clock = clock
        self._skills = skills
        self._max_steps = max_steps
        self._breaker = FailureTracker()

    # ------------------------------------------------------------------ API

    async def start(self, message: str, skill: str | None = None) -> CopilotSession:
        now = self._clock()
        session = CopilotSession(
            session_id=uuid4().hex,
            created_at=now,
            skill=skill,
            status="running",
            turns=[Turn(role="user", content=message, at=now)],
        )
        self._store.save(session)
        return await self._guard(session, self._run(session))

    async def confirm(
        self, session_id: str, confirmation_id: str, *, approve: bool, operator: str
    ) -> CopilotSession:
        session = self._store.load(session_id)
        if session is None:
            raise SessionNotFound(session_id)
        pending = session.pending
        if (
            session.status != "awaiting_confirmation"
            or pending is None
            or pending.confirmation_id != confirmation_id
        ):
            raise ConfirmationMismatch(confirmation_id)
        if approve and (not isinstance(operator, str) or not operator.strip()):
            raise ValueError("operator is required to approve a tool call")

        # Claim the confirmation before running anything, so a duplicate
        # confirm with the same id is rejected instead of running twice.
        session.pending = None
        session.status = "running"
        self._store.save(session)
        return await self._guard(session, self._resume(session, pending, approve=approve, operator=operator))

    async def _resume(
        self, session: CopilotSession, pending: PendingConfirmation, *, approve: bool, operator: str
    ) -> CopilotSession:
        if self._clock() > pending.expires_at:
            self._append_tool(session, pending.tool, pending.args, "blocked", "确认已过期，工具未执行")
        elif not approve:
            self._append_tool(
                session, pending.tool, pending.args, "blocked", f"用户拒绝（operator={operator}），工具未执行"
            )
        else:
            tool = self._tools.get(pending.tool)
            if tool is None:
                result = ToolResult("domain_error", {}, "unknown tool")
            elif self._breaker.tripped(tool.name):
                result = ToolResult("infra_error", {}, "circuit open")
            else:
                result = await self._execute(tool, pending.args)
            self._append_tool(
                session, pending.tool, pending.args, result.status, _result_json(result, operator=operator)
            )
        return await self._run(session)

    # ------------------------------------------------------------------ loop

    async def _guard(
        self, session: CopilotSession, work: Coroutine[Any, Any, CopilotSession]
    ) -> CopilotSession:
        """Never leave a session ``running``: an unexpected error fails it.

        ``Exception`` -> the failed session is returned. Anything else
        (``asyncio.CancelledError`` from a dropped request, ``KeyboardInterrupt``)
        is re-raised after the failed state is saved.
        """
        try:
            return await work
        except Exception as exc:  # noqa: BLE001 - fail the session, never leave it running
            # Traceback goes to the server log only; the session keeps just the type.
            logger.exception("copilot session %s failed unexpectedly", session.session_id)
            return self._finish(session, "failed", f"INTERRUPTED: {type(exc).__name__}")
        except BaseException as exc:
            logger.warning("copilot session %s interrupted", session.session_id, exc_info=True)
            self._finish(session, "failed", f"INTERRUPTED: {type(exc).__name__}")
            raise

    async def _run(self, session: CopilotSession) -> CopilotSession:
        skill_text = self._skills(session.skill) if session.skill else None
        contract_failed = False
        while True:
            # Each model call (corrective re-asks included) leaves one assistant
            # turn, so the persisted transcript is the step counter.
            if sum(1 for t in session.turns if t.role == "assistant") >= self._max_steps:
                return self._finish(session, "failed", "MAX_STEPS")

            system, user = build_prompt(self._tools, skill_text, session.turns)
            try:
                raw = await self._chat.chat(
                    system=system, user=user, max_tokens=_MAX_TOKENS, temperature=_TEMPERATURE
                )
            except Exception as exc:  # noqa: BLE001 - provider failures end the session, fail-closed
                # Only the exception type is persisted: provider messages may echo request details.
                # The full error goes to the server log, never into the session.
                logger.warning("copilot LLM call failed (session %s)", session.session_id, exc_info=True)
                return self._finish(session, "failed", f"LLM_ERROR: {type(exc).__name__}")
            if not isinstance(raw, str):
                raw = "" if raw is None else str(raw)

            action = parse_action(raw)
            assistant = Turn(role="assistant", content=raw, at=self._clock())
            session.turns.append(assistant)
            if isinstance(action, FinalAnswer):
                assistant.status = "final"
                return self._finish(session, "completed", None)
            self._store.save(session)

            if isinstance(action, ContractFail):
                if contract_failed:
                    return self._finish(session, "failed", f"CONTRACT_FAIL: {action.reason}")
                contract_failed = True
                session.turns.append(Turn(
                    role="note",
                    content=(
                        f"CONTRACT_FAIL: {action.reason}. Reply with exactly one JSON object: "
                        '{"action":"tool","tool":...,"args":{...}} or {"action":"final","answer":...}.'
                    ),
                    at=self._clock(),
                ))
                self._store.save(session)
                continue
            contract_failed = False

            args = action.args
            tool = self._tools.get(action.tool)
            if tool is None:
                self._append_tool_result(session, action.tool, args, ToolResult("domain_error", {}, "unknown tool"))
                continue
            if self._breaker.tripped(tool.name):
                self._append_tool_result(session, tool.name, args, ToolResult("infra_error", {}, "circuit open"))
                continue
            if mask_args(args) != args:
                # Refuse rather than run/pause with masked values: a tool must
                # only ever run with exactly the args a human could see.
                self._append_tool_result(
                    session, tool.name, args, ToolResult("domain_error", {}, _SENSITIVE_ARGS_MESSAGE)
                )
                continue
            if tool.risk is RiskTier.READONLY:
                result = await self._execute(tool, args)
                self._append_tool_result(session, tool.name, args, result)
                continue

            # DRAFT_WRITE (and any future non-readonly tier): pause for a human.
            # Sensitive arg names were refused above, so the pending args are
            # exactly what the human sees and exactly what an approval runs.
            session.pending = PendingConfirmation(
                confirmation_id=uuid4().hex,
                tool=tool.name,
                args=args,
                description=describe_confirmation(tool, args),
                expires_at=self._clock() + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
            )
            session.status = "awaiting_confirmation"
            self._store.save(session)
            return session

    # --------------------------------------------------------------- helpers

    async def _execute(self, tool: CopilotTool, args: dict) -> ToolResult:
        try:
            result = await asyncio.to_thread(tool.run, self._ctx, dict(args))
        except Exception as exc:  # noqa: BLE001 - registry tools never raise; guard foreign ones
            logger.exception("copilot tool %s raised", tool.name)
            result = ToolResult("infra_error", {}, f"{type(exc).__name__}: {exc}")
        self._breaker.record(tool.name, result.status)
        return result

    def _append_tool_result(self, session: CopilotSession, tool: str, args: dict, result: ToolResult) -> None:
        self._append_tool(session, tool, args, result.status, _result_json(result))

    def _append_tool(self, session: CopilotSession, tool: str, args: dict, status: str, content: str) -> None:
        session.turns.append(Turn(
            role="tool", content=content, tool=tool, args=mask_args(args), status=status, at=self._clock()
        ))
        self._store.save(session)

    def _finish(self, session: CopilotSession, status: str, failure: str | None) -> CopilotSession:
        session.status = status
        session.failure = failure
        session.pending = None
        self._store.save(session)
        return session

"""Copilot engine: confirmation-gated tool loop (P3 Task 4).

Fake chat client + mutable fake clock + tmp data dirs; never a real LLM,
network or wall-clock read.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application.copilot.engine import (
    CONFIRMATION_TTL_SECONDS,
    MAX_STEPS,
    ConfirmationMismatch,
    CopilotEngine,
    SessionNotFound,
)
from sigforge.application.copilot.harness import parse_action
from sigforge.application.copilot.prompt import build_prompt
from sigforge.application.copilot.session import SessionStore, Turn
from sigforge.application.copilot.tools import (
    CopilotContext,
    CopilotTool,
    RiskTier,
    ToolResult,
    build_tool_registry,
)
from sigforge.layer7_evolution.alpha.draft import DraftStore, ReviewState

_DRAFT_ARGS = {"symbols": ["BTC/USDT"], "budget": 2, "seed": 1}


class FakeChat:
    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str]] = []
        self.params: list[tuple[int, float | None]] = []

    async def chat(self, *, system: str, user: str, max_tokens: int, temperature: float | None) -> str:
        self.calls.append((system, user))
        self.params.append((max_tokens, temperature))
        return self.responses.pop(0)


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def _tool(name: str, args: dict | None = None) -> str:
    return json.dumps({"action": "tool", "tool": name, "args": args or {}})


def _final(answer: str) -> str:
    return json.dumps({"action": "final", "answer": answer})


def _engine(
    data_dir: Path,
    chat: FakeChat,
    clock: FakeClock,
    *,
    tools: dict[str, CopilotTool] | None = None,
    max_steps: int = MAX_STEPS,
) -> CopilotEngine:
    return CopilotEngine(
        tools=tools if tools is not None else build_tool_registry(),
        store=SessionStore(data_dir / "copilot" / "sessions"),
        ctx=CopilotContext(data_dir=data_dir),
        chat=chat,
        clock=clock,
        max_steps=max_steps,
    )


def _drafts(data_dir: Path) -> list:
    return DraftStore(data_dir / "alpha_drafts.json").all()


def _tool_turns(session) -> list:
    return [t for t in session.turns if t.role == "tool"]


async def test_final_answer_completes(tmp_path):
    chat = FakeChat([_final("hello")])
    engine = _engine(tmp_path, chat, FakeClock())
    session = await engine.start("hi")
    assert session.status == "completed"
    assert session.failure is None
    assert [t.role for t in session.turns] == ["user", "assistant"]
    assert session.turns[0].content == "hi"
    assert chat.params == [(1200, 0.2)]
    stored = SessionStore(tmp_path / "copilot" / "sessions").load(session.session_id)
    assert stored == session


async def test_readonly_tool_then_final(tmp_path):
    chat = FakeChat([_tool("list_drafts", {"limit": 5}), _final("no drafts yet")])
    session = await _engine(tmp_path, chat, FakeClock()).start("what drafts exist?")
    assert session.status == "completed"
    (tool_turn,) = _tool_turns(session)
    assert tool_turn.tool == "list_drafts"
    assert tool_turn.status == "ok"
    assert tool_turn.args == {"limit": 5}
    assert json.loads(tool_turn.content) == {"status": "ok", "data": {"drafts": []}, "message": ""}
    final = session.turns[-1]
    assert final.role == "assistant"
    assert final.status == "final"
    assert parse_action(final.content).answer == "no drafts yet"
    # The second model call sees the whole transcript, including the tool result.
    second_user = chat.calls[1][1]
    lines = [json.loads(line) for line in second_user.splitlines()]
    assert [line["role"] for line in lines] == ["user", "assistant", "tool"]


async def test_draft_tool_pauses_for_confirmation(tmp_path):
    clock = FakeClock()
    chat = FakeChat([_tool("draft_hypotheses", _DRAFT_ARGS)])
    session = await _engine(tmp_path, chat, clock).start("draft something")
    assert session.status == "awaiting_confirmation"
    assert session.pending is not None
    assert session.pending.tool == "draft_hypotheses"
    assert session.pending.args == _DRAFT_ARGS
    assert len(session.pending.confirmation_id) == 32
    assert session.pending.expires_at == clock.now + timedelta(seconds=CONFIRMATION_TTL_SECONDS)
    assert "draft_hypotheses" in session.pending.description
    assert _tool_turns(session) == []
    assert _drafts(tmp_path) == []


async def test_confirm_approve_runs_tool_once(tmp_path):
    clock = FakeClock()
    chat = FakeChat([_tool("draft_hypotheses", _DRAFT_ARGS), _final("drafted")])
    engine = _engine(tmp_path, chat, clock)
    paused = await engine.start("draft something")
    cid = paused.pending.confirmation_id
    clock.advance(10)
    done = await engine.confirm(paused.session_id, cid, approve=True, operator="alice")
    assert done.status == "completed"
    assert done.pending is None
    (tool_turn,) = _tool_turns(done)
    assert tool_turn.status == "ok"
    content = json.loads(tool_turn.content)
    assert content["operator"] == "alice"
    drafts = _drafts(tmp_path)
    assert drafts
    assert all(d.review_state is ReviewState.PENDING for d in drafts)
    # Draft batch ids are stamped by the engine's clock, not wall-clock time.
    assert content["data"]["batch_id"].startswith("B-20260102T030415-")
    with pytest.raises(ConfirmationMismatch):
        await engine.confirm(paused.session_id, cid, approve=True, operator="alice")
    assert len(_drafts(tmp_path)) == len(drafts)


async def test_confirm_wrong_id_and_unknown_session(tmp_path):
    chat = FakeChat([_tool("draft_hypotheses", _DRAFT_ARGS)])
    engine = _engine(tmp_path, chat, FakeClock())
    paused = await engine.start("draft something")
    with pytest.raises(ConfirmationMismatch):
        await engine.confirm(paused.session_id, "0" * 32, approve=True, operator="alice")
    with pytest.raises(SessionNotFound):
        await engine.confirm("f" * 32, paused.pending.confirmation_id, approve=True, operator="alice")
    assert _drafts(tmp_path) == []


async def test_confirm_reject_does_not_run(tmp_path):
    chat = FakeChat([_tool("draft_hypotheses", _DRAFT_ARGS), _final("ok, not drafting")])
    engine = _engine(tmp_path, chat, FakeClock())
    paused = await engine.start("draft something")
    done = await engine.confirm(
        paused.session_id, paused.pending.confirmation_id, approve=False, operator="bob"
    )
    assert done.status == "completed"
    (tool_turn,) = _tool_turns(done)
    assert tool_turn.status == "blocked"
    assert tool_turn.content == "用户拒绝（operator=bob），工具未执行"
    assert _drafts(tmp_path) == []


async def test_confirm_after_ttl_does_not_run(tmp_path):
    clock = FakeClock()
    chat = FakeChat([_tool("draft_hypotheses", _DRAFT_ARGS), _final("expired")])
    engine = _engine(tmp_path, chat, clock)
    paused = await engine.start("draft something")
    clock.advance(CONFIRMATION_TTL_SECONDS + 1)
    done = await engine.confirm(
        paused.session_id, paused.pending.confirmation_id, approve=True, operator="alice"
    )
    (tool_turn,) = _tool_turns(done)
    assert tool_turn.status == "blocked"
    assert tool_turn.content == "确认已过期，工具未执行"
    assert _drafts(tmp_path) == []
    assert done.status == "completed"


async def test_confirm_survives_engine_restart(tmp_path):
    clock = FakeClock()
    first = _engine(tmp_path, FakeChat([_tool("draft_hypotheses", _DRAFT_ARGS)]), clock)
    paused = await first.start("draft something")
    second = _engine(tmp_path, FakeChat([_final("drafted after restart")]), clock)
    done = await second.confirm(
        paused.session_id, paused.pending.confirmation_id, approve=True, operator="alice"
    )
    assert done.status == "completed"
    assert _drafts(tmp_path)
    assert [t.role for t in done.turns] == ["user", "assistant", "tool", "assistant"]


async def test_contract_fail_retry_then_fail(tmp_path):
    chat = FakeChat(["garbage", "still garbage"])
    failed = await _engine(tmp_path, chat, FakeClock()).start("hi")
    assert failed.status == "failed"
    assert failed.failure.startswith("CONTRACT_FAIL")
    assert [t.role for t in failed.turns] == ["user", "assistant", "note", "assistant"]
    assert "no json object" in failed.turns[2].content
    assert len(chat.calls) == 2

    chat = FakeChat(["garbage", _final("recovered")])
    recovered = await _engine(tmp_path, chat, FakeClock()).start("hi")
    assert recovered.status == "completed"
    # The corrective re-ask carries the note in the transcript.
    assert '"role": "note"' in chat.calls[1][1] or '"role":"note"' in chat.calls[1][1]


async def test_unknown_tool_is_domain_error_and_not_executed(tmp_path):
    chat = FakeChat([_tool("issue_d7", {"api_key": "s3cr3t"}), _final("cannot do that")])
    session = await _engine(tmp_path, chat, FakeClock()).start("issue a D7")
    assert session.status == "completed"
    (tool_turn,) = _tool_turns(session)
    assert tool_turn.tool == "issue_d7"
    assert tool_turn.status == "domain_error"
    assert json.loads(tool_turn.content)["message"] == "unknown tool"
    assert tool_turn.args == {"api_key": "***"}


async def test_circuit_breaker_after_five_infra_errors(tmp_path):
    calls = {"n": 0}

    def _broken(ctx, args):
        calls["n"] += 1
        return ToolResult("infra_error", {}, "disk on fire")

    tools = {
        "broken": CopilotTool(
            name="broken", risk=RiskTier.READONLY, description="always fails", params={}, run=_broken
        )
    }
    chat = FakeChat([_tool("broken")] * 6 + [_final("giving up")])
    session = await _engine(tmp_path, chat, FakeClock(), tools=tools).start("go")
    assert session.status == "completed"
    turns = _tool_turns(session)
    assert len(turns) == 6
    assert calls["n"] == 5
    assert [t.status for t in turns] == ["infra_error"] * 6
    assert json.loads(turns[-1].content)["message"] == "circuit open"


async def test_max_steps_exhausted(tmp_path):
    chat = FakeChat([_tool("list_drafts")] * 3)
    session = await _engine(tmp_path, chat, FakeClock(), max_steps=3).start("loop forever")
    assert session.status == "failed"
    assert session.failure == "MAX_STEPS"
    assert len(chat.calls) == 3
    assert MAX_STEPS == 12


async def test_chat_error_fails_session(tmp_path):
    class BrokenChat(FakeChat):
        async def chat(self, **kwargs):
            raise RuntimeError("network down")

    session = await _engine(tmp_path, BrokenChat([]), FakeClock()).start("hi")
    assert session.status == "failed"
    assert session.failure.startswith("LLM_ERROR")


async def test_skill_text_reaches_system_prompt(tmp_path):
    chat = FakeChat([_final("done")])
    engine = CopilotEngine(
        tools=build_tool_registry(),
        store=SessionStore(tmp_path / "s"),
        ctx=CopilotContext(data_dir=tmp_path),
        chat=chat,
        clock=FakeClock(),
        skills=lambda name: "SKILL-BODY-XYZ" if name == "factor-research" else None,
    )
    session = await engine.start("run the skill", skill="factor-research")
    assert session.skill == "factor-research"
    assert "SKILL-BODY-XYZ" in chat.calls[0][0]


def test_prompt_lists_only_registry_tools():
    system, user = build_prompt(build_tool_registry(), None, [])
    for name in ("list_hypotheses", "list_drafts", "read_skill", "draft_hypotheses"):
        assert name in system
    lowered = system.lower()
    for forbidden in ("issue_d7", "/trade", "approve"):
        assert forbidden not in lowered
    assert '"action"' in system
    assert user == ""


def _recording_tool(name: str, risk: RiskTier, seen: list) -> CopilotTool:
    def _run(ctx, args):
        seen.append(dict(args))
        return ToolResult("ok", {"ran": True})

    return CopilotTool(name=name, risk=risk, description="records its args", params={}, run=_run)


async def test_sensitive_arg_names_refused_for_readonly_tool(tmp_path):
    seen: list = []
    tools = {"peek": _recording_tool("peek", RiskTier.READONLY, seen)}
    chat = FakeChat([_tool("peek", {"limit": 3, "api_token": "abc"}), _final("refused")])
    session = await _engine(tmp_path, chat, FakeClock(), tools=tools).start("peek")
    assert session.status == "completed"
    assert seen == []
    (tool_turn,) = _tool_turns(session)
    assert tool_turn.status == "domain_error"
    assert json.loads(tool_turn.content)["message"] == "sensitive argument names are not accepted"
    assert tool_turn.args == {"limit": 3, "api_token": "***"}
    stored = (tmp_path / "copilot" / "sessions" / f"{session.session_id}.json").read_text(encoding="utf-8")
    assert '"api_token":"***"' in stored


async def test_sensitive_arg_names_refused_for_draft_tool_without_pausing(tmp_path):
    chat = FakeChat([_tool("draft_hypotheses", {**_DRAFT_ARGS, "password": "pw"}), _final("refused")])
    session = await _engine(tmp_path, chat, FakeClock()).start("draft with a password")
    assert session.status == "completed"
    assert session.pending is None
    (tool_turn,) = _tool_turns(session)
    assert tool_turn.tool == "draft_hypotheses"
    assert tool_turn.status == "domain_error"
    assert json.loads(tool_turn.content)["message"] == "sensitive argument names are not accepted"
    assert _drafts(tmp_path) == []


async def test_approved_run_executes_exactly_the_confirmed_args(tmp_path):
    seen: list = []
    tools = {"write_it": _recording_tool("write_it", RiskTier.DRAFT_WRITE, seen)}
    args = {"symbols": ["BTC/USDT", "ETH/USDT"], "budget": 3, "nested": {"a": [1, 2]}}
    chat = FakeChat([_tool("write_it", args), _final("done")])
    engine = _engine(tmp_path, chat, FakeClock(), tools=tools)
    paused = await engine.start("write")
    assert paused.pending.args == args
    assert json.dumps(args, ensure_ascii=False) in paused.pending.description
    done = await engine.confirm(
        paused.session_id, paused.pending.confirmation_id, approve=True, operator="alice"
    )
    assert done.status == "completed"
    assert seen == [args]


async def test_cancelled_chat_marks_session_failed_and_reraises(tmp_path):
    class CancelledChat(FakeChat):
        async def chat(self, **kwargs):
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await _engine(tmp_path, CancelledChat([]), FakeClock()).start("hi")
    (stored,) = SessionStore(tmp_path / "copilot" / "sessions").list_recent()
    assert stored.status == "failed"
    assert stored.failure == "INTERRUPTED: CancelledError"


async def test_cancel_after_confirmed_tool_marks_session_failed(tmp_path):
    class CancelAfterFirst(FakeChat):
        async def chat(self, **kwargs):
            if not self.responses:
                raise asyncio.CancelledError()
            return await super().chat(**kwargs)

    engine = _engine(tmp_path, CancelAfterFirst([_tool("draft_hypotheses", _DRAFT_ARGS)]), FakeClock())
    paused = await engine.start("draft")
    with pytest.raises(asyncio.CancelledError):
        await engine.confirm(paused.session_id, paused.pending.confirmation_id, approve=True, operator="alice")
    stored = SessionStore(tmp_path / "copilot" / "sessions").load(paused.session_id)
    assert stored.status == "failed"
    assert stored.failure == "INTERRUPTED: CancelledError"
    assert _tool_turns(stored)[0].status == "ok"


async def test_unexpected_error_marks_session_failed(tmp_path):
    def _broken_skills(name):
        raise RuntimeError("skill store broken")

    engine = CopilotEngine(
        tools=build_tool_registry(),
        store=SessionStore(tmp_path / "s"),
        ctx=CopilotContext(data_dir=tmp_path),
        chat=FakeChat([]),
        clock=FakeClock(),
        skills=_broken_skills,
    )
    session = await engine.start("hi", skill="factor-research")
    assert session.status == "failed"
    assert session.failure == "INTERRUPTED: RuntimeError"
    assert SessionStore(tmp_path / "s").load(session.session_id) == session


def test_prompt_truncates_long_tool_results_with_marker():
    from sigforge.application.copilot.prompt import MAX_TOOL_RESULT_CHARS

    at = datetime(2026, 1, 2, tzinfo=timezone.utc)
    long_content = "x" * (MAX_TOOL_RESULT_CHARS + 500)
    turns = [
        Turn(role="user", content="u" * (MAX_TOOL_RESULT_CHARS + 10), at=at),
        Turn(role="tool", content=long_content, tool="list_hypotheses", args={}, status="ok", at=at),
        Turn(role="tool", content="short", tool="list_drafts", args={}, status="ok", at=at),
    ]
    _, user = build_prompt(build_tool_registry(), None, turns)
    user_line, long_line, short_line = (json.loads(line) for line in user.splitlines())
    assert user_line["content"] == turns[0].content  # only tool results are capped
    assert long_line["content"].startswith("x" * MAX_TOOL_RESULT_CHARS)
    assert long_line["content"].endswith("[TRUNCATED: 500 more chars]")
    assert len(long_line["content"]) < len(long_content)
    assert short_line["content"] == "short"


def test_prompt_tells_model_about_truncation():
    system, _ = build_prompt(build_tool_registry(), None, [])
    assert "[TRUNCATED" in system


async def test_chat_error_is_logged_but_not_persisted(tmp_path, caplog):
    class BrokenChat(FakeChat):
        async def chat(self, **kwargs):
            raise RuntimeError("provider said sk-SECRET-123")

    with caplog.at_level(logging.WARNING, logger="sigforge.application.copilot.engine"):
        session = await _engine(tmp_path, BrokenChat([]), FakeClock()).start("hi")
    assert session.failure == "LLM_ERROR: RuntimeError"
    records = [r for r in caplog.records if r.name == "sigforge.application.copilot.engine"]
    assert records and records[0].exc_info is not None
    assert "sk-SECRET-123" not in session.model_dump_json()


async def test_unexpected_error_is_logged_with_traceback(tmp_path, caplog):
    def _broken_skills(name):
        raise RuntimeError("skill store broken")

    engine = CopilotEngine(
        tools=build_tool_registry(),
        store=SessionStore(tmp_path / "s"),
        ctx=CopilotContext(data_dir=tmp_path),
        chat=FakeChat([]),
        clock=FakeClock(),
        skills=_broken_skills,
    )
    with caplog.at_level(logging.WARNING, logger="sigforge.application.copilot.engine"):
        session = await engine.start("hi", skill="factor-research")
    assert session.failure == "INTERRUPTED: RuntimeError"
    records = [r for r in caplog.records if r.name == "sigforge.application.copilot.engine"]
    assert records and records[0].exc_info is not None
    assert "skill store broken" not in session.model_dump_json()


async def test_cancellation_is_logged(tmp_path, caplog):
    class CancelledChat(FakeChat):
        async def chat(self, **kwargs):
            raise asyncio.CancelledError()

    with caplog.at_level(logging.WARNING, logger="sigforge.application.copilot.engine"):
        with pytest.raises(asyncio.CancelledError):
            await _engine(tmp_path, CancelledChat([]), FakeClock()).start("hi")
    records = [r for r in caplog.records if r.name == "sigforge.application.copilot.engine"]
    assert records and records[0].exc_info is not None

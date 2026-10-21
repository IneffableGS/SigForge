"""Copilot HTTP bridge (P3 Task 6): every route behind the API key, fail-closed
without an LLM, engine errors mapped to explicit status codes.

Fake chat client + fixed clock + tmp data dirs; never a real LLM, ``.env`` or
wall-clock read.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api import bridge_copilot
from sigforge.api.auth import install_api_auth
from sigforge.api.bridge_copilot import LLMNotConfigured, get_engine
from sigforge.api.frontend_bridge import mount_frontend
from sigforge.application.copilot.engine import CopilotEngine
from sigforge.application.copilot.session import CopilotSession, PendingConfirmation, SessionStore, Turn
from sigforge.application.copilot.skills import load_skills, skill_text
from sigforge.application.copilot.tools import CopilotContext, build_tool_registry

KEY = "copilot-test-key"
AUTH = {"X-API-Key": KEY}
T0 = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
_DRAFT_ARGS = {"symbols": ["BTC/USDT"], "budget": 2, "seed": 1}


class FakeChat:
    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)

    async def chat(self, *, system: str, user: str, max_tokens: int, temperature: float | None) -> str:
        return self.responses.pop(0)


def _tool(name: str, args: dict) -> str:
    return json.dumps({"action": "tool", "tool": name, "args": args})


def _final(answer: str) -> str:
    return json.dumps({"action": "final", "answer": answer})


def _app(data_dir) -> FastAPI:
    app = FastAPI()

    class SF:
        pass

    sf = SF()
    if data_dir is not None:
        sf.data_dir = data_dir
    app.state.sf = sf
    mount_frontend(app)
    install_api_auth(app, api_key=KEY)
    return app


def _with_fake_engine(app: FastAPI, data_dir, responses: list[str]) -> None:
    engine = CopilotEngine(
        tools=build_tool_registry(),
        store=SessionStore(data_dir / "copilot" / "sessions"),
        ctx=CopilotContext(data_dir=data_dir),
        chat=FakeChat(responses),
        clock=lambda: T0,
        skills=skill_text,
    )
    app.dependency_overrides[get_engine] = lambda: engine


def _client(app: FastAPI, *, key: bool = True) -> TestClient:
    return TestClient(app, headers=AUTH if key else {})


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/copilot/skills"),
        ("get", "/api/copilot/sessions/x"),
        ("get", f"/api/copilot/sessions/{'a' * 32}"),
        ("post", "/api/copilot/sessions"),
        ("post", f"/api/copilot/sessions/{'a' * 32}/confirm"),
    ],
)
def test_every_copilot_route_needs_the_key(tmp_path, method, path):
    resp = getattr(_client(_app(tmp_path), key=False), method)(path)
    assert resp.status_code == 401


def test_skills_listed_without_llm(tmp_path, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("skills listing must not build an LLM client")

    monkeypatch.setattr("sigforge.intelligence.llm_client.create_chat_client", _boom)
    resp = _client(_app(tmp_path)).get("/api/copilot/skills")
    assert resp.status_code == 200
    skills = resp.json()["skills"]
    assert [s["name"] for s in skills] == sorted(load_skills())
    assert all(set(s) == {"name", "description"} and s["description"] for s in skills)


def test_start_completes_with_fake_engine(tmp_path):
    app = _app(tmp_path)
    _with_fake_engine(app, tmp_path, [_final("hello")])
    client = _client(app)
    resp = client.post("/api/copilot/sessions", json={"message": "hi"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["skill"] is None
    got = client.get(f"/api/copilot/sessions/{body['session_id']}")
    assert got.status_code == 200
    assert got.json() == body


def test_draft_flow_confirm_then_replay_is_409(tmp_path):
    app = _app(tmp_path)
    _with_fake_engine(app, tmp_path, [_tool("draft_hypotheses", _DRAFT_ARGS), _final("drafted")])
    client = _client(app)
    paused = client.post(
        "/api/copilot/sessions", json={"message": "draft BTC ideas", "skill": "factor-research"}
    ).json()
    assert paused["status"] == "awaiting_confirmation"
    assert paused["skill"] == "factor-research"
    sid = paused["session_id"]
    cid = paused["pending"]["confirmation_id"]
    assert client.get(f"/api/copilot/sessions/{sid}").json()["status"] == "awaiting_confirmation"

    confirm = {"confirmation_id": cid, "approve": True, "operator": "alice"}
    done = client.post(f"/api/copilot/sessions/{sid}/confirm", json=confirm)
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
    assert json.loads((tmp_path / "alpha_drafts.json").read_text(encoding="utf-8"))

    replay = client.post(f"/api/copilot/sessions/{sid}/confirm", json=confirm)
    assert replay.status_code == 409
    assert replay.json() == {"detail": "CONFIRMATION_MISMATCH"}


def test_reject_needs_operator_and_rejects_without_running(tmp_path):
    app = _app(tmp_path)
    _with_fake_engine(app, tmp_path, [_tool("draft_hypotheses", _DRAFT_ARGS), _final("not drafting")])
    client = _client(app)
    paused = client.post("/api/copilot/sessions", json={"message": "draft"}).json()
    url = f"/api/copilot/sessions/{paused['session_id']}/confirm"
    cid = paused["pending"]["confirmation_id"]
    for bad in (
        {"confirmation_id": cid, "approve": False},
        {"confirmation_id": cid, "approve": False, "operator": ""},
        {"confirmation_id": cid, "approve": False, "operator": "   "},
        {"confirmation_id": cid, "approve": False, "operator": "x" * 65},
        {"confirmation_id": cid, "approve": "yes", "operator": "bob"},
    ):
        assert client.post(url, json=bad).status_code == 422, bad
    done = client.post(url, json={"confirmation_id": cid, "approve": False, "operator": "bob"})
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
    assert not (tmp_path / "alpha_drafts.json").exists()


def test_unknown_session_is_404(tmp_path):
    app = _app(tmp_path)
    _with_fake_engine(app, tmp_path, [])
    client = _client(app)
    for sid in ("x", "f" * 32):
        got = client.get(f"/api/copilot/sessions/{sid}")
        assert got.status_code == 404
        assert got.json() == {"detail": "SESSION_NOT_FOUND"}
        confirm = client.post(
            f"/api/copilot/sessions/{sid}/confirm",
            json={"confirmation_id": "c", "approve": True, "operator": "alice"},
        )
        assert confirm.status_code == 404
        assert confirm.json() == {"detail": "SESSION_NOT_FOUND"}


def test_start_validation(tmp_path):
    app = _app(tmp_path)
    _with_fake_engine(app, tmp_path, [])
    client = _client(app)
    assert client.post("/api/copilot/sessions", json={"message": ""}).status_code == 422
    assert client.post("/api/copilot/sessions", json={"message": "x" * 4001}).status_code == 422
    unknown = client.post("/api/copilot/sessions", json={"message": "hi", "skill": "place-orders"})
    assert unknown.status_code == 422
    assert unknown.json() == {"detail": "UNKNOWN_SKILL"}


def test_llm_not_configured_is_503(tmp_path):
    app = _app(tmp_path)

    def _not_configured():
        raise LLMNotConfigured()

    app.dependency_overrides[get_engine] = _not_configured
    client = _client(app)
    start = client.post("/api/copilot/sessions", json={"message": "hi"})
    assert start.status_code == 503
    assert start.json() == {"detail": "LLM_NOT_CONFIGURED"}
    confirm = client.post(
        f"/api/copilot/sessions/{'a' * 32}/confirm",
        json={"confirmation_id": "c", "approve": True, "operator": "alice"},
    )
    assert confirm.status_code == 503
    assert confirm.json() == {"detail": "LLM_NOT_CONFIGURED"}


def test_real_factory_without_chat_client_is_503(tmp_path, monkeypatch):
    monkeypatch.setattr("sigforge.intelligence.llm_client.create_chat_client", lambda *a, **k: None)
    resp = _client(_app(tmp_path)).post("/api/copilot/sessions", json={"message": "hi"})
    assert resp.status_code == 503
    assert resp.json() == {"detail": "LLM_NOT_CONFIGURED"}


def test_real_factory_without_data_dir_is_501(monkeypatch):
    monkeypatch.setattr("sigforge.intelligence.llm_client.create_chat_client", lambda *a, **k: FakeChat([]))
    client = _client(_app(None))
    assert client.post("/api/copilot/sessions", json={"message": "hi"}).status_code == 501
    assert client.get(f"/api/copilot/sessions/{'a' * 32}").status_code == 501


def test_real_factory_runs_and_is_cached_per_app(tmp_path, monkeypatch):
    chat = FakeChat([_final("one"), _final("two")])
    built: list[int] = []

    def _create(*args, **kwargs):
        built.append(1)
        return chat

    monkeypatch.setattr("sigforge.intelligence.llm_client.create_chat_client", _create)
    monkeypatch.setattr(bridge_copilot, "_utc_now", lambda: T0)
    client = _client(_app(tmp_path))
    first = client.post("/api/copilot/sessions", json={"message": "hi"}).json()
    second = client.post("/api/copilot/sessions", json={"message": "again"}).json()
    assert first["status"] == second["status"] == "completed"
    assert first["created_at"].startswith("2026-01-02T03:04:05")
    assert built == [1]


def test_real_factory_never_shares_the_engine_chat_with_drafting(tmp_path, monkeypatch):
    import sigforge.layer7_evolution.alpha.research_agent as research_agent

    made: list[FakeChat] = []

    def _create(*args, **kwargs):
        responses = [_tool("draft_hypotheses", _DRAFT_ARGS), _final("drafted")] if not made else []
        made.append(FakeChat(responses))
        return made[-1]

    original = research_agent.generate_drafts
    seen: list = []

    async def _generate(directive, *, memories, seed=None, use_llm=True, llm_client=None, budget=None):
        seen.append((use_llm, llm_client))
        return await original(directive, memories=memories, seed=seed, use_llm=False, budget=budget)

    monkeypatch.setattr("sigforge.intelligence.llm_client.create_chat_client", _create)
    monkeypatch.setattr(research_agent, "generate_drafts", _generate)
    monkeypatch.setattr(bridge_copilot, "_utc_now", lambda: T0)
    client = _client(_app(tmp_path))
    paused = client.post("/api/copilot/sessions", json={"message": "draft"}).json()
    assert paused["status"] == "awaiting_confirmation"
    done = client.post(
        f"/api/copilot/sessions/{paused['session_id']}/confirm",
        json={"confirmation_id": paused["pending"]["confirmation_id"], "approve": True, "operator": "alice"},
    ).json()
    assert done["status"] == "completed"
    assert len(made) == 2
    ((use_llm, draft_client),) = seen
    assert use_llm is True
    assert draft_client is made[1]
    assert draft_client is not made[0]  # made[0] is the engine's chat client


def test_startup_recovers_interrupted_sessions(tmp_path):
    store = SessionStore(tmp_path / "copilot" / "sessions")
    running = CopilotSession(
        session_id="1" * 32, created_at=T0, skill=None, status="running",
        turns=[Turn(role="user", content="hi", at=T0)],
    )
    awaiting = CopilotSession(
        session_id="2" * 32, created_at=T0, skill=None, status="awaiting_confirmation",
        turns=[Turn(role="user", content="draft", at=T0)],
        pending=PendingConfirmation(
            confirmation_id="c", tool="draft_hypotheses", args={}, description="d",
            expires_at=T0 + timedelta(seconds=300),
        ),
    )
    store.save(running)
    store.save(awaiting)
    with _client(_app(tmp_path)) as client:
        got = client.get(f"/api/copilot/sessions/{running.session_id}").json()
        assert got["status"] == "failed"
        assert got["failure"] == "INTERRUPTED_BY_RESTART"
        kept = client.get(f"/api/copilot/sessions/{awaiting.session_id}").json()
        assert kept["status"] == "awaiting_confirmation"


def test_ai_assist_still_not_wired(tmp_path):
    resp = _client(_app(tmp_path)).post("/api/models/ai-assist")
    assert resp.status_code == 501

"""Copilot tool registry: names, risk tiers and tool behaviour (P3 Task 2)."""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.alpha_registry_view import LEDGER_DB_NAME
from sigforge.application.copilot.tools import (
    ALLOWED_TOOL_NAMES,
    CopilotContext,
    RiskTier,
    ToolResult,
    build_tool_registry,
)
from sigforge.layer7_evolution.alpha.draft import DraftStore, ReviewState
from sigforge.layer7_evolution.alpha.lifecycle import (
    HypothesisTransitionEvent,
    LifecycleLedger,
    TransitionReason,
)


def _ctx(data_dir: Path) -> CopilotContext:
    return CopilotContext(data_dir=data_dir)


def _call(name: str, data_dir: Path, args: dict) -> ToolResult:
    return build_tool_registry()[name].run(_ctx(data_dir), args)


def _seed_ledger(path: Path, hypothesis_id: str = "H01") -> None:
    ledger = LifecycleLedger(path)
    ledger.append(
        HypothesisTransitionEvent(
            hypothesis_id, "backlog", "validating", TransitionReason("GATE_PASSED"),
            "2026-01-01T00:00:00+00:00",
        )
    )
    ledger.close()


def test_registry_names_and_tiers():
    registry = build_tool_registry()
    assert set(registry) == ALLOWED_TOOL_NAMES
    assert ALLOWED_TOOL_NAMES == frozenset(
        {"list_hypotheses", "list_drafts", "read_skill", "draft_hypotheses"}
    )
    assert registry["draft_hypotheses"].risk is RiskTier.DRAFT_WRITE
    for name, tool in registry.items():
        assert tool.name == name
        assert tool.description
        if name != "draft_hypotheses":
            assert tool.risk is RiskTier.READONLY


def test_list_hypotheses_empty_data_dir(tmp_path):
    result = _call("list_hypotheses", tmp_path, {})
    assert result.status == "ok"
    assert result.data == {"hypotheses": [], "source": None}
    assert not (tmp_path / LEDGER_DB_NAME).exists()


def test_list_hypotheses_reads_ledger_without_writing(tmp_path):
    path = tmp_path / LEDGER_DB_NAME
    _seed_ledger(path)
    before = path.read_bytes()
    result = _call("list_hypotheses", tmp_path, {})
    assert result.status == "ok"
    assert result.data["source"] == f"alpha-lifecycle-ledger:{LEDGER_DB_NAME}"
    rows = result.data["hypotheses"]
    assert [r["hypothesis_id"] for r in rows] == ["H01"]
    assert set(rows[0]) == {"hypothesis_id", "name", "status", "source", "symbol"}
    assert rows[0]["status"] == "validating"
    assert path.read_bytes() == before


def test_list_drafts_empty_and_limit_validation(tmp_path):
    result = _call("list_drafts", tmp_path, {})
    assert result.status == "ok"
    assert result.data == {"drafts": []}
    assert _call("list_drafts", tmp_path, {"limit": 51}).status == "domain_error"
    assert _call("list_drafts", tmp_path, {"limit": 0}).status == "domain_error"
    assert _call("list_drafts", tmp_path, {"limit": "x"}).status == "domain_error"


def test_read_skill_unknown_until_loader_exists(tmp_path):
    result = _call("read_skill", tmp_path, {"name": "anything"})
    assert result.status == "domain_error"
    assert "unknown skill" in result.message


def test_draft_hypotheses_validates_budget(tmp_path):
    over = _call("draft_hypotheses", tmp_path, {"symbols": ["BTC/USDT"], "budget": 11})
    assert over.status == "domain_error"
    zero = _call("draft_hypotheses", tmp_path, {"symbols": ["BTC/USDT"], "budget": 0})
    assert zero.status == "domain_error"
    empty = _call("draft_hypotheses", tmp_path, {"symbols": []})
    assert empty.status == "domain_error"
    too_many = _call("draft_hypotheses", tmp_path, {"symbols": [f"S{i}/USDT" for i in range(6)]})
    assert too_many.status == "domain_error"
    assert not (tmp_path / "alpha_drafts.json").exists()


def test_draft_hypotheses_rule_path_writes_pending_drafts(tmp_path):
    args = {"symbols": ["BTC/USDT"], "budget": 2, "seed": 1}
    result = _call("draft_hypotheses", tmp_path, args)
    assert result.status == "ok", result.message
    data = result.data
    assert set(data) == {"batch_id", "directive_hash", "queued", "eliminated", "next_step"}
    assert data["next_step"].startswith("人工审批：sf alpha approve")
    store = DraftStore(tmp_path / "alpha_drafts.json")
    assert data["queued"]
    for draft_id in data["queued"]:
        draft = store.load(draft_id)
        assert draft is not None
        assert draft.review_state is ReviewState.PENDING
        assert draft.batch_id == data["batch_id"]
    for item in data["eliminated"]:
        assert set(item) == {"draft_id", "reason"}
    # The copilot never creates the Lifecycle Ledger.
    assert not (tmp_path / LEDGER_DB_NAME).exists()

    listed = _call("list_drafts", tmp_path, {"limit": 50})
    assert listed.status == "ok"
    ids = [d["draft_id"] for d in listed.data["drafts"]]
    assert set(data["queued"]) <= set(ids)
    assert set(listed.data["drafts"][0]) == {"draft_id", "review_state", "review_reason", "batch_id"}


def test_draft_hypotheses_leaves_existing_ledger_bytes_unchanged(tmp_path):
    path = tmp_path / LEDGER_DB_NAME
    _seed_ledger(path, "H-X")
    before = path.read_bytes()
    result = _call("draft_hypotheses", tmp_path, {"symbols": ["BTC/USDT"], "budget": 2, "seed": 1})
    assert result.status == "ok", result.message
    assert path.read_bytes() == before


def test_draft_hypotheses_infra_error_is_contained(tmp_path):
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x", encoding="utf-8")
    result = _call("draft_hypotheses", blocker, {"symbols": ["BTC/USDT"], "budget": 1, "seed": 1})
    assert result.status == "infra_error"
    assert result.message


def test_list_drafts_corrupt_store_is_infra_error(tmp_path):
    (tmp_path / "alpha_drafts.json").write_text("{not json", encoding="utf-8")
    result = _call("list_drafts", tmp_path, {})
    assert result.status == "infra_error"
    assert "JSONDecodeError" in result.message


def test_draft_hypotheses_uses_context_clock(tmp_path):
    fixed = datetime(2026, 3, 4, 5, 6, 7, tzinfo=timezone.utc)
    ctx = CopilotContext(data_dir=tmp_path, clock=lambda: fixed)
    result = build_tool_registry()["draft_hypotheses"].run(
        ctx, {"symbols": ["BTC/USDT"], "budget": 1, "seed": 1}
    )
    assert result.status == "ok", result.message
    assert result.data["batch_id"].startswith("B-20260304T050607-")


class _SentinelClient:
    """Stands in for a chat client; records the loop its async close ran on."""

    def __init__(self) -> None:
        self.closed_on = None

    async def aclose(self) -> None:
        self.closed_on = asyncio.get_running_loop()


def _record_generate_drafts(monkeypatch) -> list[dict]:
    import sigforge.layer7_evolution.alpha.research_agent as research_agent

    original = research_agent.generate_drafts
    seen: list[dict] = []

    async def _fake(directive, *, memories, seed=None, use_llm=True, llm_client=None, budget=None):
        seen.append({"use_llm": use_llm, "client": llm_client, "loop": asyncio.get_running_loop()})
        # Always the deterministic rule path: no provider is ever called.
        return await original(directive, memories=memories, seed=seed, use_llm=False, budget=budget)

    monkeypatch.setattr(research_agent, "generate_drafts", _fake)
    return seen


_DRAFT = {"symbols": ["BTC/USDT"], "budget": 1, "seed": 1}


def test_draft_tool_gets_a_fresh_client_per_call_closed_in_its_own_loop(tmp_path, monkeypatch):
    seen = _record_generate_drafts(monkeypatch)
    made: list[_SentinelClient] = []

    def _factory() -> _SentinelClient:
        made.append(_SentinelClient())
        return made[-1]

    ctx = CopilotContext(data_dir=tmp_path, llm_client_factory=_factory)
    tool = build_tool_registry()["draft_hypotheses"]
    assert tool.run(ctx, _DRAFT).status == "ok"
    assert tool.run(ctx, _DRAFT).status == "ok"
    assert len(made) == 2 and made[0] is not made[1]
    assert [s["use_llm"] for s in seen] == [True, True]
    assert [s["client"] for s in seen] == made
    # Each client is closed inside the event loop that used it.
    assert [c.closed_on for c in made] == [s["loop"] for s in seen]


def test_chat_client_aclose_closes_provider_client():
    from sigforge.intelligence.llm_client import ChatClient

    class _Provider:
        closed = False

        async def close(self) -> None:
            self.closed = True

    provider = _Provider()
    asyncio.run(ChatClient(provider="openai", model="m", _client=provider).aclose())
    assert provider.closed is True
    asyncio.run(ChatClient(provider="openai", model="m", _client=object()).aclose())  # no close: no-op


def test_draft_tool_use_llm_only_when_factory_returns_a_client(tmp_path, monkeypatch):
    seen = _record_generate_drafts(monkeypatch)
    tool = build_tool_registry()["draft_hypotheses"]
    assert tool.run(CopilotContext(data_dir=tmp_path, llm_client_factory=lambda: None), _DRAFT).status == "ok"
    assert tool.run(CopilotContext(data_dir=tmp_path), _DRAFT).status == "ok"
    assert [(s["use_llm"], s["client"]) for s in seen] == [(False, None), (False, None)]


def test_draft_tool_calls_are_serialised(tmp_path, monkeypatch):
    from sigforge.application.copilot import tools as tools_mod

    state = {"active": 0, "max": 0}
    guard = threading.Lock()

    def _fake_batch(**kwargs):
        with guard:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        time.sleep(0.2)  # long enough for an unserialised second call to overlap
        with guard:
            state["active"] -= 1
        return {
            "batch": {"batch_id": "B-1", "directive_hash": "h"},
            "queue": [],
            "eliminated": [],
        }

    monkeypatch.setattr(tools_mod, "run_draft_batch", _fake_batch)
    results: list[ToolResult] = []

    def _worker():
        results.append(_call("draft_hypotheses", tmp_path, {"symbols": ["BTC/USDT"], "budget": 1, "seed": 1}))

    threads = [threading.Thread(target=_worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert [r.status for r in results] == ["ok", "ok"]
    assert state["max"] == 1


def test_unexpected_tool_error_is_logged_with_traceback(tmp_path, monkeypatch, caplog):
    from sigforge.application.copilot import tools as tools_mod

    def _boom(**kwargs):
        raise RuntimeError("draft engine exploded")

    monkeypatch.setattr(tools_mod, "run_draft_batch", _boom)
    with caplog.at_level(logging.WARNING, logger="sigforge.application.copilot.tools"):
        result = _call("draft_hypotheses", tmp_path, {"symbols": ["BTC/USDT"], "budget": 1, "seed": 1})
    assert result.status == "infra_error"
    records = [r for r in caplog.records if r.name == "sigforge.application.copilot.tools"]
    assert records and records[0].exc_info is not None

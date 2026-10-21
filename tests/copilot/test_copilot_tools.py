"""Copilot tool registry: names, risk tiers and tool behaviour (P3 Task 2)."""
from __future__ import annotations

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


def _ctx(data_dir: Path, llm_client: object | None = None) -> CopilotContext:
    return CopilotContext(data_dir=data_dir, llm_client=llm_client)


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
    ctx = CopilotContext(data_dir=tmp_path, llm_client=None, clock=lambda: fixed)
    result = build_tool_registry()["draft_hypotheses"].run(
        ctx, {"symbols": ["BTC/USDT"], "budget": 1, "seed": 1}
    )
    assert result.status == "ok", result.message
    assert result.data["batch_id"].startswith("B-20260304T050607-")

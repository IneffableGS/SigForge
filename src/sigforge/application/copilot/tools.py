"""Copilot tool registry with risk tiers (P3).

Every tool is research-only:

* ``READONLY`` tools read the hypothesis registry (over an in-memory ledger
  copy) or the draft store.
* ``DRAFT_WRITE`` tools write PENDING drafts to the draft store and nothing
  else: the Lifecycle Ledger is never opened for writing, hypothesis status
  never changes, and approval stays human-only (``sf alpha approve``).

No tool reaches authority, execution or promotion code; the boundary tests in
``tests/copilot/test_copilot_boundary.py`` pin this down. ``run`` never raises:
failures come back as ``domain_error`` (bad input / domain refusal) or
``infra_error`` (disk / database / unexpected).
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import types
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from sigforge.application.alpha_draft_batch import run_draft_batch
from sigforge.application.alpha_registry_view import (
    hypothesis_registry_view,
    readonly_ledger_copy,
)
from sigforge.application.copilot.skills import skill_text
from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger
from sigforge.layer7_evolution.alpha.memory import build_memory_view
from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective

logger = logging.getLogger(__name__)

# Serialises draft writes in this process: DraftStore.save is a read-modify-write
# of one JSON file, so two concurrent batches could otherwise lose drafts.
_DRAFT_WRITE_LOCK = threading.Lock()

MAX_DRAFT_BUDGET = 10
MAX_SYMBOLS = 5
DEFAULT_DRAFT_BUDGET = 5
MAX_LIST_LIMIT = 50
DEFAULT_LIST_LIMIT = 20
DRAFT_STORE_NAME = "alpha_drafts.json"  # same file `sf alpha` uses (cli/alpha.py _paths)

ALLOWED_TOOL_NAMES: frozenset[str] = frozenset(
    {"list_hypotheses", "list_drafts", "read_skill", "draft_hypotheses"}
)


class RiskTier(StrEnum):
    READONLY = "readonly"
    DRAFT_WRITE = "draft_write"


@dataclass(frozen=True)
class ToolResult:
    status: Literal["ok", "domain_error", "infra_error"]
    data: dict
    message: str = ""


@dataclass(frozen=True)
class CopilotContext:
    data_dir: Path
    # Builds a fresh chat client for each draft batch (None -> rule path). A
    # factory, never a shared instance: async clients hold a connection pool
    # bound to one event loop, and run_draft_batch drives its own loop in the
    # tool's worker thread, so the engine's client must never be reused there.
    llm_client_factory: Callable[[], object | None] | None = None
    # Stamps draft batches when set (the engine passes its own clock so drafts
    # are deterministic in tests); None falls back to run_draft_batch's UTC now.
    clock: Callable[[], datetime] | None = None


@dataclass(frozen=True)
class CopilotTool:
    name: str
    risk: RiskTier
    description: str
    params: dict[str, str]
    run: Callable[[CopilotContext, dict], ToolResult]


class _ToolInputError(Exception):
    """Invalid tool arguments; mapped to ``domain_error``."""


def _ok(data: dict) -> ToolResult:
    return ToolResult("ok", data)


def _domain(message: str) -> ToolResult:
    return ToolResult("domain_error", {}, message)


def _guarded(fn: Callable[[CopilotContext, dict], ToolResult]) -> Callable[[CopilotContext, dict], ToolResult]:
    """Map every failure to a ToolResult so no exception escapes ``run``."""

    def run(ctx: CopilotContext, args: dict) -> ToolResult:
        try:
            if not isinstance(args, dict):
                raise _ToolInputError("arguments must be a JSON object")
            return fn(ctx, args)
        except _ToolInputError as exc:
            return _domain(str(exc))
        except (OSError, sqlite3.Error, json.JSONDecodeError) as exc:
            # JSONDecodeError subclasses ValueError but means a corrupt store
            # (e.g. alpha_drafts.json), not bad input: catch it first.
            return ToolResult("infra_error", {}, f"{type(exc).__name__}: {exc}")
        except ValueError as exc:
            return _domain(f"{type(exc).__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001 - tool failures never escape the loop
            logger.exception("copilot tool %s failed unexpectedly", fn.__name__)
            return ToolResult("infra_error", {}, f"{type(exc).__name__}: {exc}")

    run.__name__ = fn.__name__
    return run


def _reject_unknown(args: dict, allowed: set[str]) -> None:
    unknown = sorted(set(args) - allowed)
    if unknown:
        raise _ToolInputError(f"unknown argument(s): {', '.join(unknown)}")


def _int_arg(args: dict, key: str, *, default: int | None, lo: int, hi: int) -> int | None:
    value = args.get(key, default)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise _ToolInputError(f"{key} must be an integer")
    if not lo <= value <= hi:
        raise _ToolInputError(f"{key} must be between {lo} and {hi}, got {value}")
    return value


def _str_list_arg(args: dict, key: str, *, required: bool, max_len: int | None = None) -> list[str]:
    value = args.get(key)
    if value is None:
        if required:
            raise _ToolInputError(f"{key} is required")
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise _ToolInputError(f"{key} must be a list of non-empty strings")
    items = [v.strip() for v in value]
    if required and not items:
        raise _ToolInputError(f"{key} must contain at least one entry")
    if max_len is not None and len(items) > max_len:
        raise _ToolInputError(f"{key} accepts at most {max_len} entries, got {len(items)}")
    return items


def _list_hypotheses(ctx: CopilotContext, args: dict) -> ToolResult:
    _reject_unknown(args, set())
    view = hypothesis_registry_view(types.SimpleNamespace(data_dir=Path(ctx.data_dir)))
    if view is None:
        return _ok({"hypotheses": [], "source": None})
    try:
        rows = [
            {
                "hypothesis_id": h.hypothesis_id,
                "name": h.name,
                "status": str(h.status),
                "source": h.source,
                "symbol": h.symbol,
            }
            for h in view.hypotheses()
        ]
    finally:
        view.ledger.close()
    return _ok({"hypotheses": rows, "source": view.source})


def _list_drafts(ctx: CopilotContext, args: dict) -> ToolResult:
    _reject_unknown(args, {"limit"})
    limit = _int_arg(args, "limit", default=DEFAULT_LIST_LIMIT, lo=1, hi=MAX_LIST_LIMIT)
    drafts = DraftStore(Path(ctx.data_dir) / DRAFT_STORE_NAME).all()
    newest_first = list(reversed(drafts))[:limit]  # the store appends on save
    return _ok({
        "drafts": [
            {
                "draft_id": d.draft_id,
                "review_state": d.review_state.value,
                "review_reason": d.review_reason,
                "batch_id": d.batch_id,
            }
            for d in newest_first
        ]
    })


def _read_skill(ctx: CopilotContext, args: dict) -> ToolResult:
    _reject_unknown(args, {"name"})
    name = args.get("name")
    if not isinstance(name, str) or not name.strip():
        raise _ToolInputError("name must be a non-empty string")
    body = skill_text(name.strip())
    if body is None:
        return _domain(f"unknown skill: {name}")
    return _ok({"name": name.strip(), "body": body})


def _draft_hypotheses(ctx: CopilotContext, args: dict) -> ToolResult:
    _reject_unknown(args, {"symbols", "sources", "contexts", "budget", "seed"})
    symbols = _str_list_arg(args, "symbols", required=True, max_len=MAX_SYMBOLS)
    sources = _str_list_arg(args, "sources", required=False)
    contexts = _str_list_arg(args, "contexts", required=False)
    budget = _int_arg(args, "budget", default=DEFAULT_DRAFT_BUDGET, lo=1, hi=MAX_DRAFT_BUDGET)
    seed = _int_arg(args, "seed", default=None, lo=0, hi=2**31 - 1)
    directive = ResearchDirective(symbols=symbols, sources=sources, contexts=contexts, budget=budget)

    data_dir = Path(ctx.data_dir)
    with _DRAFT_WRITE_LOCK:
        # Memories come from an in-memory ledger COPY: restore_from_ledger may append
        # builtin creation events, which must never reach the on-disk ledger.
        ledger = readonly_ledger_copy(data_dir)
        try:
            memories = build_memory_view(restore_from_ledger(ledger))
        finally:
            ledger.close()

        payload = run_draft_batch(
            memories=memories,
            store_path=data_dir / DRAFT_STORE_NAME,
            directive=directive,
            seed=seed,
            use_llm=ctx.llm_client_factory is not None,
            llm_client_factory=ctx.llm_client_factory,
            now=ctx.clock,
        )
    batch: dict[str, Any] = payload["batch"]
    batch_id = batch["batch_id"]
    return _ok({
        "batch_id": batch_id,
        "directive_hash": batch["directive_hash"],
        "queued": list(payload["queue"]),
        "eliminated": [
            {"draft_id": d["draft_id"], "reason": d.get("review_reason", "")}
            for d in payload["eliminated"]
        ],
        "next_step": f"人工审批：sf alpha approve <draft_id|--batch {batch_id}>",
    })


def build_tool_registry() -> dict[str, CopilotTool]:
    tools = (
        CopilotTool(
            name="list_hypotheses",
            risk=RiskTier.READONLY,
            description="List registered alpha hypotheses (id, name, status, source, symbol) from the lifecycle ledger.",
            params={},
            run=_guarded(_list_hypotheses),
        ),
        CopilotTool(
            name="list_drafts",
            risk=RiskTier.READONLY,
            description="List hypothesis drafts in the draft store, newest first, with their review state.",
            params={"limit": f"optional int, 1-{MAX_LIST_LIMIT} (default {DEFAULT_LIST_LIMIT})"},
            run=_guarded(_list_drafts),
        ),
        CopilotTool(
            name="read_skill",
            risk=RiskTier.READONLY,
            description="Read a research skill document by name.",
            params={"name": "skill name (string)"},
            run=_guarded(_read_skill),
        ),
        CopilotTool(
            name="draft_hypotheses",
            risk=RiskTier.DRAFT_WRITE,
            description=(
                "Generate a batch of PENDING hypothesis drafts for human review. "
                "Writes only the draft store; draft approval is human-only and happens outside the copilot."
            ),
            params={
                "symbols": f"list of 1-{MAX_SYMBOLS} symbols, e.g. [\"BTC/USDT\"]",
                "sources": "optional list of source names (whitelist)",
                "contexts": "optional list of context dimensions",
                "budget": f"optional int, 1-{MAX_DRAFT_BUDGET} (default {DEFAULT_DRAFT_BUDGET})",
                "seed": "optional non-negative int for reproducible rule drafts",
            },
            run=_guarded(_draft_hypotheses),
        ),
    )
    registry = {tool.name: tool for tool in tools}
    if set(registry) != ALLOWED_TOOL_NAMES:
        raise RuntimeError("copilot tool registry drifted from ALLOWED_TOOL_NAMES")
    return registry

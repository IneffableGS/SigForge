"""Draft batch runner: directive -> generate -> G1-G5 -> persist to the DraftStore.

Extracted from ``sf alpha agent-draft`` so the CLI and the research copilot
share one path. Machines never write the Lifecycle Ledger: this takes
precomputed memories and only writes the draft store.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.memory import HypothesisMemory
    from sigforge.layer7_evolution.alpha.research_directive import ResearchDirective


async def _aclose(client: object) -> None:
    """Close a client built for one batch, inside the loop that used it."""
    close = getattr(client, "aclose", None) or getattr(client, "close", None)
    if close is None:
        return
    result = close()
    if inspect.isawaitable(result):
        await result


def run_draft_batch(
    *,
    memories: list[HypothesisMemory],
    store_path: Path,
    directive: ResearchDirective,
    seed: int | None,
    use_llm: bool,
    llm_client: object | None = None,
    now: Callable[[], datetime] | None = None,
    llm_client_factory: Callable[[], object | None] | None = None,
) -> dict:
    """Generate, gate and persist one draft batch; returns the CLI payload.

    Synchronous: uses ``asyncio.run`` and therefore must NOT be called from a
    running event loop (async callers should run it in a worker thread).

    ``llm_client_factory`` (instead of ``llm_client``) builds a fresh client
    inside this call's own event loop and closes it there, so no async client
    is ever shared across loops. With a factory the LLM path is used only when
    the factory returns a client; otherwise the rule path runs (no implicit
    client from the environment).
    """
    from sigforge.layer7_evolution.alpha.batch import DraftBatch, process_batch
    from sigforge.layer7_evolution.alpha.draft import DraftStore
    from sigforge.layer7_evolution.alpha.research_agent import generate_drafts

    if llm_client is not None and llm_client_factory is not None:
        raise ValueError("pass llm_client or llm_client_factory, not both")

    async def _generate() -> list:
        client = llm_client
        if use_llm and llm_client_factory is not None:
            client = llm_client_factory()
        try:
            return await generate_drafts(
                directive,
                memories=memories,
                seed=seed,
                use_llm=use_llm and (llm_client_factory is None or client is not None),
                llm_client=client,
            )
        finally:
            if llm_client_factory is not None and client is not None:
                await _aclose(client)

    clock = now or (lambda: datetime.now(timezone.utc))
    drafts = asyncio.run(_generate())
    stamp = clock()
    batch_id = f"B-{stamp.strftime('%Y%m%dT%H%M%S')}-{uuid4().hex[:6]}"
    generated_at = clock().isoformat(timespec="seconds")
    result = process_batch(
        drafts, directive=directive, memories=memories,
        batch_id=batch_id, generated_at=generated_at,
    )
    store = DraftStore(store_path)
    for draft in (*result.survivors, *result.eliminated):
        store.save(draft)
    batch = DraftBatch(
        batch_id=batch_id,
        directive_hash=directive.directive_hash(),
        generated_at=generated_at,
        items=tuple(d.draft_id for d in (*result.survivors, *result.eliminated)),
    )
    return {
        "batch": batch.to_dict(),
        "survivors": [d.to_dict() for d in result.survivors],
        "eliminated": [d.to_dict() for d in result.eliminated],
        "queue": [d.draft_id for d in result.survivors],
    }

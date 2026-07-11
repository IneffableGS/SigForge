from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from sigforge.workflow.context import WorkflowContext
from sigforge.workflow.loader import topological_layers, validate_workflow_graph
from sigforge.workflow.registry import NodeRegistry
from sigforge.workflow.schema import NodeResult, WorkflowDef, WorkflowResult


class WorkflowEngine:
    def __init__(self, registry: NodeRegistry, *, fail_fast: bool = True) -> None:
        self.registry = registry
        self.fail_fast = fail_fast

    async def run(
        self,
        wf: WorkflowDef,
        *,
        overrides: dict[str, Any] | None = None,
        dry_run: bool = False,
        app: Any = None,
    ) -> WorkflowResult:
        validate_workflow_graph(wf)
        unknown = {
            nid: node.type
            for nid, node in wf.nodes.items()
            if node.enabled and node.type not in self.registry.known_types()
        }
        if unknown and not dry_run:
            bad = ", ".join(f"{k}={v}" for k, v in unknown.items())
            raise ValueError(f"unknown node type(s): {bad}")

        overrides = overrides or {}
        inputs = {**wf.inputs, **overrides}
        ctx = WorkflowContext(
            symbol=str(inputs.get("symbol", "BTC/USDT")),
            timeframe=str(inputs.get("timeframe", "1h")),
            trace_id=str(inputs.get("trace_id") or uuid.uuid4().hex[:12]),
            dry_run=dry_run,
            app=app,
        )

        t0 = time.perf_counter()
        node_results: dict[str, NodeResult] = {}
        overall = "ok"
        error: str | None = None

        layers = topological_layers(wf)
        stop = False

        for layer in layers:
            if stop:
                break
            # Partition: disabled → skipped; enabled → run (possibly parallel)
            to_run: list[str] = []
            for nid in layer:
                node = wf.nodes[nid]
                if not node.enabled:
                    node_results[nid] = NodeResult(status="skipped")
                    ctx.node_results[nid] = node_results[nid].model_dump()
                    continue
                if dry_run:
                    node_results[nid] = NodeResult(status="dry_ok")
                    ctx.node_results[nid] = node_results[nid].model_dump()
                    continue
                to_run.append(nid)

            if not to_run:
                continue

            async def _run_one(nid: str) -> tuple[str, NodeResult]:
                node = wf.nodes[nid]
                handler = self.registry.get(node.type)
                started = time.perf_counter()
                try:
                    out = await handler(ctx, dict(node.params))
                    latency = (time.perf_counter() - started) * 1000
                    return nid, NodeResult(
                        status="ok",
                        latency_ms=latency,
                        output=out or {},
                    )
                except Exception as exc:  # noqa: BLE001 — node boundary
                    latency = (time.perf_counter() - started) * 1000
                    return nid, NodeResult(
                        status="failed",
                        latency_ms=latency,
                        error=str(exc),
                    )

            results = await asyncio.gather(*[_run_one(nid) for nid in to_run])
            for nid, nr in results:
                node_results[nid] = nr
                ctx.node_results[nid] = nr.model_dump()
                if nr.status == "failed":
                    overall = "failed"
                    error = nr.error
                    if self.fail_fast:
                        stop = True

            if ctx.stop_requested and self.fail_fast:
                stop = True

        elapsed = (time.perf_counter() - t0) * 1000
        return WorkflowResult(
            name=wf.name,
            status=overall,
            node_results=node_results,
            error=error,
            elapsed_ms=elapsed,
        )

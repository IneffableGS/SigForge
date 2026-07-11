from __future__ import annotations

import pytest
import yaml

from sigforge.workflow.engine import WorkflowEngine
from sigforge.workflow.loader import load_workflow
from sigforge.workflow.registry import NodeRegistry
from sigforge.workflow.schema import WorkflowDef


def _wf_from_text(text: str) -> WorkflowDef:
    return WorkflowDef.model_validate(yaml.safe_load(text))


@pytest.mark.asyncio
async def test_engine_runs_layers_and_skips_disabled(tmp_path):
    calls: list[str] = []

    async def handler_a(ctx, params):
        calls.append("a")
        return {"ok": True}

    async def handler_b(ctx, params):
        calls.append("b")
        return {"ok": True}

    async def handler_c(ctx, params):
        calls.append("c")
        return {"ok": True}

    reg = NodeRegistry()
    reg.register("type_a", handler_a)
    reg.register("type_b", handler_b)
    reg.register("type_c", handler_c)

    p = tmp_path / "w.yaml"
    p.write_text(
        """
name: t
nodes:
  a: { type: type_a }
  b: { type: type_b, needs: [a], enabled: false }
  c: { type: type_c, needs: [a, b] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    result = await WorkflowEngine(reg).run(wf)
    assert result.status == "ok"
    assert result.node_results["a"].status == "ok"
    assert result.node_results["b"].status == "skipped"
    assert result.node_results["c"].status == "ok"
    assert calls == ["a", "c"]


@pytest.mark.asyncio
async def test_engine_fail_fast_stops_downstream(tmp_path):
    calls: list[str] = []

    async def fail_a(ctx, params):
        calls.append("a")
        raise RuntimeError("boom")

    async def handler_c(ctx, params):
        calls.append("c")
        return {}

    reg = NodeRegistry()
    reg.register("type_a", fail_a)
    reg.register("type_c", handler_c)

    p = tmp_path / "w.yaml"
    p.write_text(
        """
name: fail
nodes:
  a: { type: type_a }
  c: { type: type_c, needs: [a] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    result = await WorkflowEngine(reg, fail_fast=True).run(wf)
    assert result.status == "failed"
    assert result.node_results["a"].status == "failed"
    assert "c" not in result.node_results or result.node_results["c"].status != "ok"
    assert "c" not in calls


@pytest.mark.asyncio
async def test_engine_dry_run_skips_handlers(tmp_path):
    calls: list[str] = []

    async def handler_a(ctx, params):
        calls.append("a")
        return {}

    reg = NodeRegistry()
    reg.register("type_a", handler_a)
    p = tmp_path / "w.yaml"
    p.write_text(
        """
name: dry
nodes:
  a: { type: type_a }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    result = await WorkflowEngine(reg).run(wf, dry_run=True)
    assert result.status == "ok"
    assert result.node_results["a"].status == "dry_ok"
    assert calls == []

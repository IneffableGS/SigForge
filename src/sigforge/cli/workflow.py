from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from sigforge.cli.helpers import analysis_app
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.workflow.engine import WorkflowEngine
from sigforge.workflow.loader import list_workflows, load_workflow, validate_workflow_graph
from sigforge.workflow.nodes import build_default_registry


def resolve_workflows_dir(config_dir: str | Path = "config") -> Path:
    settings = load_sigforge_settings(config_dir)
    root = Path(config_dir)
    wf_dir = Path(settings.workflow.dir)
    if not wf_dir.is_absolute():
        wf_dir = root / wf_dir
    return wf_dir


def _workflow_path(name: str, workflows_dir: Path) -> Path:
    path = workflows_dir / f"{name}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"workflow not found: {path}")
    return path


def cmd_list(args: argparse.Namespace) -> int:
    wf_dir = resolve_workflows_dir()
    names = list_workflows(wf_dir)
    if args.json:
        print(json.dumps({"workflows": names, "dir": str(wf_dir)}, ensure_ascii=False, indent=2))
        return 0
    if not names:
        print(f"(no workflows in {wf_dir})")
        return 0
    for name in names:
        print(name)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    wf_dir = resolve_workflows_dir()
    path = _workflow_path(args.name, wf_dir)
    wf = load_workflow(path)
    validate_workflow_graph(wf)
    registry = build_default_registry()
    unknown = sorted(
        {
            f"{nid}:{node.type}"
            for nid, node in wf.nodes.items()
            if node.enabled and node.type not in registry.known_types()
        }
    )
    if unknown:
        print(f"FAIL: unknown node type(s): {', '.join(unknown)}")
        return 1
    if args.json:
        from sigforge.workflow.loader import topological_layers

        print(
            json.dumps(
                {
                    "name": wf.name,
                    "ok": True,
                    "layers": topological_layers(wf),
                    "nodes": list(wf.nodes),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"OK: {wf.name} ({len(wf.nodes)} nodes)")
    return 0


async def _run_workflow(args: argparse.Namespace) -> int:
    wf_dir = resolve_workflows_dir()
    path = _workflow_path(args.name, wf_dir)
    wf = load_workflow(path)
    validate_workflow_graph(wf)
    registry = build_default_registry()

    overrides: dict = {}
    if args.symbol:
        overrides["symbol"] = args.symbol
    if args.timeframe:
        overrides["timeframe"] = args.timeframe

    app = None if args.dry_run else analysis_app()
    engine = WorkflowEngine(registry, fail_fast=True)
    result = await engine.run(wf, overrides=overrides or None, dry_run=args.dry_run, app=app)

    if args.json:
        print(result.model_dump_json(indent=2))
    else:
        print(f"workflow={result.name} status={result.status} elapsed_ms={result.elapsed_ms:.0f}")
        for nid, nr in result.node_results.items():
            extra = f" error={nr.error}" if nr.error else ""
            print(f"  {nid}: {nr.status} ({nr.latency_ms:.0f}ms){extra}")
        if result.error:
            print(f"error: {result.error}")
    return 0 if result.status == "ok" else 1


def cmd_run(args: argparse.Namespace) -> int:
    return asyncio.run(_run_workflow(args))


def register_parsers(sub: argparse._SubParsersAction) -> None:
    wf = sub.add_parser("workflow", help="YAML DAG 编排（双轨；不替代 analyze/trade）")
    wf_sub = wf.add_subparsers(dest="workflow_command", required=True)

    lst = wf_sub.add_parser("list", help="列出 config/workflows 下的工作流")
    lst.add_argument("--json", action="store_true")

    val = wf_sub.add_parser("validate", help="校验 DAG（环 / 未知依赖 / 未知 type）")
    val.add_argument("name", help="工作流名称（不含 .yaml）")
    val.add_argument("--json", action="store_true")

    run = wf_sub.add_parser("run", help="执行工作流")
    run.add_argument("name", help="工作流名称（不含 .yaml）")
    run.add_argument("--symbol", default=None)
    run.add_argument("--timeframe", "-t", default=None)
    run.add_argument("--dry-run", action="store_true", help="只解析拓扑，不调外部 API")
    run.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "workflow":
        return None
    cmd = args.workflow_command
    if cmd == "list":
        return cmd_list(args)
    if cmd == "validate":
        return cmd_validate(args)
    if cmd == "run":
        return cmd_run(args)
    return 1

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.governance import checks  # noqa: F401  (populates REGISTRY)
from sigforge.governance.config import GovernanceConfig
from sigforge.governance.context import RepoContext
from sigforge.governance.evidence import write_evidence
from sigforge.governance.model import GovernanceError, MissingInputError
from sigforge.governance.runner import run_all


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m sigforge.governance")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run governance checks")
    check.add_argument("--check", action="append", default=None, dest="check_ids")
    check.add_argument("--format", choices=["text", "json"], default="text")
    check.add_argument("--output", type=Path, default=None)
    check.add_argument("--root", type=Path, default=Path("."))
    check.add_argument("--config", type=Path, default=None)
    baseline = sub.add_parser(
        "baseline", help="emit architecture baseline proposal for human approval"
    )
    baseline.add_argument("--output", type=Path, required=True)
    baseline.add_argument("--root", type=Path, default=Path("."))
    baseline.add_argument("--config", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "baseline":
        return _cmd_baseline(args)
    try:
        ctx = RepoContext.create(args.root, config_path=args.config)
        cfg = GovernanceConfig.load(ctx.config_path)
        report = run_all(ctx, cfg, check_ids=args.check_ids)
    except MissingInputError as exc:
        print(json.dumps({"verdict": "ERROR", "exit_code": 3, "error": str(exc)}))
        return 3
    except GovernanceError as exc:
        print(json.dumps({"verdict": "ERROR", "exit_code": 2, "error": str(exc)}))
        return 2
    if args.output is not None:
        write_evidence(report, Path(args.output))
    else:
        write_evidence(report, ctx.evidence_dir / report.run_id)
    if args.format == "json":
        print(json.dumps(report.to_dict(), sort_keys=True, indent=2))
    else:
        _print_text(report)
    return report.exit_code


def _cmd_baseline(args: object) -> int:  # noqa: ANN001
    from pathlib import Path as _Path

    import yaml

    from sigforge.governance.checks.architecture_boundary import _is_violation
    from sigforge.governance.config import GovernanceConfig
    from sigforge.governance.context import RepoContext
    from sigforge.governance.scan import collect_import_edges

    ctx = RepoContext.create(args.root, config_path=args.config)
    cfg = GovernanceConfig.load(ctx.config_path)
    edges = collect_import_edges(ctx.root / cfg.inputs["source_root"])
    violations = sorted(
        (s, d) for s, dsts in edges.items() for d in dsts if _is_violation(s, d)
    )
    proposal = {
        "architecture_baseline": {
            "generated_at": "PENDING_HUMAN_APPROVAL",
            "approved_at": None,
            "edges": [
                {
                    "src": s,
                    "dst": d,
                    "reason": "",
                    "owner": "",
                    "approved_id": "",
                }
                for s, d in violations
            ],
        }
    }
    _Path(args.output).write_text(
        yaml.safe_dump(proposal, sort_keys=False), encoding="utf-8"
    )
    print(f"baseline proposal written to {args.output} ({len(violations)} edges)")
    return 0


def _print_text(report: object) -> None:  # noqa: ANN001
    d = report.to_dict()
    print(
        f"run_id={d['run_id']} head={d['head_sha'][:12]} verdict={d['verdict']} "
        f"exit_code={d['exit_code']} warn_findings={d['warn_findings']}"
    )
    for cid, res in sorted(d["checks"].items()):
        print(
            f"  {cid}: {res['severity']} {res['verdict']} "
            f"findings={len(res['findings'])} pending={res['pending_reasons']}"
        )


def entry() -> None:
    raise SystemExit(main())

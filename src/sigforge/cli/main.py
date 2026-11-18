from __future__ import annotations

import argparse
import sys

from sigforge.core.config.bootstrap import bootstrap_env

from sigforge.cli import (
    alpha,
    admin,
    agent_cmd,
    analysis,
    bootstrap_measurement,
    candidate,
    decision_replay_cmd,
    factor,
    forecast,
    futures_measurement,
    indicators_cmd,
    paper,
    pilot,
    scan,
    tools,
    trace_cmd,
    trade,
    universe,
    workflow,
)

# Backward-compatible re-exports for tests and extensions
register_admin_parsers = admin.register_admin_parsers
dispatch_admin = admin.dispatch_admin


def main(argv: list[str] | None = None) -> int:
    bootstrap_env()
    from sigforge.cli.helpers import ensure_utf8_stdio

    ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        prog="sf",
        description="SigForge Analysis OS — analyze · forecast-train · forecast-walkforward · trade (+ admin tools)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    alpha.register_parsers(sub)
    analysis.register_parsers(sub)
    trade.register_parsers(sub)
    forecast.register_parsers(sub)
    factor.register_parsers(sub)
    scan.register_parsers(sub)
    candidate.register_parsers(sub)
    universe.register_parsers(sub)
    workflow.register_parsers(sub)
    paper.register_parsers(sub)
    pilot.register_parsers(sub)
    tools.register_parsers(sub)
    agent_cmd.register_parsers(sub)
    trace_cmd.register_parsers(sub)
    decision_replay_cmd.register_parsers(sub)
    bootstrap_measurement.register_parsers(sub)
    futures_measurement.register_parsers(sub)
    indicators_cmd.register_parsers(sub)

    admin_group = sub.add_parser("admin", help="运维：backtest / outcomes / forecast-eval / leaderboard / doctor")
    admin_sub = admin_group.add_subparsers(dest="admin_command", required=True)
    register_admin_parsers(admin_sub)

    # 向后兼容顶层别名
    register_admin_parsers(sub, legacy=True)

    args = parser.parse_args(argv)

    if args.command == "admin":
        return dispatch_admin(args)

    for module in (
        analysis,
        trade,
        forecast,
        factor,
        scan,
        candidate,
        universe,
        workflow,
        paper,
        pilot,
        tools,
        agent_cmd,
        alpha,
        trace_cmd,
        decision_replay_cmd,
        bootstrap_measurement,
        futures_measurement,
        indicators_cmd,
        admin,
    ):
        # getattr's default is evaluated eagerly: admin has only dispatch_legacy, so
        # `getattr(module, "dispatch_legacy", module.dispatch)` raised for every
        # top-level admin alias (sf live-gate, ops-gate, ...).
        dispatch = getattr(module, "dispatch_legacy", None) or module.dispatch
        code = dispatch(args.command, args)
        if code is not None:
            return code

    return 1


if __name__ == "__main__":
    sys.exit(main())

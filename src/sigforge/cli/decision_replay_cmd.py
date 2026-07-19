"""CLI: decision-replay — Decision Flow Replay (≠ replay-backtest / ≠ trace replay)."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path


def cmd_decision_replay(args: argparse.Namespace) -> int:
    """Assemble a read-only ReplayNarrative for a correlation_id."""
    from sigforge.application.decision_replay import run_decision_replay
    from sigforge.core.config.settings import AiRuntimeSettings
    from sigforge.layer4_decision.runtime.flags import resolve_m5_flags
    from sigforge.persistence.decision_ledger import DecisionLedger
    from sigforge.persistence.event_store import SQLiteEventStore
    from sigforge.persistence.replay.engine import ReplayEngine

    flags = resolve_m5_flags(AiRuntimeSettings())
    if not flags.replay_engine and not getattr(args, "force", False):
        print(
            "REPLAY_ENGINE disabled (SIGFORGE_REPLAY_ENGINE=0). "
            "Pass --force to run anyway for local inspection."
        )
        return 2

    db = Path(args.event_store)
    if not db.is_file():
        print(f"event store not found: {db}")
        return 1

    store = SQLiteEventStore(db)
    ledger = None
    if args.ledger:
        ledger_path = Path(args.ledger)
        if ledger_path.is_file():
            ledger = DecisionLedger(ledger_path)

    engine = ReplayEngine(store, ledger=ledger)
    narrative = asyncio.run(
        run_decision_replay(
            engine,
            correlation_id=args.correlation_id,
            include_ledger_view=bool(args.ledger),
        )
    )
    if args.json:
        print(json.dumps(narrative.model_dump(mode="json"), ensure_ascii=False, indent=2))
    else:
        print(
            f"decision-replay correlation_id={narrative.correlation_id} "
            f"steps={len(narrative.steps)} gaps={len(narrative.gaps)} "
            f"produces_facts={narrative.produces_facts} is_decision={narrative.is_decision}"
        )
        for node, ok in narrative.spine_coverage.items():
            print(f"  spine[{node}]={'ok' if ok else 'GAP'}")
        for gap in narrative.gaps[:10]:
            print(f"  gap: {gap.expected_spine_node} ({gap.reason})")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "decision-replay",
        help=(
            "Decision Flow Replay — assemble Narrative from EventStore "
            "(≠ OHLCV replay-backtest; ≠ analysis trace replay)"
        ),
    )
    p.add_argument("correlation_id", help="correlation_id / trace_id")
    p.add_argument(
        "--event-store",
        default="data/event_store.db",
        help="SQLite EventStore path",
    )
    p.add_argument("--ledger", default=None, help="Optional Decision Ledger db (read-only)")
    p.add_argument("--json", action="store_true")
    p.add_argument(
        "--force",
        action="store_true",
        help="Run even when SIGFORGE_REPLAY_ENGINE=0",
    )


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command == "decision-replay":
        return cmd_decision_replay(args)
    return None

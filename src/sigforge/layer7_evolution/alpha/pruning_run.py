# src/sigforge/layer7_evolution/alpha/pruning_run.py
from __future__ import annotations

import argparse
import json
import sqlite3
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.pruning import (
    GateSnapshot,
    PruningConfig,
    PruningVerdict,
    evaluate_pruning,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.schema import ConfigPatch

if TYPE_CHECKING:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

_SNAPSHOT_KIND = "alpha_gate_snapshot"
_STATUS_TARGET_FILE = "sigforge_alpha_status.yaml"


def load_gate_snapshots(ledger: EvaluationLedger) -> dict[str, list[GateSnapshot]]:
    """Read alpha_gate_snapshot rows from the ledger, grouped by hypothesis_id.

    Reads the ledger sqlite db directly (no kind-scan public method exists),
    following the ``optimizer_run._live_outcomes_from_ledger`` pattern. Rows are
    ordered by ``created_at`` ascending; grouping preserves that order.
    """
    with sqlite3.connect(ledger.db_path) as conn:
        rows = conn.execute(
            """
            SELECT trace_id, symbol, regime, payload, created_at
            FROM evaluation_entries
            WHERE kind = ?
            ORDER BY created_at ASC
            """,
            (_SNAPSHOT_KIND,),
        ).fetchall()

    grouped: dict[str, list[GateSnapshot]] = {}
    for _trace_id, _symbol, _regime, payload_json, created_at in rows:
        payload = json.loads(payload_json)
        hypothesis_id = str(payload.get("hypothesis_id", ""))
        if not hypothesis_id:
            continue
        status = str(payload.get("status", ""))
        snapshot = GateSnapshot(
            hypothesis_id=hypothesis_id,
            status=status,
            created_at=str(created_at),
        )
        grouped.setdefault(hypothesis_id, []).append(snapshot)

    return grouped


def run_pruning(
    ledger: EvaluationLedger,
    config: PruningConfig,
    *,
    registry: HypothesisRegistry | None = None,
    apply: bool = False,
) -> ConfigPatch:
    """Offline replay of gate history into a downgrade-only ConfigPatch proposal.

    Never writes any file. With ``apply=False`` (default) the returned patch has
    ``dry_run=True``. With ``apply=True`` the patch has ``dry_run=False`` to
    signal "if approved, downgrade these", but real persistence to
    ``sigforge_alpha_status.yaml`` is deferred until a consumer exists. Weight
    files and any frozen-zone config are never touched.
    """
    registry = registry or HypothesisRegistry()
    snapshots = load_gate_snapshots(ledger)
    verdicts = evaluate_pruning(snapshots, config)

    downgrades = [v.hypothesis_id for v in verdicts if v.should_downgrade]

    if not downgrades:
        return ConfigPatch(
            dry_run=True,
            message="no alpha meets downgrade threshold",
        )

    reasons = "; ".join(
        f"{v.hypothesis_id}: {v.reason}"
        for v in verdicts
        if v.should_downgrade
    )
    if apply:
        message = (
            f"would downgrade {len(downgrades)} alpha(s): {reasons} "
            "(apply 落盘待 sigforge_alpha_status.yaml 有消费者后实现)"
        )
    else:
        message = f"proposing downgrade for {len(downgrades)} alpha(s): {reasons}"

    return ConfigPatch(
        target_file=_STATUS_TARGET_FILE,
        downgrades=downgrades,
        dry_run=not apply,
        message=message,
    )


def render_pruning_report(verdicts: list[PruningVerdict]) -> str:
    """Standalone plain-text report; one line per hypothesis. Does not touch report.py."""
    if not verdicts:
        return "no hypotheses with gate snapshots"

    lines = ["hypothesis_id | kill_count | sample | downgrade | reason"]
    for v in verdicts:
        lines.append(
            f"{v.hypothesis_id} | {v.kill_count} | {v.sample_in_window} | "
            f"{v.should_downgrade} | {v.reason}"
        )
    return "\n".join(lines)


def _build_config(args: argparse.Namespace) -> PruningConfig:
    config = PruningConfig()
    if args.window is not None:
        config.window = args.window
    if args.min_kill is not None:
        config.min_kill_count = args.min_kill
    if args.kill_ratio is not None:
        config.kill_ratio = args.kill_ratio
    return config


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Offline continuous alpha pruning (downgrade-only, dry-run by default).",
    )
    parser.add_argument("--ledger", required=True, help="path to evaluation ledger sqlite db")
    parser.add_argument("--apply", action="store_true", help="mark patch dry_run=False (no file write)")
    parser.add_argument("--window", type=int, default=None, help="rolling window size")
    parser.add_argument("--min-kill", type=int, default=None, help="minimum kill count to downgrade")
    parser.add_argument("--kill-ratio", type=float, default=None, help="kill ratio threshold [0-1]")
    args = parser.parse_args()

    from sigforge.layer7_evolution.ledger import EvaluationLedger

    ledger = EvaluationLedger(args.ledger)
    config = _build_config(args)

    snapshots = load_gate_snapshots(ledger)
    verdicts = evaluate_pruning(snapshots, config)
    print(render_pruning_report(verdicts))

    patch = run_pruning(ledger, config, apply=args.apply)
    print(patch.model_dump())


if __name__ == "__main__":
    main()
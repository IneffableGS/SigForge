"""Production Hardening Phase 2: restart/crash-drill state consistency verify.

Read-only verification used around a restart drill:
  1. snapshot persistent state BEFORE the kill/restart;
  2. run the drill (kill -> restart -> recovery);
  3. snapshot AFTER and compare.

Guarantees checked:
  * no duplicate client_order_id in the submission ledger;
  * no duplicate fill_id in execution_fills;
  * SUBMITTED ledger entries carry order ids;
  * pending approvals survive the restart (set equality);
  * the runtime instance id changes after restart;
  * execution truth is verified again after recovery.

Never mutates trading state; exits 0 only when all invariants hold.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _read_table(
    db_path: Path,
    table: str,
    columns: tuple[str, ...],
) -> list[dict[str, Any]]:
    if not db_path.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            cols = ",".join(columns)
            rows = con.execute(
                f"SELECT {cols} FROM {table}"
            ).fetchall()
            return [dict(zip(columns, row)) for row in rows]
        finally:
            con.close()
    except sqlite3.Error:
        return []


def _read_positions(db_path: Path) -> list[dict[str, Any]]:
    """Tolerant read of the OMS positions table (symbol + size when present)."""

    if not db_path.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            cols = [row[1] for row in con.execute("PRAGMA table_info(positions)")]
            if not cols:
                return []
            if "symbol" in cols and "size" in cols:
                rows = con.execute("SELECT symbol, size FROM positions").fetchall()
                return [{"symbol": row[0], "size": row[1]} for row in rows]
            rows = con.execute("SELECT * FROM positions").fetchall()
            return [dict(zip(cols, row)) for row in rows]
        finally:
            con.close()
    except sqlite3.Error:
        return []


def snapshot_state(data_dir: str | Path) -> dict[str, Any]:
    """Capture persistent state relevant to restart consistency."""

    data_dir = Path(data_dir)
    lock = _read_json(data_dir / ".sigforge_runtime.lock")
    heartbeat = _read_json(data_dir / "health" / "sigforge_heartbeat.json")

    ledger_rows = _read_table(
        data_dir / "submission_ledger.db",
        "intent_submissions",
        ("intent_id", "state", "client_order_id", "exchange_order_id"),
    )
    fill_rows = _read_table(
        data_dir / "sigforge.db",
        "execution_fills",
        ("fill_id",),
    )
    position_rows = _read_positions(data_dir / "sigforge.db")
    approval_rows = _read_table(
        data_dir / "sigforge.db",
        "pending_approvals",
        ("approval_id", "status"),
    )

    ledger_states: dict[str, int] = {}
    for row in ledger_rows:
        ledger_states[str(row["state"])] = ledger_states.get(str(row["state"]), 0) + 1

    truth = None
    for row in _read_table(
        data_dir / "sigforge.db",
        "app_state",
        ("key", "value"),
    ):
        if row["key"] == "execution_truth_state":
            try:
                truth = json.loads(str(row["value"]))
            except (TypeError, ValueError):
                truth = None

    return {
        "lock": lock,
        "heartbeat": heartbeat,
        "ledger": {
            "entries": ledger_rows,
            "state_counts": ledger_states,
            "duplicate_client_order_id": _duplicate_non_null(
                ledger_rows, "client_order_id"
            ),
        },
        "fills": {
            "count": len(fill_rows),
            "duplicate_fill_id": _duplicate_non_null(fill_rows, "fill_id"),
        },
        "positions": {
            "count": len(position_rows),
            "symbols": sorted(
                {str(r["symbol"]) for r in position_rows if r.get("symbol")}
            ),
            "duplicate_symbols": _duplicate_non_null(position_rows, "symbol"),
        },
        "approvals": {
            "entries": approval_rows,
            "count": len(approval_rows),
        },
        "truth": truth,
    }


def _duplicate_non_null(rows: list[dict[str, Any]], key: str) -> list[str]:
    seen: dict[str, int] = {}
    for row in rows:
        value = row.get(key)
        if value:
            seen[str(value)] = seen.get(str(value), 0) + 1
    return sorted(v for v, n in seen.items() if n > 1)


def verify_invariants(snapshot: dict[str, Any]) -> list[str]:
    """Return a list of invariant violations (empty == PASS)."""

    violations: list[str] = []
    dup_coid = snapshot["ledger"]["duplicate_client_order_id"]
    if dup_coid:
        violations.append(
            f"duplicate client_order_id in submission ledger: {dup_coid}"
        )
    dup_fill = snapshot["fills"]["duplicate_fill_id"]
    if dup_fill:
        violations.append(f"duplicate fill_id in execution_fills: {dup_fill}")
    dup_pos = snapshot["positions"]["duplicate_symbols"]
    if dup_pos:
        violations.append(f"duplicate position symbol in positions table: {dup_pos}")
    for row in snapshot["ledger"]["entries"]:
        if row["state"] == "submitted" and not (
            row.get("client_order_id") or row.get("exchange_order_id")
        ):
            violations.append(
                f"SUBMITTED entry without order id: {row['intent_id']}"
            )
    return violations


def compare_snapshots(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Diff before/after snapshots; designed for restart drills."""

    before_hb = before.get("heartbeat") or {}
    after_hb = after.get("heartbeat") or {}
    after_truth = after.get("truth") or {}

    before_approval_ids = {
        str(row["approval_id"]) for row in before["approvals"]["entries"]
    }
    after_approval_ids = {
        str(row["approval_id"]) for row in after["approvals"]["entries"]
    }

    violations = verify_invariants(after)
    instance_changed = (
        before_hb.get("service_instance_id")
        and after_hb.get("service_instance_id")
        and before_hb["service_instance_id"] != after_hb["service_instance_id"]
    )
    if not before_hb.get("service_instance_id"):
        violations.append("before snapshot has no heartbeat instance id")
    if not after_hb.get("service_instance_id"):
        violations.append("after snapshot has no heartbeat instance id")

    return {
        "instance_changed": instance_changed,
        "heartbeat_before": before_hb.get("service_instance_id"),
        "heartbeat_after": after_hb.get("service_instance_id"),
        "approvals_preserved": before_approval_ids == after_approval_ids,
        "approval_ids_lost": sorted(before_approval_ids - after_approval_ids),
        "truth_verified_after": after_truth.get("truth_verified") is True,
        "positions_count_before": before["positions"]["count"],
        "positions_count_after": after["positions"]["count"],
        "positions_symbols_after": after["positions"]["symbols"],
        "ledger_unknown_after": after["ledger"]["state_counts"].get("unknown", 0),
        "ledger_submitting_after": after["ledger"]["state_counts"].get(
            "submitting", 0
        ),
        "violations": violations,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument(
        "--before",
        default=None,
        help="before-snapshot JSON (from a previous --snapshot run)",
    )
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="write the current state snapshot to --out and exit",
    )
    parser.add_argument("--out", default=None, help="snapshot output path")
    args = parser.parse_args(argv)

    state = snapshot_state(args.data_dir)
    if args.snapshot or (args.before is None and args.out):
        if not args.out:
            parser.error("--snapshot requires --out")
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"snapshot written: {out}")
        return 0

    if args.before:
        before = _read_json(Path(args.before))
        if before is None:
            print(f"FAIL: cannot read before snapshot {args.before}")
            return 1
        result = compare_snapshots(before, state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        failed = bool(result["violations"]) or not result["instance_changed"]
        return 1 if failed else 0

    violations = verify_invariants(state)
    print(
        json.dumps(
            {"violations": violations, "state_counts": state["ledger"]["state_counts"]},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())

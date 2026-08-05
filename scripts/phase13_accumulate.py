"""EP1 Phase 13: real OOS data accumulation automation (data-only, no decisions).

Pipeline per run:

    Binance closed 4h bars
        -> phase13 OHLCV backfill (data/ohlcv_history_phase13.db)
        -> phase13 factor panel rebuild (data/factor_panel_phase13.db)
        -> read-only integrity audit
        -> read-only OOS readiness report
        -> data/phase13_accumulation_status.json + NDJSON log

Hard safety boundary (see EP1 Phase 13 design):
  * writes ONLY the two phase13 databases plus the status/log artifacts;
  * never opens alpha_cycle.db / alpha_lifecycle.db / sigforge_evaluation.db
    for writing and never invokes any research/claim command;
  * readiness is a DATA PREPARATION status only - it never means validation,
    an ADVANCED cycle, or Alpha Validity.

Exit codes:
  0 = success (data updated + integrity + canonical guards passed)
  2 = retryable failure (network/API during backfill; panel untouched)
  3 = integrity/canonical anomaly or unrecoverable error (no auto-fix;
      previous successful status artifact is preserved)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer2_factor.backfill import backfill_ohlcv_history, end_cutoff_ms
from sigforge.layer2_factor.ohlcv_history import OhlcvHistoryStore
from sigforge.layer2_factor.panel import build_factor_panel
from sigforge.layer2_factor.store import FactorPanelStore

# ---------------------------------------------------------------------------
# Phase 13 constants (approved design; no magic numbers)
# ---------------------------------------------------------------------------

# H06 (Phase 13 real hypothesis) canonical approval timestamp.
APPROVAL_TIMESTAMP = "2026-08-05T08:06:00.328129+00:00"

REQUIRED_WINDOW_DAYS = 210
REQUIRED_INDEPENDENT_WINDOWS = 3
# 3 independent 210-ts windows -> 630 post-approval timestamps minimum.
REQUIRED_TOTAL_POST_APPROVAL_TS = (
    REQUIRED_WINDOW_DAYS * REQUIRED_INDEPENDENT_WINDOWS
)
# Factor construction needs a few fully-closed prior bars (ret_24h uses 7
# closes); this buffer keeps pre-approval context available for PIT factors.
PRE_APPROVAL_CONTEXT_BARS = 60
# Slack for API pagination / a few missed ticks; longer outages self-heal
# because the fetch window slides and the store is cumulative.
RECOVERY_HEADROOM_BARS = 10

# Backfill span covers 630 post-approval bars + context + recovery headroom.
TARGET_BARS = (
    REQUIRED_TOTAL_POST_APPROVAL_TS
    + PRE_APPROVAL_CONTEXT_BARS
    + RECOVERY_HEADROOM_BARS
)

TIMEFRAME = "4h"
BAR_SECONDS = 4 * 3600

OHLCV_DB_NAME = "ohlcv_history_phase13.db"
PANEL_DB_NAME = "factor_panel_phase13.db"
STATUS_NAME = "phase13_accumulation_status.json"
LOG_NAME = "phase13_accumulation.ndjson"

# Phase 10 immutable baseline (read-only guard; never written by this script).
PHASE10_FILES = (
    (
        "phase10_r1/sigforge_evaluation.db",
        "156ab57db11cc415bcbc4f3a3e39a9de3a052324df535e5b6550d0507cc148d9",
    ),
    (
        "phase10_r1/alpha_lifecycle.db",
        "1a376e9ca6da68a6dfd60df7ef77e949e563d4750f8eed39aa701c858a58be94",
    ),
    (
        "factor_panel_phase10.db",
        "5b91f0d8d7cf6df85d3abf0f5720462c81be6d4ed8f90301619a3d2008718f53",
    ),
)

# Canonical claim-plane files whose mtime must not change during a run.
CANONICAL_MTIME_NAMES = ("alpha_lifecycle.db", "sigforge_evaluation.db")
CYCLE_DB_NAME = "alpha_cycle.db"

EXIT_OK = 0
EXIT_RETRYABLE = 2
EXIT_GUARD = 3

ALLOWED_WRITE_NAMES = (
    OHLCV_DB_NAME,
    PANEL_DB_NAME,
    STATUS_NAME,
    LOG_NAME,
)
CANONICAL_DENIED_NAMES = (
    CYCLE_DB_NAME,
    "alpha_lifecycle.db",
    "sigforge_evaluation.db",
)


class Phase13GuardError(RuntimeError):
    """Raised when a write path violates the phase13 boundary."""


def _parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def closed_bar_cutoff(now: datetime | None = None) -> str:
    """ISO start-ms of the last fully-closed 4h bar (BAR-1 boundary)."""
    return datetime.fromtimestamp(
        end_cutoff_ms(now=now, timeframe=TIMEFRAME) / 1000, tz=timezone.utc
    ).isoformat()


def classify_readiness(post_approval_ts_count: int) -> str:
    """Data-readiness tier from the number of post-approval timestamps."""
    if post_approval_ts_count >= REQUIRED_TOTAL_POST_APPROVAL_TS:
        return "CYCLE_3_READY"
    if post_approval_ts_count >= REQUIRED_WINDOW_DAYS * 2:
        return "CYCLE_2_READY"
    if post_approval_ts_count >= REQUIRED_WINDOW_DAYS:
        return "CYCLE_1_READY"
    return "NOT_READY"


def compute_readiness(
    distinct_ts: list[str],
    approval_timestamp: str,
    *,
    window_days: int = REQUIRED_WINDOW_DAYS,
    independent_windows: int = REQUIRED_INDEPENDENT_WINDOWS,
) -> dict:
    """Readiness snapshot; only panel ts strictly after approval qualify."""
    approval = _parse_dt(approval_timestamp)
    post = [t for t in distinct_ts if _parse_dt(t) > approval]
    required_total = window_days * independent_windows
    return {
        "approval_timestamp": approval_timestamp,
        "latest_closed_bar": distinct_ts[-1] if distinct_ts else None,
        "total_distinct_ts": len(distinct_ts),
        "post_approval_ts_count": len(post),
        "required_window_days": window_days,
        "required_independent_windows": independent_windows,
        "required_total_post_approval_ts": required_total,
        "independent_windows_available": len(post) // window_days,
        "readiness": classify_readiness(len(post)),
    }


def remaining_bars(post_approval_ts_count: int) -> tuple[int, int, int]:
    c1 = max(0, REQUIRED_WINDOW_DAYS - post_approval_ts_count)
    c2 = max(0, REQUIRED_WINDOW_DAYS * 2 - post_approval_ts_count)
    c3 = max(0, REQUIRED_WINDOW_DAYS * 3 - post_approval_ts_count)
    return c1, c2, c3


def assert_write_allowed(path: Path, allowed: set[Path], denied: set[Path]) -> None:
    resolved = path.resolve()
    if resolved in {d.resolve() for d in denied}:
        raise Phase13GuardError(f"denied write path: {path}")
    if resolved not in {a.resolve() for a in allowed}:
        raise Phase13GuardError(f"write path not allowed: {path}")


def startup_guard(data_dir: Path, phase10_root: Path, status_out: Path, log_out: Path) -> list[str]:
    problems: list[str] = []
    allowed = {data_dir / name for name in ALLOWED_WRITE_NAMES}
    denied = {data_dir / name for name in CANONICAL_DENIED_NAMES}
    for rel, _expected in PHASE10_FILES:
        denied.add(phase10_root / rel)
    denied.add(data_dir / "claim_submissions")
    overlap = allowed & denied
    if overlap:
        problems.append(f"allow_deny_overlap:{sorted(str(p) for p in overlap)}")
    for p in (status_out, log_out):
        if p.parent != data_dir and data_dir not in p.parents:
            problems.append(f"artifact_outside_data_dir:{p}")
    return problems


def check_integrity(
    store: OhlcvHistoryStore,
    panel_db: Path,
    closed_cutoff_iso: str,
    universe: dict,
) -> tuple[bool, list[str]]:
    """Read-only integrity audit. Violations are never auto-fixed."""
    violations: list[str] = []
    if store.duplicate_keys() != 0:
        violations.append("duplicate_keys")

    # 4h bar continuity per symbol (gaps are recorded, never patched).
    for symbol in universe.get("symbols", []):
        rows = store.load_window(
            exchange=universe.get("exchange", "binance"),
            symbol=symbol,
            timeframe=TIMEFRAME,
            start_ts="1970-01-01T00:00:00+00:00",
            end_ts="2999-01-01T00:00:00+00:00",
        )
        if len(rows) < 2:
            continue
        prev = _parse_dt(rows[0]["ts"])
        for row in rows[1:]:
            cur = _parse_dt(row["ts"])
            if abs((cur - prev).total_seconds() - BAR_SECONDS) > 1:
                violations.append(
                    f"bar_gap:{symbol}:{prev.isoformat()}->{cur.isoformat()}"
                )
            prev = cur

    con = sqlite3.connect(f"file:{panel_db}?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    dup_factor_keys = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT ts || '|' || exchange || '|' || "
        "symbol || '|' || factor_id) FROM factor_values"
    ).fetchone()[0]
    if dup_factor_keys != 0:
        violations.append("factor_duplicate_ts")
    ts_rows = [r[0] for r in con.execute(
        "SELECT DISTINCT ts FROM factor_values ORDER BY ts"
    )]
    parsed = [_parse_dt(t) for t in ts_rows]
    if any(parsed[i] >= parsed[i + 1] for i in range(len(parsed) - 1)):
        violations.append("ts_not_monotonic")
    if parsed:
        cutoff = _parse_dt(closed_cutoff_iso)
        if parsed[-1] > cutoff:
            violations.append(
                f"latest_after_closed_cutoff:{parsed[-1].isoformat()}>{cutoff.isoformat()}"
            )
    con.close()
    return (not violations, violations)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_mtimes(data_dir: Path) -> dict[str, int | None]:
    return {
        name: ((data_dir / name).stat().st_mtime_ns if (data_dir / name).exists() else None)
        for name in CANONICAL_MTIME_NAMES
    }


def canonical_guard(
    phase10_entries: list[tuple[str, str]],
    phase10_root: Path,
    mtime_before: dict[str, int | None],
    mtime_after: dict[str, int | None],
    cycle_before: bool,
    cycle_after: bool,
) -> tuple[bool, dict]:
    """Read-only guard proving the run never touched canonical state."""
    problems: list[str] = []
    hash_status = "MATCH"
    for rel, expected in phase10_entries:
        path = phase10_root / rel
        if not path.exists():
            problems.append(f"phase10_missing:{rel}")
            hash_status = "MISSING"
        elif _sha256(path) != expected.lower():
            problems.append(f"phase10_hash_changed:{rel}")
            hash_status = "CHANGED"
    for name in mtime_before:
        if mtime_before[name] is not None and mtime_after.get(name) != mtime_before[name]:
            problems.append(f"canonical_mtime_changed:{name}")
    if cycle_after and not cycle_before:
        problems.append("cycle_db_created")
    ok = not problems
    details = {
        "phase10_hash_status": hash_status,
        "canonical_touched": not ok,
        "cycle_db_exists_before": cycle_before,
        "cycle_db_exists_after": cycle_after,
        "problems": problems,
    }
    return ok, details


def append_ndjson(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def write_status(path: Path, status: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(status, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Phase 13 OOS data accumulation (data-only; no research decisions)"
    )
    parser.add_argument("--data-dir", default=None, help="phase13 data dir (default: repo/data)")
    parser.add_argument("--status-out", default=None, help="status artifact path")
    parser.add_argument("--log-out", default=None, help="NDJSON log path")
    parser.add_argument("--universe-file", default=None, help="frozen universe contract json")
    parser.add_argument("--approval-timestamp", default=APPROVAL_TIMESTAMP)
    parser.add_argument("--target-bars", type=int, default=TARGET_BARS)
    parser.add_argument("--phase10-root", default=None, help="dir containing Phase 10 baseline files")
    return parser.parse_args(argv)


def _fail(
    log_out: Path,
    run_ts: str,
    approval_ts: str,
    code: int,
    message: str,
    *,
    run_id: str,
    stage: str,
) -> int:
    append_ndjson(
        log_out,
        {
            "schema_version": 1,
            "run_id": run_id,
            "run_timestamp": run_ts,
            "approval_timestamp": approval_ts,
            "exit_code": code,
            "stage": stage,
            "error": message,
        },
    )
    print(f"phase13_accumulate: exit={code} error={message}")
    return code


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    repo_root = Path(__file__).resolve().parents[1]
    data_dir = Path(args.data_dir) if args.data_dir else repo_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    phase10_root = Path(args.phase10_root) if args.phase10_root else repo_root / "data"
    universe_file = (
        Path(args.universe_file)
        if args.universe_file
        else repo_root / "data" / "universe" / "binance_spot_v1.json"
    )
    status_out = Path(args.status_out) if args.status_out else data_dir / STATUS_NAME
    log_out = Path(args.log_out) if args.log_out else data_dir / LOG_NAME
    approval_ts = args.approval_timestamp or APPROVAL_TIMESTAMP

    run_ts = datetime.now(timezone.utc).isoformat()
    run_id = str(uuid.uuid4())
    universe = json.loads(universe_file.read_text(encoding="utf-8"))
    ohlcv_db = data_dir / OHLCV_DB_NAME
    panel_db = data_dir / PANEL_DB_NAME

    guard_problems = startup_guard(data_dir, phase10_root, status_out, log_out)
    if guard_problems:
        return _fail(
            log_out, run_ts, approval_ts, EXIT_GUARD,
            f"startup guard: {guard_problems}",
            run_id=run_id, stage="startup_guard",
        )
    allowed = {data_dir / name for name in ALLOWED_WRITE_NAMES}
    denied = {data_dir / name for name in CANONICAL_DENIED_NAMES}
    for rel, _expected in PHASE10_FILES:
        denied.add(phase10_root / rel)
    denied.add(data_dir / "claim_submissions")
    assert_write_allowed(ohlcv_db, allowed, denied)
    assert_write_allowed(panel_db, allowed, denied)

    # Read-only pre-snapshot of canonical state.
    mtime_before = _snapshot_mtimes(data_dir)
    cycle_before = (data_dir / CYCLE_DB_NAME).exists()

    # 1) Backfill (BAR-1 closed bars only; idempotent upsert).
    try:
        store = OhlcvHistoryStore(ohlcv_db)
        backfill_summary = backfill_ohlcv_history(
            store,
            universe=universe,
            market_type=universe["market_type"],
            testnet=universe["testnet"],
            target_bars=args.target_bars,
        )
    except Exception as exc:  # network/API failure: retryable, panel untouched
        return _fail(
            log_out, run_ts, approval_ts, EXIT_RETRYABLE,
            f"backfill failed: {exc}", run_id=run_id, stage="backfill",
        )

    # 2) Factor panel rebuild (idempotent full rebuild from the raw store).
    try:
        panel_summary = build_factor_panel(
            store, FactorPanelStore(panel_db), universe=universe
        )
    except Exception as exc:
        return _fail(
            log_out, run_ts, approval_ts, EXIT_GUARD,
            f"panel rebuild failed: {exc}", run_id=run_id, stage="panel",
        )

    # 3) Readiness (read-only).
    con = sqlite3.connect(f"file:{panel_db}?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    distinct_ts = [r[0] for r in con.execute(
        "SELECT DISTINCT ts FROM factor_values ORDER BY ts"
    )]
    con.close()
    readiness = compute_readiness(distinct_ts, approval_ts)
    c1, c2, c3 = remaining_bars(readiness["post_approval_ts_count"])
    dup_keys = store.duplicate_keys()
    con2 = sqlite3.connect(f"file:{panel_db}?mode=ro", uri=True)
    con2.execute("PRAGMA query_only=ON")
    try:
        factor_dup = con2.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT ts || '|' || exchange || '|' || "
            "symbol || '|' || factor_id) FROM factor_values"
        ).fetchone()[0]
        ts_rows = [r[0] for r in con2.execute("SELECT DISTINCT ts FROM factor_values ORDER BY ts")]
        parsed = [_parse_dt(t) for t in ts_rows]
        monotonic_ok = all(parsed[i] < parsed[i + 1] for i in range(len(parsed) - 1))
    finally:
        con2.close()

    # 4) Integrity audit (never auto-fixes).
    closed_cutoff = backfill_summary["requested_until_iso"]
    ok_int, violations = check_integrity(store, panel_db, closed_cutoff, universe)
    if not ok_int:
        return _fail(
            log_out, run_ts, approval_ts, EXIT_GUARD,
            f"integrity violations: {violations}",
            run_id=run_id, stage="integrity",
        )

    # 5) Canonical protection (read-only guard).
    mtime_after = _snapshot_mtimes(data_dir)
    cycle_after = (data_dir / CYCLE_DB_NAME).exists()
    ok_can, guard_details = canonical_guard(
        list(PHASE10_FILES),
        phase10_root,
        mtime_before,
        mtime_after,
        cycle_before,
        cycle_after,
    )
    if not ok_can:
        return _fail(
            log_out, run_ts, approval_ts, EXIT_GUARD,
            f"canonical guard: {guard_details}",
            run_id=run_id, stage="canonical",
        )

    # 6) Success artifact (only after every guard passed).
    files_touched = [str(ohlcv_db), str(panel_db), str(status_out), str(log_out)]
    for f in files_touched:
        assert_write_allowed(Path(f), allowed, denied)
    status = {
        "schema_version": 1,
        "run_id": run_id,
        "run_timestamp": run_ts,
        "stage": "complete",
        "approval_timestamp": approval_ts,
        "latest_closed_bar": readiness["latest_closed_bar"],
        "total_distinct_ts": readiness["total_distinct_ts"],
        "post_approval_ts_count": readiness["post_approval_ts_count"],
        "required_window_days": readiness["required_window_days"],
        "required_independent_windows": readiness["required_independent_windows"],
        "required_total_post_approval_ts": readiness["required_total_post_approval_ts"],
        "independent_windows_available": readiness["independent_windows_available"],
        "readiness": readiness["readiness"],
        "C1_remaining": c1,
        "C2_remaining": c2,
        "C3_remaining": c3,
        "backfill_result": {
            "ok": True,
            "rows_fetched": backfill_summary.get("rows_fetched"),
            "rows_written": backfill_summary.get("rows_written"),
            "skipped_incomplete": backfill_summary.get("rows_skipped_incomplete"),
        },
        "panel_result": {
            "ok": True,
            "symbols_with_data": panel_summary.get("symbols_with_data"),
            "symbols_total": panel_summary.get("symbols_total"),
            "total_factor_ts": panel_summary.get("total_factor_ts"),
        },
        "duplicate_keys": dup_keys + factor_dup,
        "monotonicity_status": "OK" if monotonic_ok else "VIOLATION",
        "pit_violation_count": len(panel_summary.get("pit_violations", [])),
        "universe_fingerprint": backfill_summary.get("fingerprint", ""),
        "coverage": f"{panel_summary.get('symbols_with_data')}/{panel_summary.get('symbols_total')}",
        "backfill_summary": backfill_summary,
        "panel_summary": panel_summary,
        "pit_violations": list(panel_summary.get("pit_violations", [])),
        "phase10_hash_status": guard_details["phase10_hash_status"],
        "canonical_touched": False,
        "cycle_db_exists_before": guard_details["cycle_db_exists_before"],
        "cycle_db_exists_after": guard_details["cycle_db_exists_after"],
        "files_touched": files_touched,
        "exit_code": EXIT_OK,
    }
    write_status(status_out, status)
    append_ndjson(log_out, status)

    print(
        "phase13_accumulate: exit=0 "
        f"distinct_ts={status['total_distinct_ts']} "
        f"post_approval_ts={status['post_approval_ts_count']} "
        f"readiness={status['readiness']} "
        f"phase10={status['phase10_hash_status']} canonical_touched=False"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

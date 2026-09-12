"""Append-only evidence store for Production E2E simulation runs.

Engineering evidence only. A run is an independent directory
(``data/simulation_runs/<simulation_run_id>/``) holding:

    run.json          chain identity (run id, git SHA, input/chain/evidence fingerprints)
    stages.jsonl      append-only stage records (one line per stage, single-shot)
    stage_XX_*.json   immutable per-stage snapshot incl. payload
    verdict.json      SIMULATION_PASS | SIMULATION_FAIL (written once)

Nothing here touches production state: the simulation's own storage directory
is passed in by the caller, so approvals/orders/fills stay inside the run.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_ROOT = ROOT / "data" / "simulation_runs"

REQUIRED_STAGES: tuple[str, ...] = (
    "INPUT",
    "TRADE_INTENT",
    "POLICY",
    "RISK",
    "ORDER_COMMAND",
    "OMS",
    "EXECUTION",
    "LEDGER",
    "RECONCILIATION",
    "TCA",
    "VERDICT",
)
STAGE_STATUSES: tuple[str, ...] = ("PASS", "FAIL", "DENY", "SKIPPED")
VERDICTS: tuple[str, ...] = ("SIMULATION_PASS", "SIMULATION_FAIL")
_STAGE_FILES = {
    stage: f"stage_{index:02d}_{stage.lower()}.json"
    for index, stage in enumerate(REQUIRED_STAGES, start=1)
}


def canonical(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    )


def fingerprint(payload: Any) -> str:
    """Deterministic sha256 over a canonical JSON projection."""
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def stage_file(stage: str) -> str:
    return _STAGE_FILES[stage]


def git_head_sha(root: Path = ROOT) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(root),
            capture_output=True, text=True, timeout=30, check=False,
        )
    except OSError:
        return "unknown"
    return out.stdout.strip() or "unknown"


def is_dirty(root: Path = ROOT) -> bool:
    """True when the worktree has changes (recorded, never treated as failure)."""
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"], cwd=str(root),
            capture_output=True, text=True, timeout=30, check=False,
        )
    except OSError:
        return True
    return bool(out.stdout.strip())


def chain_projection(stages: list[dict]) -> list[dict]:
    return [
        {
            "stage": s["stage"],
            "status": s["status"],
            "input_fingerprint": s["input_fingerprint"],
            "output_fingerprint": s["output_fingerprint"],
        }
        for s in stages
    ]


def chain_fingerprint(stages: list[dict]) -> str:
    return fingerprint(chain_projection(stages))


def _read_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def evidence_fingerprint(run_dir: Path) -> str:
    """Deterministic fingerprint over the published artifacts of one run.

    Volatile per-run identity (run id, created_at, timestamps) is deliberately
    excluded: identical input + parameters + code must fingerprint identically
    so two replays can be compared without requiring the same UUID.
    """
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    verdict_path = run_dir / "verdict.json"
    verdict = (
        json.loads(verdict_path.read_text(encoding="utf-8")).get("verdict")
        if verdict_path.is_file()
        else None
    )
    return fingerprint(
        {
            "scope": run.get("scope"),
            "input_fingerprint": run.get("input_fingerprint"),
            "chain_fingerprint": run.get("chain_fingerprint"),
            "git_head_sha": run.get("git_head_sha"),
            "verdict": verdict,
        }
    )


class SimulationRun:
    """One independent simulation run directory (append-only)."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.run_id = self.path.name

    # -- reading ------------------------------------------------------------
    @property
    def run_json(self) -> dict:
        return json.loads((self.path / "run.json").read_text(encoding="utf-8"))

    def stages(self) -> list[dict]:
        return _read_jsonl(self.path / "stages.jsonl")

    def verdict(self) -> str | None:
        path = self.path / "verdict.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8")).get("verdict")

    def stage_snapshot(self, stage: str) -> dict | None:
        path = self.path / stage_file(stage)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    # -- writing ------------------------------------------------------------
    def append_stage(
        self,
        *,
        stage: str,
        status: str,
        reason: str,
        input_fingerprint: str,
        output_fingerprint: str,
        payload: dict,
        volatile: dict | None = None,
    ) -> dict:
        if stage not in REQUIRED_STAGES:
            raise ValueError(f"unknown stage: {stage}")
        if status not in STAGE_STATUSES:
            raise ValueError(f"invalid stage status: {status}")
        if stage in {s["stage"] for s in self.stages()}:
            raise ValueError(f"stage already recorded (append-only): {stage}")
        record = {
            "stage": stage,
            "status": status,
            "reason": reason,
            "input_fingerprint": input_fingerprint,
            "output_fingerprint": output_fingerprint,
            "at": datetime.now(timezone.utc).isoformat(),
            "git_head_sha": self.run_json["git_head_sha"],
        }
        with (self.path / "stages.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        # ``payload`` must be deterministic (it is what gets fingerprinted);
        # per-run ids/timestamps belong in ``volatile``.
        snapshot = {**record, "payload": payload, "volatile": volatile or {}}
        (self.path / stage_file(stage)).write_text(
            json.dumps(snapshot, indent=2, default=str), encoding="utf-8"
        )
        return record

    def write_verdict(self, verdict: str) -> None:
        if verdict not in VERDICTS:
            raise ValueError(
                f"simulation verdict must be one of {VERDICTS}, got {verdict!r}"
            )
        path = self.path / "verdict.json"
        if path.exists():
            raise ValueError("verdict already written (write-once)")
        path.write_text(
            json.dumps(
                {"verdict": verdict, "at": datetime.now(timezone.utc).isoformat()},
                indent=2,
            ),
            encoding="utf-8",
        )
        stages = self.stages()
        doc = self.run_json
        doc["chain_fingerprint"] = chain_fingerprint(stages)
        (self.path / "run.json").write_text(
            json.dumps(doc, indent=2), encoding="utf-8"
        )
        doc["evidence_fingerprint"] = evidence_fingerprint(self.path)
        (self.path / "run.json").write_text(
            json.dumps(doc, indent=2), encoding="utf-8"
        )


class SimulationRunStore:
    """Creates and loads independent simulation runs under one root."""

    def __init__(self, root: Path | str = DEFAULT_ROOT) -> None:
        self.root = Path(root)

    def create(self, *, run_id: str | None = None, input_payload: dict) -> SimulationRun:
        run_id = run_id or f"sim-{uuid.uuid4().hex}"
        path = self.root / run_id
        if path.exists():
            raise FileExistsError(f"simulation run already exists: {path}")
        path.mkdir(parents=True)
        (path / "stages.jsonl").write_text("", encoding="utf-8")
        (path / "run.json").write_text(
            json.dumps(
                {
                    "simulation_run_id": run_id,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "git_head_sha": git_head_sha(),
                    "dirty": is_dirty(),
                    "scope": "simulation",
                    "input_fingerprint": fingerprint(input_payload),
                    "chain_fingerprint": "",
                    "evidence_fingerprint": "",
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return SimulationRun(path)

    def load(self, run_id: str) -> SimulationRun:
        path = self.root / run_id
        if not (path / "run.json").is_file():
            raise FileNotFoundError(f"simulation run not found: {path}")
        return SimulationRun(path)


def snapshot_production_state(data_dir: Path | str) -> dict[str, int]:
    """Read-only row counts of the production state a simulation must not touch."""
    data_dir = Path(data_dir)
    out: dict[str, int] = {}
    db = data_dir / "sigforge.db"
    if not db.is_file():
        return {t: 0 for t in ("pending_approvals", "execution_fills", "oms_orders")}
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        tables = {
            row[0]
            for row in con.execute("select name from sqlite_master where type='table'")
        }
        for table in ("pending_approvals", "execution_fills", "oms_orders"):
            out[table] = (
                con.execute(f"select count(*) from {table}").fetchone()[0]
                if table in tables
                else 0
            )
    finally:
        con.close()
    return out

"""Run a pinned owner campaign as one local, serial worker. No network or trading."""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from sigforge.application import research_authoring as ra
from sigforge.application import research_campaign as rc
from sigforge.application import research_runs as runs
from sigforge.layer7_evolution.research import intraday_backtest_job as job
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord, append_exploration, exploration_summary,
)
from sigforge.layer7_evolution.research.simulation_ledger import project_simulation_ledger


@lru_cache(maxsize=1)
def _bars(data: Path, symbol: str, start: str, end: str, snapshot: str):
    lo, hi = job._date_bounds_ms(start, end)
    return job.load_minute_klines_db(data, symbol, start_ts=lo, end_ts=hi)


def _execute(data, protocol, kind, index, proposal, directory):
    if kind != "momentum":
        from sigforge.application.campaign_models import run_model

        return run_model(data, protocol, kind, index)
    spec = proposal["spec"]
    bars = _bars(data, spec["symbol"], spec["start"], spec["end"], protocol["snapshot"])
    result, records, trades = job.run_spec(data, proposal["record_id"], proposal["name"], spec,
                                            proposal["spec_sha256"], series_override=bars)
    with (directory / "trades.jsonl").open("x", encoding="utf-8") as f:
        for trade in trades:
            f.write(json.dumps(trade, allow_nan=False) + "\n")
    record, = records
    return result, record


def _watch(stop: threading.Event, root: Path, seconds: float) -> None:
    until = time.monotonic() + seconds
    while not stop.wait(.25):
        if time.monotonic() >= until or (root / "REVOKED").exists():
            # An interrupted claim consumes a slot; stale locks require review.
            os._exit(125)


def _jobs(stage, records, protocol):
    if stage == "momentum":
        for index, row in enumerate(records):
            yield "momentum", index, row["record_id"], row["spec_sha256"], row
        return
    for kind in ("screen", "har", "pair_controls"):
        specs = protocol["screen"]["candidates"] if kind == "screen" else protocol[kind]
        for index, spec in enumerate(specs):
            fingerprint = ra.spec_sha256({"spec": spec, "kind": kind, "snapshot": protocol["snapshot"]})
            yield kind, index, f"RC-{kind}-{index:03d}", fingerprint, None


def execute_stage(source: Path, stage: str) -> int:
    if stage not in ("momentum", "models"):
        raise ValueError("UNAUTHORIZED_STAGE")
    grant, root, protocol = rc.load_grant(source)
    data = root / "data"
    lease = root / "worker.lock"
    lease.mkdir()
    stop = threading.Event()
    try:
        seconds = rc.remaining(grant, root, rc.utc())
        threading.Thread(target=_watch, args=(stop, root, seconds), daemon=True).start()
        snapshot = rc.verify_inputs(grant, root, protocol)
        stamp = snapshot.stat()
        records = rc.preflight(grant, data, protocol)
        ledger = data / rc.DEFAULT_LEDGER_RELPATH
        previous = exploration_summary(ledger)
        if not (root / "momentum").exists() and rc.digest(ledger) != grant["ledger_prefix_sha256"]:
            raise ValueError("LEDGER_CHANGED")
        if stage == "models":
            from sigforge.application.campaign_models import run_model

            if not callable(run_model) or not (root / "momentum" / "complete.json").is_file():
                raise ValueError("MOMENTUM_NOT_COMPLETE")
            prior = json.loads((root / "momentum" / "complete.json").read_bytes())
            if prior["ledger_sha256"] != rc.digest(ledger):
                raise ValueError("LEDGER_CHANGED")
        if runs.active(data):
            raise ValueError("WORKER_BUSY")
        base = dict(campaign_id=grant["campaign_id"], source_sha256=grant["source_sha256"],
                    protocol_sha256=grant["protocol_sha256"], grant_sha256=rc.digest(rc.RECEIPT),
                    snapshot=protocol["snapshot"], authorizes_orders=False)
        phase = root / stage
        rc.claim(phase, {**base, "started_at": rc.utc().isoformat(), "prior": previous})
        count = failed = 0
        for kind, index, rid, sha, proposal in _jobs(stage, records, protocol):
            rc.remaining(grant, root, rc.utc())
            current = snapshot.stat()
            if ((stamp.st_size, stamp.st_mtime_ns, stamp.st_ino) !=
                    (current.st_size, current.st_mtime_ns, current.st_ino)
                    or any(snapshot.parent.glob(snapshot.name+"-*"))
                    or rc.digest(rc.RECEIPT) != base["grant_sha256"]
                    or (ledger.parent / "lock.json").exists()):
                raise ValueError("CAMPAIGN_CHANGED")
            directory = runs.run_dir(data, rid)
            directory.parent.mkdir(parents=True, exist_ok=True)
            slot = dict(**base, operation=kind, ordinal=index, record_id=rid, spec_sha256=sha)
            rc.claim(directory, slot)
            (directory / "heartbeat").touch()
            runs.write_status(directory, **slot, kind="intraday_spec" if proposal else kind,
                              started_at=rc.utc().isoformat(), started_epoch=time.time(), state=runs.RUNNING)
            try:
                result, item = _execute(data, protocol, kind, index, proposal, directory)
                if (result.get("authorizes_orders", False) is not False or item.tests_conducted != 1
                        or item.outcome == "FAILED" or result.get("stat_kind") != "EXPLORATORY"):
                    raise ValueError("INVALID_CAMPAIGN_RESULT")
                result.update(campaign=slot, authorizes_orders=False)
                item = replace(item, parameters={**(item.parameters or {}), "campaign": slot}, exploration_fingerprint="")
                # Reject invalid JSON before publishing a success to the usual ledger.
                json.dumps(result, allow_nan=False)
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"[:400]
                item = ExplorationRecord(f"{rid}:{sha[:12]}", rid, rc.utc().date().isoformat(), error, "FAILED",
                                         parameters={"kind": "intraday_spec" if proposal else kind,
                                                     "campaign": slot, "record_id": rid})
                append_exploration(item, ledger)
                runs.write_status(directory, state=runs.FAILED, error=error, finished_at=rc.utc().isoformat(), trials=1)
                print(rid, error, flush=True)
                failed += 1
            else:
                append_exploration(item, ledger)
                result["ledger"] = exploration_summary(ledger)
                tmp = directory / "result.json.tmp"
                tmp.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
                tmp.replace(directory / "result.json")
                if proposal:
                    project_simulation_ledger(directory)
                runs.write_status(directory, state=runs.DONE, finished_at=rc.utc().isoformat(), trials=1,
                                  result_sha256=rc.digest(directory / "result.json"))
            count += 1
            if count % 10 == 0:
                print(kind, count, failed, flush=True)
        rc.verify_inputs(grant, root, protocol)
        summary = exploration_summary(ledger)
        if summary["tests_conducted"] - previous["tests_conducted"] != count:
            raise ValueError("TRIAL_ACCOUNTING")
        with (phase / "complete.json").open("x", encoding="utf-8") as f:
            json.dump(dict(**base, trials=count, failed=failed, finished_at=rc.utc().isoformat(),
                           ledger_sha256=rc.digest(ledger), ledger=summary), f)
        return 1 if failed else 0
    finally:
        stop.set()
        lease.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("stage", choices=("momentum", "models"))
    args = parser.parse_args()
    execute_env = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
    if not all(os.environ.get(k) == "1" for k in execute_env):
        parser.error("set OPENBLAS_NUM_THREADS, OMP_NUM_THREADS and MKL_NUM_THREADS to 1 before startup")
    raise SystemExit(execute_stage(args.source, args.stage))

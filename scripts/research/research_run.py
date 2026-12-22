"""Run one approved run-once object of the research workbench (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071). ONE SHOT.

Started by the backend (``application/research_runs.start``) as a child process after the owner's approval, never
by hand in normal use. It loads the record, refuses unless the record is APPROVED, its spec still matches its hash
and no result exists, computes the run, appends its exploration-ledger records, writes ``result.json`` and marks
the run DONE. While it works it touches ``heartbeat``; it ends itself at the time limit of its kind.

Usage:
    python scripts/research/research_run.py strategy_spec --record-id SP-20261111-01 [--data-dir data]
    python scripts/research/research_run.py model_experiment --record-id MX-20261111-01 [--data-dir data]
    python scripts/research/research_run.py mining_run --record-id MR-20261111-01 [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

from sigforge.application import cs_mapt_l1_job as l1j
from sigforge.application import cs_mapt_pair_job as mapj
from sigforge.application import cs_mapt_workbench_service as wbsvc
from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.layer7_evolution.research import deep_sequence_job as dsj
from sigforge.layer7_evolution.research import factor_mining as fm
from sigforge.layer7_evolution.research import holdout_test_job as htj
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research import stat_arb_portfolio_job as sapj
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research.exploration_accounting import append_exploration, exploration_summary

LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scores(data_dir: Path, record_id: str) -> dict[date, dict[str, float]] | None:
    path = runs.run_dir(data_dir, record_id) / "scores.json"
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {date.fromisoformat(day): {s: float(v) for s, v in row.items()} for day, row in body["scores"].items()}


def _strategy_spec(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    signal = record["spec"].get("signal") or {}
    scores = _scores(data_dir, signal["record_id"]) if signal.get("source") == "model_experiment" else None
    return wbj.run_spec(data_dir, record["record_id"], record["name"], record["spec"], record["spec_sha256"],
                        scores=scores)


def _model_experiment(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    result, records, scores = mxj.run_spec(data_dir, record["record_id"], record["name"], record["spec"],
                                           record["spec_sha256"])
    tmp = directory / "scores.json.tmp"  # kept so that a strategy spec can use the scores as its signal
    tmp.write_text(json.dumps({"record_id": record["record_id"], "spec_sha256": record["spec_sha256"],
                               "oos_start": record["spec"]["walk_forward"]["oos_start"], "scores": scores}),
                   encoding="utf-8")
    tmp.replace(directory / "scores.json")
    return result, records


def _intraday_spec(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    result, records, trades = ibj.run_spec(data_dir, record["record_id"], record["name"], record["spec"],
                                           record["spec_sha256"])
    tmp = directory / "trades.jsonl.tmp"
    tmp.write_text("".join(json.dumps(row) + "\n" for row in trades), encoding="utf-8")
    tmp.replace(directory / "trades.jsonl")
    return result, records


def _mining_run(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    result, records, log = fm.run_spec(data_dir, record["record_id"], record["name"], record["spec"],
                                       record["spec_sha256"])
    tmp = directory / "candidates.jsonl.tmp"  # every drawn expression with what it scored: the full log of the search
    tmp.write_text("".join(json.dumps(row) + "\n" for row in log), encoding="utf-8")
    tmp.replace(directory / "candidates.jsonl")
    return result, records


def _holdout_test(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    spec = record["spec"]
    target_spec = spec.get("target_spec") or {}
    sig = target_spec.get("signal") or {}
    scores = _scores(data_dir, sig["record_id"]) if sig.get("source") == "model_experiment" else None
    return htj.run_spec(data_dir, record["record_id"], record["name"], spec, record["spec_sha256"], scores=scores)


def _deep_sequence(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    result, records, signals_payload = dsj.run_spec(
        data_dir, record["record_id"], record["name"], record["spec"], record["spec_sha256"]
    )
    tmp = directory / "signals.json.tmp"
    tmp.write_text(json.dumps(signals_payload), encoding="utf-8")
    tmp.replace(directory / "signals.json")
    return result, records


def _stat_arb_portfolio(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    return sapj.run_spec(
        data_dir, record["record_id"], record["name"], record["spec"], record["spec_sha256"]
    )


def _cs_mapt_pair(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    return mapj.run(data_dir, record, directory, ra.REPO_ROOT)


def _cs_mapt_l1(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    return l1j.run(data_dir, record, directory, ra.REPO_ROOT)


def _cs_mapt_cs(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    return wbsvc.execute_workbench_record("cs_mapt_cs", data_dir, record, directory, ra.REPO_ROOT)


def _cs_mapt_intra(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    return wbsvc.execute_workbench_record("cs_mapt_intra", data_dir, record, directory, ra.REPO_ROOT)


def _cs_mapt_evt(data_dir: Path, record: dict, directory: Path) -> tuple[dict, list]:
    return wbsvc.execute_workbench_record("cs_mapt_evt", data_dir, record, directory, ra.REPO_ROOT)


RUNNERS = {
    mapj.KIND: _cs_mapt_pair,
    l1j.KIND: _cs_mapt_l1,
    "cs_mapt_cs": _cs_mapt_cs,
    "cs_mapt_intra": _cs_mapt_intra,
    "cs_mapt_evt": _cs_mapt_evt,
    "strategy_spec": _strategy_spec,
    "intraday_spec": _intraday_spec,
    "model_experiment": _model_experiment,
    "deep_sequence": _deep_sequence,
    "mining_run": _mining_run,
    "holdout_test": _holdout_test,
    "stat_arb_portfolio": _stat_arb_portfolio,
}


def _beat(directory: Path, stop: threading.Event) -> None:
    while not stop.is_set():
        (directory / "heartbeat").write_text(_now(), encoding="utf-8")
        stop.wait(runs.HEARTBEAT_SECONDS)


def _watchdog(directory: Path, limit: float, stop: threading.Event) -> None:
    if not stop.wait(limit):
        runs.write_status(directory, state=runs.FAILED, error=f"the run passed its limit of {limit:g} s",
                          finished_at=_now())
        os._exit(3)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=sorted(RUNNERS))
    parser.add_argument("--record-id", required=True)
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    if args.kind == mapj.KIND and not re.fullmatch(r"CP-\d{8}-\d{2,}", args.record_id):
        parser.error("invalid paired research record identity")
    if args.kind == l1j.KIND and not re.fullmatch(r"L1-\d{8}-\d{2,}", args.record_id):
        parser.error("invalid L1 research record identity")
    if args.kind == "cs_mapt_cs" and not re.fullmatch(r"MC-\d{8}-\d{2,}", args.record_id):
        parser.error("invalid CS-MAPT-CS record identity")
    if args.kind == "cs_mapt_intra" and not re.fullmatch(r"MI-\d{8}-\d{2,}", args.record_id):
        parser.error("invalid CS-MAPT-INTRA record identity")
    if args.kind == "cs_mapt_evt" and not re.fullmatch(r"ME-\d{8}-\d{2,}", args.record_id):
        parser.error("invalid CS-MAPT-EVT record identity")
    directory = runs.run_dir(data_dir, args.record_id)
    directory.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    threading.Thread(target=_beat, args=(directory, stop), daemon=True).start()
    limit = float(runs.TIME_LIMIT_SECONDS[args.kind])
    threading.Thread(target=_watchdog, args=(directory, limit, stop), daemon=True).start()
    runs.write_status(directory, state=runs.RUNNING, kind=args.kind, record_id=args.record_id, started_at=_now(),
                      started_epoch=time.time(), pid=os.getpid(), error=None)
    try:
        store = ra.KINDS[args.kind].store
        record = store.find(store.read(data_dir), args.record_id)
        if record.get("status") != ra.APPROVED:
            raise RuntimeError(f"REFUSED: {args.record_id} is {record.get('status')}, not approved")
        if ra.spec_sha256(record["spec"]) != record["spec_sha256"]:
            raise RuntimeError(f"REFUSED: the spec of {args.record_id} no longer matches its hash")
        out = directory / "result.json"
        if out.exists():
            raise RuntimeError(f"REFUSED: {out} exists; this record already ran (one shot)")
        result, records = RUNNERS[args.kind](data_dir, record, directory)
        ledger = data_dir / LEDGER
        for item in records:  # after the whole run: a failure part way leaves no partial accounting behind
            append_exploration(item, ledger)
        result["ledger"] = exploration_summary(ledger)
        tmp = directory / "result.json.tmp"
        tmp.write_text(json.dumps(result, indent=2), encoding="utf-8")
        tmp.replace(out)
        if args.kind == "intraday_spec":
            try:
                from sigforge.layer7_evolution.research.simulation_ledger import project_simulation_ledger

                project_simulation_ledger(directory)
            except Exception:
                traceback.print_exc()
        if args.kind == mapj.KIND:
            trials = 5
        elif args.kind == l1j.KIND:
            trials = int((record.get("spec") or {}).get("budget", {}).get("trial_units", 8))
        elif args.kind in ra.WORKBENCH_KINDS:
            trials = wbsvc.trials_for_spec(record.get("spec") or {})
        else:
            trials = sum(item.tests_conducted for item in records)
        runs.write_status(directory, state=runs.DONE, finished_at=_now(), trials=trials)
        print(f"{args.record_id}: done, {len(records)} exploration record(s), {trials} trial(s); "
              f"ledger {result['ledger']}")
        return 0
    except Exception as exc:  # noqa: BLE001 - the run's failure is its outcome; it is recorded, not raised
        traceback.print_exc()
        runs.write_status(directory, state=runs.FAILED, error=f"{type(exc).__name__}: {exc}"[:600], finished_at=_now())
        return 1
    finally:
        stop.set()


if __name__ == "__main__":
    sys.exit(main())

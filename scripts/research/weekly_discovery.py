"""Weekly automated discovery on the research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 3, CHG-2026-11-023).

Exploratory, NOT governed evidence, never a trading input. Rules: ``layer7_evolution.research.weekly_discovery``.

1. Load the factor library; refuse to run unless ``docs/registries/data_usage.json`` records the window of
   every data family the due entries read, and unless the research panels were built from the current
   library within ``PANEL_MAX_AGE_HOURS``.
2. Due entries = library entries without an exploration ledger record in the current data quarter. None due:
   write the status and stop (no trial is spent).
3. Write the batch spec (``data/research/discovery/auto/<batch_id>.json``) before the run, then screen it with
   ``factor_screen_run.py`` (one ledger record per screen; the trial count is cumulative).
4. Fold the results into ``data/research/discovery/candidates.json``: passing the fixed rule makes a
   "待预注册候选"; preregistering it is the owner's decision in the research screening page.

Status of every run: ``data/research/discovery/weekly_status.json`` (read by GET /api/research/screening).

Usage:
    python scripts/research/weekly_discovery.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.data_usage import load_data_usage
from sigforge.layer7_evolution.research.exploration_accounting import exploration_summary
from sigforge.layer7_evolution.research.weekly_discovery import (
    batch_spec,
    due_entries,
    entry_families,
    load_factor_library,
    merge_candidates,
    passes,
    quarter_of,
    retired_ids,
    screened_entries,
    usage_recorded,
)

DISCOVERY = Path("research") / "discovery"
PANELS_STATUS = Path("research") / "universe100" / "panels_status.json"
PANEL_MAX_AGE_HOURS = 36


def _runner():
    spec = importlib.util.spec_from_file_location("factor_screen_run", Path(__file__).with_name("factor_screen_run.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path: Path, body: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    now = datetime.now(timezone.utc)
    quarter = quarter_of(now.date())
    status_path = data / DISCOVERY / "weekly_status.json"
    ledger = data / DISCOVERY / "exploration_ledger.jsonl"
    status: dict = {"ran_at": now.isoformat(), "quarter": quarter, "batch_id": None, "screened": 0,
                    "new_candidates": [], "outcome": None, "reason": None}

    def stop(outcome: str, reason: str, code: int) -> int:
        status.update(outcome=outcome, reason=reason, ledger=exploration_summary(ledger))
        _write(status_path, status)
        print(json.dumps(status, ensure_ascii=False))
        return code

    library = load_factor_library()
    status["library_sha256"] = library["library_sha256"]
    due = due_entries(library["entries"], screened_entries(ledger, quarter), retired=retired_ids(library))
    if not due:
        retired_note = " or is retired" if library.get("retired") else ""
        return stop("NOTHING_DUE", f"every library entry already has a screen in {quarter}{retired_note}", 0)
    usage = load_data_usage()
    # an entry defined by an expression may read several data families: each window has to be recorded
    unrecorded = sorted({f for e in due for f in entry_families(e) if not usage_recorded(usage, f)})
    if unrecorded:
        return stop("REFUSED", f"data_usage registry does not record the discovery window of {unrecorded}", 2)
    try:
        panels = json.loads((data / PANELS_STATUS).read_text(encoding="utf-8"))
        built = datetime.fromisoformat(panels["finished_utc"])
    except (OSError, ValueError, KeyError) as exc:
        return stop("REFUSED", f"research panels not built: {exc}", 2)
    if panels.get("library_sha256") != library["library_sha256"]:
        return stop("REFUSED", "research panels were built from another factor library version", 2)
    if now - built > timedelta(hours=PANEL_MAX_AGE_HOURS):
        return stop("REFUSED", f"research panels are older than {PANEL_MAX_AGE_HOURS} h ({panels['finished_utc']})", 2)
    missing = sorted({e["panel"] for e in due} - set(panels.get("panels") or {}))
    if missing:
        return stop("REFUSED", f"research panels missing: {missing}", 2)

    spec = batch_spec(due, now=now, library_sha256=library["library_sha256"])
    spec_dir = data / DISCOVERY / "auto"
    base, n = spec["batch_id"], 1
    while (spec_dir / f"{spec['batch_id']}.json").exists():
        n += 1
        spec["batch_id"] = f"{base}-{n}"
    spec_path = spec_dir / f"{spec['batch_id']}.json"
    _write(spec_path, spec)  # declared before the run
    status.update(batch_id=spec["batch_id"], spec=spec_path.as_posix(), screened=len(due))
    try:
        code = _runner().main(["--spec", str(spec_path), "--data-dir", str(data)])
    except Exception as exc:  # noqa: BLE001 - reported; the screens recorded before the crash stay counted
        return stop("FAILED", f"factor_screen_run raised {type(exc).__name__}: {exc}"[:500], 1)
    if code != 0:
        return stop("FAILED", f"factor_screen_run exited {code}", code)
    report_path = data / "research" / f"factor_screen_{spec['batch_id'].lower()}.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    candidates_path = data / DISCOVERY / "candidates.json"
    state = json.loads(candidates_path.read_text(encoding="utf-8")) if candidates_path.exists() else {}
    before = {k for k, v in (state.get("candidates") or {}).items() if v.get("status") == "PENDING_PREREGISTRATION"}
    merged = merge_candidates(state, report["results"], batch_id=spec["batch_id"], generated_at=now.isoformat())
    _write(candidates_path, merged)
    status.update(report=report_path.as_posix(), number_of_trials=report["number_of_trials"],
                  passed=[r["library_entry"] for r in report["results"] if passes(r)],
                  new_candidates=sorted(k for k, v in merged["candidates"].items()
                                        if v.get("status") == "PENDING_PREREGISTRATION" and k not in before))
    return stop("SCREENED", f"{len(due)} library entries screened", 0)


if __name__ == "__main__":
    sys.exit(main())

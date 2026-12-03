"""Read model of the research main line: six stages, two exits, the hypotheses in play (read-only).

The stages are the steps an idea takes: hypothesis -> factor -> evaluation -> model -> strategy -> validation.
Each stage reports counts taken from the files of that stage (``factor_catalog``, ``strategy_research``, the
forward-unit status, the registries); a count that cannot be read is ``None``. The two exits are separate and
neither replaces the other: incubation (a strategy in the signed scope of the experimental trader) and
certification (claim gate -> qualification -> certified candidate -> certification decision).

Since HG-RESEARCH-AUTHORING-1111 (CHG-2026-11-071): the model stage is an optional branch (a factor or a rule
can go straight to a strategy); backtest evidence counts under the strategy stage, because a backtest here is
exploration and the last stage is forward validation and incubation; ``base`` is the data every stage rests on
and ``feedback`` is what was refuted or given up, which goes back to the hypothesis stage.

A count here is a count. It qualifies, certifies and authorizes nothing.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import factor_catalog as fc
from sigforge.application import factor_proposals as fp
from sigforge.application import research_hypotheses as rh
from sigforge.application import strategy_research as sr
from sigforge.application.research_records import (
    HOLDOUT_TESTS,
    INTRADAY_SPECS,
    LINKED_STORES,
    MODEL_EXPERIMENTS,
    STRATEGY_SPECS,
    RecordStore,
)
from sigforge.layer2_factor.research_factor_catalog import RESEARCH_FACTOR_DEFINITIONS
from sigforge.layer7_evolution.research import holdout_test_job as htj
from sigforge.layer7_evolution.research import weekly_discovery as wd

REPO_ROOT = Path(__file__).resolve().parents[3]
UNITS_STATUS_RELPATH = Path("research") / "single_evaluations" / "status.json"
DUE_WITHIN_DAYS = 30
STAGES = ("hypothesis", "factor", "evaluation", "model", "strategy", "validation")
OPTIONAL_STAGES = ("model",)
NOT_WIRED_INTO_SIZING = "not wired into sizing"

# What the pages cannot do, and how it is done today. The page shows these instead of a disabled control.
# Built since HG-RESEARCH-AUTHORING-1111: weekly strategy specs, intraday event/indicator strategy specs,
# model experiments (ridge, shallow gradient boosting), factor mining runs, and UI one-shot holdout tests.
_NOT_IMPLEMENTED = (
    ("deep_models", "weekly factor-panel model experiments stay capped at ridge regression and depth-3 gradient "
                    "boosting; intraday PyTorch sequence models (DS-*) are exploratory only, rejected by "
                    "phase2_single_contract, and not wired into certification or production"),
)
STATUS_PROPOSED = "PROPOSED"


def _authored(data_dir: Path, store: RecordStore) -> int | None:
    """Records started in the interface that were not declined or withdrawn; ``None`` if the store is unreadable."""
    records = store.records(data_dir)
    return None if records is None else sum(1 for r in records if r.get("status") not in ("DECLINED", "WITHDRAWN"))


def _authored_total(data_dir: Path, *stores: RecordStore) -> int | None:
    total = 0
    for store in stores:
        cnt = _authored(data_dir, store)
        if cnt is None:
            return None
        total += cnt
    return total


def _pending_runs(data_dir: Path) -> list[dict[str, Any]] | None:
    """Model experiments, strategy specs and mining runs waiting for the owner; ``None`` if a store is unreadable."""
    waiting: list[dict[str, Any]] = []
    for kind, store in LINKED_STORES:
        records = store.records(data_dir)
        if records is None:
            return None
        waiting += [{"kind": kind, "record_id": r.get("record_id"), "name": r.get("name"),
                     "submitted_by": r.get("submitted_by")} for r in records if r.get("status") == STATUS_PROPOSED]
    return waiting


def _read(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _certification(root: Path) -> dict[str, Any]:
    decisions = []
    for path in sorted(root.glob("docs/audits/**/certification_decision.json")):
        body = _read(path)
        if isinstance(body, dict):  # older decision files record ``final_state`` instead of ``decision``
            decisions.append({"path": path.relative_to(root).as_posix(),
                              "decision": body.get("decision") or body.get("final_state"),
                              "hypothesis_id": body.get("hypothesis_id")})
    return {"certified_candidates": sum(1 for d in decisions if d["decision"] == "CERTIFIED"), "decisions": decisions}


def _decision_count(rows: list[dict[str, Any]], prefix: str) -> int:
    return sum(1 for r in rows if str((r.get("evidence") or {}).get("decision") or "").startswith(prefix))


def research_workflow(data_dir: Path, *, root: Path = REPO_ROOT, now: datetime | None = None) -> dict[str, Any]:
    """Stage counts, the two exits, the hypotheses in play, what waits for the owner and what is not built."""
    data_dir, root = Path(data_dir), Path(root)
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(timezone.utc).date()
    quarter = wd.quarter_of(today)

    catalog = fc.factor_catalog(data_dir, root=root)
    entries = catalog["entries"]
    library_ok = catalog["library"]["detail"] is None
    strategies = sr.strategy_table(data_dir, root=root)["strategies"]
    declared = [r for r in strategies if r["spec"]]
    models = sr.model_experiments(data_dir, root=root)
    panels = (catalog["panels"] or {}).get("panels") or {}
    registry = _read(root / sr.CONFIRMATORY_RELPATH)
    units_status = _read(data_dir / UNITS_STATUS_RELPATH)
    units = [u for u in (units_status or {}).get("units") or [] if isinstance(u, dict)] if isinstance(
        units_status, dict) else None

    screened = wd.screened_entries(data_dir / fc.LEDGER_RELPATH, quarter) & {e["id"] for e in entries}
    pending = sorted(e["id"] for e in entries if e["status"] == wd.STATUS_PENDING)
    proposals = fp.pending_summary(data_dir)  # None: the proposal store cannot be read
    recorded = rh.STORE.records(data_dir)  # None: the hypothesis store cannot be read
    recorded_open = [h for h in recorded or [] if h.get("status") == rh.STATUS_OPEN]
    usage = _read(root / rh.DATA_USAGE_PATH)
    stages = {
        "hypothesis": {"factor_entries": len(entries) if library_ok else None, "strategy_specs": len(declared),
                       "pending_proposals": len(proposals) if proposals is not None else None,
                       "recorded": len(recorded_open) if recorded is not None else None},
        "factor": {"panel_factors": len(RESEARCH_FACTOR_DEFINITIONS),
                   "expression_factors": len({e["factor"] for e in entries if e["expression"]}),
                   "weekly_timestamps": (panels.get("1w") or {}).get("timestamps"),
                   "daily_timestamps": (panels.get("1d") or {}).get("timestamps"),
                   "panels_built_at": (catalog["panels"] or {}).get("finished_utc")},
        "evaluation": {"trials_total": catalog["trials_total"], "quarter": quarter,
                       "screened_this_quarter": len(screened) if library_ok else None,
                       "library_entries": len(entries) if library_ok else None,
                       "passed": sum(1 for e in entries if e["passed"]) if library_ok else None,
                       "pending_candidates": len(pending)},
        "model": {"experiments": len(models["experiments"]),
                  "trials": sum(len(e["trials"]) for e in models["experiments"]),
                  "volatility_models": 1 if models["volatility"] else 0,
                  "authored": _authored(data_dir, MODEL_EXPERIMENTS)},
        "strategy": {"specs": len(declared), "evidence_files": sum(1 for r in declared if r["evidence"]),
                     "authored": _authored_total(data_dir, STRATEGY_SPECS, INTRADAY_SPECS)},
        "validation": {"entered_tier0": _decision_count(declared, "ENTER_TIER0"),
                       "not_entered": _decision_count(declared, "NOT_ENTERED"),
                       "units_waiting": sum(1 for u in units if u.get("state") == "WAITING") if units is not None else None,
                       "units_withdrawn": sum(1 for u in units if u.get("state") == "WITHDRAWN") if units is not None else None,
                       "authored_holdouts": _authored(data_dir, HOLDOUT_TESTS),
                       "confirmatory_tests": (len(registry.get("entries") or []) + len(htj.load_ui_confirmatory_tests(data_dir))) if isinstance(registry, dict) else None},
    }

    hypotheses: list[dict[str, Any]] = []
    by_entry = {e["id"]: e for e in entries}
    linked = rh.links(data_dir)
    quantified: set[str] = set()  # library entries a recorded hypothesis already stands for
    for h in recorded_open:
        found = linked.get(h["hypothesis_id"], [])
        entry = next((by_entry[k["entry_id"]] for k in found if k["type"] == "factor_proposal"
                      and k.get("status") == fp.STATUS_APPROVED and k.get("entry_id") in by_entry), None)
        if entry is not None:
            quantified.add(entry["id"])
            target, stage = {"type": "factor_entry", "id": entry["id"]}, entry["status"]
            verdict = None if entry["passed"] is None else ("PASSED" if entry["passed"] else "NOT_PASSED")
        else:
            target = {"type": found[0]["type"], "id": found[0]["id"]} if found else None
            waits = (h.get("fit") or {}).get("missing") or []
            stage, verdict = (rh.STAGE_QUANTIFIED if found else rh.STAGE_NO_PATH if waits else rh.STATUS_OPEN), None
        hypotheses.append({
            "id": h["hypothesis_id"], "kind": h["kind"], "statement": h["statement"], "literature": h["literature"],
            "other_sources": h.get("other_sources") or [],
            "record": None, "quantified_as": target, "stage": stage, "verdict": verdict, "recorded": True,
            "plan": h["plan"], "falsification": h["falsification"], "links": found})
    for e in entries:
        if e["id"] in quantified:
            continue
        hypotheses.append({
            "id": e["id"], "kind": "factor", "statement": e["rationale"],
            "literature": [e["reference"]["literature"]] if e["reference"].get("literature") else [],
            "record": e["reference"].get("record"),
            "quantified_as": {"type": "factor_entry", "id": e["id"]}, "stage": e["status"],
            "verdict": None if e["passed"] is None else ("PASSED" if e["passed"] else "NOT_PASSED")})
    for r in declared:
        hypotheses.append({
            "id": r["strategy_id"], "kind": "strategy", "statement": r["name"], "literature": r["literature"],
            "record": r["spec"], "quantified_as": {"type": "strategy", "id": r["strategy_id"]},
            "stage": "IN_SCOPE" if r["scope"] else ("EVALUATED" if r["evidence"] else "DECLARED"),
            "verdict": (r["evidence"] or {}).get("decision")})
    known = {h["id"] for h in hypotheses} | {e["unit_id"] for e in entries if e["unit_id"]}
    for u in units or []:
        unit_id = str(u.get("unit_id") or "")
        if unit_id and unit_id not in known:
            hypotheses.append({"id": unit_id, "kind": "unit", "statement": None, "literature": [], "record": None,
                               "quantified_as": {"type": "unit", "id": unit_id}, "stage": u.get("state"),
                               "verdict": u.get("verdict")})

    horizon = today + timedelta(days=DUE_WITHIN_DAYS)
    due = [{"unit_id": u.get("unit_id"), "projected_completion": u.get("projected_completion")}
           for u in units or [] if u.get("state") == "WAITING" and (d := _day(u.get("projected_completion"))) and d <= horizon]

    not_implemented = [{"id": i, "current_practice": text} for i, text in _NOT_IMPLEMENTED]
    volatility = models["volatility"]
    if volatility and NOT_WIRED_INTO_SIZING in str(volatility.get("kind") or ""):
        not_implemented.append({"id": "volatility_sizing", "current_practice": str(volatility["kind"])})
    # what recorded ideas wait for: a capability no path has yet, with the number of open hypotheses that need it
    waiting = {w["capability"]: w["hypotheses"] for w in rh.waiting(recorded)}
    listed = {item["id"] for item in not_implemented}
    not_implemented += [{"id": cid, "current_practice": rh.MISSING_CAPABILITIES[cid]} for cid in waiting if cid not in listed]
    for item in not_implemented:
        item["waiting_hypotheses"] = waiting.get(item["id"], 0)

    return {
        "stages": [{"id": stage, "counts": stages[stage], "optional": stage in OPTIONAL_STAGES} for stage in STAGES],
        "base": {"price_start": wd.PRICE_START.isoformat(), "derivative_start": wd.DERIVATIVE_START.isoformat(),
                 "usage_rows": len(usage["entries"]) if isinstance(usage, dict) and isinstance(
                     usage.get("entries"), list) else None,
                 "panels_built_at": (catalog["panels"] or {}).get("finished_utc")},
        "feedback": {"factors_not_passed": sum(1 for e in entries if e["passed"] is False) if library_ok else None,
                     "strategies_not_entered": _decision_count(declared, "NOT_ENTERED"),
                     "units_withdrawn": stages["validation"]["units_withdrawn"],
                     "hypotheses_dropped": sum(1 for h in recorded if h.get("status") == rh.STATUS_DROPPED)
                     if recorded is not None else None},
        "exits": {"incubation": {"in_scope": sr.scope_sleeves(root), "scope_path": sr.SCOPE_PATH.as_posix()},
                  "certification": _certification(root)},
        "hypotheses": hypotheses,
        "queue": {"pending_candidates": pending, "pending_proposals": proposals,
                  "pending_runs": _pending_runs(data_dir), "units_due": due, "due_within_days": DUE_WITHIN_DAYS},
        "units_checked_utc": units_status.get("finished_utc") if isinstance(units_status, dict) else None,
        "not_implemented": not_implemented,
        "source": "hypothesis records / factor library / exploration ledger / intraday & weekly specs / incubation specs / "
                  "forward-unit status / registries / signed scope (read-only)",
    }

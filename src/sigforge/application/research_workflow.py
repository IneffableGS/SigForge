"""Read model of the research main line: six stages, two exits, the hypotheses in play (read-only).

The stages are the steps an idea takes: hypothesis -> factor -> evaluation -> model -> strategy -> validation.
Each stage reports counts taken from the files of that stage (``factor_catalog``, ``strategy_research``, the
forward-unit status, the registries); a count that cannot be read is ``None``. The two exits are separate and
neither replaces the other: incubation (a strategy in the signed scope of the experimental trader) and
certification (claim gate -> qualification -> certified candidate -> certification decision).

A count here is a count. It qualifies, certifies and authorizes nothing.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import factor_catalog as fc
from sigforge.application import factor_proposals as fp
from sigforge.application import strategy_research as sr
from sigforge.layer2_factor.research_factor_catalog import RESEARCH_FACTOR_DEFINITIONS
from sigforge.layer7_evolution.research import weekly_discovery as wd

REPO_ROOT = Path(__file__).resolve().parents[3]
UNITS_STATUS_RELPATH = Path("research") / "single_evaluations" / "status.json"
DUE_WITHIN_DAYS = 30
STAGES = ("hypothesis", "factor", "evaluation", "model", "strategy", "validation")
NOT_WIRED_INTO_SIZING = "not wired into sizing"

# What the pages cannot do, and how it is done today. The page shows these instead of a disabled control.
_NOT_IMPLEMENTED = (
    ("model_training_ui", "write a spec under config/research/incubation/ and run its one-shot script; each model "
                          "configuration is one exploration-ledger trial"),
    ("strategy_backtest_ui", "write a spec under config/research/incubation/ and run its one-shot script; a holdout "
                             "runs once"),
    ("unified_backtest_engine", "each strategy family has its own weekly bookkeeping function (trend, funding carry, "
                                "listing events, machine-learning factor) with the same cost convention"),
)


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
    stages = {
        "hypothesis": {"factor_entries": len(entries) if library_ok else None, "strategy_specs": len(declared),
                       "pending_proposals": len(proposals) if proposals is not None else None},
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
                  "volatility_models": 1 if models["volatility"] else 0},
        "strategy": {"specs": len(declared)},
        "validation": {"evidence_files": sum(1 for r in declared if r["evidence"]),
                       "entered_tier0": _decision_count(declared, "ENTER_TIER0"),
                       "not_entered": _decision_count(declared, "NOT_ENTERED"),
                       "units_waiting": sum(1 for u in units if u.get("state") == "WAITING") if units is not None else None,
                       "units_withdrawn": sum(1 for u in units if u.get("state") == "WITHDRAWN") if units is not None else None,
                       "confirmatory_tests": len(registry.get("entries") or []) if isinstance(registry, dict) else None},
    }

    hypotheses: list[dict[str, Any]] = []
    for e in entries:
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

    return {
        "stages": [{"id": stage, "counts": stages[stage]} for stage in STAGES],
        "exits": {"incubation": {"in_scope": sr.scope_sleeves(root), "scope_path": sr.SCOPE_PATH.as_posix()},
                  "certification": _certification(root)},
        "hypotheses": hypotheses,
        "queue": {"pending_candidates": pending, "pending_proposals": proposals, "units_due": due,
                  "due_within_days": DUE_WITHIN_DAYS},
        "units_checked_utc": units_status.get("finished_utc") if isinstance(units_status, dict) else None,
        "not_implemented": not_implemented,
        "source": "factor library / exploration ledger / incubation specs and evidence / forward-unit status / "
                  "registries / signed scope (read-only)",
    }

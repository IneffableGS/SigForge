"""Research-plane bridge reads for the React frontend (master contract, read-only).

Routes: ``GET /api/research/{datasets,runs,evidence,certification}``,
``GET /api/research/{pre-registered,evidence-chain/{hypothesis_id}}`` and the tracked research-programme
registries ``GET /api/research/{confirmatory-tests,data-usage}`` (read from ``docs/registries``).

Backing stores (all under the workspace data dir, ``api.workspace.workspace_data_dir``: the app
``data_dir`` under ``serve``, ``--workspace-data-dir`` under ``serve-trading``; the same canonical
layout the production provenance assembly reads):

* runs     -- ``ResearchRunStore`` over ``canonical/research_runs`` and
  ``research_runs`` (canonical, binding-verified runs only);
* datasets -- the byte-level ``DatasetIdentity`` manifests those runs carry
  (dedup by identity fingerprint), plus the latest data-layer ``DatasetStateStore``
  record (``canonical/l1_dataset_state.jsonl``, persisted file name) when one exists;
* evidence -- ``ResearchEvidenceStore`` over ``canonical/research_evidence`` and
  ``research_evidence``;
* certification -- canonical ``CertificationDecision`` artifacts in
  ``canonical/certification_decisions`` (``DecisionStore``; integrity checked);
* pre-registered / evidence-chain -- the Alpha Lifecycle Ledger (``alpha_lifecycle.db``, the ``sf alpha``
  convention) restored via ``restore_from_ledger`` on an in-memory COPY, so a
  GET never appends registration events to the source ledger.

Master's seeded fields we cannot derive (train/val/OOS windows, PIT flags,
hit-rate, rolling stability, tuning-trial budgets, evidence signatures, regime
stratification) are ``null``; missing stores give empty lists / ``null`` plus
``source``. Nothing here certifies, qualifies or authorizes anything.
"""

from __future__ import annotations

import dataclasses
import logging
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from sigforge.api.workspace import workspace_data_dir
from sigforge.application.alpha_registry_view import (  # noqa: F401 - re-exported (bridge_lifecycle)
    LEDGER_DB_NAME,
    RegistryView,
    hypothesis_registry_view,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-research"])



def _data_dir(request: Request) -> Path | None:
    """Where the research artifacts live: the workspace (``data/``), where the research jobs write.

    Under ``serve`` that is the app data dir; ``serve-trading`` keeps its runtime stores in its own
    ``--data-dir`` (the service runs ``data/soak_demo``), so reading ``sf.data_dir`` there showed empty
    research pages while ``/research/screening`` (already on the workspace) had data.
    """
    return workspace_data_dir(request)


def _canonical(data_dir: Path) -> Path:
    return data_dir / "canonical"


# --- stores -----------------------------------------------------------------


def run_store(data_dir: Path) -> Any:
    from sigforge.application.research_run_store import ResearchRunStore

    return ResearchRunStore([_canonical(data_dir) / "research_runs", data_dir / "research_runs"])


def evidence_store(data_dir: Path) -> Any:
    from sigforge.application.research_evidence_store import ResearchEvidenceStore

    # Same two roots as the run store: canonical/ and the conventional workspace root.
    return ResearchEvidenceStore([_canonical(data_dir) / "research_evidence", data_dir / "research_evidence"])


def decision_store(data_dir: Path) -> Any:
    from sigforge.application.decision_store import DecisionStore

    return DecisionStore.from_root(_canonical(data_dir) / "certification_decisions")


def certification_decisions(data_dir: Path) -> list[Any]:
    """Canonical decisions, integrity-verified via DecisionStore.find_by_ref, oldest first."""
    from sigforge.application.research_certification import load_decision

    store = decision_store(data_dir)
    out: dict[str, Any] = {}
    for path in store.files():
        try:
            ref = load_decision(path).decision_id
            out[ref] = store.find_by_ref(ref)
        except Exception:  # noqa: BLE001 - non-canonical / tampered / ambiguous stays invisible
            continue
    return sorted(out.values(), key=lambda d: d.decision_timestamp_utc)


# --- shaping ----------------------------------------------------------------


def _window(window: dict[str, str], *keys: str) -> str | None:
    for key in keys:
        if window.get(key):
            return str(window[key])
    return None


def dataset_item(identity: Any, *, state: Any | None) -> dict[str, Any]:
    window = dict(identity.dataset_window or {})
    return {
        "dataset_id": identity.dataset_identity_fingerprint,
        "dataset_ref": identity.dataset_ref,
        "symbol": window.get("symbol") or None,
        "timeframe": window.get("timeframe") or None,
        "market_type": None,
        "timezone": "UTC",
        "fingerprint": identity.dataset_sha256,
        "fingerprint_kind": "dataset_sha256 (byte-level multi-file manifest)",
        "lock_sha256": identity.lock_sha256,
        "start_time_utc": _window(window, "start", "first", "start_utc", "start_time_utc"),
        "end_time_utc": _window(window, "end", "last", "end_utc", "end_time_utc"),
        "row_count": int(identity.rows) if identity.rows else None,
        "file_count": len(identity.files),
        "data_version": None,
        "pit_compliant": None,
        "l1_state": state.model_dump(mode="json") if state is not None else None,
    }


def run_item(run: Any) -> dict[str, Any]:
    return {
        "run_id": run.research_run_id,
        "research_run_id": run.research_run_id,
        "run_fingerprint": run.run_fingerprint,
        "run_kind": run.run_kind,
        "research_unit_ref": run.research_unit_ref,
        "dataset_id": run.dataset_identity.dataset_identity_fingerprint,
        "hypothesis_mapping_fingerprint": run.hypothesis_identity.mapping_fingerprint,
        "economic_unit_version": run.economic_unit_version,
        "timestamp_utc": run.produced_at_utc or None,
        "producer_identity": run.producer_identity or None,
        "config_fingerprint": run.research_config_ref or None,
        "replay_manifest_ref": run.replay_manifest_ref or None,
        "admitted": run.admission is not None,
        "code_version": None,
        "train_window": None,
        "val_window": None,
        "oos_window": None,
        "is_oos_disjoint": None,
    }


def evidence_item(evidence: Any) -> dict[str, Any]:
    edge = dict(evidence.edge_metrics or {})
    if evidence.injected_measurement:
        source = "injected"
    elif evidence.measurement_status == "MEASURED":
        source = "measured"
    else:
        source = None
    return {
        "evidence_id": evidence.research_evidence_id,
        "hypothesis_id": evidence.hypothesis_ref,
        "run_id": evidence.research_run_id,
        "research_result_id": evidence.research_result_id,
        "research_unit_ref": evidence.research_unit_ref,
        "dataset_identity_fingerprint": evidence.dataset_identity_fingerprint,
        "factor_name": None,
        "measurement_status": evidence.measurement_status,
        "measurement_source": source,
        "sample_n": evidence.sample_count,
        "ic_mean": evidence.ic_mean,
        "normalized_ic_mean": evidence.normalized_ic_mean,
        "ic_ir": evidence.ir,
        "sharpe": evidence.sharpe,
        "max_drawdown": evidence.max_drawdown,
        "hit_rate": edge.get("hit_rate"),
        "rolling_ic_stability": None,
        "edge_metrics": edge,
        "skip_or_failure_reason": evidence.skip_or_failure_reason or None,
        "created_at_utc": evidence.produced_at_utc or None,
    }


def decision_item(decision: Any) -> dict[str, Any]:
    return {
        "decision_id": decision.decision_id,
        "candidate_id": decision.candidate_id,
        "hypothesis_id": decision.hypothesis_id,
        "research_run_id": decision.research_run_id,
        "decision": decision.decision,
        "decision_reason": decision.decision_reason,
        "criteria_results": dict(decision.criteria_results),
        "certification_rules_version": decision.certification_rules_version,
        "decision_timestamp_utc": decision.decision_timestamp_utc.isoformat(),
    }


def certification_record(decisions: list[Any]) -> dict[str, Any] | None:
    """master CertificationRecord from the newest CERTIFIED decision, else the newest one."""
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

    if not decisions:
        return None
    certified = [d for d in decisions if d.decision == "CERTIFIED"]
    chosen = (certified or decisions)[-1]
    is_certified = chosen.decision == "CERTIFIED"
    return {
        "certification_id": chosen.decision_id,
        "candidate_id": chosen.candidate_id,
        "status": "CERTIFIED" if is_certified else "NONE",
        "decision": chosen.decision,
        "decision_reason": chosen.decision_reason,
        "hypothesis_id": chosen.hypothesis_id,
        "criteria_results": dict(chosen.criteria_results),
        "min_production_edge_bps": float(PRODUCTION_MIN_EDGE_BPS),
        "min_sample_count": None,
        "certified_by": None,
        "certified_at_utc": chosen.decision_timestamp_utc.isoformat() if is_certified else None,
        "cost_model_applied": None,
        "notes": "projection of a canonical CertificationDecision artifact; not a trading authorization",
    }


# --- hypothesis registry (read-only restore) ---------------------------------


def event_item(event: Any) -> dict[str, Any]:
    return {
        "hypothesis_id": event.hypothesis_id,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "reason_primary": event.reason.primary,
        "evidence": event.reason.evidence,
        "timestamp": event.timestamp,
    }


EVALUATION_DB_NAME = "sigforge_evaluation.db"  # where `sf alpha validate` records its evidence


def validation_evidence(data_dir: Path | None) -> dict[str, list[Any]]:
    """``alpha_validation`` evidence of the workspace EvaluationLedger (read-only), by hypothesis."""
    if data_dir is None:
        return {}
    from sigforge.layer7_evolution.alpha.memory import read_validation_evidence

    return read_validation_evidence(Path(data_dir) / EVALUATION_DB_NAME)


def validation_item(evidence: Any) -> dict[str, Any]:
    """One recorded validation run, verbatim; the per-window series are counted, not copied."""
    rng = evidence.falsifiable_ic_range
    return {
        "timestamp": evidence.timestamp or None,
        "verdict_status": evidence.verdict_status or None,
        "judgment": evidence.judgment,
        "failed_checks": list(evidence.failed_checks),
        "ic_mean": evidence.ic_mean,
        "ic_ir": evidence.ic_ir,
        "normalized_ic_mean": evidence.normalized_ic_mean,
        "normalized_ic_ir": evidence.normalized_ic_ir,
        "sample_n": evidence.sample_n,
        "falsifiable_ic_range": list(rng) if rng else None,
        "ic_method": evidence.ic_method or None,
        "factor_id": evidence.factor_id,
        "signal_spec": evidence.signal_spec,
        "horizon": evidence.horizon or None,
        "declared_regime": evidence.declared_regime or None,
        "measured_regime": evidence.measured_regime or None,
        "measurement_source": evidence.measurement_source or None,
        "window_returns_source": evidence.window_returns_source or None,
        "ic_series_n": len(evidence.ic_series) if evidence.ic_series else 0,
        "window_returns_n": len(evidence.window_returns) if evidence.window_returns else 0,
        "evidence_type": evidence.evidence_type or None,
        "annualization": evidence.annualization,
    }


def hypothesis_item(hypothesis: Any, events: list[Any], validations: list[Any] | None = None) -> dict[str, Any]:
    item = dataclasses.asdict(hypothesis)
    item["falsifiable_ic_range"] = list(hypothesis.falsifiable_ic_range)
    item.update(
        {
            "pre_registered_at_utc": events[0].timestamp if events else None,
            "hypothesis_text": hypothesis.description or hypothesis.name,
            "formula_expression": None,
            "target_symbol": hypothesis.symbol or None,
            "target_timeframe": None,
            "target_regimes": [hypothesis.effective_regime],
            "max_allowable_tuning_trials": None,
            "consumed_tuning_trials": None,
            "author": None,
            "event_count": len(events),
            "lifecycle_events": [event_item(e) for e in events],
            # The latest `sf alpha validate` record (EvaluationLedger kind=alpha_validation); null = never validated.
            "validation": validation_item(validations[-1]) if validations else None,
            "validation_count": len(validations or []),
        }
    )
    return item


# --- routes -----------------------------------------------------------------


def _datasets(data_dir: Path) -> list[dict[str, Any]]:
    from sigforge.application.dataset_state import DatasetStateStore

    states = DatasetStateStore.from_root(_canonical(data_dir))
    seen: dict[str, dict[str, Any]] = {}
    for run in run_store(data_dir).runs():
        identity = run.dataset_identity
        key = identity.dataset_identity_fingerprint
        if key not in seen:
            seen[key] = dataset_item(identity, state=states.latest_for(identity.dataset_ref))
    return list(seen.values())


@router.get("/research/datasets")
async def bridge_research_datasets(request: Request) -> dict[str, Any]:
    data_dir = _data_dir(request)
    if data_dir is None:
        return {"datasets": [], "source": "research-run-store:no-data-dir"}
    try:
        datasets = await run_in_threadpool(_datasets, data_dir)
    except Exception as exc:  # noqa: BLE001
        return {"datasets": [], "source": "research-run-store:error", "detail": str(exc)}
    return {"datasets": datasets, "count": len(datasets), "source": "research-run-store:dataset-identity"}


@router.get("/research/runs")
async def bridge_research_runs(request: Request) -> dict[str, Any]:
    data_dir = _data_dir(request)
    if data_dir is None:
        return {"runs": [], "source": "research-run-store:no-data-dir"}
    try:
        runs = await run_in_threadpool(lambda: [run_item(r) for r in run_store(data_dir).runs()])
    except Exception as exc:  # noqa: BLE001
        return {"runs": [], "source": "research-run-store:error", "detail": str(exc)}
    return {"runs": runs, "count": len(runs), "source": "research-run-store"}


@router.get("/research/evidence")
async def bridge_research_evidence(request: Request, hypothesis_id: str | None = None) -> dict[str, Any]:
    data_dir = _data_dir(request)
    if data_dir is None:
        return {"evidence": [], "source": "research-evidence-store:no-data-dir"}
    try:
        rows = await run_in_threadpool(lambda: [evidence_item(e) for e in evidence_store(data_dir).records()])
    except Exception as exc:  # noqa: BLE001
        return {"evidence": [], "source": "research-evidence-store:error", "detail": str(exc)}
    if hypothesis_id:
        rows = [r for r in rows if r["hypothesis_id"] == hypothesis_id]
    return {"evidence": rows, "count": len(rows), "source": "research-evidence-store"}


@router.get("/research/certification")
async def bridge_research_certification(request: Request) -> dict[str, Any]:
    """master ``{certification}`` (null when no decision exists) + ``certified_candidate``."""
    data_dir = _data_dir(request)
    if data_dir is None:
        return {"certification": None, "certified_candidate": None, "decisions": [],
                "source": "certification-decision-store:no-data-dir"}
    try:
        decisions = await run_in_threadpool(certification_decisions, data_dir)
    except Exception as exc:  # noqa: BLE001
        return {"certification": None, "certified_candidate": None, "decisions": [],
                "source": "certification-decision-store:error", "detail": str(exc)}
    record = certification_record(decisions)
    return {
        "certification": record,
        "certified_candidate": record["candidate_id"] if record and record["status"] == "CERTIFIED" else None,
        "decisions": [decision_item(d) for d in decisions],
        "source": "certification-decision-store",
    }


@router.get("/research/pre-registered")
async def bridge_research_pre_registered(request: Request) -> dict[str, Any]:
    """Registered hypotheses restored from the Alpha Lifecycle Ledger."""

    def _load() -> dict[str, Any]:
        data_dir = _data_dir(request)
        view = hypothesis_registry_view(request.app.state.sf, data_dir=data_dir)
        if view is None:
            return {"hypotheses": [], "count": 0, "source": "alpha-lifecycle-ledger:absent"}
        evidence = validation_evidence(data_dir)
        items = [
            hypothesis_item(h, view.ledger.events(h.hypothesis_id), evidence.get(h.hypothesis_id))
            for h in view.hypotheses()
        ]
        return {
            "hypotheses": items,
            "count": len(items),
            "source": view.source,
            "validation_source": f"evaluation-ledger:{EVALUATION_DB_NAME}:alpha_validation",
        }

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001
        return {"hypotheses": [], "count": 0, "source": "alpha-lifecycle-ledger:error", "detail": str(exc)}


@router.get("/research/evidence-chain/{hypothesis_id}")
async def bridge_research_evidence_chain(request: Request, hypothesis_id: str) -> dict[str, Any]:
    """Real chain for one hypothesis: ledger events + linked evidence + decisions."""

    def _load() -> dict[str, Any]:
        sf = request.app.state.sf
        data_dir = _data_dir(request)
        view = hypothesis_registry_view(sf, data_dir=data_dir)
        if view is None:
            return {"hypothesis_id": hypothesis_id, "evidence_chain": None, "events": [], "count": 0,
                    "source": "alpha-lifecycle-ledger:absent"}
        hypothesis = view.registry.get(hypothesis_id) if hypothesis_id in view.present else None
        if hypothesis is None:
            return {"hypothesis_id": hypothesis_id, "evidence_chain": None, "events": [], "count": 0,
                    "source": view.source, "detail": "HYPOTHESIS_NOT_IN_LEDGER"}
        events = [event_item(e) for e in view.ledger.events(hypothesis_id)]
        evidence = (
            [evidence_item(e) for e in evidence_store(data_dir).records() if e.hypothesis_ref == hypothesis_id]
            if data_dir is not None else []
        )
        decisions = (
            [decision_item(d) for d in certification_decisions(data_dir) if d.hypothesis_id == hypothesis_id]
            if data_dir is not None else []
        )
        chain = {
            "hypothesis_id": hypothesis_id,
            "hypothesis": hypothesis_item(
                hypothesis, view.ledger.events(hypothesis_id), validation_evidence(data_dir).get(hypothesis_id)
            ),
            "current_status": hypothesis.status,
            "lifecycle_events": events,
            "research_evidence": evidence,
            "certification_decisions": decisions,
            "pre_registration_ref": {"registered_at_utc": events[0]["timestamp"] if events else None},
            "dataset_manifest_ref": None,
            "walk_forward_folds": None,
            "deflated_sharpe": None,
            "regime_stratification": None,
            "chain_integrity_signature": None,
        }
        return {"hypothesis_id": hypothesis_id, "evidence_chain": chain, "events": events,
                "count": len(events), "source": view.source}

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001
        return {"hypothesis_id": hypothesis_id, "evidence_chain": None, "events": [], "count": 0,
                "source": "alpha-lifecycle-ledger:error", "detail": str(exc)}


_LITERATURE_DISCLAIMER = (
    "Literature is a prior, not evidence: it suggests what to test and how much to discount "
    "published effects; it never replaces SigForge's own tests, gates or authorization."
)


@router.get("/research/literature")
async def bridge_research_literature() -> dict[str, Any]:
    """Core quant literature library (CHG-2026-11-014; docs/research/literature/registry.jsonl)."""

    def _load() -> dict[str, Any]:
        from sigforge.layer7_evolution.research.literature_registry import (
            REGISTRY_PATH,
            literature_summary,
            load_literature,
        )

        papers = load_literature()
        return {"papers": papers, "summary": literature_summary(papers), "source": REGISTRY_PATH.as_posix(),
                "disclaimer": _LITERATURE_DISCLAIMER}

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001 - an unreadable registry shows as empty, never invented
        return {"papers": [], "summary": None, "source": "literature-registry:error", "detail": str(exc),
                "disclaimer": _LITERATURE_DISCLAIMER}


@router.get("/research/literature/{paper_id}")
async def bridge_research_literature_entry(paper_id: str) -> dict[str, Any]:
    """One paper with its note text (``note_text`` null without a note); ``paper`` null when unknown."""

    def _load() -> dict[str, Any]:
        from sigforge.layer7_evolution.research.literature_registry import literature_entry

        return {"paper": literature_entry(paper_id), "disclaimer": _LITERATURE_DISCLAIMER}

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001
        return {"paper": None, "source": "literature-registry:error", "detail": str(exc),
                "disclaimer": _LITERATURE_DISCLAIMER}


# --- research screening view (owner 2026-11-05 "筛选"; CHG-2026-11-021) -------------------------

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREEN_FIELDS = ("factor", "source", "direction", "rebalance_every", "status", "n_periods", "rank_ic_mean",
                  "rank_ic_t", "gross_bps", "mean_turnover", "net_turnover_scaled_bps", "scaled_net_boot_lo_bps",
                  "scaled_net_boot_hi_bps", "deflated_sharpe_probability", "rationale",
                  # weekly discovery on the research universe (CHG-2026-11-023)
                  "library_entry", "panel", "direction_rank_ic_mean", "leg_liquidity_usdt")


def _read_json(path: Path) -> Any | None:
    import json

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# --- research dataset records (workspace data integrity records) ---------------------------------

# Data integrity records the research data jobs write in the workspace: one per research dataset
# directory, plus the Binance Data Vision archive status. Summarized as recorded, never interpreted.
_DATASET_RECORD_GLOBS = (
    "research/*/integrity.json",
    "research/*/*_integrity.json",
    "research/*/panels_status.json",
    "binance_vision/status.json",
)
_RECORD_TIMES = ("started_utc", "finished_utc")


def _scalar(value: Any) -> bool:
    return value is None or isinstance(value, (bool, int, float, str))


def _summarize(mapping: dict[str, Any], *, skip: tuple[str, ...] = ()) -> dict[str, Any]:
    """Scalars as-is; lists and dicts as ``<key>_count``; a dict of scalars flattened one level."""
    out: dict[str, Any] = {}
    for key, value in mapping.items():
        if key in skip:
            continue
        if _scalar(value):
            out[key] = value
        elif isinstance(value, dict) and value and all(_scalar(v) for v in value.values()):
            out.update({f"{key}.{inner}": v for inner, v in value.items()})
        elif isinstance(value, (list, dict)):
            out[f"{key}_count"] = len(value)
    return out


def dataset_record_item(path: Path, data_dir: Path) -> dict[str, Any]:
    item: dict[str, Any] = {
        "dataset": path.parent.name,
        "record": path.relative_to(data_dir).as_posix(),
        "databases": [
            {"file": db.name, "bytes": db.stat().st_size} for db in sorted(path.parent.glob("*.db")) if db.is_file()
        ],
    }
    document = _read_json(path)
    if not isinstance(document, dict):
        item["error"] = "unreadable"
        return item
    sections = document.get("steps") if isinstance(document.get("steps"), dict) else document.get("panels")
    item.update({key: document.get(key) for key in _RECORD_TIMES})
    item["steps"] = [
        {"step": name, **_summarize(step)} for name, step in (sections or {}).items() if isinstance(step, dict)
    ]
    item["summary"] = _summarize(document, skip=(*_RECORD_TIMES, "steps", "panels"))
    return item


@router.get("/research/dataset-records")
async def bridge_research_dataset_records(request: Request) -> dict[str, Any]:
    """The research datasets' data integrity records in the workspace (symbols, files, gaps, missing
    and errored items, fingerprints, coverage windows, database files), summarized as recorded."""
    data_dir = _data_dir(request)
    if data_dir is None or not data_dir.is_dir():
        return {"records": [], "count": 0, "source": "workspace-dataset-records:no-data-dir"}

    def _load() -> list[dict[str, Any]]:
        paths = sorted({p for pattern in _DATASET_RECORD_GLOBS for p in data_dir.glob(pattern) if p.is_file()})
        return [dataset_record_item(p, data_dir) for p in paths]

    try:
        records = await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001 - fail closed to an empty list with the reason
        return {"records": [], "count": 0, "source": "workspace-dataset-records:error", "detail": str(exc)}
    return {"records": records, "count": len(records), "source": "workspace-dataset-records"}


# --- the current research programme: confirmatory tests and data usage (tracked registries) -------

# Two-stage holdout results (CHG-2026-11-015), mirrored under docs/research by the evaluation runs.
_HOLDOUT_RESULTS = "docs/research/*-holdout-result.json"
_HOLDOUT_FIELDS = ("stage", "verdict", "n_periods", "period_hours", "net_mean_bps", "net_ci_low_bps",
                   "net_ci_high_bps", "stressed_net_mean_bps", "sharpe_annualized", "p_value", "criteria")


def holdout_results(root: Path = _REPO_ROOT) -> dict[str, dict[str, Any]]:
    """Two-stage holdout results by unit id, as recorded (batch 1 keeps segments in the unit spec)."""
    out: dict[str, dict[str, Any]] = {}
    for path in sorted(root.glob(_HOLDOUT_RESULTS)):
        document = _read_json(path)
        if not isinstance(document, dict) or not isinstance(document.get("units"), dict):
            continue
        for unit_id, unit in document["units"].items():
            if not isinstance(unit, dict):
                continue
            spec = unit.get("unit") if isinstance(unit.get("unit"), dict) else {}
            item = {key: unit.get(key) for key in _HOLDOUT_FIELDS}
            item.update({
                "family_id": document.get("family_id"),
                "evaluated_at": document.get("evaluated_at"),
                "lock": document.get("lock"),
                "segments": unit.get("segments") or spec.get("segments"),
                "result_ref": path.relative_to(root).as_posix(),
            })
            out[unit_id] = item
    return out


@router.get("/research/confirmatory-tests")
async def bridge_research_confirmatory_tests(request: Request) -> dict[str, Any]:
    """Every confirmatory test the project has run (``docs/registries/confirmatory_tests.json``, the DSR
    number of trials of cert-v2, plus UI-initiated one-shot holdout registrations), each with its holdout
    result when one exists."""
    data_dir = _data_dir(request)

    def _load() -> dict[str, Any]:
        from sigforge.layer7_evolution.research import confirmatory_registry
        from sigforge.layer7_evolution.research.holdout_test_job import load_ui_confirmatory_tests

        registry = confirmatory_registry.load_confirmatory_tests()
        holdouts = holdout_results()
        tests = [
            {
                "unit_id": entry["unit_id"],
                "evaluated": entry.get("evaluated"),
                "cells": entry.get("cells"),
                "verdict": entry.get("verdict"),
                "evidence_ref": entry.get("evidence_ref"),
                "count_basis": entry.get("count_basis"),
                "holdout": holdouts.get(entry["unit_id"]),
            }
            for entry in registry["entries"]
        ]
        if data_dir is not None:
            for item in load_ui_confirmatory_tests(data_dir):
                tests.append({
                    "unit_id": item.get("unit_id"),
                    "evaluated": item.get("evaluated"),
                    "cells": item.get("cells", 1),
                    "verdict": item.get("verdict"),
                    "evidence_ref": item.get("evidence_ref"),
                    "count_basis": item.get("count_basis"),
                    "holdout": item.get("holdout"),
                })
        return {"tests": tests, "count": len(tests), "not_counted": registry["not_counted"],
                "source": "docs/registries/confirmatory_tests.json"}

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001 - fail closed to an empty list with the reason
        return {"tests": [], "count": 0, "not_counted": [], "source": "confirmatory-registry:error", "detail": str(exc)}


@router.get("/research/data-usage")
async def bridge_research_data_usage(request: Request) -> dict[str, Any]:
    """Every recorded use of a data window by research (``docs/registries/data_usage.json``, plus UI holdout
    consumption records): the basis for calling a holdout window unused."""
    data_dir = _data_dir(request)

    def _load() -> dict[str, Any]:
        from sigforge.layer7_evolution.research.data_usage import load_data_usage
        from sigforge.layer7_evolution.research.holdout_test_job import load_ui_data_usage

        fields = ("id", "family", "symbols", "start", "end", "used_by", "evidence_ref")
        entries = [{key: entry.get(key) for key in fields} for entry in load_data_usage()]
        if data_dir is not None:
            for entry in load_ui_data_usage(data_dir):
                entries.append({key: entry.get(key) for key in fields})
        return {"entries": entries, "count": len(entries), "source": "docs/registries/data_usage.json"}

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001 - fail closed to an empty list with the reason
        return {"entries": [], "count": 0, "source": "data-usage-registry:error", "detail": str(exc)}


def _screening(data_dir: Path | None) -> dict[str, Any]:
    from datetime import datetime, timezone

    data = data_dir or Path("data")
    index: dict[str, Any] = {"status": "UNAVAILABLE", "members": [], "core": [], "watch": [], "detail": None}
    try:
        from sigforge.layer0_universe.crypto_index import (
            CONTRACT_NAME,
            CONTRACT_RELPATH,
            load_index_contract,
            month_view,
        )

        contract = load_index_contract(data / CONTRACT_RELPATH)
        view = month_view(contract, datetime.now(timezone.utc))
        index = {"status": "OK", "contract": CONTRACT_NAME, "fingerprint": contract.fingerprint[:16],
                 "generated_at": contract.generated_at, "month": getattr(view, "month", None),
                 "members": list(view.members), "core": list(view.core), "watch": list(getattr(view, "watch", ())),
                 "detail": None}
    except Exception as exc:  # noqa: BLE001 - a missing or stale contract is reported, never replaced by a list
        index["detail"] = f"{type(exc).__name__}: {exc}"
    status = _read_json(data / "research" / "single_evaluations" / "status.json") or {}
    discovery = []
    for path in sorted((data / "research").glob("factor_screen_*.json"), reverse=True):
        batch = _read_json(path) or {}
        discovery.append({"batch_id": batch.get("batch_id"), "file": path.name,
                          "generated_at": batch.get("generated_at"), "number_of_trials": batch.get("number_of_trials"),
                          "results": [{k: r.get(k) for k in _SCREEN_FIELDS} for r in batch.get("results") or []]})
    registry = _read_json(_REPO_ROOT / "docs" / "registries" / "confirmatory_tests.json") or {}
    certified = 0
    for path in _REPO_ROOT.glob("docs/audits/**/certification_decision.json"):
        certified += int((_read_json(path) or {}).get("decision") == "CERTIFIED")
    from sigforge.application.discovery_candidates import candidate_view

    return {"index": index, "units": status.get("units") or [], "units_checked_utc": status.get("finished_utc"),
            "discovery": discovery, "confirmatory_tests": len(registry.get("entries") or []),
            "certified_candidates": certified, "research_universe": _research_universe(data),
            **candidate_view(data),
            "source": "single_evaluations / factor_screen / crypto_index / research universe / discovery candidates "
                      "/ registries (read-only)"}


def _research_universe(data: Path) -> dict[str, Any]:
    """The research universe "crypto 100" in force (HG-UNIVERSE-DISCOVERY-1105); never a substitute list."""
    from datetime import datetime, timezone

    from sigforge.layer0_universe.crypto_index import load_index_contract, month_view
    from sigforge.layer0_universe.research_universe import (
        RESEARCH_CONTRACT_NAME,
        RESEARCH_CONTRACT_RELPATH,
        RESEARCH_RULE,
    )

    out: dict[str, Any] = {"status": "NOT_BUILT", "contract": RESEARCH_CONTRACT_NAME,
                           "decision": "HG-UNIVERSE-DISCOVERY-1105 (CHG-2026-11-023)", "planned_size": RESEARCH_RULE.size,
                           "month": None, "members": [], "core": [], "flags": [], "fingerprint": None,
                           "generated_at": None, "months": None, "detail": None}
    path = data / RESEARCH_CONTRACT_RELPATH
    if not path.is_file():
        return out
    try:
        contract = load_index_contract(path)
        view = month_view(contract, datetime.now(timezone.utc))
    except Exception as exc:  # noqa: BLE001 - reported, never replaced
        return {**out, "status": "UNAVAILABLE", "detail": f"{type(exc).__name__}: {exc}"}
    return {**out, "status": "OK", "month": view.month, "members": list(view.members), "core": list(view.core),
            "flags": list(view.flags), "fingerprint": contract.fingerprint[:16], "generated_at": contract.generated_at,
            "months": len(contract.months)}


@router.get("/research/screening")
async def bridge_research_screening(request: Request) -> dict[str, Any]:
    """Index membership, preregistered units' progress, discovery batches and candidate counts (read-only)."""
    return await run_in_threadpool(_screening, workspace_data_dir(request))  # where the research jobs write


class CandidateDecisionBody(BaseModel):
    confirm: str = Field(description="the candidate id typed again by the owner")
    approved_by: str = Field(description="the owner's name, recorded with the decision")
    note: str = ""


async def _decide(request: Request, candidate_id: str, body: CandidateDecisionBody, action: str) -> dict[str, Any]:
    from sigforge.application import discovery_candidates as dc

    fn = dc.preregister_candidate if action == "preregister" else dc.decline_candidate
    try:
        return await run_in_threadpool(fn, workspace_data_dir(request) or Path("data"), candidate_id, confirm=body.confirm,
                                       approved_by=body.approved_by, note=body.note)
    except dc.CandidateDecisionError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/research/candidates/{candidate_id}/preregister")
async def bridge_research_candidate_preregister(request: Request, candidate_id: str,
                                                body: CandidateDecisionBody) -> dict[str, Any]:
    """Owner approval (decision 3): freeze the candidate as a forward unit (HG-UNIVERSE-DISCOVERY-1105)."""
    return await _decide(request, candidate_id, body, "preregister")


@router.post("/research/candidates/{candidate_id}/decline")
async def bridge_research_candidate_decline(request: Request, candidate_id: str,
                                            body: CandidateDecisionBody) -> dict[str, Any]:
    """Owner decision not to preregister the candidate (recorded; the candidate is never re-opened)."""
    return await _decide(request, candidate_id, body, "decline")

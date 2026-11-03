"""Strategy-lifecycle bridge reads for the React frontend (master contract).

Read-only routes:

* ``GET /api/lifecycle/decay`` -- master ``decay_trackers[]`` built from the
  real ``AlphaDecayMonitor`` (signal IC / hit-rate over the decay window) for
  every recent ``live_alpha`` (symbol, regime) pair in the EvaluationLedger --
  the same pairs and halt threshold the ops gate uses -- plus the requested
  ``symbol``. The pre-master ``symbol``/``snapshot`` fields are kept.
  The monitor measures signal IC, not net edge in bps, so every bps field and
  the breach counters are ``null``. ``decay_status``: ``INSUFFICIENT`` (fewer
  samples than ``min_samples``), ``DECAYING`` (decay below the configured
  ``decay_halt_threshold``, i.e. the ops-gate decay check fails), else
  ``HEALTHY``. Nothing is revoked from here.
* ``GET /api/lifecycle/drift`` -- ``drift_metrics: []``: no KS/PSI feature
  drift monitor exists in the Python runtime. ``model_lifecycle[]`` lists the
  real ``ModelLifecycleRegistry`` states. ``evaluate_model_health`` is NOT
  called because the runtime records none of its inputs (decay / OOS IC /
  walk-forward) per model; calling it without inputs returns ``healthy=True``,
  which would turn UNKNOWN into PASS. ``health`` is therefore ``null``.
* ``GET /api/lifecycle/knowledge-base`` -- master ``knowledge[]`` from the
  Alpha Knowledge Graph (``build_graph`` + ``deaths`` + ``sources_exhausted``)
  over the Alpha Lifecycle Ledger (read-only copy, see bridge_research).
* ``GET /api/lifecycle/recommendations`` -- pending hypothesis drafts from
  the ``DraftStore`` (``alpha_drafts.json``): machine/human research proposals
  that only a human ``sf alpha approve`` can promote.

``POST decay-record`` and ``POST recommendations/approve`` stay 501: they are
governance writes (lifecycle ledger / draft approval) that must go through the
human CLI flows.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-lifecycle"])

DEFAULT_SYMBOL = "BTC/USDT"
DRAFT_STORE_NAME = "alpha_drafts.json"  # same file `sf alpha` uses (cli/alpha.py _paths)
MODEL_LIFECYCLE_DB = Path("model_governance") / "model_lifecycle.db"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- decay ------------------------------------------------------------------


def decay_tracker(snapshot: dict[str, Any], *, halt_threshold: float | None, evaluated_at: str) -> dict[str, Any]:
    samples = int(snapshot.get("sample_count") or 0)
    minimum = int(snapshot.get("min_samples") or 0)
    value = snapshot.get("decay")
    if samples < minimum:
        status = "INSUFFICIENT"
    elif halt_threshold is not None and value is not None and float(value) < float(halt_threshold):
        status = "DECAYING"
    else:
        status = "HEALTHY"
    symbol = str(snapshot.get("symbol"))
    regime = str(snapshot.get("regime") or "all")
    return {
        "tracker_id": f"{symbol}|{regime}",
        "hypothesis_id": None,
        "strategy_identity": None,
        "symbol": symbol,
        "regime": regime,
        "metric": snapshot.get("metric"),
        "decay_value": value,
        "ic": snapshot.get("ic"),
        "hit_rate": snapshot.get("hit_rate"),
        "sample_count": samples,
        "min_samples": minimum,
        "window_days": snapshot.get("window_days"),
        "halt_threshold": halt_threshold,
        "decay_status": status,
        "decay_status_rule": "INSUFFICIENT if sample_count<min_samples; DECAYING if decay<halt_threshold; else HEALTHY",
        "baseline_net_edge_bps": None,
        "current_realized_edge_bps": None,
        "decay_rate_pct": None,
        "half_life_days": None,
        "consecutive_sub_threshold_observations": None,
        "max_tolerated_sub_threshold": None,
        "last_evaluated_at_utc": evaluated_at,
        "revocation_reference": None,
    }


def _live_alpha_pairs(sf: Any, window_days: int) -> list[tuple[str, str]]:
    ledger = getattr(sf, "evaluation_ledger", None)
    if ledger is None:
        return []
    # Same (symbol, regime) selection the ops-gate decay check evaluates.
    from sigforge.layer7_evolution.alpha.ops_gate import _recent_live_alpha_pairs

    return _recent_live_alpha_pairs(ledger, window_days=window_days)


@router.get("/lifecycle/decay")
@router.get("/lifecycle/p3/decay", include_in_schema=False)  # legacy alias
async def bridge_lifecycle_decay(request: Request, symbol: str | None = None, regime: str = "") -> dict[str, Any]:
    sf = request.app.state.sf
    target = symbol or DEFAULT_SYMBOL
    monitor = getattr(sf, "alpha_decay_monitor", None)
    if monitor is None or not hasattr(monitor, "snapshot"):
        return {
            "decay_trackers": [],
            "symbol": target,
            "snapshot": None,
            "source": "alpha-decay-monitor:not-wired",
            "detail": "server runtime has no alpha_decay_monitor (alpha disabled or no signal store)",
        }
    alpha = getattr(getattr(sf, "settings", None), "alpha", None)
    halt = getattr(alpha, "decay_halt_threshold", None)
    window = int(getattr(alpha, "decay_window_days", 30) or 30)

    def _load() -> dict[str, Any]:
        pairs = _live_alpha_pairs(sf, window)
        if symbol and (symbol, regime) not in pairs:
            pairs.append((symbol, regime))
        now = _utc_now()
        trackers = [decay_tracker(monitor.snapshot(s, r), halt_threshold=halt, evaluated_at=now) for s, r in pairs]
        return {
            "decay_trackers": trackers,
            "symbol": target,
            "snapshot": monitor.snapshot(target, regime),
            "source": "alpha-decay-monitor",
        }

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001
        return {"decay_trackers": [], "symbol": target, "snapshot": None,
                "source": "alpha-decay-monitor:error", "detail": str(exc)}


@router.post("/lifecycle/decay-record")
@router.post("/lifecycle/p3/decay-record", include_in_schema=False)  # legacy alias
async def bridge_lifecycle_decay_record_not_wired() -> dict[str, Any]:
    raise HTTPException(
        status_code=501,
        detail="NOT_WIRED: decay observations come from the signal store / evaluation ledger, "
        "never from a REST-posted edge value (governance write)",
    )


# --- drift ------------------------------------------------------------------


def _model_lifecycle(data_dir: Path) -> list[dict[str, Any]] | None:
    path = data_dir / MODEL_LIFECYCLE_DB
    if not path.is_file():
        return None
    from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry

    registry = ModelLifecycleRegistry(path)
    by_model: dict[str, list[Any]] = {}
    for event in registry.history():
        if event.model_id != "*":
            by_model.setdefault(event.model_id, []).append(event)
    return [
        {
            "model_id": model_id,
            "lifecycle_state": registry.effective_state(model_id),
            "event_count": len(events),
            "last_event": events[-1].to_dict(),
            "health": None,
            "health_reason": "no recorded decay / OOS IC / walk-forward inputs for this model",
        }
        for model_id, events in by_model.items()
    ]


@router.get("/lifecycle/drift")
@router.get("/lifecycle/p3/drift", include_in_schema=False)  # legacy alias
async def bridge_lifecycle_drift(request: Request) -> dict[str, Any]:
    data_dir = getattr(request.app.state.sf, "data_dir", None)
    try:
        models = await run_in_threadpool(_model_lifecycle, Path(data_dir)) if data_dir is not None else None
        lifecycle_error = None
    except Exception as exc:  # noqa: BLE001
        models, lifecycle_error = None, str(exc)
    payload: dict[str, Any] = {
        "drift_metrics": [],
        "drift_monitor": {
            "available": False,
            "reason": "no KS/PSI feature-drift monitor exists in the Python runtime",
        },
        "model_lifecycle": models or [],
        "model_lifecycle_source": "model-lifecycle-registry" if models is not None else "model-lifecycle-registry:absent",
        "source": "frontend-bridge:drift-monitor-unavailable",
    }
    if lifecycle_error:
        payload["model_lifecycle_source"] = "model-lifecycle-registry:error"
        payload["detail"] = lifecycle_error
    return payload


# --- knowledge base -----------------------------------------------------------


def knowledge_entry(memory: Any) -> dict[str, Any]:
    cause = memory.death_cause
    return {
        "failure_id": f"{memory.hypothesis_id}:{cause.killed_at}",
        "hypothesis_id": memory.hypothesis_id,
        "factor_name": memory.hypothesis.source,
        "failure_category": cause.reason_primary,
        "falsified_at_utc": cause.killed_at,
        "rejection_root_cause": cause.evidence,
        "effective_regime": cause.effective_regime,
        "measured_regime": cause.measured_regime,
        "ic_mean": cause.ic_mean,
        "normalized_ic_mean": cause.normalized_ic_mean,
        "forbidden_parameter_space": None,
        "lessons_learned": None,
    }


@router.get("/lifecycle/knowledge-base")
@router.get("/lifecycle/p3/knowledge-base", include_in_schema=False)  # legacy alias
async def bridge_lifecycle_knowledge_base(request: Request) -> dict[str, Any]:
    from sigforge.api.bridge_research import hypothesis_registry_view

    sf = request.app.state.sf

    def _load() -> dict[str, Any]:
        from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, deaths, sources_exhausted

        view = hypothesis_registry_view(sf)
        if view is None:
            return {"knowledge": [], "deaths_by_reason": {}, "sources_exhausted": [],
                    "source": "alpha-lifecycle-ledger:absent"}
        graph = build_graph(view.registry, lifecycle_ledger=view.ledger)
        killed = [m for m in graph.memories if m.death_cause is not None and m.hypothesis_id in view.present]
        by_reason = {
            reason: [c.to_dict() for c in causes]
            for reason, causes in deaths(graph, group_by="reason").items()
        }
        return {
            "knowledge": [knowledge_entry(m) for m in killed],
            "deaths_by_reason": by_reason,
            "sources_exhausted": sources_exhausted(graph),
            "source": f"alpha-knowledge-graph:{view.source}",
        }

    try:
        return await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001
        return {"knowledge": [], "deaths_by_reason": {}, "sources_exhausted": [],
                "source": "alpha-knowledge-graph:error", "detail": str(exc)}


# --- recommendations --------------------------------------------------------

_REVIEW_TO_MASTER = {"pending": "PENDING_HUMAN_APPROVAL", "approved": "APPROVED", "rejected": "DISMISSED"}


def recommendation_item(draft: Any) -> dict[str, Any]:
    state = getattr(draft.review_state, "value", str(draft.review_state))
    lineage = draft.lineage.to_dict() if draft.lineage is not None and hasattr(draft.lineage, "to_dict") else None
    return {
        "recommendation_id": draft.draft_id,
        "parent_hypothesis_id": draft.extends_prior or None,
        "proposed_variation": draft.name or draft.description or draft.source,
        "source": draft.source,
        "symbol": draft.symbol or None,
        "target_regime": draft.effective_regime or None,
        "rationale": draft.rationale or None,
        "expected_improvement": None,
        "requires_human_approval": True,
        "approval_status": _REVIEW_TO_MASTER.get(state, state.upper()),
        "review_state": state,
        "machine_generated": bool(draft.machine_generated_provenance),
        "author_of_record": draft.author_of_record or None,
        "batch_id": draft.batch_id or None,
        "lineage": lineage,
        "created_at_utc": None,
        "approved_at_utc": None,
        "approved_by": None,
    }


@router.get("/lifecycle/recommendations")
@router.get("/lifecycle/p3/recommendations", include_in_schema=False)  # legacy alias
async def bridge_lifecycle_recommendations(request: Request) -> dict[str, Any]:
    from sigforge.layer7_evolution.alpha.research_directive import ALL_LINEAGE_BASES

    data_dir = getattr(request.app.state.sf, "data_dir", None)
    bases = [b.value for b in ALL_LINEAGE_BASES]
    if data_dir is None:
        return {"recommendations": [], "allowed_lineage_bases": bases, "source": "alpha-draft-store:no-data-dir"}
    path = Path(data_dir) / DRAFT_STORE_NAME

    def _load() -> list[dict[str, Any]]:
        from sigforge.layer7_evolution.alpha.draft import DraftStore

        return [recommendation_item(d) for d in DraftStore(path).all()]

    try:
        items = await run_in_threadpool(_load)
    except Exception as exc:  # noqa: BLE001
        return {"recommendations": [], "allowed_lineage_bases": bases,
                "source": "alpha-draft-store:error", "detail": str(exc)}
    return {
        "recommendations": items,
        "allowed_lineage_bases": bases,
        "approval_path": "human CLI only: sf alpha approve <draft_id>",
        "source": "alpha-draft-store" if path.is_file() else "alpha-draft-store:absent",
    }


@router.post("/lifecycle/recommendations/approve")
@router.post("/lifecycle/p3/recommendations/approve", include_in_schema=False)  # legacy alias
async def bridge_lifecycle_recommendation_approve_not_wired() -> dict[str, Any]:
    raise HTTPException(
        status_code=501,
        detail="NOT_WIRED: draft approval is a human governance write (sf alpha approve), not exposed over REST",
    )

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

Write route:

* ``POST /api/lifecycle/drafts`` -- the REST twin of ``sf alpha draft``: builds a
  ``DraftHypothesis`` from the five pre-registration elements, runs the same
  ``validate_draft_contract`` + ``check_draft_against_memory`` (killed-hypothesis
  memory from the workspace ledger, read-only) and, unless ``dry_run`` or blocked,
  appends it to the workspace ``DraftStore`` as PENDING. A draft is a proposal, not
  a hypothesis: nothing here touches the Lifecycle Ledger.

``POST decay-record`` and ``POST recommendations/approve`` stay 501: they are
governance writes (lifecycle ledger / draft approval) that must go through the
human CLI flows (``sf alpha approve <draft_id> --author <name>``).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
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


def knowledge_entry(memory: Any, last_validation: Any | None = None) -> dict[str, Any]:
    """``last_validation``: the hypothesis's latest ``alpha_validation`` record, read-only. The death cause
    takes its IC and measured regime from that record when the graph is built with an evaluation ledger;
    this read builds it without one (opening an EvaluationLedger creates tables), so they come from here."""
    cause = memory.death_cause
    lv = last_validation

    def _pick(own: Any, attr: str) -> Any:
        if own not in (None, ""):
            return own
        value = getattr(lv, attr, None) if lv is not None else None
        return value if value not in (None, "") else None

    return {
        "failure_id": f"{memory.hypothesis_id}:{cause.killed_at}",
        "hypothesis_id": memory.hypothesis_id,
        "factor_name": memory.hypothesis.source,
        "failure_category": cause.reason_primary,
        "falsified_at_utc": cause.killed_at,
        "rejection_root_cause": cause.evidence,
        "effective_regime": cause.effective_regime,
        "measured_regime": _pick(cause.measured_regime, "measured_regime"),
        "ic_mean": _pick(cause.ic_mean, "ic_mean"),
        "normalized_ic_mean": _pick(cause.normalized_ic_mean, "normalized_ic_mean"),
        "forbidden_parameter_space": None,
        "lessons_learned": None,
    }


@router.get("/lifecycle/knowledge-base")
async def bridge_lifecycle_knowledge_base(request: Request) -> dict[str, Any]:
    from sigforge.api.bridge_research import hypothesis_registry_view, validation_evidence
    from sigforge.api.workspace import workspace_data_dir

    sf = request.app.state.sf
    # The ledger is a research artifact: the workspace's, not the trading runtime's own store.
    workspace = workspace_data_dir(request)

    def _load() -> dict[str, Any]:
        from sigforge.layer7_evolution.alpha.knowledge_graph import build_graph, deaths, sources_exhausted

        view = hypothesis_registry_view(sf, data_dir=workspace)
        if view is None:
            return {"knowledge": [], "deaths_by_reason": {}, "sources_exhausted": [],
                    "source": "alpha-lifecycle-ledger:absent"}
        graph = build_graph(view.registry, lifecycle_ledger=view.ledger)
        evidence = validation_evidence(workspace)
        killed = [m for m in graph.memories if m.death_cause is not None and m.hypothesis_id in view.present]
        by_reason = {
            reason: [c.to_dict() for c in causes]
            for reason, causes in deaths(graph, group_by="reason").items()
        }
        return {
            "knowledge": [knowledge_entry(m, (evidence.get(m.hypothesis_id) or [None])[-1]) for m in killed],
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
async def bridge_lifecycle_recommendations(request: Request) -> dict[str, Any]:
    from sigforge.layer7_evolution.alpha.research_directive import ALL_LINEAGE_BASES

    from sigforge.api.workspace import workspace_data_dir

    # Drafts are research proposals (`sf alpha` writes them to the workspace), not runtime state.
    data_dir = workspace_data_dir(request)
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


class DraftBody(BaseModel):
    """The five pre-registration elements plus authorship (``sf alpha draft`` arguments)."""

    source: str = Field("", max_length=200)
    expected_direction: str = Field("", max_length=20)
    effective_regime: str = Field("", max_length=40)
    falsifiable_ic_range: list[float] | None = Field(None, min_length=2, max_length=2)
    invalidation_condition: str = Field("", max_length=2000)
    name: str = Field("", max_length=200)
    description: str = Field("", max_length=4000)
    rationale: str = Field("", max_length=4000)
    author_of_record: str = Field("", max_length=120)
    symbol: str = Field("", max_length=40)
    extends_prior: str | None = Field(None, max_length=40)
    human_override: str | None = Field(None, max_length=2000)
    dry_run: bool = False


_DRAFT_WRITE_LOCK = threading.Lock()


def draft_from_body(body: DraftBody, draft_id: str) -> Any:
    from sigforge.layer7_evolution.alpha.draft import DraftHypothesis

    rng = body.falsifiable_ic_range
    return DraftHypothesis(
        draft_id=draft_id,
        source=body.source.strip(),
        expected_direction=body.expected_direction.strip(),
        effective_regime=body.effective_regime.strip(),
        falsifiable_ic_range=(float(rng[0]), float(rng[1])) if rng else None,
        invalidation_condition=body.invalidation_condition.strip(),
        description=body.description.strip(),
        name=body.name.strip(),
        rationale=body.rationale.strip(),
        author_of_record=body.author_of_record.strip(),
        symbol=body.symbol.strip(),
        extends_prior=(body.extends_prior or "").strip() or None,
        human_override=(body.human_override or "").strip() or None,
    )


def submit_draft(sf: Any, workspace: Path, body: DraftBody) -> dict[str, Any]:
    """Contract + memory check, then (not dry_run, nothing blocked) a PENDING DraftStore entry."""
    from sigforge.api.bridge_research import hypothesis_registry_view
    from sigforge.layer7_evolution.alpha.draft import (
        DraftStore,
        check_draft_against_memory,
        new_draft_id,
        validate_draft_contract,
    )
    from sigforge.layer7_evolution.alpha.memory import build_memory_view

    draft = draft_from_body(body, new_draft_id())
    contract = validate_draft_contract(draft)
    view = hypothesis_registry_view(sf, data_dir=workspace)
    memories = build_memory_view(view.registry, lifecycle_ledger=view.ledger) if view is not None else []
    memory = check_draft_against_memory(draft, memories)
    blocked = [
        name
        for name, failed in (
            ("contract", not contract.ok),
            ("memory", not memory.allowed),
            # W2: a human is the author of record; the approval writes that name into the ledger.
            ("author_of_record", not draft.author_of_record),
        )
        if failed
    ]
    path = workspace / DRAFT_STORE_NAME
    saved = not body.dry_run and not blocked
    if saved:
        with _DRAFT_WRITE_LOCK:
            DraftStore(path).save(draft)
    return {
        "saved": saved,
        "dry_run": body.dry_run,
        "draft_id": draft.draft_id if saved else None,
        "draft": draft.to_dict(),
        "contract": contract.to_dict(),
        "memory": memory.to_dict(),
        "memory_hypotheses": len(memories),
        "blocked_by": blocked,
        "saved_to": str(path) if saved else None,
        "next_steps": (
            [
                f'sf alpha approve {draft.draft_id} --author "{draft.author_of_record}" --data-dir "{workspace}"',
                f'sf alpha validate --hypothesis <assigned id> --data-dir "{workspace}"',
            ]
            if saved
            else []
        ),
        "source": "alpha-draft-store",
    }


@router.post("/lifecycle/drafts")
async def bridge_lifecycle_draft_submit(request: Request, body: DraftBody) -> dict[str, Any]:
    from sigforge.api.workspace import workspace_data_dir

    workspace = workspace_data_dir(request)
    if workspace is None:
        raise HTTPException(status_code=503, detail="NO_WORKSPACE: the server has no research workspace data dir")
    return await run_in_threadpool(submit_draft, request.app.state.sf, Path(workspace), body)


@router.post("/lifecycle/recommendations/approve")
async def bridge_lifecycle_recommendation_approve_not_wired() -> dict[str, Any]:
    raise HTTPException(
        status_code=501,
        detail="NOT_WIRED: draft approval is a human governance write (sf alpha approve), not exposed over REST",
    )

"""Pure assembler: envelopes (+ optional ledger view) → ReplayNarrative."""

from __future__ import annotations

from typing import Any

from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.replay.types import (
    GapMarker,
    GapReason,
    ReplayNarrative,
    ReplayRequest,
    ReplayStep,
    VersionRef,
)

# Minimal decision-flow spine for coverage reporting (Design §6)
_SPINE_NODES: tuple[str, ...] = (
    "trade_intent",
    "order_command",
    "outcome",
)

_EVENT_TO_SPINE: dict[str, str] = {
    "trade_intent": "trade_intent",
    "trade_intent_submitted": "trade_intent",
    "order_command": "order_command",
    "order_command_created": "order_command",
    # Pipeline / EventType.ORDER_COMMAND_ISSUED (Obs-R2 alignment; no new EventType)
    "order_command_issued": "order_command",
    "outcome": "outcome",
    "outcome_recorded": "outcome",
}


def _as_version_ref(raw: VersionRef | dict[str, Any]) -> VersionRef:
    if isinstance(raw, VersionRef):
        ver = raw.version if raw.version not in (None, "") else "unavailable"
        return VersionRef(name=raw.name, version=str(ver), source=raw.source)
    name = str(raw.get("name") or "unknown")
    ver = raw.get("version")
    if ver is None or ver == "":
        ver = "unavailable"
    return VersionRef(name=name, version=str(ver), source=str(raw.get("source") or ""))


def assemble_narrative(
    envelopes: list[EventEnvelope],
    request: ReplayRequest,
    *,
    ledger_view: list[dict[str, Any]] | None = None,
) -> ReplayNarrative:
    steps: list[ReplayStep] = []
    warnings: list[str] = []
    seen_types: set[str] = set()

    for env in envelopes:
        if not request.include_commands and env.event_type.startswith("command"):
            continue
        seen_types.add(env.event_type)
        schema = env.schema_version or "unavailable"
        if schema in ("", "legacy"):
            if schema == "legacy":
                warnings.append(f"legacy schema on event {env.event_id}")
            schema = schema or "unavailable"
        summary = {}
        if env.payload:
            # shallow summary — no mutation of store
            summary = {k: env.payload[k] for k in list(env.payload)[:8]}
        steps.append(
            ReplayStep(
                sequence=env.sequence,
                occurred_at=env.occurred_at,
                event_id=env.event_id,
                event_type=env.event_type,
                producer=env.producer,
                plane=env.plane,
                schema_version=schema,
                payload_summary=summary,
                payload_ref=env.payload_ref,
                aggregate_type=env.aggregate_type,
                aggregate_id=env.aggregate_id,
                contract_refs={
                    k: env.payload.get(k)
                    for k in ("intent_id", "order_id", "outcome_id", "policy_verdict_id")
                    if isinstance(env.payload, dict) and env.payload.get(k) is not None
                },
            )
        )

    covered_spine: set[str] = set()
    for et in seen_types:
        node = _EVENT_TO_SPINE.get(et)
        if node:
            covered_spine.add(node)

    gaps: list[GapMarker] = []
    coverage: dict[str, bool] = {}
    for node in _SPINE_NODES:
        ok = node in covered_spine
        coverage[node] = ok
        if not ok:
            gaps.append(
                GapMarker(
                    expected_spine_node=node,
                    reason=GapReason.MISSING_EVENT,
                    detail=f"no event mapped to spine node {node}",
                )
            )

    model_refs = [_as_version_ref(r) for r in request.model_refs]
    plugin_refs = [_as_version_ref(r) for r in request.plugin_refs]
    config_refs = [_as_version_ref(r) for r in request.config_refs]
    for ref in (*model_refs, *plugin_refs, *config_refs):
        if ref.version == "unavailable":
            gaps.append(
                GapMarker(
                    expected_spine_node=ref.name,
                    reason=GapReason.VERSION_UNAVAILABLE,
                    detail=f"{ref.source or 'ref'} version unavailable",
                )
            )

    return ReplayNarrative(
        correlation_id=request.correlation_id,
        steps=steps,
        gaps=gaps,
        warnings=warnings,
        spine_coverage=coverage,
        provenance_summary={
            "schema_versions": sorted({s.schema_version for s in steps}),
            "model_refs": [r.model_dump() for r in model_refs],
            "plugin_refs": [r.model_dump() for r in plugin_refs],
            "config_refs": [r.model_dump() for r in config_refs],
        },
        ledger_view=ledger_view,
        read_only=True,
        produces_facts=False,
        is_decision=False,
    )

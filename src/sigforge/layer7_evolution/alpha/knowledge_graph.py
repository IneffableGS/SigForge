"""B2-I1/I2: Alpha Knowledge Graph - read-only association projection (ADR-B2 BD-1..BD-4).

Pure projection over the existing truth sources (Registry current state +
LifecycleLedger lifecycle facts & creation evidence + EvaluationLedger
validation evidence). Zero write paths, zero new storage, no caching: the
graph is assembled on demand and is deterministic for identical inputs.

Edge facts (BD-4 vocabulary):
- HAS_SOURCE / VALID_IN: hypothesis contract (source / effective_regime) plus
  any explicit context in the creation evidence.
- DIED_WITH: terminal lifecycle transition reason.primary (REASON_PRIMARY_CODES).
- Lineage edges (EXTENDS / COUNTERS / CONDITIONS / OVERRIDES): reconstructed
  from the creation-event evidence - structured ResearchLineage when present,
  else the A2-era flat extends_prior / human_override fallback (same semantics
  as cycle._lineage_from_evidence / check_exit_a).

Assembly reuses build_memory_view and the cycle lineage helpers (BD-9: reuse
the same projection family, never copy implementations).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable

from sigforge.layer7_evolution.alpha.cycle import (
    _approval_evidence,
    _lineage_from_evidence,
)
from sigforge.layer7_evolution.alpha.memory import (
    HypothesisMemory,
    build_memory_view,
    death_ledger_by_reason,
    death_ledger_by_regime,
    death_ledger_by_source,
)

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        AlphaHypothesis,
        HypothesisRegistry,
    )
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
    from sigforge.layer7_evolution.ledger import EvaluationLedger

NODE_HYPOTHESIS = "hypothesis"
NODE_SOURCE = "source"
NODE_CONTEXT = "context"
NODE_REASON = "reason"

EDGE_HAS_SOURCE = "HAS_SOURCE"
EDGE_VALID_IN = "VALID_IN"
EDGE_DIED_WITH = "DIED_WITH"
EDGE_EXTENDS = "EXTENDS"
EDGE_COUNTERS = "COUNTERS"
EDGE_CONDITIONS = "CONDITIONS"
EDGE_OVERRIDES = "OVERRIDES"

# ResearchLineage basis -> hypothesis-to-hypothesis edge type.
# NEW_SOURCE / NEW_CONTEXT express themselves through HAS_SOURCE / VALID_IN
# attribute edges and produce no extra edge here. CONDITIONING / OVERRIDE_PRIOR
# produce a hypothesis edge only when a ref_hypothesis_id is present (G3 does
# not require one for these codes).
_EDGE_BY_BASIS = {
    "EXTENDS_PRIOR": EDGE_EXTENDS,
    "COUNTER_HYPOTHESIS": EDGE_COUNTERS,
    "CONDITIONING": EDGE_CONDITIONS,
    "OVERRIDE_PRIOR": EDGE_OVERRIDES,
}


@dataclass(frozen=True)
class GraphNode:
    """One graph node. node_type in NODE_* vocabulary."""

    node_type: str
    node_id: str
    label: str = ""

    def to_dict(self) -> dict:
        return {"node_type": self.node_type, "node_id": self.node_id, "label": self.label}


@dataclass(frozen=True)
class GraphEdge:
    """One typed edge. edge_type in EDGE_* vocabulary.

    provenance answers "why does this edge exist": the creation-evidence JSON
    (primary) plus a ledger timestamp reference (secondary). Dataclass-level
    event ids are NOT promised (ADR-B2 BD-4).
    """

    edge_type: str
    source: str
    target: str
    provenance: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "edge_type": self.edge_type,
            "source": self.source,
            "target": self.target,
            "provenance": self.provenance,
        }


@dataclass(frozen=True)
class KnowledgeGraph:
    """Association projection: nodes + typed edges over the truth sources."""

    hypotheses: tuple["AlphaHypothesis", ...]
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    memories: tuple[HypothesisMemory, ...]

    def to_dict(self) -> dict:
        return {
            "hypotheses": [h.hypothesis_id for h in self.hypotheses],
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }

    def nodes_of(self, node_type: str) -> tuple[GraphNode, ...]:
        return tuple(n for n in self.nodes if n.node_type == node_type)

    def edges_of(self, edge_type: str) -> tuple[GraphEdge, ...]:
        return tuple(e for e in self.edges if e.edge_type == edge_type)


def _explicit_context(evidence: dict) -> str | None:
    ctx = evidence.get("context")
    if isinstance(ctx, str) and ctx.strip():
        return ctx.strip()
    return None


def _lineage_edge_provenance(
    *,
    basis: str,
    ref: str,
    lineage_evidence: str,
    ledger_ref: str | None,
    context: str | None,
) -> dict:
    payload: dict = {
        "source": "lineage",
        "basis": basis,
        "ref_hypothesis_id": ref,
        "ledger_ref": ledger_ref,
    }
    if lineage_evidence:
        payload["lineage_evidence"] = lineage_evidence
    if context:
        payload["context"] = context
    return payload


def _flat_edge_provenance(*, kind: str, ledger_ref: str | None, context: str | None) -> dict:
    payload: dict = {"source": f"flat_{kind}", "ledger_ref": ledger_ref}
    if context:
        payload["context"] = context
    return payload


def _build_nodes(
    memories: list[HypothesisMemory], explicit_contexts: set[str]
) -> tuple[GraphNode, ...]:
    sources: set[str] = set()
    contexts: set[str] = set(explicit_contexts)
    reasons: set[str] = set()
    for memory in memories:
        h = memory.hypothesis
        sources.add(h.source)
        contexts.add(h.effective_regime)
        if memory.death_cause is not None:
            reasons.add(memory.death_cause.reason_primary)
    nodes: list[GraphNode] = []
    nodes.extend(GraphNode(NODE_HYPOTHESIS, m.hypothesis.hypothesis_id) for m in memories)
    nodes.extend(GraphNode(NODE_SOURCE, s) for s in sorted(sources))
    nodes.extend(GraphNode(NODE_CONTEXT, c) for c in sorted(contexts))
    nodes.extend(GraphNode(NODE_REASON, r) for r in sorted(reasons))
    return tuple(nodes)


def _build_edges(
    memories: list[HypothesisMemory], registered_ids: set[str]
) -> tuple[GraphEdge, ...]:
    edges: list[GraphEdge] = []
    for memory in memories:
        h = memory.hypothesis
        hid = h.hypothesis_id
        edges.append(GraphEdge(EDGE_HAS_SOURCE, hid, h.source, {"source": "contract"}))
        edges.append(GraphEdge(EDGE_VALID_IN, hid, h.effective_regime, {"source": "contract"}))
        if memory.death_cause is not None:
            edges.append(
                GraphEdge(
                    EDGE_DIED_WITH,
                    hid,
                    memory.death_cause.reason_primary,
                    {
                        "source": "lifecycle",
                        "reason_primary": memory.death_cause.reason_primary,
                        "killed_at": memory.death_cause.killed_at,
                    },
                )
            )
        evidence = _approval_evidence(memory)
        ledger_ref = memory.lifecycle[0].timestamp if memory.lifecycle else None
        context = _explicit_context(evidence)
        if context:
            edges.append(
                GraphEdge(
                    EDGE_VALID_IN,
                    hid,
                    context,
                    {"source": "creation_evidence", "ledger_ref": ledger_ref},
                )
            )
        basis, ref, lineage_evidence = _lineage_from_evidence(evidence)
        if basis is not None:
            if ref and ref in registered_ids and basis in _EDGE_BY_BASIS:
                edges.append(
                    GraphEdge(
                        _EDGE_BY_BASIS[basis],
                        hid,
                        ref,
                        _lineage_edge_provenance(
                            basis=basis,
                            ref=ref,
                            lineage_evidence=lineage_evidence,
                            ledger_ref=ledger_ref,
                            context=context,
                        ),
                    )
                )
        else:
            ext = evidence.get("extends_prior")
            if ext and str(ext) in registered_ids:
                edges.append(
                    GraphEdge(
                        EDGE_EXTENDS,
                        hid,
                        str(ext),
                        _flat_edge_provenance(
                            kind="extends_prior", ledger_ref=ledger_ref, context=context
                        ),
                    )
                )
            override = evidence.get("human_override")
            if override and str(override) in registered_ids:
                edges.append(
                    GraphEdge(
                        EDGE_OVERRIDES,
                        hid,
                        str(override),
                        _flat_edge_provenance(
                            kind="human_override", ledger_ref=ledger_ref, context=context
                        ),
                    )
                )
    return tuple(sorted(edges, key=lambda e: (e.edge_type, e.source, e.target)))


def build_graph(
    registry: "HypothesisRegistry",
    *,
    lifecycle_ledger: "LifecycleLedger | None" = None,
    evaluation_ledger: "EvaluationLedger | None" = None,
    decay_provider: Callable | None = None,
) -> KnowledgeGraph:
    """Assemble the read-only association projection (B2-I1/I2).

    Pure function: identical inputs -> identical output. No writes, no new
    storage. Assembly reuses build_memory_view (same truth sources as Memory).
    """
    memories = build_memory_view(
        registry,
        lifecycle_ledger=lifecycle_ledger,
        evaluation_ledger=evaluation_ledger,
        decay_provider=decay_provider,
    )
    registered_ids = {h.hypothesis_id for h in registry.all()}
    explicit_contexts: set[str] = set()
    for memory in memories:
        ctx = _explicit_context(_approval_evidence(memory))
        if ctx:
            explicit_contexts.add(ctx)
    nodes = _build_nodes(memories, explicit_contexts)
    edges = _build_edges(memories, registered_ids)
    return KnowledgeGraph(
        hypotheses=tuple(registry.all()),
        nodes=nodes,
        edges=edges,
        memories=tuple(memories),
    )


# ---------------------------------------------------------------------------
# B2-I3..I7: query primitives (ADR-B2 BD-7 / BD-8). All read-only projections.
# ---------------------------------------------------------------------------

_ALIVE_STATUSES = frozenset({"passed", "shadow", "small_capital", "production"})
_LINEAGE_EDGE_TYPES = frozenset({EDGE_EXTENDS, EDGE_COUNTERS, EDGE_CONDITIONS, EDGE_OVERRIDES})

MATCHER_VERSION = "semantic_matcher_v0.1"
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "based", "be", "been", "before",
    "by", "for", "from", "in", "into", "is", "it", "its", "of", "on", "or",
    "our", "over", "per", "the", "this", "that", "to", "under", "up", "use",
    "used", "using", "via", "was", "were", "with", "your",
})


_DEATH_GROUPERS = {
    "source": death_ledger_by_source,
    "regime": death_ledger_by_regime,
    "reason": death_ledger_by_reason,
}


def deaths(graph: KnowledgeGraph, *, group_by: str) -> dict:
    """I3: killed hypotheses grouped by source | regime | reason (B-E2).

    Delegates to the existing death_ledger_by_* projections (memory.py) -
    same implementation family, never a copy (BD-9).
    """
    try:
        grouper = _DEATH_GROUPERS[group_by]
    except KeyError:
        raise ValueError(
            f"group_by must be one of 'source' | 'regime' | 'reason', got {group_by!r}"
        ) from None
    return grouper(list(graph.memories))


def lineage_trace(graph: KnowledgeGraph, hypothesis_id: str) -> dict:
    """I4: upstream / downstream lineage chains with edge basis and provenance.

    upstream  = hypotheses this one references via lineage edges (parents).
    downstream = hypotheses that reference this one (children).
    Multi-hop BFS with cycle detection (report, never loop). A hypothesis with
    no creation-evidence lineage reports provenance="unknown" (ADR-B2 BD-4).
    """
    registered = {h.hypothesis_id for h in graph.hypotheses}
    if hypothesis_id not in registered:
        raise KeyError(f"unknown hypothesis_id {hypothesis_id!r}")

    by_source: dict[str, list[GraphEdge]] = {}
    by_target: dict[str, list[GraphEdge]] = {}
    for edge in graph.edges:
        if edge.edge_type in _LINEAGE_EDGE_TYPES:
            by_source.setdefault(edge.source, []).append(edge)
            by_target.setdefault(edge.target, []).append(edge)

    def walk(adjacency: dict[str, list[GraphEdge]], start: str) -> tuple[list[dict], bool]:
        hops: list[dict] = []
        visited = {start}
        cycle = False
        frontier = [start]
        depth = 0
        while frontier:
            depth += 1
            next_frontier: list[str] = []
            for node in frontier:
                for edge in adjacency.get(node, ()):
                    is_up = adjacency is by_source
                    other = edge.target if is_up else edge.source
                    if other in visited:
                        cycle = True
                        continue
                    visited.add(other)
                    hops.append({
                        "hop": depth,
                        "hypothesis_id": other,
                        "edge_type": edge.edge_type,
                        "basis": edge.provenance.get("basis"),
                        "provenance": edge.provenance,
                    })
                    next_frontier.append(other)
            frontier = next_frontier
        return hops, cycle

    upstream, up_cycle = walk(by_source, hypothesis_id)
    downstream, down_cycle = walk(by_target, hypothesis_id)

    sources = [e for e in by_source.get(hypothesis_id, ())]
    if sources:
        provenance = "lineage" if any(e.provenance.get("source") == "lineage" for e in sources) else "flat"
    else:
        provenance = "unknown"

    return {
        "hypothesis_id": hypothesis_id,
        "lineage_provenance": provenance,
        "upstream": upstream,
        "downstream": downstream,
        "cycle_detected": up_cycle or down_cycle,
    }


def sources_exhausted(graph: KnowledgeGraph, *, min_deaths: int = 2) -> list[dict]:
    """I5: BD-7 derived source exhaustion - query-only, never persisted."""
    if int(min_deaths) < 1:
        raise ValueError("min_deaths must be >= 1")
    sources = sorted({m.hypothesis.source for m in graph.memories})
    result: list[dict] = []
    for source in sources:
        group = [m for m in graph.memories if m.hypothesis.source == source]
        killed = [m for m in group if m.current_status == "killed"]
        survivors = [m for m in group if m.current_status in _ALIVE_STATUSES]
        result.append({
            "source": source,
            "killed_count": len(killed),
            "survivor_count": len(survivors),
            "killed_hypothesis_ids": [m.hypothesis_id for m in killed],
            "survivor_hypothesis_ids": [m.hypothesis_id for m in survivors],
            "exhausted": len(killed) >= int(min_deaths) and not survivors,
        })
    return result


def _tokens(text: str) -> frozenset[str]:
    import re

    parts = re.split(r"[^a-z0-9]+", text.lower())
    return frozenset(t for t in parts if t and t not in _STOPWORDS)


def _claim_tokens(claim: dict) -> frozenset[str]:
    fields: list[str] = []
    for key in ("source", "expected_direction", "direction", "context", "name", "description"):
        value = claim.get(key)
        if isinstance(value, str):
            fields.append(value)
        elif isinstance(value, (list, tuple)):
            fields.extend(str(x) for x in value)
    return _tokens(" ".join(fields))


def _hypothesis_tokens(memory: HypothesisMemory) -> frozenset[str]:
    h = memory.hypothesis
    parts = [h.source, h.expected_direction, h.effective_regime, h.name, h.description]
    context = _explicit_context(_approval_evidence(memory))
    if context:
        parts.append(context)
    return _tokens(" ".join(str(p) for p in parts if p))


def semantic_neighbors(graph: KnowledgeGraph, claim: dict, *, top_k: int = 5) -> dict:
    """I6: advisory semantic similarity (BD-5) - deterministic Jaccard v0.1.

    Returns a matcher_version envelope; produces NO eliminating verdict and
    writes nothing (advisory only, never GateVerdict).
    """
    if int(top_k) < 1:
        raise ValueError("top_k must be >= 1")
    claim_tokens = _claim_tokens(claim)
    scored: list[tuple[float, str]] = []
    for memory in graph.memories:
        hyp_tokens = _hypothesis_tokens(memory)
        if not claim_tokens or not hyp_tokens:
            continue
        score = len(claim_tokens & hyp_tokens) / len(claim_tokens | hyp_tokens)
        if score > 0:
            scored.append((score, memory.hypothesis_id))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    neighbors = [
        {"hypothesis_id": hid, "score": round(score, 6)} for score, hid in scored[: int(top_k)]
    ]
    return {"matcher_version": MATCHER_VERSION, "neighbors": neighbors}


def collision_view(graph: KnowledgeGraph, *, cycle_start: str | None = None) -> dict:
    """I7: (source, regime) collision view feeding M5 A/C and G4 (BD-8 #5).

    Delegates to split_cycles + check_exit_a (cycle.py): M5 assertion
    semantics stay byte-identical (parity is a hard constraint).
    """
    from sigforge.layer7_evolution.alpha.cycle import check_exit_a, split_cycles

    cycle1, cycle2 = split_cycles(list(graph.memories), cycle_start)
    check = check_exit_a(cycle1, cycle2)
    return {
        "ok": check.ok,
        "collisions": check.detail.get("collisions", []),
        "violations": list(check.violations),
    }

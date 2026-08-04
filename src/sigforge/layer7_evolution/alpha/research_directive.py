"""B1-I1: ResearchDirective — first-class research directive contract (Q5).

A directive is the input contract for the B1 generator: which symbols /
sources / contexts to explore, the per-round machine draft budget, and which
lineage codes are allowed. It is a frozen data object so the future autonomous
Researcher can produce the same type without touching B1's core.

Planner / priority / cost scheduling are B4 concerns and deliberately absent.
"""
from __future__ import annotations

from sigforge.layer7_evolution.alpha.canonical import content_hash
from dataclasses import dataclass, field

from sigforge.layer7_evolution.alpha.lineage import LineageBasis

ALL_LINEAGE_BASES: tuple[LineageBasis, ...] = (
    LineageBasis.NEW_SOURCE,
    LineageBasis.NEW_CONTEXT,
    LineageBasis.EXTENDS_PRIOR,
    LineageBasis.COUNTER_HYPOTHESIS,
    LineageBasis.CONDITIONING,
    LineageBasis.OVERRIDE_PRIOR,
)


@dataclass(frozen=True)
class ResearchDirective:
    """Frozen research directive consumed by the B1 generator."""

    symbols: list[str]
    sources: list[str] = field(default_factory=list)  # whitelist; empty = whole pool
    contexts: list[str] = field(default_factory=list)  # allowed dims; empty = regime only
    budget: int = 20  # machine draft cap per round
    allowed_lineage: tuple[LineageBasis, ...] = ALL_LINEAGE_BASES
    reference_cycle: str | None = None  # optional Memory anchor
    school: str | None = None  # optional B5 arm-school attribution (research side)

    def __post_init__(self) -> None:
        if int(self.budget) <= 0:
            raise ValueError("budget must be a positive integer")

    def canonical(self) -> dict:
        """Deterministic canonical form (sorted collections, stable output)."""
        payload = {
            "symbols": sorted(self.symbols),
            "sources": sorted(self.sources),
            "contexts": sorted(self.contexts),
            "budget": int(self.budget),
            "allowed_lineage": [b.value for b in self.allowed_lineage],
            "reference_cycle": self.reference_cycle,
        }
        if self.school is not None:
            payload["school"] = self.school
        return payload

    def directive_hash(self) -> str:
        """Stable content hash: identical directives hash identically."""
        return content_hash(self.canonical())

    def to_dict(self) -> dict:
        return self.canonical()

    @classmethod
    def from_dict(cls, payload: dict) -> "ResearchDirective":
        return cls(
            symbols=[str(x) for x in payload.get("symbols", [])],
            sources=[str(x) for x in payload.get("sources", [])],
            contexts=[str(x) for x in payload.get("contexts", [])],
            budget=int(payload.get("budget", 20)),
            allowed_lineage=tuple(
                LineageBasis(str(x))
                for x in payload.get(
                    "allowed_lineage", [b.value for b in ALL_LINEAGE_BASES]
                )
            ),
            reference_cycle=payload.get("reference_cycle"),
            school=payload.get("school"),
        )
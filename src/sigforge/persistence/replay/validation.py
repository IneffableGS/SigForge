"""Replay Validation — DRIFT-4: Narrative ≠ Decision; no config activate."""

from __future__ import annotations

from dataclasses import dataclass

from sigforge.persistence.replay.types import ReplayNarrative


@dataclass(frozen=True)
class ReplayValidationReport:
    ok_as_narrative: bool
    is_decision: bool
    may_activate_config: bool
    coverage_ratio: float
    gap_count: int
    warnings: tuple[str, ...]


def validate_replay_narrative(narrative: ReplayNarrative) -> ReplayValidationReport:
    coverage = narrative.spine_coverage or {}
    if coverage:
        ratio = sum(1 for v in coverage.values() if v) / len(coverage)
    else:
        ratio = 0.0
    warnings: list[str] = list(narrative.warnings)
    if ratio < 1.0:
        warnings.append(f"spine_coverage incomplete: {ratio:.0%}")
    if narrative.is_decision:
        warnings.append("narrative.is_decision must remain false")
    if narrative.produces_facts:
        warnings.append("narrative.produces_facts must remain false")
    return ReplayValidationReport(
        ok_as_narrative=narrative.read_only and not narrative.produces_facts,
        is_decision=bool(narrative.is_decision),
        may_activate_config=False,  # always false — Replay never activates Evolution
        coverage_ratio=ratio,
        gap_count=len(narrative.gaps),
        warnings=tuple(warnings),
    )

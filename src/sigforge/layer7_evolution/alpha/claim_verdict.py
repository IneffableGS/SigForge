"""ClaimVerdict + claim evaluation orchestration (ADR-0514 / EP1 Phase 11 I5).

evaluate_claim is a READ-ONLY audit: it never writes any Ledger / Registry /
lifecycle and never produces verdict events (ZERO-WRITE). Claim submissions
may be recorded as claim-plane artifacts (data/claim_submissions/) when
--record-submission is set; recording is not a Ledger write. All positive
conditions are AND hard gates (GATE-AND); each OOS cycle is evaluated with its
own bootstrap CI (HG-3).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from sigforge.layer7_evolution.alpha.claim_evidence import (
    DIRECTIONAL_CLAIM_TYPE,
    ClaimInsufficiency,
    ClaimSubmission,
    load_claim_evidence,
    load_directional_claim_evidence,
    read_panel_timestamps_readonly,
)
from sigforge.layer7_evolution.alpha.claim_guards import (
    cross_cycle_windows_independent,
    derive_measurement_window,
    selection_before_cutoff,
)
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.claim_stats import (
    _bootstrap_ci,
    decide_falsified,
    derive_window_seed,
    evaluate_window,
    normalize_ics,
    window_claim_stats,
)
from sigforge.layer7_evolution.alpha.cycle_boundary import (
    CycleBoundary,
    read_lifecycle_events_readonly,
    resolve_cycle_boundaries,
)
from sigforge.layer7_evolution.alpha.oos_split import (
    check_freeze_conflict,
    partition_by_boundaries,
    record_submission,
)

if TYPE_CHECKING:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

ClaimStatus = Literal["CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED"]

HR_C2_STATEMENT = (
    "ClaimVerdict is a claim-plane audit result only. It does not automatically "
    "convert Real-Market Measurement Acceptance, gate passed/validated, or "
    "cycle check PASS into Alpha Validity (HR-C2)."
)


@dataclass(frozen=True)
class ClaimVerdict:
    hypothesis_id: str
    status: ClaimStatus
    reason: str
    detail: str = ""
    evidence_count: int = 0
    complete_windows: int = 0
    windows: tuple[dict, ...] = ()
    cycles: tuple[dict, ...] = ()
    provenance_fingerprint: str = ""
    submission: dict = field(default_factory=dict)
    generated_at: str = ""

    def to_dict(self) -> dict:
        return {
            "hypothesis_id": self.hypothesis_id,
            "status": self.status,
            "reason": self.reason,
            "detail": self.detail,
            "evidence_count": self.evidence_count,
            "complete_windows": self.complete_windows,
            "windows": list(self.windows),
            "cycles": list(self.cycles),
            "provenance_fingerprint": self.provenance_fingerprint,
            "submission": self.submission,
            "generated_at": self.generated_at,
            "hr_c2": HR_C2_STATEMENT,
        }


def evaluate_claim(
    submission: ClaimSubmission,
    evaluation_ledger: "EvaluationLedger",
    *,
    policy: ClaimPolicy | None = None,
    expected_direction: str = "long",
    falsifiable_ic_range: tuple[float, float] = (-0.02, 0.02),
    effective_regime: str = "all",
    lifecycle_db: str | Path | None = None,
    submissions_dir: str | Path | None = None,
    record: bool = False,
) -> ClaimVerdict:
    """Evaluate one hypothesis-level claim (read-only; ZERO-WRITE)."""
    policy = policy or ClaimPolicy()
    base = {
        "hypothesis_id": submission.hypothesis_id,
        "submission": asdict(submission),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    # Claim-type short-circuits (v1): dependent evidence is a later ADR.
    if submission.claim_type == "per_regime":
        return ClaimVerdict(
            **base,
            status="INSUFFICIENT",
            reason="regime_slice_evidence_missing",
            detail="real regime slice measurement is a later ADR (LABEL-REAL)",
        )
    if submission.claim_type == "cross_regime":
        return ClaimVerdict(
            **base,
            status="INSUFFICIENT",
            reason="cross_regime_evidence_missing",
            detail="cross-regime read-only aggregation is a later ADR (XREG)",
        )
    # DIRECTIONAL_RETURN (A2 contract, approved 2026-09-30): additive branch.
    # The IC path below is untouched; directional returns never enter ic_series.
    if submission.claim_type == DIRECTIONAL_CLAIM_TYPE:
        return _evaluate_directional_claim(
            submission, evaluation_ledger, policy=policy, base=base
        )
    loaded = load_claim_evidence(submission, evaluation_ledger)
    if isinstance(loaded, ClaimInsufficiency):
        return ClaimVerdict(
            **base, status="INSUFFICIENT", reason=loaded.reason, detail=loaded.detail
        )

    if submissions_dir is not None:
        freeze = check_freeze_conflict(submission, submissions_dir)
        if not freeze.ok:
            return ClaimVerdict(
                **base,
                status="NOT_CLAIMED",
                reason="oos_freeze_conflict",
                detail=f"conflicts={freeze.conflicts}",
            )

    evidence = loaded.evidence
    timestamps = [e.timestamp for e in evidence]
    sample_counts = [len(e.ic_series or []) for e in evidence]

    # PERSIST-3: real cycle identity comes from CycleLedger ADVANCED boundaries
    # or hypothesis terminal-event fallback — never from 35-day calendar
    # windows. Missing provenance cannot produce CLAIMED.
    resolution = resolve_cycle_boundaries(
        submission.cycle_db or None,
        lifecycle_db,
        submission.hypothesis_id,
        submission.data_cutoff,
        submission.window_end,
        timestamps,
        sample_counts=sample_counts,
    )
    cycles_meta = tuple(asdict(boundary) for boundary in resolution.boundaries)
    if not resolution.ok:
        if resolution.reason == "missing_cycle_provenance":
            status, reason = "NOT_CLAIMED", "missing_cycle_provenance"
        else:
            status, reason = "INSUFFICIENT", resolution.reason
        return ClaimVerdict(
            **base,
            status=status,
            reason=reason,
            detail=resolution.detail,
            evidence_count=len(evidence),
            cycles=cycles_meta,
            provenance_fingerprint=resolution.fingerprint,
        )
    partition = partition_by_boundaries(
        timestamps, resolution.boundaries, sample_counts=sample_counts
    )
    if isinstance(partition, ClaimInsufficiency):
        return ClaimVerdict(
            **base,
            status="INSUFFICIENT",
            reason=partition.reason,
            detail=partition.detail,
            evidence_count=len(evidence),
            cycles=cycles_meta,
            provenance_fingerprint=resolution.fingerprint,
        )

    # P1-1 selection-before-cutoff (research freeze integrity). Runs after
    # cycle sufficiency so Phase 10 keeps INSUFFICIENT(insufficient_oos_cycles).
    if lifecycle_db is not None:
        lifecycle_events = read_lifecycle_events_readonly(
            lifecycle_db, submission.hypothesis_id
        )
        ok_selection, selection_reason = selection_before_cutoff(
            lifecycle_events or [], submission.data_cutoff
        )
        if not ok_selection:
            return ClaimVerdict(
                **base,
                status="NOT_CLAIMED",
                reason=selection_reason,
                detail=f"data_cutoff={submission.data_cutoff}",
                evidence_count=len(evidence),
                cycles=cycles_meta,
                provenance_fingerprint=resolution.fingerprint,
            )

    # P1-2 per-cycle measurement-window independence (no re-run inflation).
    window_block = _measurement_window_block_reason(
        resolution.boundaries,
        submission.panel_db,
        evidence,
        submission.window_days,
    )
    if window_block is not None:
        return ClaimVerdict(
            **base,
            status="NOT_CLAIMED",
            reason=window_block,
            detail="cross-cycle measurement windows are not independent",
            evidence_count=len(evidence),
            cycles=cycles_meta,
            provenance_fingerprint=resolution.fingerprint,
        )

    # P1-1 terminal guard: a killed / DECAY / IC_BELOW_RANGE hypothesis can
    # never be CLAIMED, and killed evidence rows are never claim evidence for
    # a positive claim. Runs AFTER cycle sufficiency so the Phase 10 dry-run
    # keeps INSUFFICIENT(insufficient_oos_cycles) (HG-4 ordering).
    terminal = _terminal_state(lifecycle_db, submission.hypothesis_id)
    if terminal is not None:
        return ClaimVerdict(
            **base,
            status="NOT_CLAIMED",
            reason="terminal_hypothesis",
            detail=terminal,
            evidence_count=len(evidence),
            cycles=cycles_meta,
            provenance_fingerprint=resolution.fingerprint,
        )
    if any(e.verdict_status == "killed" for e in evidence):
        return ClaimVerdict(
            **base,
            status="NOT_CLAIMED",
            reason="terminal_evidence",
            detail="claim evidence contains killed verdict rows",
            evidence_count=len(evidence),
            cycles=cycles_meta,
            provenance_fingerprint=resolution.fingerprint,
        )

    window_summaries: list[dict] = []
    all_passed = True
    all_falsified = True
    for index, cycle in enumerate(partition.cycles):
        runs = [evidence[i] for i in cycle.run_indices]
        if len(runs) > 1:
            return ClaimVerdict(
                **base,
                status="NOT_CLAIMED",
                reason="duplicate_runs_in_window",
                detail=(
                    f"cycle {cycle.cycle_id} ({cycle.start}..{cycle.end}) "
                    f"has {len(runs)} runs; "
                    "one independent measurement per OOS cycle is required"
                ),
                evidence_count=len(evidence),
                complete_windows=len(partition.cycles),
                cycles=cycles_meta,
                provenance_fingerprint=resolution.fingerprint,
            )
        series: list[float] = list(runs[0].ic_series or [])
        normalized = normalize_ics(series, expected_direction)
        seed = derive_window_seed(submission.seed, index)
        stats = window_claim_stats(normalized, policy, window_seed=seed)
        window_mean = sum(normalized) / len(normalized)
        passed = evaluate_window(stats, window_mean, falsifiable_ic_range, policy)
        falsified = decide_falsified(stats, window_mean, falsifiable_ic_range)
        all_passed = all_passed and passed
        all_falsified = all_falsified and falsified
        window_summaries.append(
            {
                "window_index": index,
                "cycle_id": cycle.cycle_id,
                "start": cycle.start,
                "end": cycle.end,
                "sample_n": stats.sample_n,
                "ic_mean": stats.ic_mean,
                "ic_ir": stats.ic_ir,
                "hit_rate": stats.hit_rate,
                "stability": stats.stability,
                "ci_lower": stats.ci_lower,
                "ci_upper": stats.ci_upper,
                "passed": passed,
                "falsified": falsified,
            }
        )

    if all_passed:
        missing = []
        if lifecycle_db is None:
            missing.append("lifecycle")
        if submissions_dir is None or not record:
            missing.append("submission")
        if missing:
            status, reason = "NOT_CLAIMED", "missing_claim_evidence"
            detail = f"missing={missing}"
        else:
            record_submission(submission, submissions_dir)
            status, reason = "CLAIMED", "and_gates_passed"
            detail = f"complete cycles={len(partition.cycles)}"
    elif all_falsified:
        status, reason = "FALSIFIED", "falsified"
        detail = f"complete cycles={len(partition.cycles)}"
    else:
        status, reason = "NOT_CLAIMED", "gate_failed"
        detail = f"complete cycles={len(partition.cycles)}"
    return ClaimVerdict(
        **base,
        status=status,
        reason=reason,
        detail=detail,
        evidence_count=len(evidence),
        complete_windows=len(partition.cycles),
        windows=tuple(window_summaries),
        cycles=cycles_meta,
        provenance_fingerprint=resolution.fingerprint,
    )


_DIRECTIONAL_TOLERANCE_BPS = 1e-6


def _directional_provenance_fingerprint(
    submission: ClaimSubmission, trace_id: str
) -> str:
    """Deterministic provenance tying one verdict to its exact binding."""
    from sigforge.contracts.canonical_serialization import fingerprint

    return fingerprint(
        {
            "fingerprint_target": "directional-claim-verdict-provenance-v1",
            "claim_type": submission.claim_type,
            "hypothesis_id": submission.hypothesis_id,
            "direction": submission.direction,
            "run_id": submission.run_id,
            "evidence_id": submission.evidence_id,
            "sequence": submission.sequence,
            "evidence_trace_id": trace_id,
        }
    )


def _evaluate_directional_claim(
    submission: ClaimSubmission,
    evaluation_ledger: "EvaluationLedger",
    *,
    policy: ClaimPolicy,
    base: dict,
) -> ClaimVerdict:
    """One DIRECTIONAL_RETURN verdict (A2 contract; IC semantics untouched).

    statistic  ``edge_bps = mean(direction-signed forward returns bps) - cost_bps``
    CI         circular block bootstrap, block = ``max(1, int(sqrt(n)))``,
               ``R = policy.bootstrap_r``, window seed
               ``derive_window_seed(submission.seed, 0)``, single-sided
               ``q(1 - ci_level)`` / ``q(ci_level)``  [q(0.05)/q(0.95) at 0.95]
    falsified  ``ci_upper < 0``;  criterion ``edge_bps > 0 AND ci_low_bps > 0``

    M02 (Human Gate APPROVED): CLAIMED is RESEARCH_EXISTENCE_ONLY. Economic truth
    is owned by EconomicQualified; see claim_scope / economic_truth_owner markers.

    No bps noise band is defined (P4-A). Multiplicity stays a Qualification-level
    criterion (M1-A: LONG+SHORT share one family; no attempt identity is minted).
    The verdict is recomputed from the raw signed returns, so a tampered stored
    statistic can never pass.
    """
    loaded = load_directional_claim_evidence(submission, evaluation_ledger)
    if isinstance(loaded, ClaimInsufficiency):
        return ClaimVerdict(
            **base, status="INSUFFICIENT", reason=loaded.reason, detail=loaded.detail
        )
    record = loaded.record
    try:
        returns = list(loaded.signed_returns_bps)
        cost_bps = float(record["cost_bps"])
        stored_edge = float(record["edge_bps"])
        stored_low = float(record["ci_low_bps"])
        stored_high = float(record["ci_high_bps"])
        stored_n = int(record["sample_n"])
    except (KeyError, TypeError, ValueError) as exc:
        return ClaimVerdict(
            **base,
            status="INSUFFICIENT",
            reason="directional_evidence_invalid",
            detail=str(exc),
        )
    n = len(returns)
    if n < 2:
        return ClaimVerdict(
            **base,
            status="INSUFFICIENT",
            reason="directional_evidence_insufficient",
            detail=f"bootstrap requires >= 2 valid observations, got {n}",
        )

    gross_edge_bps = sum(returns) / n
    edge_bps = gross_edge_bps - cost_bps
    window_seed = derive_window_seed(int(submission.seed), 0)
    lower_gross, upper_gross = _bootstrap_ci(
        returns, ci_level=policy.ci_level, r=policy.bootstrap_r, window_seed=window_seed
    )
    # Subtracting the constant research cost from every observation commutes with
    # the bootstrap quantiles, so the net CI is the gross CI shifted by -cost.
    ci_low_bps = lower_gross - cost_bps
    ci_high_bps = upper_gross - cost_bps

    def _close(left: float, right: float) -> bool:
        return abs(left - right) <= _DIRECTIONAL_TOLERANCE_BPS

    if (
        stored_n != n
        or not _close(stored_edge, edge_bps)
        or not _close(stored_low, ci_low_bps)
        or not _close(stored_high, ci_high_bps)
    ):
        return ClaimVerdict(
            **base,
            status="INSUFFICIENT",
            reason="measurement_tampered",
            detail=(
                f"stored=({stored_edge},{stored_low},{stored_high},{stored_n}) "
                f"recomputed=({edge_bps},{ci_low_bps},{ci_high_bps},{n})"
            ),
            evidence_count=n,
        )

    summary = {
        "direction": submission.direction,
        "sample_n": n,
        "gross_edge_bps": gross_edge_bps,
        "research_gross_edge_bps": gross_edge_bps,
        "claim_scope": "RESEARCH_EXISTENCE_ONLY",
        "economic_truth_owner": "ECONOMIC_QUALIFIED",
        "cost_bps": cost_bps,
        "edge_bps": edge_bps,
        "ci_low_bps": ci_low_bps,
        "ci_high_bps": ci_high_bps,
        "ci_level": policy.ci_level,
        "bootstrap_r": policy.bootstrap_r,
        "window_seed": window_seed,
    }
    provenance = _directional_provenance_fingerprint(submission, loaded.trace_id)

    if ci_high_bps < 0.0:
        return ClaimVerdict(
            **base,
            status="FALSIFIED",
            reason="falsified",
            detail=f"ci_upper={ci_high_bps:.3f} < 0",
            evidence_count=n,
            windows=(summary,),
            provenance_fingerprint=provenance,
        )
    if edge_bps > 0.0 and ci_low_bps > 0.0:
        status, reason = "CLAIMED", "directional_criterion_passed"
    else:
        status, reason = "NOT_CLAIMED", "directional_criterion_failed"
    return ClaimVerdict(
        **base,
        status=status,
        reason=reason,
        detail=f"edge={edge_bps:.3f} ci_low={ci_low_bps:.3f} n={n}",
        evidence_count=n,
        windows=(summary,),
        provenance_fingerprint=provenance,
    )


def write_report(verdict: ClaimVerdict, out_dir: str | Path) -> tuple[Path, Path]:
    """Write claim report artifacts (claim-plane; never a Ledger write)."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = verdict.generated_at.replace("-", "").replace(":", "")[:15]
    base = directory / f"{verdict.hypothesis_id}-{stamp}"
    json_path = base.with_suffix(".json")
    md_path = base.with_suffix(".md")
    json_path.write_text(
        json.dumps(verdict.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    md_path.write_text(verdict_markdown(verdict), encoding="utf-8")
    return json_path, md_path


def verdict_markdown(verdict: ClaimVerdict) -> str:
    """Human-readable report body (auditable; always carries HR-C2)."""
    lines = [
        f"# Claim Verdict: {verdict.hypothesis_id}",
        "",
        f"- status: {verdict.status}",
        f"- reason: {verdict.reason}",
        f"- detail: {verdict.detail}",
        f"- evidence_count: {verdict.evidence_count}",
        f"- complete_windows: {verdict.complete_windows}",
        "",
        "## Windows",
        "",
    ]
    if verdict.windows:
        lines.append(
            "| idx | start | end | sample_n | ic_mean | ic_ir | hit_rate | "
            "stability | ci_lower | ci_upper | passed | falsified |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for w in verdict.windows:
            lines.append(
                f"| {w['window_index']} | {w['start']} | {w['end']} | {w['sample_n']} | "
                f"{w['ic_mean']:.6f} | {w['ic_ir']} | {w['hit_rate']:.4f} | "
                f"{w['stability']} | {w['ci_lower']:.6f} | {w['ci_upper']:.6f} | "
                f"{w['passed']} | {w['falsified']} |"
            )
    else:
        lines.append("(none)")
    lines.append("")
    lines.append(HR_C2_STATEMENT)
    lines.append("")
    return "\n".join(lines)


def _terminal_state(
    lifecycle_db: str | Path | None,
    hypothesis_id: str,
) -> str | None:
    """Read-only terminal state (None = not terminal / provenance absent).
    Uses the read-only lifecycle reader; never writes."""
    if lifecycle_db is None:
        return None
    events = read_lifecycle_events_readonly(lifecycle_db, hypothesis_id)
    if not events:
        return None
    latest = events[-1]
    if latest["to_status"] == "killed":
        return f"hypothesis is killed (reason={latest['reason_primary']})"
    for event in events:
        if event["to_status"] == "killed" and event["reason_primary"] in (
            "DECAY",
            "IC_BELOW_RANGE",
        ):
            return f"terminal event reason={event['reason_primary']}"
    return None


def _measurement_window_block_reason(
    boundaries: tuple[CycleBoundary, ...],
    panel_db: str,
    evidence: tuple,
    window_days: int,
) -> str | None:
    """Derive each run's measurement window and reject any cross-cycle overlap.

    Returns None when windows are independent across cycles, otherwise a stable
    reason code: "overlapping_measurement_windows" or the conservative
    "cycle_mapping_failed" when windows cannot be derived / mapped.
    """
    panel_ts = read_panel_timestamps_readonly(panel_db)
    if panel_ts is None:
        return "cycle_mapping_failed"
    runs_by_cycle: list[list[int]] = [[] for _ in boundaries]
    for index, evidence_row in enumerate(evidence):
        day = str(evidence_row.timestamp)[:10]
        matches = [
            cycle_index
            for cycle_index, boundary in enumerate(boundaries)
            if boundary.start <= day < boundary.end
        ]
        if len(matches) != 1:
            return "cycle_mapping_failed"
        runs_by_cycle[matches[0]].append(index)
    windows_by_cycle: list[list[frozenset[str]]] = []
    for indices in runs_by_cycle:
        if not indices:
            continue
        windows: list[frozenset[str]] = []
        for index in indices:
            window = derive_measurement_window(
                panel_ts, evidence[index].timestamp, window_days
            )
            if not window:
                return "cycle_mapping_failed"
            windows.append(window)
        windows_by_cycle.append(windows)
    if not cross_cycle_windows_independent(windows_by_cycle):
        return "overlapping_measurement_windows"
    return None

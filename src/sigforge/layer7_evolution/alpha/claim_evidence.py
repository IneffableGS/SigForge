"""Claim evidence loading + real-market provenance (ADR-0514 / EP1 Phase 11 I2).

Reads ValidationEvidence rows of kind='alpha_validation' from the
EvaluationLedger, keeps only measurement_source == "measured", and verifies
real-market provenance (REAL-PROV):

1. evidence_trace_unresolvable - every kept row's trace_id must resolve to a
   kind='alpha_validation' ledger row;
2. real_provenance_missing - no universe contract file for the version;
3. universe_fingerprint_mismatch - contract fingerprint != submission;
4. panel_unavailable - panel missing/unreadable or below 10 symbols / 210 ts;
5. label_provenance_incomplete (HG-1) - regime claims require label_version,
   label_coverage in (0, 1] and label_source; no fallback/defaulting ever.

The IC path above is unchanged. ``DIRECTIONAL_RETURN`` (A2 contract, approved
2026-09-30) is an **additive** claim type: it binds explicitly to a
``directional_claim_measurement`` ledger row by
run_id + evidence_id + sequence + direction, and never routes directional
returns through ``ic_series``.

This module is read-only: it never writes any Ledger / Registry / lifecycle.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    _evidence_from_payload,
)

if TYPE_CHECKING:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

VALID_CLAIM_TYPES = frozenset(
    {"per_regime", "all", "cross_regime", "falsified", "DIRECTIONAL_RETURN"}
)
REGIME_CLAIM_TYPES = frozenset({"per_regime", "cross_regime"})
DIRECTIONAL_CLAIM_TYPE = "DIRECTIONAL_RETURN"
# Ledger kind for one direction's claim measurement (A2 contract, Q1-Q8 + P4/P5/M1).
DIRECTIONAL_MEASUREMENT_KIND = "directional_claim_measurement"
_DIRECTIONAL_DIRECTIONS = (1, -1)
_MIN_SYMBOLS = 10
_MIN_TIMESTAMPS = 210


@dataclass(frozen=True)
class ClaimSubmission:
    """A claim-plane audit submission (frozen at claim time; research freeze)."""

    hypothesis_id: str
    claim_type: str
    data_cutoff: str
    window_end: str
    universe_version: str
    fingerprint: str
    panel_db: str
    label_version: str = ""
    label_coverage: float | None = None
    label_source: str = ""
    label_db: str = ""
    universe_dir: str = ""
    cycle_db: str = ""
    window_days: int = 210
    seed: int = 0
    # -- DIRECTIONAL_RETURN binding (additive; unused by every IC claim type) --
    # direction is a Claim-level semantic dimension (+1 LONG / -1 SHORT), never
    # an identity dimension: no DirectionalClaimId / attempt identity is minted.
    direction: int | None = None
    run_id: str = ""
    evidence_id: str = ""
    sequence: str = ""

    def __post_init__(self) -> None:
        if self.claim_type not in VALID_CLAIM_TYPES:
            raise ValueError(f"invalid claim_type: {self.claim_type!r}")
        if not self.hypothesis_id or not self.data_cutoff or not self.window_end:
            raise ValueError("hypothesis_id/data_cutoff/window_end are required")
        if self.label_coverage is not None and not (0.0 < self.label_coverage <= 1.0):
            raise ValueError("label_coverage must be in (0, 1]")
        if self.claim_type == DIRECTIONAL_CLAIM_TYPE:
            if self.direction not in _DIRECTIONAL_DIRECTIONS:
                raise ValueError(
                    f"direction must be +1 (LONG) or -1 (SHORT), got {self.direction!r}"
                )
            missing = [
                name
                for name in ("run_id", "evidence_id", "sequence")
                if not str(getattr(self, name) or "").strip()
            ]
            if missing:
                raise ValueError(
                    f"DIRECTIONAL_RETURN requires explicit bindings; missing={missing}"
                )
        elif (
            self.direction is not None
            or self.run_id
            or self.evidence_id
            or self.sequence
        ):
            raise ValueError(
                "direction/run_id/evidence_id/sequence are DIRECTIONAL_RETURN-only fields"
            )


@dataclass(frozen=True)
class ClaimEvidenceSet:
    """Measured, real-provenanced evidence for one claim (read-only snapshot)."""

    submission: ClaimSubmission
    evidence: tuple[ValidationEvidence, ...]
    panel_summary: dict
    trace_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClaimInsufficiency:
    """Claim cannot proceed; reason is a stable audit code (never a verdict)."""

    reason: str
    detail: str = ""


@dataclass(frozen=True)
class DirectionalClaimEvidence:
    """One direction's measured claim evidence, exactly bound to its submission."""

    submission: ClaimSubmission
    record: dict
    trace_id: str

    @property
    def signed_returns_bps(self) -> tuple[float, ...]:
        return tuple(float(value) for value in self.record["signed_returns_bps"])


def load_directional_claim_evidence(
    submission: ClaimSubmission,
    evaluation_ledger: "EvaluationLedger",
) -> DirectionalClaimEvidence | ClaimInsufficiency:
    """Resolve the ONE directional measurement row bound to this submission.

    Fail-closed: a missing, ambiguous, injected, non-finite or
    differently-bound row is never silently accepted (no latest-record lookup,
    no time-window guessing, no fuzzy matching).
    """
    if submission.claim_type != DIRECTIONAL_CLAIM_TYPE:
        return ClaimInsufficiency(
            "invalid_claim_type",
            detail=f"expected {DIRECTIONAL_CLAIM_TYPE}, got {submission.claim_type!r}",
        )
    matches = [
        row
        for row in evaluation_ledger.by_kind(DIRECTIONAL_MEASUREMENT_KIND)
        if _directional_binding_matches(row["payload"], submission)
    ]
    if not matches:
        return ClaimInsufficiency(
            "directional_evidence_missing",
            detail=(
                f"no {DIRECTIONAL_MEASUREMENT_KIND} row for "
                f"run={submission.run_id} evidence={submission.evidence_id} "
                f"sequence={submission.sequence} direction={submission.direction}"
            ),
        )
    if len(matches) > 1:
        return ClaimInsufficiency(
            "directional_evidence_ambiguous",
            detail=f"{len(matches)} rows match the same binding",
        )
    row = matches[0]
    payload = row["payload"]
    if payload.get("measurement_source") != "measured":
        return ClaimInsufficiency(
            "injected_evidence_only",
            detail=f"measurement_source={payload.get('measurement_source')!r}",
        )
    returns = payload.get("signed_returns_bps")
    if not isinstance(returns, list) or not returns:
        return ClaimInsufficiency(
            "directional_evidence_invalid", detail="signed_returns_bps missing/empty"
        )
    for value in returns:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return ClaimInsufficiency(
                "directional_evidence_invalid", detail="non-numeric signed_returns_bps"
            )
        if not math.isfinite(float(value)):
            return ClaimInsufficiency(
                "directional_evidence_invalid", detail="non-finite signed_returns_bps"
            )
    if not row["trace_id"]:
        return ClaimInsufficiency(
            "evidence_trace_unresolvable", detail="empty trace_id"
        )
    return DirectionalClaimEvidence(
        submission=submission, record=payload, trace_id=str(row["trace_id"])
    )


def _directional_binding_matches(payload: dict, submission: ClaimSubmission) -> bool:
    """Exact, deterministic binding: every field must match (no defaults)."""
    return (
        payload.get("claim_type") == DIRECTIONAL_CLAIM_TYPE
        and payload.get("hypothesis_id") == submission.hypothesis_id
        and payload.get("direction") == submission.direction
        and payload.get("run_id") == submission.run_id
        and payload.get("evidence_id") == submission.evidence_id
        and payload.get("sequence") == submission.sequence
    )


def load_claim_evidence(
    submission: ClaimSubmission,
    evaluation_ledger: "EvaluationLedger",
) -> ClaimEvidenceSet | ClaimInsufficiency:
    """Load measured evidence for the submission's hypothesis and verify REAL-PROV."""
    rows = [
        row
        for row in evaluation_ledger.by_kind("alpha_validation")
        if row["payload"].get("hypothesis_id") == submission.hypothesis_id
    ]
    measured = [
        row for row in rows if row["payload"].get("measurement_source") == "measured"
    ]
    if not measured:
        return ClaimInsufficiency(
            "injected_evidence_only",
            detail=f"hypothesis {submission.hypothesis_id}: no measured evidence",
        )

    trace_ids = [row["trace_id"] for row in measured]
    if any(not trace_id for trace_id in trace_ids):
        return ClaimInsufficiency(
            "evidence_trace_unresolvable",
            detail="empty trace_id present",
        )
    if len(set(trace_ids)) != len(trace_ids):
        return ClaimInsufficiency(
            "evidence_trace_unresolvable",
            detail=f"duplicate trace_ids={sorted(t for t in set(trace_ids) if trace_ids.count(t) > 1)}",
        )
    unresolved = [
        trace_id
        for row, trace_id in zip(measured, trace_ids)
        if not _trace_resolvable(evaluation_ledger, trace_id)
    ]
    if unresolved:
        return ClaimInsufficiency(
            "evidence_trace_unresolvable",
            detail=f"unresolved trace_ids={unresolved[:3]}",
        )

    # HG-1: label_version provenance completeness (regime claims only).
    if submission.claim_type in REGIME_CLAIM_TYPES:
        if (
            not submission.label_version
            or submission.label_coverage is None
            or not submission.label_source
        ):
            return ClaimInsufficiency(
                "label_provenance_incomplete",
                detail="label_version/label_coverage/label_source required for regime claims",
            )
        if not submission.label_db:
            return ClaimInsufficiency(
                "label_provenance_incomplete",
                detail="label_db required for regime claims (HG-1 store verification)",
            )
        if not _label_version_exists(submission.label_db, submission.label_version):
            return ClaimInsufficiency(
                "label_provenance_incomplete",
                detail=(
                    f"label_version={submission.label_version!r} not found in "
                    f"label store {submission.label_db!r}"
                ),
            )

    contract = _universe_contract(
        submission.universe_version, submission.universe_dir
    )
    if contract is None:
        return ClaimInsufficiency(
            "real_provenance_missing",
            detail=f"no universe contract data/universe/{submission.universe_version}.json",
        )
    if str(contract.get("fingerprint", "")) != submission.fingerprint:
        return ClaimInsufficiency(
            "universe_fingerprint_mismatch",
            detail=(
                f"contract fingerprint={contract.get('fingerprint')!r} "
                f"!= submission {submission.fingerprint!r}"
            ),
        )

    summary = _panel_summary(submission.panel_db)
    if (
        summary is None
        or summary["symbols"] < _MIN_SYMBOLS
        or summary["timestamps"] < _MIN_TIMESTAMPS
    ):
        return ClaimInsufficiency(
            "panel_unavailable",
            detail=f"panel={submission.panel_db!r} summary={summary}",
        )
    universe_symbols = set(str(s) for s in contract.get("symbols", []))
    unknown_symbols = sorted(set(summary["symbol_list"]) - universe_symbols)
    if unknown_symbols:
        return ClaimInsufficiency(
            "panel_symbol_mismatch",
            detail=f"panel symbols outside universe: {unknown_symbols[:5]}",
        )
    if summary.get("timeframe_hours") != 4:
        return ClaimInsufficiency(
            "panel_timeframe_mismatch",
            detail=(
                f"panel timeframe is not 4h "
                f"(timeframe_hours={summary.get('timeframe_hours')})"
            ),
        )

    # P2-1 evidence <-> panel binding: factor presence + sample plausibility.
    panel_factors = set(summary["factors"])
    panel_ts_count = int(summary["timestamps"])
    for row in measured:
        payload = row["payload"]
        factor_id = payload.get("factor_id")
        if not factor_id:
            return ClaimInsufficiency(
                "factor_mismatch",
                detail=f"evidence without factor_id (trace={row['trace_id']})",
            )
        if factor_id not in panel_factors:
            return ClaimInsufficiency(
                "factor_mismatch",
                detail=f"factor_id={factor_id!r} absent from panel {submission.panel_db!r}",
            )
        sample_n = int(payload.get("sample_n") or 0)
        if sample_n < 1 or sample_n > panel_ts_count:
            return ClaimInsufficiency(
                "sample_mismatch",
                detail=(
                    f"evidence sample_n={sample_n} incompatible with panel "
                    f"timestamps={panel_ts_count} (trace={row['trace_id']})"
                ),
            )

    evidence = tuple(
        _evidence_from_payload(row["payload"], row["created_at"]) for row in measured
    )
    trace_ids = tuple(row["trace_id"] for row in measured)
    return ClaimEvidenceSet(
        submission=submission,
        evidence=evidence,
        panel_summary=summary,
        trace_ids=trace_ids,
    )


def _trace_resolvable(evaluation_ledger: "EvaluationLedger", trace_id: str) -> bool:
    return any(
        row.get("kind") == "alpha_validation"
        for row in evaluation_ledger.by_trace(trace_id)
    )


def _universe_contract(universe_version: str, universe_dir: str = "") -> dict | None:
    base = Path(universe_dir) if universe_dir else Path("data") / "universe"
    path = base / f"{universe_version}.json"
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _panel_summary(panel_db: str) -> dict | None:
    """Read-only panel metadata: symbols/timestamps/factors + 4h timeframe."""
    path = Path(panel_db)
    if not path.is_file():
        return None
    try:
        with sqlite3.connect(str(path)) as conn:
            conn.execute("PRAGMA query_only = ON")
            symbols = [
                row[0]
                for row in conn.execute("SELECT DISTINCT symbol FROM factor_values")
            ]
            timestamps = [
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT ts FROM factor_values ORDER BY ts"
                )
            ]
            factors = [
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT factor_id FROM factor_values"
                )
            ]
    except sqlite3.Error:
        return None
    gaps: list[float] = []
    for a, b in zip(timestamps, timestamps[1:]):
        try:
            hours = (
                datetime.fromisoformat(b) - datetime.fromisoformat(a)
            ).total_seconds() / 3600.0
        except ValueError:
            return None
        gaps.append(hours)
    timeframe_hours: int | None = None
    if gaps and all(gap % 4 == 0 for gap in gaps):
        mode = Counter(gaps).most_common(1)[0][0]
        if mode == 4.0:
            timeframe_hours = 4
    return {
        "symbols": len(set(symbols)),
        "timestamps": len(timestamps),
        "symbol_list": sorted(set(symbols)),
        "factors": sorted(set(factors)),
        "timeframe_hours": timeframe_hours,
    }


def _label_version_exists(label_db: str, label_version: str) -> bool:
    """Read-only check that label_version has rows in the regime label store."""
    path = Path(label_db)
    if not path.is_file():
        return False
    try:
        with sqlite3.connect(str(path)) as conn:
            conn.execute("PRAGMA query_only = ON")
            row = conn.execute(
                "SELECT COUNT(*) FROM regime_label WHERE label_version = ?",
                (label_version,),
            ).fetchone()
    except sqlite3.Error:
        return False
    return bool(row and int(row[0]) > 0)


def read_panel_timestamps_readonly(panel_db: str) -> list[str] | None:
    """Read-only distinct panel timestamps (ascending), or None when the file
    is missing / not a factor panel. ZERO-WRITE: URI mode=ro + query_only."""
    path = Path(panel_db)
    if not path.is_file():
        return None
    try:
        with sqlite3.connect(path.resolve().as_uri(), uri=True) as conn:
            conn.execute("PRAGMA query_only = ON")
            table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='factor_values'"
            ).fetchone()
            if table is None:
                return None
            rows = conn.execute(
                "SELECT DISTINCT ts FROM factor_values ORDER BY ts"
            ).fetchall()
    except sqlite3.Error:
        return None
    return [row[0] for row in rows]

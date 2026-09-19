"""HG-01 evidence-formation boundary (RESEARCH → measured economic evidence).

SCOPE / NON-SCOPE
-----------------
This module defines and mechanically enforces **what a canonical economic
sequence must prove before any measured-evidence payload may be formed**. It is
deliberately NOT an ``alpha_validation`` producer:

* it imports no ledger, store, evidence or certification module
* it never writes anything (no ledger row, no artifact, no registry entry)
* :func:`build_directional_trade_edge_evidence` returns ``None`` (fail-closed)
  whenever the canonical sequence cannot legally back a measured economic edge
* the optional :meth:`DirectionalTradeEdgeEvidence.as_alpha_validation_record`
  is an explicit CONVERSION for a caller that already owns a sanctioned ledger
  write path; producing the dict is not a write and grants no authority

Frozen boundaries respected (HG-04 / HG-09 / HG-13 CLOSED, DEC-CERTAUTH §10):

* no ``measurement_source`` value is added or redefined (only ``measured`` is
  used, and only because the existing evidence contract requires it)
* the evidence type is declared ``DIRECTIONAL_TRADE_EDGE`` (HG-04) — it is never
  inferred from factor / signal / bar statistics
* ``EvidencePackage`` canonical payload, ``evidence_fingerprint`` and
  Qualification / Certification are untouched

Cost completeness gate (HG-01 condition D): a sample may only back measured
economic evidence when its economics are complete (fee + slippage + funding as
produced by HG-13). Because the runtime fill store has no per-lifecycle
funding/slippage source today, this yields ``None`` in practice — a fail-closed
result, not a defect. No zero-defaulting is performed anywhere.

MEASUREMENT UNITS (HG-01 measurement-semantics correction)
----------------------------------------------------------
Two different, both-canonical units meet at this boundary and must never be
conflated:

* ``EconomicSample.net_bps`` (HG-13) is BASIS POINTS:
  ``net_pnl / entry_notional * 10000`` (``application/economic_lifecycle.py``).
* the ``alpha_validation`` / ``ValidationEvidence.window_returns`` contract
  (ADR-0506 AD-2) is a FRACTIONAL RETURN where ``1.0 == 100% == 10000 bps``.
  Both consumers of that field confirm it: ``evidence_validation`` multiplies
  by 10000 to reach bps before the gate arithmetic, and
  ``measured_edge.resolve_measured_edge`` computes ``mean * 10000`` bps. Both
  producers agree: the factor path emits ``(last - base) / base`` and the
  signal path emits mean ``return_pct`` (its correctness threshold is 0.002).

:func:`bps_to_window_return` is the SINGLE conversion between the two units;
it is applied exactly once, here, at the producer boundary. No threshold,
statistic, or downstream consumer is changed by it.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sigforge.application.research_run_store import verify_run_binding
from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)

EVIDENCE_TYPE_DIRECTIONAL_TRADE_EDGE = DIRECTIONAL_TRADE_EDGE
WINDOW_RETURNS_SOURCE_DIRECTIONAL_ROUND_TRIP = "directional_trade_round_trip_v1"

#: The declared unit of ``alpha_validation.window_returns`` (ADR-0506 AD-2).
WINDOW_RETURNS_UNIT = "fractional_return"
#: 1.0 fractional return == 10000 basis points.
BPS_PER_UNIT_RETURN = Decimal("10000")

REASON_RUN_SEQUENCE_BINDING = "RUN_SEQUENCE_BINDING_INVALID"
REASON_SEQUENCE_BLOCKED = "SEQUENCE_BLOCKED"
REASON_NO_COMPLETE_SAMPLES = "NO_COMPLETE_ECONOMIC_SAMPLE"
REASON_INSUFFICIENT_COMPLETE_SAMPLES = "INSUFFICIENT_COMPLETE_SAMPLES"
REASON_SAMPLE_MISSING_NET_BPS = "SAMPLE_MISSING_NET_BPS"
REASON_MIXED_PROVENANCE = "MIXED_SAMPLE_PROVENANCE"
REASON_HYPOTHESIS_MAPPING_INVALID = "HYPOTHESIS_MAPPING_INVALID"


class EvidenceBoundaryError(RuntimeError):
    """Declared inputs cannot legally form measured economic evidence (FAIL)."""


def bps_to_window_return(value: Decimal | int | str) -> float:
    """Basis points -> the ``window_returns`` fractional-return unit.

    The conversion is computed in ``Decimal`` (exact for a power-of-ten
    divisor) and converted to ``float`` exactly once, because the evidence
    contract requires JSON numbers. Applying it twice, or applying the
    downstream ``* 10000`` here, is a dimensional error.
    """
    from sigforge.contracts.canonical_serialization import canonical_decimal

    canonical = canonical_decimal(value, field="net_bps")
    return float(Decimal(canonical) / BPS_PER_UNIT_RETURN)


@dataclass(frozen=True)
class DirectionalTradeEdgeEvidence:
    """Validated, replayable projection of a canonical sequence.

    This is a *derived view* of already-measured economics. It carries no
    authority: only the unique Certification Authority can act on evidence, and
    only the sanctioned ledger write path can create an ``alpha_validation`` row.
    """

    research_run_id: str
    run_fingerprint: str
    sequence_id: str
    sequence_fingerprint: str
    research_unit_ref: str
    lock_sha256: str
    dataset_identity_fingerprint: str
    hypothesis_identity_fingerprint: str
    production_hypothesis_id: str
    economic_unit_version: str
    evidence_type: str
    provenance: str
    sample_ids: tuple[str, ...]
    net_bps_series: tuple[str, ...]
    replay_fingerprint: str

    @property
    def sample_n(self) -> int:
        return len(self.sample_ids)

    def as_alpha_validation_record(
        self,
        *,
        horizon: str,
        timestamp_utc: str,
        evidence_trace_id: str,
    ) -> dict[str, Any]:
        """Convert to the shape the EXISTING evidence gate consumes.

        Producing this dict performs no write and confers no authority. The
        caller must already own a sanctioned ledger write path and must supply
        the resulting ledger trace id.

        ``window_returns`` is emitted in the contract unit - a FRACTIONAL
        RETURN - by converting the canonical ``net_bps`` series exactly once
        (:func:`bps_to_window_return`). ``_finite_returns`` requires JSON
        numbers, so the values are floats; the full-precision decimal bps form
        remains on this object (``net_bps_series``) and in the §10 binding.
        """
        if not horizon or not str(horizon).strip():
            raise EvidenceBoundaryError("HORIZON_MISSING")
        if not timestamp_utc or not str(timestamp_utc).strip():
            raise EvidenceBoundaryError("TIMESTAMP_MISSING")
        if not evidence_trace_id or not str(evidence_trace_id).strip():
            raise EvidenceBoundaryError("EVIDENCE_TRACE_ID_MISSING")
        return {
            "hypothesis_id": self.production_hypothesis_id,
            "measurement_source": "measured",
            "window_returns": [
                bps_to_window_return(value) for value in self.net_bps_series
            ],
            "window_returns_unit": WINDOW_RETURNS_UNIT,
            "window_returns_source": WINDOW_RETURNS_SOURCE_DIRECTIONAL_ROUND_TRIP,
            "sample_n": self.sample_n,
            "horizon": str(horizon),
            "timestamp": str(timestamp_utc),
            "evidence_type": self.evidence_type,
            "_evidence_trace_id": str(evidence_trace_id),
            "research_run_id": self.research_run_id,
            "run_fingerprint": self.run_fingerprint,
            "sequence_id": self.sequence_id,
            "sequence_fingerprint": self.sequence_fingerprint,
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "hypothesis_identity_fingerprint": self.hypothesis_identity_fingerprint,
            "economic_unit_version": self.economic_unit_version,
        }


def summarize_evidence_gap(samples: tuple[EconomicSample, ...]) -> tuple[str, ...]:
    """Why a sample set cannot back measured economic evidence (reason codes)."""
    reasons: list[str] = []
    if not samples:
        return (REASON_NO_COMPLETE_SAMPLES,)
    complete = [s for s in samples if s.state == "COMPLETE"]
    if not complete:
        reasons.append(REASON_NO_COMPLETE_SAMPLES)
    for name in ("FAIL", "EXCLUDE", "INVALID", "BLOCK"):
        count = sum(1 for s in samples if s.state == name)
        if count:
            reasons.append(f"{name}:{count}")
    return tuple(reasons)


def build_directional_trade_edge_evidence(
    *,
    run: ResearchRun,
    sequence: CanonicalSequence,
    min_complete_samples: int = 1,
    mapping_store: Any | None = None,
) -> DirectionalTradeEdgeEvidence | None:
    """Derive measured directional-trade-edge evidence, or ``None`` (fail-closed).

    Returns ``None`` — never a partial or fabricated projection — when:

    * the run/sequence binding does not recompute (identity mismatch)
    * the sequence is blocked (run-level integrity failure)
    * fewer than ``min_complete_samples`` samples are COMPLETE
    * any COMPLETE sample lacks its net economics
    * COMPLETE samples mix provenance classes
    * a supplied ``mapping_store`` fails to re-verify the hypothesis mapping

    Only COMPLETE samples may contribute; FAIL / EXCLUDE / INVALID / BLOCK never
    become evidence and are never silently dropped from the gap summary.
    """
    ok, _reasons = verify_run_binding(run, sequence)
    if not ok:
        return None
    if sequence.blocked:
        return None

    if mapping_store is not None:
        mapping_ok, _mapping_reasons = mapping_store.validate(run.hypothesis_identity)
        if not mapping_ok:
            return None

    complete = [sample for sample in sequence.samples if sample.state == "COMPLETE"]
    if len(complete) < max(1, int(min_complete_samples)):
        return None
    if any(sample.net_bps is None for sample in complete):
        return None
    provenances = {sample.provenance for sample in complete}
    if len(provenances) != 1:
        return None

    ordered = sorted(complete, key=lambda sample: sample.economic_sample_id)
    series = tuple(
        # canonical decimal string: the projection keeps full precision; the
        # legacy record conversion above is where float conversion happens.
        _decimal_text(sample.net_bps)  # type: ignore[arg-type]
        for sample in ordered
    )
    replay_fingerprint = _replay_fingerprint(
        research_run_id=run.research_run_id,
        run_fingerprint=run.run_fingerprint,
        sequence_fingerprint=sequence.sequence_fingerprint,
        sample_ids=tuple(sample.economic_sample_id for sample in ordered),
        series=series,
        dataset_identity_fingerprint=(
            run.dataset_identity.dataset_identity_fingerprint
        ),
        hypothesis_identity_fingerprint=run.hypothesis_identity.mapping_fingerprint,
        economic_unit_version=run.economic_unit_version,
    )
    return DirectionalTradeEdgeEvidence(
        research_run_id=run.research_run_id,
        run_fingerprint=run.run_fingerprint,
        sequence_id=sequence.sequence_id,
        sequence_fingerprint=sequence.sequence_fingerprint,
        research_unit_ref=run.research_unit_ref,
        lock_sha256=run.lock_sha256,
        dataset_identity_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=run.hypothesis_identity.mapping_fingerprint,
        production_hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
        economic_unit_version=run.economic_unit_version,
        evidence_type=EVIDENCE_TYPE_DIRECTIONAL_TRADE_EDGE,
        provenance=provenances.pop(),
        sample_ids=tuple(sample.economic_sample_id for sample in ordered),
        net_bps_series=series,
        replay_fingerprint=replay_fingerprint,
    )


def _decimal_text(value: Any) -> str:
    from sigforge.contracts.canonical_serialization import canonical_decimal

    return canonical_decimal(value, field="net_bps")


def _replay_fingerprint(**payload: Any) -> str:
    from sigforge.contracts.canonical_serialization import fingerprint

    canonical = {
        key: (list(value) if isinstance(value, tuple) else value)
        for key, value in payload.items()
    }
    return fingerprint(canonical)

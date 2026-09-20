"""Bootstrap Measurement -> Economic Evidence producers (HG-BM-02 / 06A / 24).

Two producers live here, and both are fail-closed:

1. ``evaluate_measurement_sample`` turns one declared real lifecycle into an
   EconomicSample verdict. It always goes through the existing HG-13 / HG-12-D
   consumption layer (``declare_lifecycle`` / ``consume_lifecycle``) so symbol,
   direction, chronology, duplicate/overlap and quantity checks are enforced -
   it never calls the bare ``build_sample_from_fills``.

   HG-BM-06A: a Safety / Protector exit keeps its real execution truth but is
   EXCLUDED from the valid measurement population. It is never COMPLETE and
   never INVALID (``EXCLUDE != INVALID``).

2. ``publish_directional_trade_edge`` converts a canonical COMPLETE sample set
   into ``DIRECTIONAL_TRADE_EDGE`` evidence and appends it through the existing
   sanctioned evaluation ledger. A real fill never becomes evidence by itself.

Neither producer creates a candidate, a certification decision, a strategy
decision or a registry entry.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Sequence

from sigforge.application.hg01_evidence_boundary import (
    build_directional_trade_edge_evidence,
)
from sigforge.application.lifecycle_consumption import (
    RUNTIME_FILL_PAIRING_RULE,
    LifecycleConsumption,
    consume_lifecycle,
)
from sigforge.contracts.bootstrap_measurement import (
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
    EXIT_AUTHORITIES,
    REASON_SAFETY_EXIT_EXCLUDED,
)
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

LEDGER_KIND_ALPHA_VALIDATION = "alpha_validation"
MEASUREMENT_SOURCE_MEASURED = "measured"


class BootstrapEvidenceError(RuntimeError):
    """Fail-closed evidence producer error."""


@dataclass(frozen=True)
class MeasurementSampleVerdict:
    """One measurement's sample verdict (facts preserved, fail-closed)."""

    measurement_id: str
    state: str
    exit_authority: str
    sample: EconomicSample | None = None
    certification_sample: EconomicSample | None = None
    consumption: LifecycleConsumption | None = None
    reasons: tuple[str, ...] = ()

    @property
    def counts_toward_valid_n(self) -> bool:
        """Only a NORMAL measurement exit may ever count toward valid n."""
        return (
            self.exit_authority == EXIT_AUTHORITY_NORMAL_MEASUREMENT
            and self.state == "COMPLETE"
            and self.certification_sample is not None
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "measurement_id": self.measurement_id,
            "state": self.state,
            "exit_authority": self.exit_authority,
            "sample_id": None if self.sample is None else self.sample.economic_sample_id,
            "counts_toward_valid_n": self.counts_toward_valid_n,
            "reasons": list(self.reasons),
        }


def evaluate_measurement_sample(
    *,
    measurement_id: str,
    exit_authority: str,
    fills: Sequence[Any],
    binding: Any,
    entry_fill_ids: Sequence[str],
    exit_fill_ids: Sequence[str] = (),
    funding: Any | None = None,
    arrival_bbo_store: Any | None = None,
    sign_convention: Any | None = None,
    grouping_rule_ref: str = RUNTIME_FILL_PAIRING_RULE,
) -> MeasurementSampleVerdict:
    """Build the EconomicSample verdict for one measurement lifecycle."""
    if exit_authority not in EXIT_AUTHORITIES:
        raise BootstrapEvidenceError(f"EXIT_AUTHORITY_UNKNOWN:{exit_authority}")

    consumption = consume_lifecycle(
        fills=list(fills),
        binding=binding,
        entry_fill_ids=list(entry_fill_ids),
        exit_fill_ids=list(exit_fill_ids),
        grouping_rule_ref=grouping_rule_ref,
        funding=funding,
        sign_convention=sign_convention,
        arrival_bbo_store=arrival_bbo_store,
    )

    if exit_authority != EXIT_AUTHORITY_NORMAL_MEASUREMENT:
        # HG-BM-06A: preserved as fact, excluded from the valid population.
        return MeasurementSampleVerdict(
            measurement_id=measurement_id,
            state="EXCLUDE",
            exit_authority=exit_authority,
            sample=consumption.sample,
            certification_sample=None,
            consumption=consumption,
            reasons=(REASON_SAFETY_EXIT_EXCLUDED,) + tuple(consumption.blockers),
        )

    certification_sample = consumption.certification_sample
    state = consumption.sample_state or (
        "COMPLETE" if certification_sample is not None else "FAIL"
    )
    if certification_sample is None and state == "COMPLETE":
        # a COMPLETE lifecycle still requires proven account scope + fee unit
        state = "FAIL"
    return MeasurementSampleVerdict(
        measurement_id=measurement_id,
        state=state,
        exit_authority=exit_authority,
        sample=consumption.sample,
        certification_sample=certification_sample,
        consumption=consumption,
        reasons=tuple(consumption.blockers) + tuple(consumption.certification_blockers),
    )


@dataclass(frozen=True)
class DirectionalEdgePublication:
    """Result of a DIRECTIONAL_TRADE_EDGE publication attempt."""

    published: bool
    ledger_row_id: int | None = None
    evidence_trace_id: str = ""
    record: dict[str, Any] | None = None
    reasons: tuple[str, ...] = ()


def publish_directional_trade_edge(
    *,
    run: Any,
    sequence: Any,
    ledger: Any,
    symbol: str,
    horizon: str,
    timestamp_utc: str,
    evidence_trace_id: str,
    mapping_store: Any | None = None,
) -> DirectionalEdgePublication:
    """COMPLETE samples -> DIRECTIONAL_TRADE_EDGE -> sanctioned ledger row."""
    projection = build_directional_trade_edge_evidence(
        run=run, sequence=sequence, mapping_store=mapping_store
    )
    if projection is None:
        return DirectionalEdgePublication(
            published=False, reasons=("DIRECTIONAL_TRADE_EDGE_NOT_DERIVABLE",)
        )
    record = projection.as_alpha_validation_record(
        horizon=horizon,
        timestamp_utc=timestamp_utc,
        evidence_trace_id=evidence_trace_id,
    )
    reasons: list[str] = []
    if record.get("measurement_source") != MEASUREMENT_SOURCE_MEASURED:
        reasons.append("MEASUREMENT_SOURCE_NOT_MEASURED")
    if record.get("evidence_type") != DIRECTIONAL_TRADE_EDGE:
        reasons.append("EVIDENCE_TYPE_NOT_DIRECTIONAL_TRADE_EDGE")
    if not record.get("window_returns"):
        reasons.append("WINDOW_RETURNS_EMPTY")
    if reasons:
        return DirectionalEdgePublication(
            published=False, record=record, reasons=tuple(reasons)
        )
    row_id = ledger.append(
        trace_id=evidence_trace_id,
        symbol=str(symbol),
        kind=LEDGER_KIND_ALPHA_VALIDATION,
        payload=record,
    )
    return DirectionalEdgePublication(
        published=True,
        ledger_row_id=int(row_id),
        evidence_trace_id=str(evidence_trace_id),
        record=record,
    )


def validate_sample_arithmetic(sample: EconomicSample) -> tuple[bool, tuple[str, ...]]:
    """Re-check the frozen HG-13 net-bps formula on a COMPLETE sample."""
    if sample.state != "COMPLETE":
        return False, ("SAMPLE_NOT_COMPLETE",)
    values = (sample.entry_notional, sample.gross_pnl, sample.fee, sample.slippage, sample.funding)
    if any(value is None for value in values):
        return False, ("SAMPLE_COST_INCOMPLETE",)
    expected = (
        (sample.gross_pnl - sample.fee - sample.slippage - sample.funding)
        / sample.entry_notional
        * Decimal("10000")
    )
    if expected != sample.net_bps:
        return False, ("SAMPLE_NET_BPS_INCONSISTENT",)
    return True, ()

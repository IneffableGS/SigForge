"""Application facade for the Bootstrap Measurement Authority (capability only).

This service is the single application-level entry used by the CLI. It is a
CAPABILITY surface, never a campaign runner:

* no scheduler, no worker, no retry loop, no automatic entry/exit
* every submission is one explicit, human-initiated call
* non-paper profiles are refused: this phase is ``REAL MEASUREMENT = NOT
  AUTHORIZED``
* missing research binding / account scope / fee / funding is reported as a
  fail-closed blocker, never as a fabricated default
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Sequence

from sigforge.application.bootstrap_evidence import (
    DirectionalEdgePublication,
    MeasurementSampleVerdict,
    evaluate_measurement_sample,
    publish_directional_trade_edge,
)
from sigforge.application.bootstrap_fill_adapter import (
    FillReader,
    bind_measurement_fills,
    load_bound_measurement_fills,
    measurement_fill_ids,
)
from sigforge.application.bootstrap_measurement import (
    BootstrapMeasurementRuntime,
    GuardVerdict,
    authorization_summary,
    evaluate_measurement_guard,
)
from sigforge.application.bootstrap_measurement_store import (
    BootstrapMeasurementStore,
)
from sigforge.contracts.bootstrap_measurement import (
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
    MeasurementAuthorization,
)

REAL_MEASUREMENT_AUTHORIZED = False
REASON_REAL_MEASUREMENT_NOT_AUTHORIZED = "REAL_MEASUREMENT_NOT_AUTHORIZED"
PAPER_PROFILE = "paper"


class BootstrapMeasurementServiceError(RuntimeError):
    """Fail-closed application error."""


@dataclass(frozen=True)
class SubmissionOutcome:
    ok: bool
    payload: dict[str, Any]


class BootstrapMeasurementService:
    """Explicit, auditable capability surface over the bootstrap plane."""

    def __init__(
        self,
        *,
        store: BootstrapMeasurementStore,
        runtime: BootstrapMeasurementRuntime | None = None,
    ) -> None:
        self._store = store
        self._runtime = runtime

    @classmethod
    def for_data_dir(cls, data_dir: str | Path) -> "BootstrapMeasurementService":
        return cls(store=BootstrapMeasurementStore(Path(data_dir)))

    @property
    def store(self) -> BootstrapMeasurementStore:
        return self._store

    def bind_runtime(self, runtime: BootstrapMeasurementRuntime) -> None:
        """Attach the execution runtime explicitly (paper capability wiring)."""
        self._runtime = runtime

    # -- authorization --------------------------------------------------------

    def create_authorization(
        self,
        *,
        authorization_id: str,
        authorizing_human: str,
        issued_at: str,
        expires_at: str,
        measurement_procedure_identity: str,
        maximum_notional: Decimal,
        maximum_capital: Decimal,
        window_start: str,
        window_end: str,
        symbol_allowlist: Sequence[str],
    ) -> MeasurementAuthorization:
        """Create one authorization; every scope field is required."""
        authorization = MeasurementAuthorization(
            authorization_id=authorization_id,
            authorizing_human=authorizing_human,
            issued_at=issued_at,
            expires_at=expires_at,
            scope={
                "maximum_notional": maximum_notional,
                "maximum_capital": maximum_capital,
                "window_start": window_start,
                "window_end": window_end,
                "symbol_allowlist": tuple(symbol_allowlist),
            },
            measurement_procedure_identity=measurement_procedure_identity,
        )
        self._store.append_authorization(authorization)
        return authorization

    def list_authorizations(self) -> tuple[str, ...]:
        return tuple(
            str(row.get("authorization_id") or "")
            for row in self._store.authorizations()
        )

    def status(self, authorization_id: str) -> dict[str, Any]:
        return authorization_summary(self._store, authorization_id)

    def guards(
        self, *, authorization_id: str, symbol: str, notional: Decimal | None
    ) -> GuardVerdict:
        return evaluate_measurement_guard(
            store=self._store,
            authorization_id=authorization_id,
            symbol=symbol,
            notional=notional,
        )

    # -- fills ----------------------------------------------------------------

    def bind_fills(
        self,
        *,
        measurement_id: str,
        entry_fill_ids: Sequence[str],
        exit_fill_ids: Sequence[str] = (),
    ) -> dict:
        return bind_measurement_fills(
            store=self._store,
            measurement_id=measurement_id,
            entry_fill_ids=entry_fill_ids,
            exit_fill_ids=exit_fill_ids,
        )

    def declared_fill_ids(self, measurement_id: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        return measurement_fill_ids(store=self._store, measurement_id=measurement_id)

    def load_fills(self, *, measurement_id: str, fill_reader: FillReader):
        return load_bound_measurement_fills(
            store=self._store,
            fill_reader=fill_reader,
            measurement_id=measurement_id,
        )

    # -- sample evaluation ----------------------------------------------------

    def evaluate_sample(
        self,
        *,
        measurement_id: str,
        fill_reader: FillReader,
        binding: Any,
        exit_authority: str = EXIT_AUTHORITY_NORMAL_MEASUREMENT,
        funding: Any | None = None,
        arrival_bbo_store: Any | None = None,
        sign_convention: Any | None = None,
    ) -> MeasurementSampleVerdict:
        fills = self.load_fills(
            measurement_id=measurement_id, fill_reader=fill_reader
        )
        entry_ids, exit_ids = self.declared_fill_ids(measurement_id)
        return evaluate_measurement_sample(
            measurement_id=measurement_id,
            exit_authority=exit_authority,
            fills=fills,
            binding=binding,
            entry_fill_ids=entry_ids,
            exit_fill_ids=exit_ids,
            funding=funding,
            arrival_bbo_store=arrival_bbo_store,
            sign_convention=sign_convention,
        )

    # -- evidence publication -------------------------------------------------

    def publish_edge(
        self,
        *,
        research_run_id: str,
        ledger: Any,
        symbol: str,
        horizon: str,
        timestamp_utc: str,
        evidence_trace_id: str,
        run_store: Any | None = None,
        mapping_store: Any | None = None,
    ) -> DirectionalEdgePublication:
        """Publish measured DIRECTIONAL_TRADE_EDGE evidence, or report the blocker."""
        if run_store is None:
            return DirectionalEdgePublication(
                published=False,
                reasons=("MEASUREMENT_SAMPLE_PENDING_BINDING:RESEARCH_RUN_STORE_MISSING",),
            )
        try:
            run = run_store.find_run(research_run_id)
            sequence = run_store.load_sequence(run.sequence_ref.sequence_id)
        except Exception as exc:  # noqa: BLE001 - missing binding fails closed
            return DirectionalEdgePublication(
                published=False,
                reasons=(
                    f"MEASUREMENT_SAMPLE_PENDING_BINDING:{type(exc).__name__}",
                ),
            )
        return publish_directional_trade_edge(
            run=run,
            sequence=sequence,
            ledger=ledger,
            symbol=symbol,
            horizon=horizon,
            timestamp_utc=timestamp_utc,
            evidence_trace_id=evidence_trace_id,
            mapping_store=mapping_store,
        )

    # -- submission (capability gate) -----------------------------------------

    def assert_submission_profile(self, profile: str) -> None:
        """Only the paper profile may exercise the capability in this phase."""
        normalized = (profile or "").strip().lower()
        if normalized != PAPER_PROFILE:
            raise BootstrapMeasurementServiceError(
                f"{REASON_REAL_MEASUREMENT_NOT_AUTHORIZED}:{normalized or 'unknown'}"
            )

    def submit_entry(
        self,
        *,
        profile: str,
        authorization_id: str,
        intent: Any,
        notional: Decimal | None,
    ) -> SubmissionOutcome:
        self.assert_submission_profile(profile)
        runtime = self._require_runtime()
        submission = runtime.submit_entry(
            authorization_id=authorization_id, intent=intent, notional=notional
        )
        return SubmissionOutcome(
            ok=submission.accepted,
            payload={
                "accepted": submission.accepted,
                "measurement_id": submission.measurement_id,
                "attempt_ordinal": submission.attempt_ordinal,
                "reasons": list(submission.reasons),
            },
        )

    def confirm_entry(self, *, profile: str, measurement_id: str, approval_id: str) -> dict:
        self.assert_submission_profile(profile)
        order = self._require_runtime().confirm_entry(
            measurement_id=measurement_id, approval_id=approval_id
        )
        return {
            "success": bool(getattr(order, "success", False)),
            "order_id": getattr(order, "order_id", None),
        }

    def submit_normal_exit(
        self, *, profile: str, measurement_id: str, intent: Any, exit_reason: str
    ) -> SubmissionOutcome:
        self.assert_submission_profile(profile)
        submission = self._require_runtime().submit_normal_exit(
            measurement_id=measurement_id, intent=intent, exit_reason=exit_reason
        )
        return SubmissionOutcome(
            ok=submission.accepted,
            payload={
                "accepted": submission.accepted,
                "measurement_id": submission.measurement_id,
                "approval_id": submission.approval_id,
                "reasons": list(submission.reasons),
            },
        )

    def confirm_normal_exit(
        self, *, profile: str, measurement_id: str, approval_id: str, exit_reason: str
    ) -> dict:
        self.assert_submission_profile(profile)
        order = self._require_runtime().confirm_normal_exit(
            measurement_id=measurement_id,
            approval_id=approval_id,
            exit_reason=exit_reason,
        )
        return {
            "success": bool(getattr(order, "success", False)),
            "order_id": getattr(order, "order_id", None),
        }

    def record_safety_exit(
        self,
        *,
        measurement_id: str,
        exit_reason: str,
        safety_event_reference: str,
    ) -> dict:
        return self._require_runtime().record_safety_exit(
            measurement_id=measurement_id,
            exit_reason=exit_reason,
            safety_event_reference=safety_event_reference,
        )

    def _require_runtime(self) -> BootstrapMeasurementRuntime:
        if self._runtime is None:
            raise BootstrapMeasurementServiceError("RUNTIME_NOT_CONFIGURED")
        return self._runtime


def fill_reader_from_mapping(rows: Mapping[str, Mapping[str, Any]]) -> FillReader:
    """Test / offline reader over an explicit fill mapping (no DB access)."""

    def _read(fill_id: str) -> Mapping[str, Any] | None:
        row = rows.get(str(fill_id))
        return row if isinstance(row, Mapping) else None

    return _read

"""Frozen-Zone-independent Futures measurement lifecycle assembly.

This is the wiring layer of the Futures measurement plane: it joins the
existing ``FuturesMeasurementRuntime`` (contract validation, fee reconciliation,
HEDGE mapping, flat verification, COMPLETE-only sample gate) with the research
identity, the measurement authorization, the account scope and the fee /
funding / arrival-BBO / flat provenance of one bounded lifecycle.

Every missing piece is fail-closed: no authorization record means no sample, a
missing identity means no sample, and the runtime's COMPLETE gate still has the
final say. Nothing here submits an order: ``submit_entry`` is a thin delegate to
the runtime, which refuses while ``REAL_MEASUREMENT_AUTHORIZED`` is False.

NOT HERE
--------
* no Production Strategy / StrategyDecision / TradeIntent / execution authority / layer5
  execution import, and no production eligibility change;
* no synthetic ResearchRun / ResearchResult / Evidence / Candidate;
* no store write: the caller decides whether anything is persisted.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from sigforge.application.futures_account_scope import (
    AccountScopeEvidence,
    FuturesAccountScopeError,
    account_scope_evidence,
)
from sigforge.application.futures_measurement_runtime import (
    FuturesMeasurementRuntime,
    FuturesMeasurementRuntimeError,
)
from sigforge.application.lifecycle_consumption import (
    ACCOUNT_SCOPE_UNPROVEN,
    REASON_ACCOUNT_SCOPE_UNPROVEN,
    AccountScope,
)
from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.canonical_serialization import fingerprint, is_hex64
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.futures_measurement import (
    FlatVerification,
    FundingProvenance,
    MeasurementIdentity,
    TradeFill,
)

FUTURES_MEASUREMENT_VERSION = "futures-measurement-lifecycle-v1"

#: Opened by the BM-AUTH-2 Human Gate (2026-09-23). The authorization record
#: itself must still carry a human approval + matching scope fingerprint, and
#: ``REAL_MEASUREMENT_AUTHORIZED`` stays a separate, still-closed final gate.
FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED = True

STATUS_BLOCKED = "BLOCKED"
STATUS_COMPLETE = "COMPLETE"

REASON_AUTHORIZATION_MISSING = "FUTURES_MEASUREMENT_AUTHORIZATION_MISSING"
REASON_AUTHORIZATION_NOT_APPROVED = "FUTURES_MEASUREMENT_NOT_AUTHORIZED"
REASON_AUTHORIZATION_FINGERPRINT_MISMATCH = (
    "FUTURES_MEASUREMENT_AUTHORIZATION_FINGERPRINT_MISMATCH"
)
REASON_IDENTITY_MISSING = "FUTURES_RESEARCH_IDENTITY_MISSING"
REASON_SYMBOL_NOT_AUTHORIZED = "FUTURES_SYMBOL_NOT_AUTHORIZED"
REASON_NOTIONAL_LIMIT_EXCEEDED = "FUTURES_NOTIONAL_LIMIT_EXCEEDED"
REASON_SAMPLE_NOT_COMPLETE = "FUTURES_SAMPLE_NOT_COMPLETE"
REASON_ACCOUNT_SCOPE_EVIDENCE_MISSING = "ACCOUNT_SCOPE_EVIDENCE_MISSING"
REASON_PROTOCOL_UNOBSERVED = "PROTOCOL_METADATA_UNOBSERVED"
REASON_PROTOCOL_MISMATCH = "PROTOCOL_METADATA_MISMATCH"

#: Gate 1 protocol metadata (fail-closed declared/observed consistency).
DECLARED_PROTOCOL_METADATA = {
    "leverage": 20,
    "margin_mode": "CROSS",
    "position_mode": "HEDGE",
}


class FuturesMeasurementLifecycleError(RuntimeError):
    """Fail-closed lifecycle error."""


@dataclass(frozen=True)
class FuturesMeasurementAuthorization:
    """One approved BM-AUTH-2 scope (an approved record, never a default)."""

    authorization_id: str
    research_unit_ref: str
    procedure_identity: str
    maximum_notional: Decimal
    maximum_capital: Decimal
    window_start_utc: str
    window_end_utc: str
    symbol_allowlist: tuple[str, ...]
    authorization_fingerprint: str
    approved_by: str = ""
    approved_at_utc: str = ""

    @property
    def approved(self) -> bool:
        """An authorization counts only when its Gate is open AND it is approved.

        Two independent locks: the module-level BM-AUTH-2 constant (a governance
        decision the caller cannot flip) and a recorded human approval with a
        fingerprint over the exact scope payload.
        """
        return bool(
            FUTURES_MEASUREMENT_AUTHORIZATION_APPROVED
            and self.approved_by.strip()
            and self.approved_at_utc.strip()
            and is_hex64(self.authorization_fingerprint)
        )

    @classmethod
    def from_approved_record(
        cls, record: Mapping[str, Any]
    ) -> "FuturesMeasurementAuthorization":
        """Build from an approved Human Gate record (every field mandatory)."""
        if not isinstance(record, Mapping):
            raise FuturesMeasurementLifecycleError(REASON_AUTHORIZATION_MISSING)
        try:
            authorization = cls(
                authorization_id=str(record["authorization_id"]),
                research_unit_ref=str(record["research_unit_ref"]),
                procedure_identity=str(record["procedure_identity"]),
                maximum_notional=_decimal(record["maximum_notional"]),
                maximum_capital=_decimal(record["maximum_capital"]),
                window_start_utc=str(record["window_start_utc"]),
                window_end_utc=str(record["window_end_utc"]),
                symbol_allowlist=tuple(
                    str(item) for item in record["symbol_allowlist"]
                ),
                authorization_fingerprint=str(record["authorization_fingerprint"]),
                approved_by=str(record["approved_by"]),
                approved_at_utc=str(record["approved_at_utc"]),
            )
        except (KeyError, TypeError, InvalidOperation) as exc:
            raise FuturesMeasurementLifecycleError(
                REASON_AUTHORIZATION_MISSING
            ) from exc
        if not authorization.approved:
            raise FuturesMeasurementLifecycleError(REASON_AUTHORIZATION_NOT_APPROVED)
        return authorization

    def scope_record(self) -> dict[str, Any]:
        """The declared scope fields (raw form; fingerprinting normalizes them)."""
        return {
            "authorization_id": self.authorization_id,
            "research_unit_ref": self.research_unit_ref,
            "procedure_identity": self.procedure_identity,
            "maximum_notional": self.maximum_notional,
            "maximum_capital": self.maximum_capital,
            "window_start_utc": self.window_start_utc,
            "window_end_utc": self.window_end_utc,
            "symbol_allowlist": self.symbol_allowlist,
            "approved_by": self.approved_by,
            "approved_at_utc": self.approved_at_utc,
        }

    def canonical_payload(self) -> dict[str, Any]:
        """The scope payload the authorization fingerprint commits to."""
        return _authorization_payload(self.scope_record())

    @property
    def computed_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    def scope_reasons(
        self, *, symbol: str, notional: Decimal | None
    ) -> tuple[str, ...]:
        """Fail-closed scope check for one candidate measurement."""
        reasons: list[str] = []
        canonical_symbol = str(symbol).replace("/", "").upper()
        allowed = {item.replace("/", "").upper() for item in self.symbol_allowlist}
        if canonical_symbol not in allowed:
            reasons.append(f"{REASON_SYMBOL_NOT_AUTHORIZED}:{canonical_symbol}")
        if notional is not None and notional > self.maximum_notional:
            reasons.append(
                f"{REASON_NOTIONAL_LIMIT_EXCEEDED}:{notional}>{self.maximum_notional}"
            )
        return tuple(reasons)

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": FUTURES_MEASUREMENT_VERSION,
            "approved": self.approved,
            "authorization": self.canonical_payload(),
            "authorization_fingerprint": self.authorization_fingerprint,
            "computed_fingerprint": self.computed_fingerprint,
        }


@dataclass(frozen=True)
class FuturesMeasurementOutcome:
    """One bounded measurement evaluation result (no store write)."""

    status: str
    sample: EconomicSample | None = None
    reasons: tuple[str, ...] = ()
    account_scope: AccountScope | None = None
    authorization_id: str = ""
    version: str = FUTURES_MEASUREMENT_VERSION

    @property
    def complete(self) -> bool:
        return self.status == STATUS_COMPLETE and self.sample is not None

    @property
    def certification_ready(self) -> bool:
        """A COMPLETE sample is still not evidence without a proven scope."""
        return bool(
            self.complete
            and self.account_scope is not None
            and self.account_scope.proven
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": self.status,
            "complete": self.complete,
            "certification_ready": self.certification_ready,
            "authorization_id": self.authorization_id,
            "reasons": list(self.reasons),
            "account_scope": (
                None if self.account_scope is None else self.account_scope.to_payload()
            ),
            "sample": (
                None
                if self.sample is None
                else {
                    "state": self.sample.state,
                    "reason_code": self.sample.reason_code,
                    "entry_notional": (
                        None
                        if self.sample.entry_notional is None
                        else str(self.sample.entry_notional)
                    ),
                    "net_bps": (
                        None
                        if self.sample.net_bps is None
                        else str(self.sample.net_bps)
                    ),
                }
            ),
        }


class FuturesMeasurementLifecycle:
    """Assemble one bounded Futures measurement from observed venue truth."""

    def __init__(
        self,
        *,
        runtime: FuturesMeasurementRuntime,
        authorization: FuturesMeasurementAuthorization | None = None,
        identity: MeasurementIdentity | None = None,
        scope_evidence: AccountScopeEvidence | None = None,
    ) -> None:
        self.runtime = runtime
        self.authorization = authorization
        self.identity = identity
        self.scope_evidence = scope_evidence

    # -- fail-closed preconditions -------------------------------------------

    @property
    def account_scope(self) -> AccountScope:
        if self.scope_evidence is None:
            return AccountScope(
                status=ACCOUNT_SCOPE_UNPROVEN,
                reasons=(
                    REASON_ACCOUNT_SCOPE_EVIDENCE_MISSING,
                    REASON_ACCOUNT_SCOPE_UNPROVEN,
                ),
            )
        return self.scope_evidence.to_account_scope()

    def blockers(self) -> tuple[str, ...]:
        """What still prevents a measurement sample, in fail-closed order."""
        reasons: list[str] = []
        if self.authorization is None:
            reasons.append(REASON_AUTHORIZATION_MISSING)
        elif not self.authorization.approved:
            reasons.append(REASON_AUTHORIZATION_NOT_APPROVED)
        if self.identity is None:
            reasons.append(REASON_IDENTITY_MISSING)
        return tuple(reasons)

    def _protocol_reasons(self) -> tuple[str, ...]:
        """Declared/observed protocol metadata must match or nothing proceeds."""
        facts = None if self.scope_evidence is None else self.scope_evidence.facts
        observed = {
            "leverage": None if facts is None else facts.leverage,
            "margin_mode": None if facts is None else facts.margin_mode,
            "position_mode": None if facts is None else facts.position_mode,
        }
        reasons: list[str] = []
        for field, declared in DECLARED_PROTOCOL_METADATA.items():
            value = observed[field]
            if value is None:
                reasons.append(f"{REASON_PROTOCOL_UNOBSERVED}:{field}")
            elif field == "leverage":
                try:
                    matches = int(value) == int(declared)
                except (TypeError, ValueError):
                    matches = False
                if not matches:
                    reasons.append(
                        f"{REASON_PROTOCOL_MISMATCH}:leverage:"
                        f"declared={declared},observed={value}"
                    )
            elif str(value).strip().upper() != str(declared).strip().upper():
                reasons.append(
                    f"{REASON_PROTOCOL_MISMATCH}:{field}:"
                    f"declared={declared},observed={value}"
                )
        return tuple(reasons)

    # -- measurement evaluation ----------------------------------------------

    def evaluate(
        self,
        *,
        entry: TradeFill,
        exit: TradeFill,
        funding: FundingProvenance,
        flat: FlatVerification | None,
        identity: MeasurementIdentity | None = None,
    ) -> FuturesMeasurementOutcome:
        """Build a COMPLETE sample only when every gate holds (never synthetic).

        ponytail: one bounded lifecycle per call, one account scope, one
        position side. A measurement campaign loop is permanently prohibited by
        governance, so there is deliberately no batching/campaign API to add -
        each measurement is one explicit human-initiated step.
        """
        scope = self.account_scope
        reasons = list(self.blockers())
        authorization = self.authorization
        if authorization is not None and authorization.approved:
            notional = entry.quantity * entry.price
            reasons.extend(
                authorization.scope_reasons(symbol=entry.symbol, notional=notional)
            )
            if (
                authorization.authorization_fingerprint
                != authorization.computed_fingerprint
            ):
                reasons.append(REASON_AUTHORIZATION_FINGERPRINT_MISMATCH)
        reasons.extend(self._protocol_reasons())
        binding_identity = identity or self.identity
        if binding_identity is None and REASON_IDENTITY_MISSING not in reasons:
            reasons.append(REASON_IDENTITY_MISSING)
        if reasons:
            return FuturesMeasurementOutcome(
                status=STATUS_BLOCKED,
                reasons=tuple(dict.fromkeys(reasons)),
                account_scope=scope,
                authorization_id=(
                    authorization.authorization_id if authorization else ""
                ),
            )
        try:
            sample = self.runtime.build_complete_sample(
                entry=entry,
                exit=exit,
                funding=funding,
                flat=flat,
                identity=binding_identity.canonical_payload(),  # type: ignore[union-attr]
            )
        except FuturesMeasurementRuntimeError as exc:
            return FuturesMeasurementOutcome(
                status=STATUS_BLOCKED,
                reasons=(f"{REASON_SAMPLE_NOT_COMPLETE}:{exc}",),
                account_scope=scope,
                authorization_id=(
                    authorization.authorization_id if authorization else ""
                ),
            )
        return FuturesMeasurementOutcome(
            status=STATUS_COMPLETE,
            sample=sample,
            reasons=(() if scope.proven else (REASON_ACCOUNT_SCOPE_UNPROVEN,)),
            account_scope=scope,
            authorization_id=authorization.authorization_id if authorization else "",
        )

    def to_sequence(
        self, *, samples: Sequence[EconomicSample], research_run_id: str
    ) -> CanonicalSequence:
        """Canonical sequence over COMPLETE samples (runtime gate unchanged)."""
        return self.runtime.build_sequence(
            samples=samples, research_run_id=research_run_id
        )

    def submit_entry(self, payload: Mapping[str, Any]) -> Any:
        """Delegate to the runtime; refuses while REAL_MEASUREMENT is not authorized."""
        return self.runtime.submit_entry(payload)

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": FUTURES_MEASUREMENT_VERSION,
            "authorization": (
                None if self.authorization is None else self.authorization.to_payload()
            ),
            "identity": (
                None if self.identity is None else self.identity.canonical_payload()
            ),
            "account_scope": self.account_scope.to_payload(),
            "blockers": list(self.blockers()),
        }


def futures_measurement_lifecycle(
    *,
    runtime: FuturesMeasurementRuntime,
    authorization: Mapping[str, Any] | FuturesMeasurementAuthorization | None = None,
    identity: MeasurementIdentity | None = None,
    facts: Mapping[str, Any] | None = None,
    canonical_scope: Any | None = None,
) -> FuturesMeasurementLifecycle:
    """Convenience factory: never authorizes anything by itself."""
    if isinstance(authorization, FuturesMeasurementAuthorization):
        resolved: FuturesMeasurementAuthorization | None = authorization
    elif authorization is None:
        resolved = None
    else:
        resolved = FuturesMeasurementAuthorization.from_approved_record(authorization)
    try:
        evidence = account_scope_evidence(facts=facts, canonical=canonical_scope)
    except FuturesAccountScopeError:
        evidence = None
    return FuturesMeasurementLifecycle(
        runtime=runtime,
        authorization=resolved,
        identity=identity,
        scope_evidence=evidence,
    )


def _decimal(value: Any) -> Decimal:
    if isinstance(value, float):
        raise FuturesMeasurementLifecycleError("FLOAT_NOT_ALLOWED")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise FuturesMeasurementLifecycleError("INVALID_DECIMAL") from exc
    if not result.is_finite():
        raise FuturesMeasurementLifecycleError("DECIMAL_MUST_BE_FINITE")
    return result


def _authorization_payload(record: Mapping[str, Any]) -> dict[str, Any]:
    """Canonical scope payload of an approved authorization record."""
    return {
        "authorization_id": str(record["authorization_id"]),
        "research_unit_ref": str(record["research_unit_ref"]),
        "procedure_identity": str(record["procedure_identity"]),
        "maximum_notional": str(record["maximum_notional"]),
        "maximum_capital": str(record["maximum_capital"]),
        "window_start_utc": str(record["window_start_utc"]),
        "window_end_utc": str(record["window_end_utc"]),
        "symbol_allowlist": sorted(
            str(item) for item in (record["symbol_allowlist"] or ())
        ),
        "approved_by": str(record["approved_by"]),
        "approved_at_utc": str(record["approved_at_utc"]),
    }


def authorization_fingerprint(record: Mapping[str, Any]) -> str:
    """Fingerprint an authorization scope (the Gate records this value)."""
    try:
        return fingerprint(_authorization_payload(record))
    except KeyError as exc:
        raise FuturesMeasurementLifecycleError(
            f"{REASON_AUTHORIZATION_MISSING}:{exc}"
        ) from exc

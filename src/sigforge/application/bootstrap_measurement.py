"""Bootstrap Measurement runtime guards (HG-BM-01 .. HG-BM-06A).

This module is the ONLY sanctioned entry point of the Bootstrap Measurement
Authority. It confers no strategy, candidate or certification authority:

* it never creates a CertifiedCandidate, never writes the
  ProductionStrategyRegistry, never produces a StrategyDecision or a Strategy
  TradeIntent, and never schedules anything (``automatic loop`` is prohibited)
* entry and exit are submitted through the EXISTING execution spine
  (``ExecutionPipeline.propose`` / ``confirm_and_execute``) - the same
  Risk / Policy / HITL / OMS / Truth path every other intent uses
* Safety / Protector exits are neither disabled nor intercepted; a safety exit
  is only RECORDED (exit authority + reason + safety reference)

Attempt semantics (HG-BM-04B): an attempt is consumed exactly when a request
passes every guard and formally enters entry execution submission. A request
rejected by the authorization / scope / window / lifecycle / cap guard never
consumes an attempt; an attempt consumed by a submission is never refunded,
even if Risk / Policy / the exchange later rejects it.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sigforge.application.bootstrap_measurement_store import (
    BootstrapMeasurementStore,
)
from sigforge.contracts.bootstrap_measurement import (
    ATTEMPT_CAP,
    AUTHORIZATION_STATUS_ACTIVE,
    AUTHORIZATION_STATUS_EXPIRED,
    AUTHORIZATION_STATUS_NOT_YET_EFFECTIVE,
    AUTHORIZATION_STATUS_REVOKED,
    AUTOMATIC_LOOP_PERMITTED,
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
    EXIT_AUTHORITY_PROTECTOR_SAFETY,
    MAXIMUM_OPEN_MEASUREMENT,
    REASON_ATTEMPT_CAP_REACHED,
    REASON_AUTHORIZATION_EXPIRED,
    REASON_AUTHORIZATION_MISSING,
    REASON_AUTHORIZATION_NOT_YET_EFFECTIVE,
    REASON_AUTHORIZATION_REVOKED,
    REASON_AUTO_CLOSE_REDUCE_NOT_DISABLED,
    REASON_CAPITAL_EXCEEDS_SCOPE,
    REASON_HITL_APPROVAL_NOT_CREATED,
    REASON_MEASUREMENT_ALREADY_CLOSED,
    REASON_MEASUREMENT_NOT_FOUND,
    REASON_NOTIONAL_EXCEEDS_SCOPE,
    REASON_NOTIONAL_REQUIRED,
    REASON_OPEN_MEASUREMENT_EXISTS,
    REASON_SYMBOL_NOT_ALLOWED,
    REASON_VALID_SAMPLE_TARGET_REACHED,
    REASON_WINDOW_EXPIRED,
    REASON_WINDOW_NOT_ACTIVE,
    VALID_SAMPLE_TARGET,
    BootstrapMeasurementError,
    MeasurementAuthorization,
    assert_governance_constants,
)


@dataclass(frozen=True)
class GuardVerdict:
    """Fail-closed verdict of the pre-submission guards."""

    ok: bool
    reasons: tuple[str, ...] = ()
    detail: tuple[str, ...] = ()
    attempt_ordinal: int = 0

    def to_payload(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "reasons": list(self.reasons),
            "detail": list(self.detail),
            "attempt_ordinal": self.attempt_ordinal,
        }


@dataclass(frozen=True)
class EntrySubmission:
    accepted: bool
    measurement_id: str = ""
    attempt_ordinal: int = 0
    verdict: GuardVerdict | None = None
    proposal: Any = None
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExitSubmission:
    accepted: bool
    measurement_id: str = ""
    exit_authority: str = EXIT_AUTHORITY_NORMAL_MEASUREMENT
    approval_id: str = ""
    proposal: Any = None
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class StopStatus:
    """Which hard stop has been reached (any True means STOP)."""

    valid_sample_target_reached: bool = False
    attempt_cap_reached: bool = False
    notional_exhausted: bool = False
    capital_exhausted: bool = False
    authorization_inactive: bool = False
    reasons: tuple[str, ...] = field(default=())

    @property
    def stop(self) -> bool:
        return any(
            (
                self.valid_sample_target_reached,
                self.attempt_cap_reached,
                self.notional_exhausted,
                self.capital_exhausted,
                self.authorization_inactive,
            )
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "stop": self.stop,
            "valid_sample_target_reached": self.valid_sample_target_reached,
            "attempt_cap_reached": self.attempt_cap_reached,
            "notional_exhausted": self.notional_exhausted,
            "capital_exhausted": self.capital_exhausted,
            "authorization_inactive": self.authorization_inactive,
            "reasons": list(self.reasons),
        }


def _utc_stamp(now: datetime | None) -> str:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise BootstrapMeasurementError("MEASUREMENT_NOW_NAIVE")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def measurement_id_for(
    *, authorization_id: str, attempt_ordinal: int, intent_id: str
) -> str:
    """Deterministic measurement identity (independent namespace)."""
    payload = f"{authorization_id}|{int(attempt_ordinal)}|{intent_id}"
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
    return f"bm-{int(attempt_ordinal):03d}-{digest}"


def evaluate_measurement_guard(
    *,
    store: BootstrapMeasurementStore,
    authorization_id: str,
    symbol: str,
    notional: Decimal | None,
    now: datetime | None = None,
) -> GuardVerdict:
    """All pre-submission guards, fail-closed, in one deterministic verdict."""
    assert_governance_constants()
    reasons: list[str] = []
    detail: list[str] = []

    authorization = store.find_authorization(authorization_id)
    if authorization is None:
        return GuardVerdict(
            ok=False,
            reasons=(REASON_AUTHORIZATION_MISSING,),
            detail=(f"{REASON_AUTHORIZATION_MISSING}:{authorization_id}",),
        )

    status = authorization.status(now)
    if status == AUTHORIZATION_STATUS_REVOKED:
        reasons.append(REASON_AUTHORIZATION_REVOKED)
    elif status == AUTHORIZATION_STATUS_EXPIRED:
        reasons.append(REASON_AUTHORIZATION_EXPIRED)
    elif status == AUTHORIZATION_STATUS_NOT_YET_EFFECTIVE:
        reasons.append(REASON_AUTHORIZATION_NOT_YET_EFFECTIVE)
    elif status != AUTHORIZATION_STATUS_ACTIVE:
        reasons.append(REASON_AUTHORIZATION_MISSING)

    if not authorization.allows_symbol(str(symbol)):
        reasons.append(REASON_SYMBOL_NOT_ALLOWED)
        detail.append(f"{REASON_SYMBOL_NOT_ALLOWED}:{symbol}")

    stamp = _utc_stamp(now)
    if stamp < authorization.scope.window_start:
        reasons.append(REASON_WINDOW_NOT_ACTIVE)
    if stamp > authorization.scope.window_end:
        reasons.append(REASON_WINDOW_EXPIRED)

    if notional is None:
        reasons.append(REASON_NOTIONAL_REQUIRED)
    else:
        requested = Decimal(str(notional))
        if requested <= 0 or not requested.is_finite():
            reasons.append(REASON_NOTIONAL_REQUIRED)
        elif requested > authorization.scope.maximum_notional:
            reasons.append(REASON_NOTIONAL_EXCEEDS_SCOPE)
            detail.append(
                f"{REASON_NOTIONAL_EXCEEDS_SCOPE}:{requested}>"
                f"{authorization.scope.maximum_notional}"
            )
        else:
            committed = store.committed_notional(authorization_id)
            if committed + requested > authorization.scope.maximum_capital:
                reasons.append(REASON_CAPITAL_EXCEEDS_SCOPE)
                detail.append(
                    f"{REASON_CAPITAL_EXCEEDS_SCOPE}:{committed + requested}>"
                    f"{authorization.scope.maximum_capital}"
                )

    attempts = store.attempt_count(authorization_id)
    if attempts >= ATTEMPT_CAP:
        reasons.append(REASON_ATTEMPT_CAP_REACHED)
        detail.append(f"{REASON_ATTEMPT_CAP_REACHED}:{attempts}")

    if store.valid_complete_sample_count(authorization_id) >= VALID_SAMPLE_TARGET:
        reasons.append(REASON_VALID_SAMPLE_TARGET_REACHED)

    if store.open_measurement(authorization_id) is not None:
        reasons.append(REASON_OPEN_MEASUREMENT_EXISTS)

    unique = tuple(dict.fromkeys(reasons))
    return GuardVerdict(
        ok=not unique,
        reasons=unique,
        detail=tuple(detail),
        attempt_ordinal=attempts + 1 if not unique else attempts,
    )


def evaluate_stop_status(
    *,
    store: BootstrapMeasurementStore,
    authorization_id: str,
    now: datetime | None = None,
) -> StopStatus:
    """The three hard stops: valid target / attempt cap / scope exhaustion."""
    authorization = store.find_authorization(authorization_id)
    reasons: list[str] = []
    valid = store.valid_complete_sample_count(authorization_id)
    attempts = store.attempt_count(authorization_id)
    valid_reached = valid >= VALID_SAMPLE_TARGET
    if valid_reached:
        reasons.append(REASON_VALID_SAMPLE_TARGET_REACHED)
    cap_reached = attempts >= ATTEMPT_CAP
    if cap_reached:
        reasons.append(REASON_ATTEMPT_CAP_REACHED)
    notional_exhausted = False
    capital_exhausted = False
    inactive = False
    if authorization is None:
        inactive = True
        reasons.append(REASON_AUTHORIZATION_MISSING)
    else:
        committed = store.committed_notional(authorization_id)
        notional_exhausted = committed >= authorization.scope.maximum_notional
        capital_exhausted = committed >= authorization.scope.maximum_capital
        if notional_exhausted:
            reasons.append(REASON_NOTIONAL_EXCEEDS_SCOPE)
        if capital_exhausted:
            reasons.append(REASON_CAPITAL_EXCEEDS_SCOPE)
        if authorization.status(now) != AUTHORIZATION_STATUS_ACTIVE:
            inactive = True
            reasons.append(REASON_AUTHORIZATION_EXPIRED)
    return StopStatus(
        valid_sample_target_reached=valid_reached,
        attempt_cap_reached=cap_reached,
        notional_exhausted=notional_exhausted,
        capital_exhausted=capital_exhausted,
        authorization_inactive=inactive,
        reasons=tuple(dict.fromkeys(reasons)),
    )


def assert_no_automatic_loop() -> None:
    """The automatic loop is prohibited by governance, not by configuration."""
    if AUTOMATIC_LOOP_PERMITTED:
        raise BootstrapMeasurementError("AUTOMATIC_LOOP_PERMITTED")
    if MAXIMUM_OPEN_MEASUREMENT != 1:
        raise BootstrapMeasurementError("MAXIMUM_OPEN_MEASUREMENT_CHANGED")


class BootstrapMeasurementRuntime:
    """Human-bounded measurement submission over the existing execution spine."""

    def __init__(
        self,
        *,
        store: BootstrapMeasurementStore,
        pipeline: Any | None = None,
        settings: Any | None = None,
    ) -> None:
        self._store = store
        self._pipeline = pipeline
        self._settings = settings
        assert_no_automatic_loop()

    @property
    def store(self) -> BootstrapMeasurementStore:
        return self._store

    def effective_auto_close_reduce(self) -> bool:
        """Read the effective settings value; unknown is treated as True (DENY)."""
        settings = self._settings
        execution = getattr(settings, "execution", None) if settings is not None else None
        if execution is None:
            return True
        return bool(getattr(execution, "auto_close_reduce", True))

    # -- entry ----------------------------------------------------------------

    def submit_entry(
        self,
        *,
        authorization_id: str,
        intent: Any,
        notional: Decimal | None,
        now: datetime | None = None,
    ) -> EntrySubmission:
        """Guard -> consume attempt -> submit through the existing propose path."""
        if self._pipeline is None:
            raise BootstrapMeasurementError("PIPELINE_REQUIRED_FOR_SUBMISSION")
        verdict = evaluate_measurement_guard(
            store=self._store,
            authorization_id=authorization_id,
            symbol=getattr(intent, "symbol", ""),
            notional=notional,
            now=now,
        )
        if not verdict.ok:
            # a rejected request never consumes an attempt
            return EntrySubmission(
                accepted=False, verdict=verdict, reasons=verdict.reasons
            )

        ordinal = verdict.attempt_ordinal
        measurement_id = measurement_id_for(
            authorization_id=authorization_id,
            attempt_ordinal=ordinal,
            intent_id=str(getattr(intent, "intent_id", "")),
        )
        # the attempt is consumed BEFORE submission and is never refunded
        self._store.append_attempt(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "attempt_ordinal": ordinal,
                "notional": str(notional),
                "symbol": str(getattr(intent, "symbol", "")),
                "intent_id": str(getattr(intent, "intent_id", "")),
                "state": "SUBMITTED",
            }
        )
        self._store.append_measurement(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "state": "ENTRY_PENDING_APPROVAL",
                "symbol": str(getattr(intent, "symbol", "")),
                "notional": str(notional),
                "attempt_ordinal": ordinal,
            }
        )
        proposal = self._pipeline.propose(intent)
        approval = getattr(proposal, "approval", None)
        auto_result = getattr(proposal, "auto_result", None)
        if approval is None and auto_result is not None:
            # an entry must never execute without HITL
            self._store.append_measurement(
                {
                    "authorization_id": authorization_id,
                    "measurement_id": measurement_id,
                    "state": "ENTRY_EXECUTED",
                    "hitl_violation": True,
                }
            )
            raise BootstrapMeasurementError(REASON_HITL_APPROVAL_NOT_CREATED)
        return EntrySubmission(
            accepted=True,
            measurement_id=measurement_id,
            attempt_ordinal=ordinal,
            verdict=verdict,
            proposal=proposal,
        )

    def confirm_entry(self, *, measurement_id: str, approval_id: str) -> Any:
        if self._pipeline is None:
            raise BootstrapMeasurementError("PIPELINE_REQUIRED_FOR_SUBMISSION")
        measurement = self._find_measurement(measurement_id)
        order = self._pipeline.confirm_and_execute(approval_id)
        state = "POSITION_OPEN" if bool(getattr(order, "success", False)) else "FAIL"
        self._store.append_measurement(
            {
                "authorization_id": measurement["authorization_id"],
                "measurement_id": measurement_id,
                "state": state,
                "approval_id": approval_id,
                "order_id": getattr(order, "order_id", None),
            }
        )
        return order

    # -- normal exit ----------------------------------------------------------

    def submit_normal_exit(
        self,
        *,
        measurement_id: str,
        intent: Any,
        exit_reason: str,
    ) -> ExitSubmission:
        """CLOSE intent -> PendingApproval. Never executes without HITL."""
        if self._pipeline is None:
            raise BootstrapMeasurementError("PIPELINE_REQUIRED_FOR_SUBMISSION")
        measurement = self._find_measurement(measurement_id)
        if str(measurement.get("state") or "") in (
            "COMPLETE",
            "EXCLUDE",
            "INVALID",
            "FAIL",
            "BLOCK",
        ):
            return ExitSubmission(
                accepted=False,
                measurement_id=measurement_id,
                reasons=(REASON_MEASUREMENT_ALREADY_CLOSED,),
            )
        if self.effective_auto_close_reduce() is not False:
            # checked BEFORE any propose call: a CLOSE would auto-execute in propose
            return ExitSubmission(
                accepted=False,
                measurement_id=measurement_id,
                reasons=(REASON_AUTO_CLOSE_REDUCE_NOT_DISABLED,),
            )
        proposal = self._pipeline.propose(intent)
        approval = getattr(proposal, "approval", None)
        if approval is None:
            raise BootstrapMeasurementError(REASON_HITL_APPROVAL_NOT_CREATED)
        authorization_id = str(measurement["authorization_id"])
        self._store.append_exit_provenance(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "exit_authority": EXIT_AUTHORITY_NORMAL_MEASUREMENT,
                "exit_reason": str(exit_reason),
                "human_approval_id": "",
                "safety_event_reference": "",
            }
        )
        self._store.append_measurement(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "state": "EXIT_PENDING_APPROVAL",
                "exit_authority": EXIT_AUTHORITY_NORMAL_MEASUREMENT,
                "exit_reason": str(exit_reason),
            }
        )
        return ExitSubmission(
            accepted=True,
            measurement_id=measurement_id,
            approval_id=str(getattr(approval, "approval_id", "") or ""),
            proposal=proposal,
        )

    def confirm_normal_exit(
        self, *, measurement_id: str, approval_id: str, exit_reason: str
    ) -> Any:
        if self._pipeline is None:
            raise BootstrapMeasurementError("PIPELINE_REQUIRED_FOR_SUBMISSION")
        measurement = self._find_measurement(measurement_id)
        order = self._pipeline.confirm_and_execute(approval_id)
        authorization_id = str(measurement["authorization_id"])
        # append-only: the human approval identity is recorded as a new row
        self._store.append_exit_provenance(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "exit_authority": EXIT_AUTHORITY_NORMAL_MEASUREMENT,
                "exit_reason": str(exit_reason),
                "human_approval_id": str(approval_id),
                "safety_event_reference": "",
                "order_id": getattr(order, "order_id", None),
            }
        )
        self._store.append_measurement(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "state": "EXIT_EXECUTED",
                "exit_authority": EXIT_AUTHORITY_NORMAL_MEASUREMENT,
                "exit_reason": str(exit_reason),
                "approval_id": str(approval_id),
                "order_id": getattr(order, "order_id", None),
            }
        )
        return order

    # -- safety exit (record only; never intercept) ---------------------------

    def record_safety_exit(
        self,
        *,
        measurement_id: str,
        exit_reason: str,
        safety_event_reference: str,
    ) -> dict:
        """Record a Safety / Protector exit. The safety path itself is untouched."""
        measurement = self._find_measurement(measurement_id)
        authorization_id = str(measurement["authorization_id"])
        record = self._store.append_exit_provenance(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "exit_authority": EXIT_AUTHORITY_PROTECTOR_SAFETY,
                "exit_reason": str(exit_reason),
                "human_approval_id": "",
                "safety_event_reference": str(safety_event_reference),
            }
        )
        self._store.append_measurement(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "state": "EXIT_EXECUTED",
                "exit_authority": EXIT_AUTHORITY_PROTECTOR_SAFETY,
                "exit_reason": str(exit_reason),
            }
        )
        return record

    # -- sample evaluation ----------------------------------------------------

    def record_sample_evaluation(
        self,
        *,
        measurement_id: str,
        state: str,
        exit_authority: str,
        reasons: tuple[str, ...] = (),
        sample_id: str = "",
    ) -> dict:
        measurement = self._find_measurement(measurement_id)
        authorization_id = str(measurement["authorization_id"])
        record = self._store.append_sample_evaluation(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "state": state,
                "exit_authority": exit_authority,
                "sample_id": sample_id,
                "reasons": list(reasons),
            }
        )
        self._store.append_measurement(
            {
                "authorization_id": authorization_id,
                "measurement_id": measurement_id,
                "state": state,
            }
        )
        return record

    # -- internals ------------------------------------------------------------

    def _find_measurement(self, measurement_id: str) -> dict:
        for row in reversed(self._store.measurements()):
            if str(row.get("measurement_id") or "") == measurement_id:
                return row
        raise BootstrapMeasurementError(f"{REASON_MEASUREMENT_NOT_FOUND}:{measurement_id}")


def authorization_summary(
    store: BootstrapMeasurementStore, authorization_id: str
) -> dict[str, Any]:
    """Read-only audit projection (no writes)."""
    authorization = store.find_authorization(authorization_id)
    status = authorization.status() if authorization is not None else None
    return {
        "authorization_id": authorization_id,
        "authorization_present": authorization is not None,
        "authorization_status": status,
        "attempt_count": store.attempt_count(authorization_id),
        "valid_complete_sample_count": store.valid_complete_sample_count(authorization_id),
        "excluded_sample_count": store.excluded_sample_count(authorization_id),
        "open_measurement": store.open_measurement(authorization_id),
        "stop_status": evaluate_stop_status(
            store=store, authorization_id=authorization_id
        ).to_payload()
        if authorization is not None
        else None,
    }

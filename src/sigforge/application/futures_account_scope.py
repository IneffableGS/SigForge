"""Frozen-Zone-independent account-scope resolver for Futures measurement.

An account scope is only ever **PROVEN** by a canonical binding a Human Gate
approved (the account-scope decision is still open). This module can OBSERVE
venue facts and carry such a binding through, but it can never create or
approve one: ``CANONICAL_ACCOUNT_SCOPE_APPROVED`` is a governance constant the
resolver cannot flip, and a binding that does not match the observed credential
fingerprint stays UNPROVEN.

FAIL-CLOSED RULES
-----------------
* an unobserved value stays ``None`` (UNKNOWN) and is never coerced to ``0``: a
  wallet of ``0`` and an unknown wallet are different facts;
* ``AccountSnapshot`` cannot express an unknown balance or an unknown trading
  permission, so a snapshot with such a value raises instead of publishing a
  fabricated ``False`` / ``0``;
* nothing here writes a store, artifact or authorization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from sigforge.application.lifecycle_consumption import (
    ACCOUNT_SCOPE_PROVEN,
    ACCOUNT_SCOPE_UNPROVEN,
    REASON_ACCOUNT_SCOPE_UNPROVEN,
    AccountScope,
)
from sigforge.contracts.canonical_serialization import fingerprint, is_hex64
from sigforge.contracts.futures_measurement import (
    AccountSnapshot,
    ProvenanceClass,
    ProvenanceFact,
)

FUTURES_ACCOUNT_SCOPE_VERSION = "futures-account-scope-v1"

#: Opened by the account-scope Human Gate (2026-09-23, operator-approved
#: binding in account_scope_binding.json over the observed facts snapshot).
#: While it is False no binding can make an account scope PROVEN.
CANONICAL_ACCOUNT_SCOPE_APPROVED = True

REASON_ACCOUNT_SCOPE_NOT_CANONICAL = "ACCOUNT_SCOPE_NOT_CANONICAL"
REASON_CANONICAL_ACCOUNT_SCOPE_NOT_APPROVED = "CANONICAL_ACCOUNT_SCOPE_NOT_APPROVED"
REASON_ACCOUNT_SCOPE_BINDING_MISMATCH = "ACCOUNT_SCOPE_BINDING_MISMATCH"
REASON_ACCOUNT_SNAPSHOT_INCOMPLETE = "ACCOUNT_SNAPSHOT_INCOMPLETE"
REASON_ACCOUNT_FACTS_MALFORMED = "ACCOUNT_FACTS_MALFORMED"

SOURCE_VENUE_SNAPSHOT = "binance_usdm_account_snapshot"


class FuturesAccountScopeError(RuntimeError):
    """Fail-closed account-scope error (never a fabricated value)."""


def _decimal_or_none(value: Any, *, field_name: str) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise FuturesAccountScopeError(f"{REASON_ACCOUNT_FACTS_MALFORMED}:{field_name}")
    if isinstance(value, float):
        raise FuturesAccountScopeError(f"{REASON_ACCOUNT_FACTS_MALFORMED}:{field_name}")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise FuturesAccountScopeError(
            f"{REASON_ACCOUNT_FACTS_MALFORMED}:{field_name}"
        ) from exc
    if not result.is_finite():
        raise FuturesAccountScopeError(f"{REASON_ACCOUNT_FACTS_MALFORMED}:{field_name}")
    return result


def _bool_or_none(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return None


def _text_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


@dataclass(frozen=True)
class FuturesAccountFacts:
    """Read-only venue facts for one account snapshot (UNKNOWN stays None)."""

    environment: str = "UNKNOWN"
    credential_fingerprint: str = ""
    futures_permission: bool | None = None
    can_trade: bool | None = None
    position_mode: str | None = None
    margin_mode: str | None = None
    leverage: int | None = None
    wallet_usdt: Decimal | None = None
    available_margin_usdt: Decimal | None = None
    observed_at_utc: str = ""
    source: str = SOURCE_VENUE_SNAPSHOT

    @classmethod
    def from_mapping(cls, row: Mapping[str, Any]) -> "FuturesAccountFacts":
        """Build facts from an injected read-only venue snapshot (no guessing)."""
        if not isinstance(row, Mapping):
            raise FuturesAccountScopeError(REASON_ACCOUNT_FACTS_MALFORMED)
        leverage = row.get("leverage")
        if leverage in (None, ""):
            leverage_value: int | None = None
        else:
            try:
                leverage_value = int(leverage)
            except (TypeError, ValueError) as exc:
                raise FuturesAccountScopeError(
                    f"{REASON_ACCOUNT_FACTS_MALFORMED}:leverage"
                ) from exc
            if leverage_value < 1:
                raise FuturesAccountScopeError(
                    f"{REASON_ACCOUNT_FACTS_MALFORMED}:leverage"
                )
        return cls(
            environment=str(row.get("environment") or "UNKNOWN"),
            credential_fingerprint=str(row.get("credential_fingerprint") or ""),
            futures_permission=_bool_or_none(row.get("futures_permission")),
            can_trade=_bool_or_none(row.get("can_trade")),
            position_mode=_text_or_none(row.get("position_mode")),
            margin_mode=_text_or_none(row.get("margin_mode")),
            leverage=leverage_value,
            wallet_usdt=_decimal_or_none(row.get("wallet_usdt"), field_name="wallet_usdt"),
            available_margin_usdt=_decimal_or_none(
                row.get("available_margin_usdt"), field_name="available_margin_usdt"
            ),
            observed_at_utc=str(row.get("observed_at_utc") or ""),
            source=str(row.get("source") or SOURCE_VENUE_SNAPSHOT),
        )

    def to_payload(self) -> dict[str, Any]:
        """Audit-safe facts (no secret; an unknown value is explicit ``None``)."""
        return {
            "version": FUTURES_ACCOUNT_SCOPE_VERSION,
            "environment": self.environment,
            "credential_fingerprint": self.credential_fingerprint,
            "futures_permission": self.futures_permission,
            "can_trade": self.can_trade,
            "position_mode": self.position_mode,
            "margin_mode": self.margin_mode,
            "leverage": self.leverage,
            "wallet_usdt": None if self.wallet_usdt is None else str(self.wallet_usdt),
            "available_margin_usdt": (
                None
                if self.available_margin_usdt is None
                else str(self.available_margin_usdt)
            ),
            "observed_at_utc": self.observed_at_utc,
            "source": self.source,
        }

    @property
    def fingerprint(self) -> str:
        payload = self.to_payload()
        payload.pop("version")
        return fingerprint(payload)


@dataclass(frozen=True)
class CanonicalAccountScopeBinding:
    """The approved account-scope binding (produced by a Human Gate, never here)."""

    account_scope_ref: str
    credential_fingerprint: str
    approved_by: str
    approved_at_utc: str
    binding_fingerprint: str

    def __post_init__(self) -> None:
        if not self.account_scope_ref.strip():
            raise FuturesAccountScopeError("CANONICAL_ACCOUNT_SCOPE_REF_MISSING")
        if not self.credential_fingerprint.strip():
            raise FuturesAccountScopeError("CANONICAL_ACCOUNT_SCOPE_SCOPE_MISSING")
        if not self.approved_by.strip():
            raise FuturesAccountScopeError("CANONICAL_ACCOUNT_SCOPE_APPROVER_MISSING")
        if not self.approved_at_utc.strip():
            raise FuturesAccountScopeError("CANONICAL_ACCOUNT_SCOPE_APPROVED_AT_MISSING")
        if not is_hex64(self.binding_fingerprint):
            raise FuturesAccountScopeError("CANONICAL_ACCOUNT_SCOPE_FINGERPRINT_INVALID")

    def matches(self, facts: FuturesAccountFacts) -> bool:
        """Only the credential identity can bind an observed account to a scope."""
        observed = facts.credential_fingerprint.strip().lower()
        declared = self.credential_fingerprint.strip().lower()
        return bool(observed) and observed == declared

    def to_payload(self) -> dict[str, Any]:
        return {
            "account_scope_ref": self.account_scope_ref,
            "credential_fingerprint": self.credential_fingerprint,
            "approved_by": self.approved_by,
            "approved_at_utc": self.approved_at_utc,
            "binding_fingerprint": self.binding_fingerprint,
        }


@dataclass(frozen=True)
class AccountScopeEvidence:
    """Auditable account-scope evidence: observed facts + optional canonical binding."""

    facts: FuturesAccountFacts = field(default_factory=FuturesAccountFacts)
    canonical: CanonicalAccountScopeBinding | None = None
    version: str = FUTURES_ACCOUNT_SCOPE_VERSION

    @property
    def reasons(self) -> tuple[str, ...]:
        """Why this scope is (not) proven; an unproven scope is always explained."""
        reasons: list[str] = []
        if self.canonical is None:
            reasons.append(REASON_ACCOUNT_SCOPE_NOT_CANONICAL)
        else:
            if not CANONICAL_ACCOUNT_SCOPE_APPROVED:
                reasons.append(REASON_CANONICAL_ACCOUNT_SCOPE_NOT_APPROVED)
            if not self.canonical.matches(self.facts):
                reasons.append(REASON_ACCOUNT_SCOPE_BINDING_MISMATCH)
        if reasons:
            reasons.append(REASON_ACCOUNT_SCOPE_UNPROVEN)
        return tuple(dict.fromkeys(reasons))

    @property
    def proven(self) -> bool:
        return not self.reasons

    @property
    def account_scope_ref(self) -> str:
        if self.canonical is not None:
            return self.canonical.account_scope_ref
        return self.facts.credential_fingerprint

    def to_account_scope(self) -> AccountScope:
        """The HG12-D consumer view (PROVEN only when every rule held)."""
        if self.proven:
            return AccountScope(
                status=ACCOUNT_SCOPE_PROVEN,
                authority=self.canonical.account_scope_ref if self.canonical else "",
                reasons=(),
            )
        return AccountScope(
            status=ACCOUNT_SCOPE_UNPROVEN,
            authority="",
            reasons=self.reasons or (REASON_ACCOUNT_SCOPE_UNPROVEN,),
        )

    def to_snapshot(self) -> AccountSnapshot:
        """The futures_measurement contract view (raises on an unknown value)."""
        unknown = [
            name
            for name, value in (
                ("wallet_usdt", self.facts.wallet_usdt),
                ("available_margin_usdt", self.facts.available_margin_usdt),
                ("can_trade", self.facts.can_trade),
                ("futures_permission", self.facts.futures_permission),
            )
            if value is None
        ]
        if unknown:
            raise FuturesAccountScopeError(
                f"{REASON_ACCOUNT_SNAPSHOT_INCOMPLETE}:{','.join(unknown)}"
            )
        scope_fact = (
            ProvenanceFact(
                value=self.canonical.account_scope_ref,
                classification=ProvenanceClass.OBSERVED,
                source="canonical_account_scope_binding",
            )
            if self.proven and self.canonical is not None
            else ProvenanceFact.unknown(source="account_scope_declaration")
        )
        return AccountSnapshot(
            environment=self.facts.environment,
            account_scope=scope_fact,
            credential_fingerprint=self.facts.credential_fingerprint,
            futures_permission=bool(self.facts.futures_permission),
            can_trade=bool(self.facts.can_trade),
            wallet_usdt=self.facts.wallet_usdt,
            available_margin_usdt=self.facts.available_margin_usdt,
            position_mode=(
                ProvenanceFact(
                    value=self.facts.position_mode,
                    classification=ProvenanceClass.OBSERVED,
                    source=self.facts.source,
                )
                if self.facts.position_mode
                else ProvenanceFact.unknown(source=self.facts.source)
            ),
            margin_mode=(
                ProvenanceFact(
                    value=self.facts.margin_mode,
                    classification=ProvenanceClass.OBSERVED,
                    source=self.facts.source,
                )
                if self.facts.margin_mode
                else ProvenanceFact.unknown(source=self.facts.source)
            ),
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "status": ACCOUNT_SCOPE_PROVEN if self.proven else ACCOUNT_SCOPE_UNPROVEN,
            "facts": self.facts.to_payload(),
            "facts_fingerprint": self.facts.fingerprint,
            "canonical_binding": (
                None if self.canonical is None else self.canonical.to_payload()
            ),
            "canonical_approved_constant": CANONICAL_ACCOUNT_SCOPE_APPROVED,
            "reasons": list(self.reasons),
        }


def account_scope_evidence(
    *,
    facts: FuturesAccountFacts | Mapping[str, Any] | None = None,
    canonical: CanonicalAccountScopeBinding | None = None,
) -> AccountScopeEvidence:
    """Resolve auditable account-scope evidence from observed facts."""
    resolved = (
        facts
        if isinstance(facts, FuturesAccountFacts)
        else FuturesAccountFacts.from_mapping(facts or {})
    )
    return AccountScopeEvidence(facts=resolved, canonical=canonical)


def canonical_binding_from_record(
    record: Mapping[str, Any] | None,
) -> CanonicalAccountScopeBinding | None:
    """Load a Human-Gate binding artifact (None when absent/malformed)."""
    if not isinstance(record, Mapping):
        return None
    try:
        binding = CanonicalAccountScopeBinding(
            account_scope_ref=str(record["account_scope_ref"]),
            credential_fingerprint=str(record["credential_fingerprint"]),
            approved_by=str(record["approved_by"]),
            approved_at_utc=str(record["approved_at_utc"]),
            binding_fingerprint=str(record["binding_fingerprint"]),
        )
    except (KeyError, TypeError, FuturesAccountScopeError):
        return None
    inputs = record.get("binding_inputs")
    if isinstance(inputs, Mapping) and fingerprint(inputs) != binding.binding_fingerprint:
        return None
    return binding


def futures_account_scope(
    *,
    facts: FuturesAccountFacts | Mapping[str, Any] | None = None,
    canonical: CanonicalAccountScopeBinding | None = None,
) -> AccountScope:
    """The consumer-facing declaration (UNPROVEN unless a Gate approved one)."""
    return account_scope_evidence(facts=facts, canonical=canonical).to_account_scope()

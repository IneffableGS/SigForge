"""Offline builder for an independent Futures research-unit identity.

The Futures measurement line needs its own research unit: the Spot
``BM-EDGE-ROUNDTRIP-1`` lock, dataset fingerprint and authorization stay
immutable and must never be reused, reopened or aliased. This module prepares
the identity *draft* (canonical scope + the approved economic-edge payload) so
the Human Gate that owns the unit can materialize it, and it refuses to produce
a final identity until that Gate is recorded.

BOUNDARIES
----------
* no file is written anywhere, and nothing under
  ``docs/research/BM-EDGE-ROUNDTRIP-1`` is read, copied or rewritten;
* reusing a locked research line (Spot BM-EDGE, RG-05) is refused;
* the market/venue/instrument scope is USDⓈ-M Futures, validated by the
  existing ``FuturesScope`` contract rather than a second symbol rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from sigforge.contracts.bootstrap_measurement_dataset import (
    economic_edge_identity_payload,
)
from sigforge.contracts.canonical_serialization import fingerprint
from sigforge.contracts.futures_measurement import (
    DEFAULT_RESEARCH_UNIVERSE,
    GOVERNED_MIN_NOTIONAL,
    FuturesScope,
)

FUTURES_IDENTITY_VERSION = "futures-research-identity-draft-v1"

#: Opened by Gate 1 — Futures Measurement Identity & Scope (2026-09-23): the
#: approved unit is ``BM-EDGE-FUTURES-ROUNDTRIP-1`` (see
#: ``docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/``). Any new/changed unit still
#: requires its own Human Gate before this builder may materialize it.
FINAL_IDENTITY_APPROVED = True

REASON_IDENTITY_NOT_APPROVED = "FUTURES_RESEARCH_IDENTITY_NOT_APPROVED"
REASON_GATE_APPROVAL_INCOMPLETE = "FUTURES_IDENTITY_GATE_APPROVAL_INCOMPLETE"
REASON_FORBIDDEN_IDENTITY_REUSE = "FORBIDDEN_RESEARCH_UNIT_REUSE"
REASON_NOTIONAL_BELOW_VENUE_FLOOR = "IDENTITY_NOTIONAL_BELOW_VENUE_FLOOR"
REASON_IDENTITY_FIELD_MISSING = "IDENTITY_FIELD_MISSING"

#: Research lines that are LOCKED/CLOSED (or belong to the Spot market) and can
#: never be reused, migrated or aliased by the Futures measurement line.
FORBIDDEN_RESEARCH_UNIT_REFS: tuple[str, ...] = (
    "BM-EDGE-ROUNDTRIP-1",
    "RG-05-SEQDIR-SOL-BTC-ETH",
)


class FuturesResearchIdentityError(RuntimeError):
    """Fail-closed identity builder error."""


@dataclass(frozen=True)
class FuturesIdentityDraft:
    """A prepared (not materialized) Futures research-unit identity."""

    research_unit_ref: str
    hypothesis_family_id: str
    factor_family_ids: tuple[str, ...]
    strategy_logic_fingerprint: str
    research_timeframe: str
    strategy_timeframe: str
    scope: FuturesScope
    notional_policy: Mapping[str, Decimal]
    measurement_procedure_identity: str
    dataset_declaration: Mapping[str, Any] = field(default_factory=dict)
    version: str = FUTURES_IDENTITY_VERSION

    @property
    def identity_payload(self) -> dict[str, Any]:
        """The RUAC 5.5 payload + the approved Economic Edge extension."""
        return economic_edge_identity_payload(
            hypothesis_family_id=self.hypothesis_family_id,
            factor_family_ids=self.factor_family_ids,
            strategy_logic_fingerprint=self.strategy_logic_fingerprint,
            research_timeframe=self.research_timeframe,
            strategy_timeframe=self.strategy_timeframe,
        )

    @property
    def identity_sha256(self) -> str:
        return fingerprint(self.identity_payload)

    @property
    def scope_fingerprint(self) -> str:
        return fingerprint(
            {
                "venue": self.scope.venue,
                "market_type": self.scope.market_type,
                "settlement_asset": self.scope.settlement_asset,
                "symbols": list(self.scope.symbols),
                "leverage": self.scope.leverage,
                "margin_mode": self.scope.margin_mode,
                "position_mode": self.scope.position_mode,
                "notional_policy": {
                    symbol: str(self.notional_policy[symbol])
                    for symbol in self.scope.symbols
                },
                "measurement_procedure_identity": self.measurement_procedure_identity,
            }
        )

    @property
    def materialized(self) -> bool:
        """A draft is never an identity: only the Gate can materialize one."""
        return False

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "research_unit_ref": self.research_unit_ref,
            "materialized": self.materialized,
            "market_type": self.scope.market_type,
            "venue": self.scope.venue,
            "settlement_asset": self.scope.settlement_asset,
            "symbols": list(self.scope.symbols),
            "leverage": self.scope.leverage,
            "margin_mode": self.scope.margin_mode,
            "position_mode": self.scope.position_mode,
            "notional_policy": {
                symbol: str(self.notional_policy[symbol])
                for symbol in self.scope.symbols
            },
            "measurement_procedure_identity": self.measurement_procedure_identity,
            "identity_payload": self.identity_payload,
            "identity_sha256": self.identity_sha256,
            "scope_fingerprint": self.scope_fingerprint,
            "dataset_declaration": dict(self.dataset_declaration),
            "final_identity_approved": FINAL_IDENTITY_APPROVED,
            "approval_requirements": list(approval_requirements()),
        }


def approval_requirements() -> tuple[str, ...]:
    """What the research-unit Human Gate must decide before materialization."""
    return (
        "approve an independent USDT-M Futures research unit id (never BM-EDGE-ROUNDTRIP-1)",
        "fix the canonical scope: venue / market / instrument / settlement / symbols",
        "fix the per-symbol notional policy (BTC >= 50, ETH >= 20 USDT)",
        "declare leverage / margin mode / position mode as protocol metadata",
        "freeze the measurement procedure + inclusion/exclusion contract identities",
        "fix window / attempt cap / valid-sample target for the new unit",
    )


def draft_futures_identity(
    *,
    research_unit_ref: str,
    hypothesis_family_id: str,
    factor_family_ids: Sequence[str],
    strategy_logic_fingerprint: str,
    research_timeframe: str,
    strategy_timeframe: str,
    measurement_procedure_identity: str,
    notional_policy: Mapping[str, Any],
    symbols: Sequence[str] = DEFAULT_RESEARCH_UNIVERSE,
    leverage: int = 20,
    margin_mode: str = "CROSS",
    position_mode: str = "HEDGE",
    dataset_declaration: Mapping[str, Any] | None = None,
) -> FuturesIdentityDraft:
    """Prepare a Futures identity draft (never a materialized identity)."""
    ref = str(research_unit_ref or "").strip()
    if not ref:
        raise FuturesResearchIdentityError(REASON_IDENTITY_FIELD_MISSING)
    for forbidden in FORBIDDEN_RESEARCH_UNIT_REFS:
        if ref.upper() == forbidden.upper():
            raise FuturesResearchIdentityError(
                f"{REASON_FORBIDDEN_IDENTITY_REUSE}:{forbidden}"
            )
    for name, value in (
        ("hypothesis_family_id", hypothesis_family_id),
        ("strategy_logic_fingerprint", strategy_logic_fingerprint),
        ("research_timeframe", research_timeframe),
        ("strategy_timeframe", strategy_timeframe),
        ("measurement_procedure_identity", measurement_procedure_identity),
    ):
        if not str(value or "").strip():
            raise FuturesResearchIdentityError(
                f"{REASON_IDENTITY_FIELD_MISSING}:{name}"
            )
    factors = [str(item) for item in factor_family_ids]
    # An empty factor family is valid for this line: the locked Economic Edge
    # precedent carries no factor family by design (measurement-only unit,
    # never a pseudo-factor placeholder).
    if len(set(factors)) != len(factors):
        raise FuturesResearchIdentityError("IDENTITY_FACTOR_IDS_DUPLICATED")
    # Canonical arrays are order-independent (RUAC S5), so the draft sorts them.
    factors = sorted(factors)
    scope = FuturesScope(
        symbols=tuple(symbols),
        leverage=leverage,
        margin_mode=margin_mode,
        position_mode=position_mode,
    )
    resolved: dict[str, Decimal] = {}
    for symbol in scope.symbols:
        raw = notional_policy.get(symbol, notional_policy.get(symbol.lower()))
        if raw in (None, ""):
            raise FuturesResearchIdentityError(
                f"{REASON_IDENTITY_FIELD_MISSING}:notional_policy:{symbol}"
            )
        floor = GOVERNED_MIN_NOTIONAL[symbol]
        value = _decimal(raw)
        if value < floor:
            raise FuturesResearchIdentityError(
                f"{REASON_NOTIONAL_BELOW_VENUE_FLOOR}:{symbol}:{value}<{floor}"
            )
        resolved[symbol] = value
    return FuturesIdentityDraft(
        research_unit_ref=ref,
        hypothesis_family_id=str(hypothesis_family_id),
        factor_family_ids=tuple(factors),
        strategy_logic_fingerprint=str(strategy_logic_fingerprint),
        research_timeframe=str(research_timeframe),
        strategy_timeframe=str(strategy_timeframe),
        scope=scope,
        notional_policy=resolved,
        measurement_procedure_identity=str(measurement_procedure_identity),
        dataset_declaration=dict(dataset_declaration or {}),
    )


def materialize_futures_identity(
    draft: FuturesIdentityDraft, *, approved_by: str = "", approved_at_utc: str = ""
) -> dict[str, Any]:
    """Materialize the approved identity payload (no file is written here).

    The Gate owns the artifact: the caller persists the returned payload under
    ``docs/research/<research_unit_ref>/`` and the deterministic tests recompute
    every fingerprint from that artifact.
    """
    if not FINAL_IDENTITY_APPROVED:
        raise FuturesResearchIdentityError(REASON_IDENTITY_NOT_APPROVED)
    if not str(approved_by or "").strip() or not str(approved_at_utc or "").strip():
        raise FuturesResearchIdentityError(REASON_GATE_APPROVAL_INCOMPLETE)
    return {
        "version": "futures-research-identity-v1",
        "research_unit_ref": draft.research_unit_ref,
        "materialized": True,
        "identity_payload": draft.identity_payload,
        "identity_sha256": draft.identity_sha256,
        "scope_fingerprint": draft.scope_fingerprint,
        "measurement_procedure_identity": draft.measurement_procedure_identity,
        "notional_policy": {
            symbol: str(value) for symbol, value in draft.notional_policy.items()
        },
        "protocol_metadata": {
            "leverage": draft.scope.leverage,
            "margin_mode": draft.scope.margin_mode,
            "position_mode": draft.scope.position_mode,
        },
        "dataset_declaration": dict(draft.dataset_declaration),
        "approved_by": str(approved_by),
        "approved_at_utc": str(approved_at_utc),
        "approving_gate": "GATE-1-FUTURES-MEASUREMENT-IDENTITY-SCOPE",
    }


def _decimal(value: Any) -> Decimal:
    if isinstance(value, float):
        raise FuturesResearchIdentityError("FLOAT_NOT_ALLOWED")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise FuturesResearchIdentityError("INVALID_DECIMAL") from exc
    if not result.is_finite():
        raise FuturesResearchIdentityError("DECIMAL_MUST_BE_FINITE")
    return result

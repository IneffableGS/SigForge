"""Bootstrap Economic Edge Measurement Dataset Contract (HG-BM-07 / HG-BM-07A).

This module canonicalizes the *pre-measurement* contracts that HG-BM-07 requires
before any real measurement:

* measurement procedure identity          (T2)
* lifecycle inclusion contract            (T2)
* lifecycle exclusion contract            (T2)
* economic measurement contract           (T2)
* canonical measurement scope             (T3 scope schema)
* final measurement dataset declaration   (T4)

Design constraints (approved):

* NO new economic rule is invented here: every entry references an already
  approved contract (HG-01 / HG-04 / HG-09 / HG-11 / HG-12-B/C/D / HG-13 /
  HG-BM-04B / HG-BM-06A)
* the module only produces canonical payloads / fingerprints / bytes; writing
  the declaration file is the caller's explicit act
* ``DatasetIdentity`` / ``dataset_sha256`` / ``dataset_identity_fingerprint`` /
  HG-13 identity formulas are NOT modified: the declaration is committed by
  being one of the files whose bytes enter the existing dataset manifest
* identity-bearing content never includes fills, orders, prices, quantities,
  PnL, net bps, sample/attempt counts, safety exits, runtime metadata or any
  future ResearchRun / EconomicSample / DIRECTIONAL_TRADE_EDGE identity
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    canonical_timestamp,
    is_hex64,
)

DECLARATION_FINGERPRINT_TARGET = "bootstrap_measurement_dataset_declaration_v1"
DATASET_CONTRACT_FINGERPRINT_TARGET = "bootstrap_measurement_dataset_contract_v1"
IDENTITY_PAYLOAD_VERSION = "ru-identity-v1+economic-edge"
SCOPE_FINGERPRINT_TARGET = "bootstrap_measurement_scope_v1"
PROCEDURE_FINGERPRINT_TARGET = "bootstrap_measurement_procedure_v1"
INCLUSION_FINGERPRINT_TARGET = "bootstrap_measurement_inclusion_v1"
EXCLUSION_FINGERPRINT_TARGET = "bootstrap_measurement_exclusion_v1"
ECONOMIC_FINGERPRINT_TARGET = "bootstrap_measurement_economic_contract_v1"

#: The ONE canonical procedure version of the Bootstrap Economic Edge line.
PROCEDURE_CONTRACT_VERSION = "bm-economic-edge-roundtrip-v1"

#: Economic Edge semantics fixed by HG-BM-07 (C2-extension).
RESEARCH_LINE = "ECONOMIC_EDGE"
EVIDENCE_DOMAIN = "REAL_EXCHANGE_FILL"
EVALUATION_TARGET = "NET_ECONOMIC_RETURN"
MEASUREMENT_SEMANTICS = "ROUND_TRIP"
EVIDENCE_TYPE = "DIRECTIONAL_TRADE_EDGE"
MEASUREMENT_SOURCE = "measured"

ECONOMIC_UNIT_VERSION = "hg09-economic-unit-v1"

REASON_DECLARATION_MALFORMED = "DECLARATION_MALFORMED"
REASON_FORBIDDEN_KEY = "DECLARATION_FORBIDDEN_KEY"
REASON_SCOPE_NON_CANONICAL = "SCOPE_NON_CANONICAL"
REASON_FINGERPRINT_MISMATCH = "DECLARATION_FINGERPRINT_MISMATCH"
REASON_BINDING_MISSING = "DECLARATION_BINDING_MISSING"

#: Key components that would make the declaration carry RESULTS instead of a
#: pre-measurement contract. Matching is per underscore-separated component so
#: legitimate reference keys (e.g. ``fill_inclusion_source``) are not rejected.
_FORBIDDEN_KEY_COMPONENTS = frozenset(
    {
        "fills",
        "fill_id",
        "fill_ids",
        "order_id",
        "order_ids",
        "orders",
        "price",
        "prices",
        "qty",
        "quantity",
        "pnl",
        "net_bps",
        "net_pnl",
        "gross_pnl",
        "sample_count",
        "attempt_count",
        "execution_result",
        "research_run_id",
        "economic_sample_id",
        "hostname",
        "pid",
        "random_seed",
        "wall_clock",
        "filled_at",
        "executed_at",
    }
)

#: Whole-key names that denote recorded facts rather than a contract.
_FORBIDDEN_EXACT_KEYS = frozenset({"fill", "order", "safety_exit", "execution_result"})


class BootstrapMeasurementDatasetError(RuntimeError):
    """Fail-closed contract error (machine-readable reason)."""


def _canonical_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# T2 — canonical procedure / inclusion / exclusion / economic contracts
# --------------------------------------------------------------------------- #


def procedure_payload() -> dict[str, Any]:
    """The canonical measurement procedure (references approved contracts only)."""
    return {
        "fingerprint_target": PROCEDURE_FINGERPRINT_TARGET,
        "procedure_contract_version": PROCEDURE_CONTRACT_VERSION,
        "research_line": RESEARCH_LINE,
        "evidence_domain": EVIDENCE_DOMAIN,
        "measurement_semantics": MEASUREMENT_SEMANTICS,
        "evaluation_target": EVALUATION_TARGET,
        "evidence_type": EVIDENCE_TYPE,
        "measurement_source": MEASUREMENT_SOURCE,
        "economic_unit_version": ECONOMIC_UNIT_VERSION,
        "lifecycle_source": "execution_fills",
        "lifecycle_declaration": "lifecycle_consumption.declare_lifecycle",
        "lifecycle_consumption": "lifecycle_consumption.consume_lifecycle",
        "event_contract": "contracts/economic_execution_event.py@economic_execution_event_v1",
        "sample_contract": "contracts/economic_sample.py@economic_sample_v1",
        "fee_semantics": "HG-01/HG12-C: execution_fills.fee_usdt corroborated by fee_source",
        "slippage_semantics": "HG-11/HG12-B: arrival BBO binding with directional sign",
        "funding_semantics": "HG-11: ACCOUNTING_TRUTH attribution over [entry_ts, exit_ts)",
        "cost_missing_rule": "missing / incoherent cost component stays UNKNOWN (never zero)",
        "net_bps_formula": "(gross_pnl - fee - slippage - funding) / entry_notional * 10000",
        "safety_exit_semantics": "HG-BM-06A: EXCLUDE from valid n (never COMPLETE, never INVALID)",
        "attempt_semantics": "HG-BM-04B: consumed at entry execution submission, never refunded",
        "governance_caps": {
            "valid_sample_target": 50,
            "attempt_cap": 60,
            "maximum_open_measurement": 1,
            "automatic_loop": False,
        },
    }


def inclusion_contract_payload() -> dict[str, Any]:
    """What MAY become a valid Economic Sample (references approved checks)."""
    return {
        "fingerprint_target": INCLUSION_FINGERPRINT_TARGET,
        "required_lifecycle": "one entry leg -> one fully closing exit leg",
        "entry_fill_required": True,
        "exit_fill_required": True,
        "same_symbol": "lifecycle_consumption.REASON_LIFECYCLE_MIXED_SYMBOL",
        "same_direction": "lifecycle_consumption.REASON_LIFECYCLE_MIXED_DIRECTION",
        "quantity_match": "lifecycle_consumption.REASON_LIFECYCLE_QTY_MISMATCH",
        "chronology": "lifecycle_consumption.REASON_LIFECYCLE_CHRONOLOGY_INVALID",
        "duplicate_fill": "lifecycle_consumption.REASON_LIFECYCLE_DUPLICATE_FILL",
        "overlapping_leg": "lifecycle_consumption.REASON_LIFECYCLE_OVERLAPPING_LEG",
        "fee_required": True,
        "funding_required": True,
        "slippage_required": True,
        "account_scope_required_for_certification_track": True,
        "binding_rule": "fills must be bound to the measurement (append-only fill_binding)",
        "attempt_is_not_sample": True,
        "valid_sample_is_not_certification": True,
    }


def exclusion_contract_payload() -> dict[str, Any]:
    """What MUST be excluded (approved state taxonomy; no new taxonomy)."""
    return {
        "fingerprint_target": EXCLUSION_FINGERPRINT_TARGET,
        "exclude": {
            "incomplete_lifecycle": "sample_exclude_unclosed",
            "partial_close": "sample_exclude_partial_close",
            "safety_protector_exit": "HG-BM-06A exclusion from valid n (facts preserved)",
        },
        "fail": {
            "missing_fee": "sample_fail_missing_fee",
            "missing_funding": "sample_fail_missing_funding",
            "missing_slippage": "sample_fail_missing_slippage",
        },
        "invalid": {
            "invalid_quantity": "invalid_quantity",
            "invalid_price": "invalid_price",
            "structural_inconsistency": "invalid_notional_or_structure",
        },
        "block": {"sequence_integrity": "canonical_sequence_blocked"},
        "exclude_is_not_invalid": True,
    }


def economic_measurement_contract_payload() -> dict[str, Any]:
    """The economic measurement subset (no new arithmetic)."""
    return {
        "fingerprint_target": ECONOMIC_FINGERPRINT_TARGET,
        "economic_unit_version": ECONOMIC_UNIT_VERSION,
        "net_bps_formula": "(gross_pnl - fee - slippage - funding) / entry_notional * 10000",
        "cost_components": ["fee", "slippage", "funding"],
        "cost_missing_rule": "UNKNOWN (never zero-filled)",
        "account_scope_required_for_certification_track": True,
        "evidence_type": EVIDENCE_TYPE,
        "measurement_source": MEASUREMENT_SOURCE,
        "certification_thresholds_referenced_not_modified": {
            "net_ci_low_bps_min": 22.0,
            "min_samples": 50,
            "net_edge_bps_min_exclusive": 0,
        },
    }


def procedure_identity() -> str:
    return fingerprint(procedure_payload())


def inclusion_contract_identity() -> str:
    return fingerprint(inclusion_contract_payload())


def exclusion_contract_identity() -> str:
    return fingerprint(exclusion_contract_payload())


def economic_measurement_contract_identity() -> str:
    return fingerprint(economic_measurement_contract_payload())


# --------------------------------------------------------------------------- #
# T3 — canonical measurement scope
# --------------------------------------------------------------------------- #


def canonical_scope(
    *,
    window_start: Any,
    window_end: Any,
    symbol_allowlist: Iterable[Any],
    maximum_notional: Any,
    maximum_capital: Any,
) -> dict[str, Any]:
    """Canonical scope: UTC timestamps, sorted+deduplicated symbols, decimals."""
    start = canonical_timestamp(window_start)
    end = canonical_timestamp(window_end)
    if start >= end:
        raise BootstrapMeasurementDatasetError("SCOPE_WINDOW_INVERTED")
    symbols = sorted(
        {coerce_symbol(value) for value in symbol_allowlist}
    )
    if not symbols:
        raise BootstrapMeasurementDatasetError("SCOPE_SYMBOL_ALLOWLIST_EMPTY")
    notional = Decimal(canonical_decimal(maximum_notional, field="maximum_notional"))
    capital = Decimal(canonical_decimal(maximum_capital, field="maximum_capital"))
    if not (notional > 0 and capital > 0 and notional.is_finite() and capital.is_finite()):
        raise BootstrapMeasurementDatasetError("SCOPE_BOUND_INVALID")
    return {
        "fingerprint_target": SCOPE_FINGERPRINT_TARGET,
        "window_start": start,
        "window_end": end,
        "symbol_allowlist": symbols,
        "maximum_notional": canonical_decimal(notional, field="maximum_notional"),
        "maximum_capital": canonical_decimal(capital, field="maximum_capital"),
    }


def coerce_symbol(value: Any) -> str:
    text = str(value).strip()
    if not text or any(ch.isspace() for ch in text):
        raise BootstrapMeasurementDatasetError(f"SYMBOL_INVALID:{value!r}")
    return text


def scope_identity(scope: Mapping[str, Any]) -> str:
    return fingerprint(scope)


# --------------------------------------------------------------------------- #
# T4 — final measurement dataset declaration
# --------------------------------------------------------------------------- #


def dataset_declaration_payload(
    *,
    research_unit_ref: str,
    research_unit_lock_sha256: str,
    research_unit_identity_sha256: str,
    hypothesis_mapping_fingerprint: str,
    procedure_identity: str,
    inclusion_contract_identity: str,
    exclusion_contract_identity: str,
    economic_measurement_contract_identity: str,
    scope: Mapping[str, Any],
    universe_binding_semantics: Mapping[str, Any],
    dataset_provenance: Mapping[str, Any],
    measurement_direction: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The canonical T4 declaration payload (no future/result-bearing fields).

    ``measurement_direction`` is an OPTIONAL additive extension (Human Decision
    2026-09-25, DIRECTION OWNERSHIP = (b)): it fixes the measurement experiment's entry
    direction as a declaration-level parameter — it is NOT a strategy signal, NOT a
    StrategyDecision, and NOT a production direction.  Omitted/None keeps the historical
    payload shape byte-identical so old declarations stay readable and unchanged.
    """
    for name, value in (
        ("research_unit_lock_sha256", research_unit_lock_sha256),
        ("research_unit_identity_sha256", research_unit_identity_sha256),
        ("hypothesis_mapping_fingerprint", hypothesis_mapping_fingerprint),
        ("procedure_identity", procedure_identity),
        ("inclusion_contract_identity", inclusion_contract_identity),
        ("exclusion_contract_identity", exclusion_contract_identity),
        ("economic_measurement_contract_identity", economic_measurement_contract_identity),
    ):
        if not is_hex64(str(value)):
            raise BootstrapMeasurementDatasetError(f"{REASON_BINDING_MISSING}:{name}")
    if not scope:
        raise BootstrapMeasurementDatasetError(f"{REASON_BINDING_MISSING}:scope")
    payload = {
        "fingerprint_target": DECLARATION_FINGERPRINT_TARGET,
        "research_line": RESEARCH_LINE,
        "evidence_domain": EVIDENCE_DOMAIN,
        "evaluation_target": EVALUATION_TARGET,
        "measurement_semantics": MEASUREMENT_SEMANTICS,
        "evidence_type": EVIDENCE_TYPE,
        "research_unit_ref": canonical_identifier(
            research_unit_ref, field="research_unit_ref"
        ),
        "research_unit_lock_sha256": research_unit_lock_sha256,
        "research_unit_identity_sha256": research_unit_identity_sha256,
        "hypothesis_mapping_fingerprint": hypothesis_mapping_fingerprint,
        "procedure_identity": procedure_identity,
        "procedure_contract_version": PROCEDURE_CONTRACT_VERSION,
        "inclusion_contract_identity": inclusion_contract_identity,
        "exclusion_contract_identity": exclusion_contract_identity,
        "economic_measurement_contract_identity": economic_measurement_contract_identity,
        "economic_unit_version": ECONOMIC_UNIT_VERSION,
        "canonical_scope": dict(scope),
        "universe_binding_semantics": dict(universe_binding_semantics),
        "dataset_provenance": dict(dataset_provenance),
    }
    if measurement_direction is not None:
        direction = str((measurement_direction or {}).get("direction") or "").strip().upper()
        if direction not in ("LONG", "SHORT"):
            raise BootstrapMeasurementDatasetError(f"{REASON_BINDING_MISSING}:measurement_direction")
        created_by = str(
            (measurement_direction or {}).get("created_by") or ""
        ).strip()
        created_at = str(
            (measurement_direction or {}).get("created_at_utc") or ""
        ).strip()
        if not created_by or not created_at:
            raise BootstrapMeasurementDatasetError(
                f"{REASON_BINDING_MISSING}:measurement_direction_provenance"
            )
        payload["measurement_direction"] = {
            "direction": direction,
            "created_by": created_by,
            "created_at_utc": canonical_timestamp(
                created_at, field="measurement_direction.created_at_utc"
            ),
            "ownership": "declaration-level measurement parameter",
        }
    _assert_no_forbidden_keys(payload)
    return payload


def dataset_declaration_fingerprint(payload: Mapping[str, Any]) -> str:
    return fingerprint(payload)


def dataset_declaration_bytes(payload: Mapping[str, Any]) -> bytes:
    """Canonical bytes written as the identity-bearing declaration file."""
    _assert_no_forbidden_keys(payload)
    return (_canonical_json(payload) + "\n").encode("utf-8")


def verify_dataset_declaration(payload: Mapping[str, Any]) -> tuple[bool, tuple[str, ...]]:
    """Fail-closed structural verification (no schema change, no writes)."""
    if not isinstance(payload, Mapping):
        return False, (REASON_DECLARATION_MALFORMED,)
    required = (
        "research_unit_ref",
        "research_unit_lock_sha256",
        "research_unit_identity_sha256",
        "hypothesis_mapping_fingerprint",
        "procedure_identity",
        "inclusion_contract_identity",
        "exclusion_contract_identity",
        "economic_measurement_contract_identity",
        "canonical_scope",
        "universe_binding_semantics",
        "dataset_provenance",
    )
    reasons: list[str] = []
    for key in required:
        if key not in payload:
            reasons.append(f"{REASON_BINDING_MISSING}:{key}")
    if reasons:
        return False, tuple(reasons)
    if payload.get("procedure_identity") != procedure_identity():
        reasons.append("PROCEDURE_IDENTITY_MISMATCH")
    if payload.get("inclusion_contract_identity") != inclusion_contract_identity():
        reasons.append("INCLUSION_CONTRACT_IDENTITY_MISMATCH")
    if payload.get("exclusion_contract_identity") != exclusion_contract_identity():
        reasons.append("EXCLUSION_CONTRACT_IDENTITY_MISMATCH")
    if payload.get("economic_measurement_contract_identity") != (
        economic_measurement_contract_identity()
    ):
        reasons.append("ECONOMIC_CONTRACT_IDENTITY_MISMATCH")
    scope = payload.get("canonical_scope")
    if not isinstance(scope, Mapping):
        reasons.append(f"{REASON_BINDING_MISSING}:canonical_scope")
    else:
        rebuilt = canonical_scope(
            window_start=scope.get("window_start"),
            window_end=scope.get("window_end"),
            symbol_allowlist=scope.get("symbol_allowlist") or (),
            maximum_notional=scope.get("maximum_notional"),
            maximum_capital=scope.get("maximum_capital"),
        )
        if rebuilt != dict(scope):
            reasons.append(REASON_SCOPE_NON_CANONICAL)
    try:
        _assert_no_forbidden_keys(payload)
    except BootstrapMeasurementDatasetError as exc:
        reasons.append(str(exc))
    if payload.get("evidence_type") != EVIDENCE_TYPE:
        reasons.append("EVIDENCE_TYPE_MISMATCH")
    return (not reasons), tuple(reasons)


def _assert_no_forbidden_keys(payload: Mapping[str, Any], path: str = "") -> None:
    for key, value in payload.items():
        lowered = str(key).lower()
        components = set(lowered.split("_"))
        if lowered in _FORBIDDEN_EXACT_KEYS or components & _FORBIDDEN_KEY_COMPONENTS:
            raise BootstrapMeasurementDatasetError(f"{REASON_FORBIDDEN_KEY}:{path}{key}")
        if isinstance(value, Mapping):
            _assert_no_forbidden_keys(value, f"{path}{key}.")


DEFAULT_UNIVERSE_BINDING_SEMANTICS: dict[str, Any] = {
    "symbol_scope_source": "T3_MEASUREMENT_AUTHORIZATION",
    "symbol_scope_rule": "authorized symbol_allowlist must be a subset of the unit market class",
    "universe_unit_of_measure": "authorization scope values (canonicalized)",
    "fill_inclusion_source": "append-only measurement fill_binding",
}


def dataset_declaration_contract_payload() -> dict[str, Any]:
    """The frozen declaration *contract* identity (RUAC 'declaration identity').

    This is deliberately NOT the per-measurement byte identity: RUAC defines
    ``LOCK.dataset_fingerprint`` as a window/declaration identity (metadata
    only), while the byte-level ``dataset_sha256`` is produced later at T4 by
    ``dataset_manifest.build_dataset_identity``.
    """
    return {
        "fingerprint_target": DATASET_CONTRACT_FINGERPRINT_TARGET,
        "procedure_identity": procedure_identity(),
        "procedure_contract_version": PROCEDURE_CONTRACT_VERSION,
        "inclusion_contract_identity": inclusion_contract_identity(),
        "exclusion_contract_identity": exclusion_contract_identity(),
        "economic_measurement_contract_identity": economic_measurement_contract_identity(),
        "declaration_fingerprint_target": DECLARATION_FINGERPRINT_TARGET,
        "scope_fingerprint_target": SCOPE_FINGERPRINT_TARGET,
        "universe_binding_semantics": dict(DEFAULT_UNIVERSE_BINDING_SEMANTICS),
    }


def dataset_declaration_contract_fingerprint() -> str:
    return fingerprint(dataset_declaration_contract_payload())


def economic_edge_identity_payload(
    *,
    hypothesis_family_id: str,
    factor_family_ids: Sequence[str],
    strategy_logic_fingerprint: str,
    research_timeframe: str,
    strategy_timeframe: str,
) -> dict[str, Any]:
    """RUAC section 5.5 base payload + the approved Economic Edge extension.

    The five base fields keep the RUAC names so the derivation stays auditable;
    the five extension fields carry the HG-BM-07 C2-extension semantics.
    """
    return {
        "identity_payload_version": IDENTITY_PAYLOAD_VERSION,
        "hypothesis_family_id": hypothesis_family_id,
        "factor_family_ids": list(factor_family_ids),
        "strategy_logic_fingerprint": strategy_logic_fingerprint,
        "research_timeframe": research_timeframe,
        "strategy_timeframe": strategy_timeframe,
        "research_line": RESEARCH_LINE,
        "evidence_domain": EVIDENCE_DOMAIN,
        "measurement_semantics": MEASUREMENT_SEMANTICS,
        "evaluation_target": EVALUATION_TARGET,
        "evidence_type": EVIDENCE_TYPE,
    }


def declared_dataset_files(declaration_path: str) -> Sequence[str]:
    """The identity-bearing files of the measurement dataset (declaration only)."""
    if not declaration_path or not str(declaration_path).strip():
        raise BootstrapMeasurementDatasetError("DECLARATION_PATH_MISSING")
    return (str(declaration_path),)

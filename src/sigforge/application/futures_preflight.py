"""Read-only Futures measurement preflight (post-Gate-1 readiness).

One call assembles every Phase 2 readiness line from verifiable sources:
the Gate 1 artifacts, the account-scope resolver, the provenance builders, the
BBO deployment package and the safety constants. There is no write path, no
order path and no gate flip here: an unknown stays UNKNOWN, and PROVEN/READY is
never assumed.

ACCOUNT FACTS
-------------
``collect_account_facts`` performs signed READ-ONLY venue queries through the
existing HG12-A transport (subclass endpoint allowlist: account, position mode,
position risk). Any unreadable field stays UNKNOWN — never a fabricated value.
``CANONICAL_ACCOUNT_SCOPE_APPROVED`` stays owned by its Human Gate.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from sigforge.application.bbo_truth import DEFAULT_BBO_DB
from sigforge.application.binance_funding_income import (
    BinanceIncomeError,
    ERROR_MALFORMED,
    BinanceReadOnlyIncomeClient,
)
from sigforge.application.futures_account_scope import (
    CANONICAL_ACCOUNT_SCOPE_APPROVED,
    CanonicalAccountScopeBinding,
    FuturesAccountFacts,
    account_scope_evidence,
)
from sigforge.application.futures_bbo_deployment import (
    BBO_CAPTURE_AUTHORIZED,
    BBO_POLICY,
    store_health,
)
from sigforge.application.futures_measurement_lifecycle import (
    DECLARED_PROTOCOL_METADATA,
    FuturesMeasurementAuthorization,
    FuturesMeasurementLifecycleError,
    REASON_PROTOCOL_MISMATCH,
    REASON_PROTOCOL_UNOBSERVED,
)
from sigforge.application.futures_provenance import (
    futures_fee_provenance,
    futures_funding_provenance,
    futures_hedge_flat_verification,
    provenance_bundle,
)
from sigforge.contracts.canonical_serialization import fingerprint, is_hex64
from sigforge.contracts.futures_measurement import (
    DEFAULT_RESEARCH_UNIVERSE,
    SUPPORTED_FUTURES_SYMBOLS,
)

PREFLIGHT_VERSION = "futures-preflight-v1"

UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")

STATUS_OBSERVED = "OBSERVED"
STATUS_UNKNOWN = "UNKNOWN"
STATUS_MISMATCH = "MISMATCH"
STATUS_READY = "READY"
STATUS_BLOCKED = "BLOCKED"
STATUS_INSUFFICIENT = "INSUFFICIENT"

REASON_IDENTITY_ARTIFACT_INVALID = "IDENTITY_ARTIFACT_INVALID"
REASON_AUTHORIZATION_ARTIFACT_INVALID = "AUTHORIZATION_ARTIFACT_INVALID"

ACCOUNT_REQUIREMENTS = (
    "environment",
    "futures_permission",
    "credential_fingerprint",
    "wallet_scope",
    "position_mode",
    "margin_mode",
    "leverage",
    "canonical_binding",
)

# Read-only USDⓈ-M endpoints added for the measurement plane (no order path).
FUTURES_ACCOUNT_READ_ONLY_ENDPOINTS = (
    "/fapi/v2/account",
    "/fapi/v1/positionSide/dual",
    "/fapi/v2/positionRisk",
)


class FuturesReadOnlyAccountClient(BinanceReadOnlyIncomeClient):
    """HG12-A read-only transport extended with Futures account queries."""

    _read_only_endpoints = (
        BinanceReadOnlyIncomeClient._read_only_endpoints
        + FUTURES_ACCOUNT_READ_ONLY_ENDPOINTS
    )

    def fetch_account(self) -> Mapping[str, Any]:
        payload = self._signed_get("/fapi/v2/account", {})
        if not isinstance(payload, dict):
            raise BinanceIncomeError(ERROR_MALFORMED, "account payload is not an object")
        return payload

    def fetch_position_mode(self) -> bool:
        payload = self._signed_get("/fapi/v1/positionSide/dual", {})
        if not isinstance(payload, dict) or not isinstance(
            payload.get("dualSidePosition"), bool
        ):
            raise BinanceIncomeError(ERROR_MALFORMED, "dualSidePosition missing")
        return bool(payload["dualSidePosition"])

    def fetch_position_risk(self) -> list[Mapping[str, Any]]:
        payload = self._signed_get("/fapi/v2/positionRisk", {})
        if not isinstance(payload, list) or any(
            not isinstance(row, dict) for row in payload
        ):
            raise BinanceIncomeError(ERROR_MALFORMED, "positionRisk payload invalid")
        return list(payload)


def _key_fingerprint(client: FuturesReadOnlyAccountClient) -> str:
    credentials = getattr(client, "_credentials", None)
    return "" if credentials is None else str(credentials.fingerprint)


class PositionRiskReader:
    """Read-only HEDGE position view over the account client's positionRisk.

    ``fetch_position`` returns the raw venue row for one symbol/positionSide
    (HEDGE: LONG/SHORT rows; ONE_WAY: the BOTH row). A missing row is an empty
    mapping, which the flat verifier turns into UNKNOWN - never "flat".
    """

    def __init__(self, client: FuturesReadOnlyAccountClient) -> None:
        self._client = client

    def fetch_position(self, symbol: str, position_side: str) -> Mapping[str, Any]:
        rows = self._client.fetch_position_risk()
        for row in rows:
            if str(row.get("symbol", "")).upper() != str(symbol).upper().replace("/", ""):
                continue
            row_side = str(row.get("positionSide", "BOTH")).upper()
            wanted = str(position_side).upper()
            if row_side == wanted or (row_side == "BOTH" and wanted in ("LONG", "SHORT")):
                return row
        return {}


def collect_account_facts(
    client: FuturesReadOnlyAccountClient, *, environment: str = "MAINNET"
) -> tuple[dict[str, Any], tuple[dict[str, Any], ...]]:
    """Signed read-only account facts + per-requirement provenance rows.

    Every row is OBSERVED (with its venue source) or UNKNOWN with a reason;
    nothing is defaulted. The canonical binding row is always UNKNOWN here:
    a binding can only come from a Human-Gate artifact, never from an API call.
    """
    facts: dict[str, Any] = {
        "environment": environment,
        "credential_fingerprint": "",
        "futures_permission": None,
        "can_trade": None,
        "wallet_usdt": None,
        "available_margin_usdt": None,
        "position_mode": None,
        "margin_mode": None,
        "leverage": None,
    }
    rows: list[dict[str, Any]] = []

    def _row(requirement: str, status: str, value: Any, source: str) -> None:
        rows.append(
            {"requirement": requirement, "status": status, "value": value, "source": source}
        )

    _row("environment", STATUS_OBSERVED, environment, "preflight_environment_argument")
    fingerprint_value = _key_fingerprint(client)
    facts["credential_fingerprint"] = fingerprint_value
    _row(
        "credential_fingerprint",
        STATUS_OBSERVED if fingerprint_value else STATUS_UNKNOWN,
        fingerprint_value,
        "binance_credentials_fingerprint",
    )
    try:
        account = client.fetch_account()
    except Exception as exc:  # noqa: BLE001 - an unreadable account is UNKNOWN
        _row("futures_permission", STATUS_UNKNOWN, None, f"ACCOUNT_QUERY_FAILED:{type(exc).__name__}")
        _row("wallet_scope", STATUS_UNKNOWN, None, f"ACCOUNT_QUERY_FAILED:{type(exc).__name__}")
    else:
        can_trade = account.get("canTrade")
        facts["futures_permission"] = can_trade if isinstance(can_trade, bool) else None
        facts["can_trade"] = facts["futures_permission"]
        _row(
            "futures_permission",
            STATUS_OBSERVED if isinstance(can_trade, bool) else STATUS_UNKNOWN,
            can_trade if isinstance(can_trade, bool) else None,
            "/fapi/v2/account:canTrade",
        )
        asset = next(
            (
                row
                for row in account.get("assets", [])
                if isinstance(row, dict) and row.get("asset") == "USDT"
            ),
            None,
        )
        wallet = asset.get("walletBalance") if asset else None
        available = (
            asset.get("availableMargin")
            or asset.get("crossWalletBalance")
            or asset.get("maxWithdrawAmount")
        ) if asset else None
        facts["wallet_usdt"] = wallet
        facts["available_margin_usdt"] = available
        _row(
            "wallet_scope",
            STATUS_OBSERVED if wallet is not None else STATUS_UNKNOWN,
            wallet,
            "/fapi/v2/account:assets[USDT]",
        )
    try:
        dual = client.fetch_position_mode()
    except Exception as exc:  # noqa: BLE001
        _row("position_mode", STATUS_UNKNOWN, None, f"POSITION_MODE_QUERY_FAILED:{type(exc).__name__}")
    else:
        facts["position_mode"] = "HEDGE" if dual else "ONE_WAY"
        _row(
            "position_mode", STATUS_OBSERVED, facts["position_mode"],
            "/fapi/v1/positionSide/dual:dualSidePosition",
        )
    try:
        risk_rows = client.fetch_position_risk()
    except Exception as exc:  # noqa: BLE001
        _row("margin_mode", STATUS_UNKNOWN, None, f"POSITION_RISK_QUERY_FAILED:{type(exc).__name__}")
        _row("leverage", STATUS_UNKNOWN, None, f"POSITION_RISK_QUERY_FAILED:{type(exc).__name__}")
    else:
        # Protocol facts (margin / leverage) come from any GOVERNED symbol's row;
        # the report scope default stays the default research universe.
        governed = [
            row
            for row in risk_rows
            if str(row.get("symbol", "")).upper() in SUPPORTED_FUTURES_SYMBOLS
        ]
        margin_types = {str(row.get("marginType", "")).upper() for row in governed if row.get("marginType")}
        leverages = {row.get("leverage") for row in governed if row.get("leverage") is not None}
        facts["margin_mode"] = margin_types.pop() if len(margin_types) == 1 else None
        facts["leverage"] = int(next(iter(leverages))) if len(leverages) == 1 else None
        _row(
            "margin_mode", STATUS_OBSERVED if facts["margin_mode"] else STATUS_UNKNOWN,
            facts["margin_mode"], "/fapi/v2/positionRisk:marginType",
        )
        _row(
            "leverage", STATUS_OBSERVED if facts["leverage"] is not None else STATUS_UNKNOWN,
            facts["leverage"], "/fapi/v2/positionRisk:leverage",
        )
    _row("canonical_binding", STATUS_UNKNOWN, None, "HUMAN_GATE_ARTIFACT_REQUIRED")
    return facts, tuple(rows)


def account_scope_items(
    facts: FuturesAccountFacts, *, canonical: CanonicalAccountScopeBinding | None
) -> tuple[dict[str, Any], ...]:
    """The approved 8-requirement rule, each OBSERVED or UNKNOWN."""
    values = {
        "environment": (facts.environment not in ("", "UNKNOWN"), facts.environment),
        "futures_permission": (facts.futures_permission is not None, facts.futures_permission),
        "credential_fingerprint": (bool(facts.credential_fingerprint), facts.credential_fingerprint),
        "wallet_scope": (facts.wallet_usdt is not None, facts.wallet_usdt),
        "position_mode": (facts.position_mode is not None, facts.position_mode),
        "margin_mode": (facts.margin_mode is not None, facts.margin_mode),
        "leverage": (facts.leverage is not None, facts.leverage),
        "canonical_binding": (canonical is not None, None if canonical is None else canonical.account_scope_ref),
    }
    return tuple(
        {
            "requirement": requirement,
            "status": STATUS_OBSERVED if known else STATUS_UNKNOWN,
            "value": (
                value if isinstance(value, (str, bool, int, type(None))) else str(value)
            ),
        }
        for requirement, (known, value) in values.items()
    )


def _load_identity(unit_dir: Path) -> dict[str, Any]:
    path = unit_dir / "identity_binding.json"
    try:
        binding = json.loads(path.read_text(encoding="utf-8"))
        identity = {
            "research_unit_ref": str(binding["research_unit_ref"]),
            "lock_sha256": str(binding["lock_sha256"]),
            "dataset_identity_fingerprint": str(binding["dataset_identity_fingerprint"]),
            "hypothesis_identity_fingerprint": str(binding["hypothesis_identity_fingerprint"]),
            "measurement_identity_sha256": str(binding["measurement_identity_sha256"]),
        }
    except Exception:  # noqa: BLE001 - a missing/broken artifact is a blocker
        return {"status": STATUS_UNKNOWN, "reasons": [REASON_IDENTITY_ARTIFACT_INVALID]}
    if not (
        is_hex64(identity["lock_sha256"])
        and is_hex64(identity["dataset_identity_fingerprint"])
        and is_hex64(identity["hypothesis_identity_fingerprint"])
    ):
        return {"status": STATUS_UNKNOWN, "reasons": [REASON_IDENTITY_ARTIFACT_INVALID]}
    recomputed = fingerprint(
        {
            "research_unit_ref": identity["research_unit_ref"],
            "lock_sha256": identity["lock_sha256"],
            "dataset_identity_fingerprint": identity["dataset_identity_fingerprint"],
            "hypothesis_identity_fingerprint": identity["hypothesis_identity_fingerprint"],
        }
    )
    if recomputed != identity["measurement_identity_sha256"]:
        return {
            "status": STATUS_MISMATCH,
            "reasons": [f"{REASON_IDENTITY_ARTIFACT_INVALID}:measurement_identity_sha256"],
        }
    return {"status": STATUS_OBSERVED, **identity, "reasons": []}


def _load_authorization(unit_dir: Path) -> dict[str, Any]:
    path = unit_dir / "authorization.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        authorization = FuturesMeasurementAuthorization.from_approved_record(record)
    except (Exception, FuturesMeasurementLifecycleError):  # noqa: BLE001
        return {"status": STATUS_UNKNOWN, "reasons": [REASON_AUTHORIZATION_ARTIFACT_INVALID]}
    fingerprint_ok = authorization.authorization_fingerprint == authorization.computed_fingerprint
    return {
        "status": STATUS_OBSERVED if (authorization.approved and fingerprint_ok) else STATUS_BLOCKED,
        "authorization_id": authorization.authorization_id,
        "research_unit_ref": authorization.research_unit_ref,
        "approved": authorization.approved,
        "fingerprint_match": fingerprint_ok,
        "reasons": [] if fingerprint_ok else ["FUTURES_MEASUREMENT_AUTHORIZATION_FINGERPRINT_MISMATCH"],
    }


def _protocol_section(
    facts: FuturesAccountFacts | None,
) -> dict[str, Any]:
    observed = {
        "leverage": None if facts is None else facts.leverage,
        "margin_mode": None if facts is None else facts.margin_mode,
        "position_mode": None if facts is None else facts.position_mode,
    }
    mismatches: list[str] = []
    unobserved: list[str] = []
    reasons: list[str] = []
    for field, declared in DECLARED_PROTOCOL_METADATA.items():
        value = observed[field]
        if value is None:
            unobserved.append(f"{REASON_PROTOCOL_UNOBSERVED}:{field}")
            continue
        matches = (
            (int(value) == int(declared))
            if field == "leverage"
            else str(value).strip().upper() == str(declared).strip().upper()
        )
        if not matches:
            mismatches.append(
                f"{REASON_PROTOCOL_MISMATCH}:{field}:declared={declared},observed={value}"
            )
    reasons = mismatches + unobserved
    status = (
        STATUS_MISMATCH
        if mismatches
        else (STATUS_UNKNOWN if unobserved else STATUS_OBSERVED)
    )
    return {
        "status": status,
        "declared": dict(DECLARED_PROTOCOL_METADATA),
        "observed": observed,
        "reasons": reasons,
    }


def run_preflight(
    *,
    facts: FuturesAccountFacts | Mapping[str, Any] | None = None,
    canonical: CanonicalAccountScopeBinding | None = None,
    unit_dir: str | Path = UNIT_DIR,
    store_path: str | Path = DEFAULT_BBO_DB,
    symbols: Sequence[str] = DEFAULT_RESEARCH_UNIVERSE,
    entry_fill: Any | None = None,
    exit_fill: Any | None = None,
    funding_adapter: Any | None = None,
    entry_ts_utc: str = "",
    exit_ts_utc: str = "",
    position_reader: Any | None = None,
    observed_at_utc: str = "",
) -> dict[str, Any]:
    """Assemble the full read-only readiness report (no writes, no orders)."""
    identity = _load_identity(Path(unit_dir))
    authorization = _load_authorization(Path(unit_dir))

    resolved_facts: FuturesAccountFacts | None
    if facts is None:
        resolved_facts = None
    elif isinstance(facts, FuturesAccountFacts):
        resolved_facts = facts
    else:
        resolved_facts = FuturesAccountFacts.from_mapping(facts)
    evidence = account_scope_evidence(facts=resolved_facts or {}, canonical=canonical)
    scope = evidence.to_account_scope()
    items = account_scope_items(
        resolved_facts or FuturesAccountFacts(), canonical=canonical
    )

    protocol = _protocol_section(resolved_facts)

    fee_entry = futures_fee_provenance(entry_fill)
    fee_exit = futures_fee_provenance(exit_fill)
    funding = futures_funding_provenance(
        symbol="BTCUSDT",
        entry_ts_utc=entry_ts_utc,
        exit_ts_utc=exit_ts_utc,
        account_scope=scope.authority,
        adapter=funding_adapter,
    )
    flat_outcomes: list[Any] = []
    if position_reader is not None:
        for symbol in symbols:
            canonical_symbol = str(symbol).upper().replace("/", "")
            for side in ("LONG", "SHORT"):
                outcome = futures_hedge_flat_verification(
                    position_reader,
                    symbol=canonical_symbol,
                    position_side=side,
                    observed_at_utc=observed_at_utc,
                )
                flat_outcomes.append((canonical_symbol, side, outcome))
    flat_rows = [
        {"symbol": symbol, "position_side": side, **outcome.to_payload()}
        for symbol, side, outcome in flat_outcomes
    ]
    flat_status = (
        STATUS_OBSERVED
        if flat_outcomes and all(outcome.flat for _, _, outcome in flat_outcomes)
        else STATUS_UNKNOWN
    )
    flat_for_bundle = flat_outcomes[0][2] if flat_outcomes else futures_hedge_flat_verification(
        None, symbol="BTCUSDT", position_side="LONG", observed_at_utc=""
    )
    bundle = provenance_bundle(entry=entry_fill, exit=exit_fill, funding=funding, flat=flat_for_bundle)

    health = store_health(symbols=symbols, store_path=store_path)
    coverage = {
        str(symbol).upper().replace("/", ""): {
            "status": (
                STATUS_OBSERVED
                if health["symbols"].get(str(symbol).upper().replace("/", ""), {}).get("count", 0) > 0
                else STATUS_INSUFFICIENT
            ),
            **health["symbols"].get(str(symbol).upper().replace("/", ""), {}),
        }
        for symbol in symbols
    }
    bbo = {
        "capture_authorized": BBO_CAPTURE_AUTHORIZED,
        "capture_status": STATUS_READY if BBO_CAPTURE_AUTHORIZED else STATUS_BLOCKED,
        "store_status": health["status"],
        "observations": health["observations"],
        "policy": dict(BBO_POLICY),
        "coverage": coverage,
    }

    identity_ok = identity["status"] == STATUS_OBSERVED
    authorization_ok = authorization["status"] == STATUS_OBSERVED
    protocol_ok = protocol["status"] == STATUS_OBSERVED
    lifecycle_blockers: list[str] = []
    if not identity_ok:
        lifecycle_blockers.append("FUTURES_RESEARCH_IDENTITY_MISSING")
    if not authorization_ok:
        lifecycle_blockers.append("FUTURES_MEASUREMENT_NOT_AUTHORIZED")
    if not protocol_ok:
        lifecycle_blockers.extend(protocol["reasons"])
    sample_ready = (
        not lifecycle_blockers
        and scope.proven
        and bundle.complete
        and flat_status == STATUS_OBSERVED
    )
    sample_reasons: list[str] = list(lifecycle_blockers)
    if not scope.proven:
        sample_reasons.extend(scope.reasons)
    if not bundle.complete:
        sample_reasons.extend(bundle.reasons)
    if flat_status != STATUS_OBSERVED:
        sample_reasons.append("POSITION_FLAT_VERIFICATION_MISSING")

    return {
        "version": PREFLIGHT_VERSION,
        "identity": identity,
        "authorization": authorization,
        "account_scope": {
            "status": scope.status,
            "canonical_account_scope_approved": CANONICAL_ACCOUNT_SCOPE_APPROVED,
            "items": list(items),
            "reasons": list(scope.reasons),
        },
        "protocol_metadata": protocol,
        "fee": {"entry": fee_entry.to_payload(), "exit": fee_exit.to_payload()},
        "funding": funding.to_payload(),
        "flat": {"status": flat_status, "positions": flat_rows},
        "bbo": bbo,
        "lifecycle": {
            "status": STATUS_READY if not lifecycle_blockers else STATUS_BLOCKED,
            "blockers": lifecycle_blockers,
        },
        "economic_sample": {
            "status": STATUS_READY if sample_ready else STATUS_BLOCKED,
            "reasons": list(dict.fromkeys(sample_reasons)),
        },
        "canonical_sequence": {
            "status": STATUS_READY if sample_ready else STATUS_BLOCKED,
            "reasons": list(dict.fromkeys(sample_reasons)),
        },
        "safety": {
            "real_measurement_authorized": False,
            "real_trading_eligible": False,
            "frozen_zone": "NOT_TOUCHED",
            "spot_line": "IMMUTABLE",
            "synthetic_production_sample": "NONE",
        },
    }

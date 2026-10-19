"""H03 statistical contract — content-addressed design lock (VS-02C).

This module materializes the Human decisions HD-2 … HD-7 for H03 as a single
canonical, content-addressed artifact. It is a NON-IDENTITY artifact: it mints
no identifier, no identity namespace, no binding identity and no Human Gate.
Its only identity is the SHA-256 of its own canonical content.

Locked by Human Decision (see
``docs/system-reconstruction/18-22bps-statistical-decision/H03-STATISTICAL-CONTRACT-LOCK.md``):

    HD-2 = F2 Moving Block Bootstrap          (F1 / F3 not selected, F4 blocked)
    HD-3 = L = 3 (FIXED_PREDECLARED), R = 5000, tail = central 95% percentile
    HD-4 = P1 derive_event_seed, identity-derived seed material
    HD-5 = NONE (no small-sample correction; recorded as a limitation)
    HD-6 = B standalone contract artifact (this module)
    HD-7 = confirm existing C1 tail + PERCENTILE construction
    multiplicity = CLAIM PLANE, m = 2, Holm-Bonferroni

Order of operations is binding: validate -> canonical serialize -> fingerprint
-> persist -> verify. Never persist -> mutate -> validate.

Producer:  :func:`build_statistical_contract` / :func:`persist_statistical_contract`
Validator: :func:`validate_statistical_contract` / :func:`load_statistical_contract`
Consumer:  NOT WIRED HERE. Pointing a measurement/qualification consumer at this
           artifact would change Qualification / Certification semantics and is
           therefore deferred to a later slice.

The frozen threshold values are imported from their existing canonical owners and
are never re-declared: ``22`` bps / ``17`` bps from
``layer7_evolution/alpha/production_contract.py``, ``n >= 50`` from
``application/research_certification.py``, ``net > 0`` floor from
``application/event_qualification_policy.py``.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from sigforge.application.event_qualification_policy import MIN_NET_BPS
from sigforge.application.research_certification import DEFAULT_MIN_SAMPLES
from sigforge.contracts.canonical_serialization import (
    CanonicalizationError,
    canonical_decimal,
    canonical_identifier,
    canonical_timestamp,
    fingerprint,
    is_hex64,
)
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)

CONTRACT_KIND = "h03-statistical-contract-v1"
CONTRACT_VERSION = 1

# -- frozen H03 identity (evidence: data/foundation_runs/vs02b-h03/*) ---------
H03_RESEARCH_RUN_ID = (
    "50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736"
)
H03_RESEARCH_UNIT_REF = "H03-direct-no-unit"
H03_HYPOTHESIS_REF = "H03"
H03_DATASET_REF = "binance-spot-btcusdt-1h-1787000400000-1790596800000"
#: sha256 of the run's frozen ``evidence_identity.json``.
H03_EVIDENCE_REF = "32396bbb32ba01ca9529b7c35f0b8097fa57de71f825a23138befa978c38c3c5"

# -- frozen design semantics ---------------------------------------------------
OBSERVATION_SEMANTICS = "EVENT"
OBSERVATION_UNIT = "EVENT_OPPORTUNITY"
HORIZON_BARS = 9
OVERLAP_POLICY = "ALLOW"
ECONOMIC_OPPORTUNITY_SEMANTICS = "UNDEFINED"
#: run-specific provenance: 26 usable EVENT observations -> 13 per direction.
DIRECTION_SAMPLE_N: dict[str, int] = {"long": 13, "short": 13}

COST_MODEL = "CONSERVATIVE_MODEL"
INFERENCE_FAMILY = "MOVING_BLOCK_BOOTSTRAP"
BLOCK_LENGTH = 3
BLOCK_LENGTH_RULE = "FIXED_PREDECLARED"
BOOTSTRAP_R = 5000
SEED_DISCIPLINE = "IDENTITY_DERIVED_DERIVE_EVENT_SEED"
SEED_MATERIAL_DEFINITION: list[str] = [
    "bootstrap_R",
    "cost_model",
    "dataset_ref",
    "evidence_ref",
    "hypothesis_ref",
    "observation_unit",
    "research_run_id",
    "research_unit_ref",
]
SMALL_SAMPLE_CORRECTION = "NONE"
TAIL_CONVENTION = "CENTRAL_95_TWO_SIDED_LOWER_ENDPOINT"
TAIL_ALPHA = "0.05"
LOWER_TAIL = "0.025"
UPPER_TAIL = "0.975"
CI_CONSTRUCTION = "PERCENTILE"

MULTIPLICITY_GOVERNING_PLANE = "CLAIM_PLANE"
MULTIPLICITY_M = 2
MULTIPLICITY_METHOD = "HOLM_BONFERRONI"

#: V2 = the same locked statistical semantics, rebound to a NEW run/dataset/evidence.
V2_CONTRACT_KIND = "h03-statistical-contract-v2"

DIRECTIONAL_CONTRACT_DRIFT = {
    "artifact": (
        "data/foundation_runs/vs02b-h03/directional_claim/evaluation_contract.json"
    ),
    "current_sha256": (
        "1fe65b3dba8f9fbce931ce13fc8c940cdebebfdae42b6f48710b7fe30fd1cc87"
    ),
    "unresolvable_ref": (
        "749d85ddcd0e248e2e1c30bd2cf22c6e6327658be63fbeccf77e9c7458835f1d"
    ),
    "referenced_by": (
        "data/foundation_runs/vs02b-h03/closure/qualification/long/"
        "qualification_result.json"
    ),
    "status": "REGISTERED",
    "supersession": "SUPERSEDED_FOR_STATISTICAL_DESIGN_ONLY",
    "registration_ref": "docs/governance/KNOWN-AMBIGUITIES.md # AMB-004",
    "historical_artifacts_modified": "NONE",
}

MULTIPLICITY_PRIOR_DECLARATION = {
    "artifact": "data/foundation_runs/vs02b-h03/criterion/multiplicity.json",
    "sha256": "a08f86679f2e607d8c565f7c423702543d4f0d27602d3c3357b1fb1ea8087fcc",
    "declared_m": 1,
    "declared_method": "holm-bonferroni",
    "status": "HISTORICAL",
}

MULTIPLICITY_SUPERSEDING_DECLARATION = {
    "artifact": (
        "data/foundation_runs/vs02b-h03/statistical_contract/"
        "multiplicity_declaration.json"
    ),
    "status": "DECLARED",
}

DEFAULT_CONTRACT_PATH = Path(
    "data/foundation_runs/vs02b-h03/statistical_contract/statistical_contract.json"
)

MULTIPLICITY_DECLARATION_KIND = "h03-multiplicity-declaration-v1"
DEFAULT_MULTIPLICITY_DECLARATION_PATH = Path(
    "data/foundation_runs/vs02b-h03/statistical_contract/"
    "multiplicity_declaration.json"
)


class StatisticalContractError(RuntimeError):
    """Fail-closed statistical-contract error (machine-readable reason)."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decimal_text(value: float, *, field: str) -> str:
    """Canonical decimal text for a threshold constant (float -> str first)."""
    return canonical_decimal(str(value), field=field)


def _frozen_content() -> dict[str, Any]:
    """The declared design content of the H03 statistical contract."""
    return {
        "contract_kind": CONTRACT_KIND,
        "contract_version": CONTRACT_VERSION,
        "research_run_id": H03_RESEARCH_RUN_ID,
        "research_unit_ref": H03_RESEARCH_UNIT_REF,
        "hypothesis_ref": H03_HYPOTHESIS_REF,
        "dataset_ref": H03_DATASET_REF,
        "evidence_ref": H03_EVIDENCE_REF,
        "observation_semantics": OBSERVATION_SEMANTICS,
        "observation_unit": OBSERVATION_UNIT,
        "horizon_bars": HORIZON_BARS,
        "overlap_policy": OVERLAP_POLICY,
        "economic_opportunity_semantics": ECONOMIC_OPPORTUNITY_SEMANTICS,
        "direction_sample_n": dict(DIRECTION_SAMPLE_N),
        "cost_model": COST_MODEL,
        "cost_bps": _decimal_text(PRODUCTION_CONSERVATIVE_TCA_BPS, field="cost_bps"),
        "inference_family": INFERENCE_FAMILY,
        "block_length": BLOCK_LENGTH,
        "block_length_rule": BLOCK_LENGTH_RULE,
        "bootstrap_R": BOOTSTRAP_R,
        "seed_discipline": SEED_DISCIPLINE,
        "seed_material_definition": list(SEED_MATERIAL_DEFINITION),
        "small_sample_correction": SMALL_SAMPLE_CORRECTION,
        "tail_convention": TAIL_CONVENTION,
        "tail_alpha": TAIL_ALPHA,
        "lower_tail": LOWER_TAIL,
        "upper_tail": UPPER_TAIL,
        "ci_construction": CI_CONSTRUCTION,
        "certification_hurdle_bps": _decimal_text(
            PRODUCTION_MIN_EDGE_BPS, field="certification_hurdle_bps"
        ),
        "certification_min_samples": int(DEFAULT_MIN_SAMPLES),
        "net_edge_floor_bps": canonical_decimal(
            str(MIN_NET_BPS), field="net_edge_floor_bps"
        ),
        "multiplicity_governing_plane": MULTIPLICITY_GOVERNING_PLANE,
        "multiplicity_m": MULTIPLICITY_M,
        "multiplicity_method": MULTIPLICITY_METHOD,
        "historical_directional_contract_drift": dict(DIRECTIONAL_CONTRACT_DRIFT),
        "multiplicity_prior_declaration": dict(MULTIPLICITY_PRIOR_DECLARATION),
        "multiplicity_superseding_declaration": dict(
            MULTIPLICITY_SUPERSEDING_DECLARATION
        ),
    }


CONTRACT_FIELDS: tuple[str, ...] = tuple(
    sorted([*_frozen_content(), "created_at_utc"])
)


def build_statistical_contract(*, created_at_utc: str | None = None) -> dict[str, Any]:
    """Build the canonical H03 statistical contract (validate -> fingerprint)."""
    content = _frozen_content()
    content["created_at_utc"] = canonical_timestamp(
        created_at_utc or _utc_now(), field="created_at_utc"
    )
    contract = dict(content)
    contract["content_fingerprint"] = contract_fingerprint(content)
    return validate_statistical_contract(contract)


def contract_fingerprint(content: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical serialization of the contract content.

    The fingerprint is bound to the actual content: any field change changes it.
    A label/constant string hash is never used.
    """
    payload = {key: value for key, value in content.items() if key != "content_fingerprint"}
    try:
        return fingerprint(payload)
    except CanonicalizationError as exc:  # floats / non-JSON nodes
        raise StatisticalContractError(
            f"STATISTICAL_CONTRACT_NOT_CANONICALIZABLE:{exc.reason}"
        ) from exc


def validate_statistical_contract(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a contract payload and return a normalized copy (fail-closed)."""
    return _validate_contract(
        contract, frozen_for=lambda _payload: _frozen_content()
    )


def _validate_contract(
    contract: Mapping[str, Any], *, frozen_for: Any
) -> dict[str, Any]:
    """Shared fail-closed validator (v1 and v2 differ only in the frozen content)."""
    if not isinstance(contract, Mapping):
        raise StatisticalContractError("STATISTICAL_CONTRACT_MALFORMED")
    payload = dict(contract)
    given_fingerprint = payload.pop("content_fingerprint", None)
    if given_fingerprint is None:
        raise StatisticalContractError("STATISTICAL_CONTRACT_FINGERPRINT_MISSING")
    if not is_hex64(given_fingerprint):
        raise StatisticalContractError("STATISTICAL_CONTRACT_FINGERPRINT_INVALID")

    provided = set(payload)
    expected = set(CONTRACT_FIELDS)
    unknown = sorted(provided - expected)
    if unknown:
        # An extra field is how a new identity / namespace would enter: refuse.
        raise StatisticalContractError(
            "STATISTICAL_CONTRACT_UNKNOWN_KEY:" + ",".join(unknown)
        )
    missing = sorted(expected - provided)
    if missing:
        raise StatisticalContractError(
            "STATISTICAL_CONTRACT_FIELD_MISSING:" + ",".join(missing)
        )

    # multiplicity first, so its own violations stay distinguishable
    if payload["multiplicity_m"] != MULTIPLICITY_M:
        raise StatisticalContractError(
            "STATISTICAL_CONTRACT_MULTIPLICITY_M_NOT_2:"
            f"{payload['multiplicity_m']!r}"
        )
    if payload["multiplicity_method"] != MULTIPLICITY_METHOD:
        raise StatisticalContractError(
            "STATISTICAL_CONTRACT_MULTIPLICITY_METHOD_INVALID:"
            f"{payload['multiplicity_method']!r}"
        )
    if payload["multiplicity_governing_plane"] != MULTIPLICITY_GOVERNING_PLANE:
        raise StatisticalContractError(
            "STATISTICAL_CONTRACT_MULTIPLICITY_PLANE_INVALID:"
            f"{payload['multiplicity_governing_plane']!r}"
        )

    frozen = frozen_for(payload)
    for key in sorted(frozen):
        if payload[key] != frozen[key]:
            raise StatisticalContractError(f"STATISTICAL_CONTRACT_MISMATCH:{key}")
    canonical_timestamp(payload["created_at_utc"], field="created_at_utc")

    recomputed = contract_fingerprint(payload)
    if recomputed != given_fingerprint:
        raise StatisticalContractError(
            "STATISTICAL_CONTRACT_FINGERPRINT_MISMATCH:"
            f"declared={given_fingerprint}:recomputed={recomputed}"
        )
    return {**payload, "content_fingerprint": given_fingerprint}


def _frozen_content_v2(
    *, research_run_id: str, dataset_ref: str, evidence_ref: str
) -> dict[str, Any]:
    """V2 frozen semantics = the V1 semantics, rebound to a new run/dataset/evidence.

    A V2 contract that merely re-labels V1 (same bindings) is refused: the whole
    point of V2 is to describe a NEW canonical run.
    """
    for name, value, v1_value in (
        ("research_run_id", research_run_id, H03_RESEARCH_RUN_ID),
        ("dataset_ref", dataset_ref, H03_DATASET_REF),
        ("evidence_ref", evidence_ref, H03_EVIDENCE_REF),
    ):
        if value == v1_value:
            raise StatisticalContractError(
                f"STATISTICAL_CONTRACT_V2_MUST_REBIND:{name}"
            )
    for name, value in (("research_run_id", research_run_id), ("evidence_ref", evidence_ref)):
        if not is_hex64(value):
            raise StatisticalContractError(
                f"STATISTICAL_CONTRACT_V2_BINDING_INVALID:{name}"
            )
    try:
        normalized_ref = canonical_identifier(dataset_ref, field="dataset_ref")
    except CanonicalizationError as exc:
        raise StatisticalContractError(
            f"STATISTICAL_CONTRACT_V2_BINDING_INVALID:dataset_ref"
        ) from exc
    content = _frozen_content()
    content["contract_kind"] = V2_CONTRACT_KIND
    content["research_run_id"] = research_run_id
    content["dataset_ref"] = normalized_ref
    content["evidence_ref"] = evidence_ref
    return content


def build_statistical_contract_v2(
    *,
    research_run_id: str,
    dataset_ref: str,
    evidence_ref: str,
    created_at_utc: str | None = None,
) -> dict[str, Any]:
    """Build the H03 statistical contract v2 (new bindings, same locked semantics)."""
    content = _frozen_content_v2(
        research_run_id=research_run_id,
        dataset_ref=dataset_ref,
        evidence_ref=evidence_ref,
    )
    content["created_at_utc"] = canonical_timestamp(
        created_at_utc or _utc_now(), field="created_at_utc"
    )
    contract = dict(content)
    contract["content_fingerprint"] = contract_fingerprint(content)
    return validate_statistical_contract_v2(contract)


def validate_statistical_contract_v2(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a v2 contract (bindings re-checked; semantics must still match v1)."""
    return _validate_contract(
        contract,
        frozen_for=lambda payload: _frozen_content_v2(
            research_run_id=payload["research_run_id"],
            dataset_ref=payload["dataset_ref"],
            evidence_ref=payload["evidence_ref"],
        ),
    )


def validate_any_statistical_contract(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Dispatch on ``contract_kind`` (used by the inference producer)."""
    kind = contract.get("contract_kind") if isinstance(contract, Mapping) else None
    if kind == CONTRACT_KIND:
        return validate_statistical_contract(contract)
    if kind == V2_CONTRACT_KIND:
        return validate_statistical_contract_v2(contract)
    raise StatisticalContractError(f"STATISTICAL_CONTRACT_KIND_UNSUPPORTED:{kind!r}")


def persist_statistical_contract(
    contract: Mapping[str, Any], *, path: Path | str = DEFAULT_CONTRACT_PATH
) -> str:
    """Persist a validated contract with overwrite protection.

    Returns ``CREATED`` or ``IDEMPOTENT``. Different content at an existing path
    is refused (never overwritten, never deleted) — use a versioned path.
    """
    return _persist_validated(
        validate_statistical_contract(contract),
        path=path,
        loader=load_statistical_contract,
        reason="STATISTICAL_CONTRACT_WRITE_CONFLICT",
    )


def _persist_validated(
    validated: dict[str, Any], *, path: Path | str, loader: Any, reason: str
) -> str:
    """Write-once persistence: IDEMPOTENT for identical content, else refuse."""
    target = Path(path)
    if target.exists():
        existing = loader(target)
        if existing == validated:
            return "IDEMPOTENT"
        raise StatisticalContractError(
            f"{reason}:existing={existing['content_fingerprint']}:"
            f"incoming={validated['content_fingerprint']}"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(validated, sort_keys=True, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return "CREATED"


def persist_statistical_contract_v2(
    contract: Mapping[str, Any], *, path: Path | str
) -> str:
    """Persist an H03 v2 contract with the same write-once protection as v1."""
    return _persist_validated(
        validate_statistical_contract_v2(contract),
        path=path,
        loader=load_statistical_contract_v2,
        reason="STATISTICAL_CONTRACT_V2_WRITE_CONFLICT",
    )


def load_statistical_contract_v2(path: Path | str) -> dict[str, Any]:
    """Read + re-verify a persisted v2 contract."""
    payload = _read_contract_json(path)
    return validate_statistical_contract_v2(payload)


def load_any_statistical_contract(path: Path | str) -> dict[str, Any]:
    """Read + re-verify whichever contract version the file holds."""
    return validate_any_statistical_contract(_read_contract_json(path))


def _read_contract_json(path: Path | str) -> dict[str, Any]:
    target = Path(path)
    if not target.is_file():
        raise StatisticalContractError("STATISTICAL_CONTRACT_MISSING")
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError, OSError) as exc:
        raise StatisticalContractError("STATISTICAL_CONTRACT_UNREADABLE") from exc


def load_statistical_contract(path: Path | str = DEFAULT_CONTRACT_PATH) -> dict[str, Any]:
    """Read and re-verify a persisted contract (content must match fingerprint)."""
    target = Path(path)
    if not target.is_file():
        raise StatisticalContractError("STATISTICAL_CONTRACT_MISSING")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError, OSError) as exc:
        raise StatisticalContractError("STATISTICAL_CONTRACT_UNREADABLE") from exc
    return validate_statistical_contract(payload)


# ---------------------------------------------------------------------------
# multiplicity re-declaration (m = 2) — a NEW content-addressed artifact
# ---------------------------------------------------------------------------


def _multiplicity_content(
    *, statistical_contract_fingerprint: str, created_at_utc: str
) -> dict[str, Any]:
    """Declared content of the multiplicity re-declaration (m = 2)."""
    if not is_hex64(statistical_contract_fingerprint):
        raise StatisticalContractError(
            "MULTIPLICITY_DECLARATION_CONTRACT_FINGERPRINT_INVALID"
        )
    return {
        "declaration_kind": MULTIPLICITY_DECLARATION_KIND,
        "declaration_version": 1,
        "research_run_id": H03_RESEARCH_RUN_ID,
        "hypothesis_ref": H03_HYPOTHESIS_REF,
        "governing_plane": MULTIPLICITY_GOVERNING_PLANE,
        "m": MULTIPLICITY_M,
        "method": MULTIPLICITY_METHOD,
        "supersedes": dict(MULTIPLICITY_PRIOR_DECLARATION),
        "statistical_contract_ref": {
            "path": str(DEFAULT_CONTRACT_PATH),
            "content_fingerprint": statistical_contract_fingerprint,
        },
        "reason": (
            "HD-1 = B evaluates LONG and SHORT as one claim family, so "
            "tests_conducted = 2 and the historical m = 1 declaration is no "
            "longer valid; it is superseded, not edited."
        ),
        "created_at_utc": created_at_utc,
    }


def build_multiplicity_declaration(
    *,
    statistical_contract_fingerprint: str,
    created_at_utc: str | None = None,
) -> dict[str, Any]:
    """Declare m = 2 / Holm-Bonferroni, superseding the historical m = 1 artifact.

    The historical artifact is referenced, never edited or overwritten.
    """
    content = _multiplicity_content(
        statistical_contract_fingerprint=statistical_contract_fingerprint,
        created_at_utc=canonical_timestamp(
            created_at_utc or _utc_now(), field="created_at_utc"
        ),
    )
    declaration = dict(content)
    declaration["content_fingerprint"] = contract_fingerprint(content)
    return validate_multiplicity_declaration(declaration)


def validate_multiplicity_declaration(
    declaration: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the multiplicity declaration and re-verify its fingerprint."""
    if not isinstance(declaration, Mapping):
        raise StatisticalContractError("MULTIPLICITY_DECLARATION_MALFORMED")
    payload = dict(declaration)
    given = payload.pop("content_fingerprint", None)
    if not is_hex64(given or ""):
        raise StatisticalContractError(
            "MULTIPLICITY_DECLARATION_FINGERPRINT_INVALID"
        )
    contract_ref = payload.get("statistical_contract_ref")
    if not isinstance(contract_ref, Mapping):
        raise StatisticalContractError(
            "MULTIPLICITY_DECLARATION_CONTRACT_REF_INVALID"
        )
    expected = _multiplicity_content(
        statistical_contract_fingerprint=str(
            contract_ref.get("content_fingerprint") or ""
        ),
        created_at_utc=canonical_timestamp(
            str(payload.get("created_at_utc") or ""), field="created_at_utc"
        ),
    )
    if payload != expected:
        for key in sorted(expected):
            if payload.get(key) != expected[key]:
                raise StatisticalContractError(
                    f"MULTIPLICITY_DECLARATION_MISMATCH:{key}"
                )
        raise StatisticalContractError("MULTIPLICITY_DECLARATION_MISMATCH:payload")
    recomputed = contract_fingerprint(payload)
    if recomputed != given:
        raise StatisticalContractError(
            "MULTIPLICITY_DECLARATION_FINGERPRINT_MISMATCH"
        )
    return {**payload, "content_fingerprint": given}


def persist_multiplicity_declaration(
    declaration: Mapping[str, Any],
    *,
    path: Path | str = DEFAULT_MULTIPLICITY_DECLARATION_PATH,
) -> str:
    """Persist the declaration with the same overwrite protection as the contract."""
    validated = validate_multiplicity_declaration(declaration)
    target = Path(path)
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            raise StatisticalContractError(
                "MULTIPLICITY_DECLARATION_UNREADABLE"
            ) from exc
        if validate_multiplicity_declaration(existing) == validated:
            return "IDEMPOTENT"
        raise StatisticalContractError(
            "MULTIPLICITY_DECLARATION_WRITE_CONFLICT:"
            f"existing={existing.get('content_fingerprint')}:"
            f"incoming={validated['content_fingerprint']}"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(validated, sort_keys=True, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return "CREATED"

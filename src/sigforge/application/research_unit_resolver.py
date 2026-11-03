"""Read-only resolver for canonical ResearchUnit lock artifacts."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import fingerprint, is_hex64
from sigforge.contracts.research_unit import ResearchUnit


class ResearchUnitResolutionError(RuntimeError):
    """Fail-closed ResearchUnit admission/resolution error."""


def resolve_research_unit(
    lock_path: str | Path,
    *,
    admission_path: str | Path | None = None,
    dataset_root: str | Path | None = None,
    dataset_identity_binding: str | Path | dict[str, Any] | None = None,
) -> ResearchUnit:
    """Resolve one locked unit.

    ``dataset_identity_binding`` (Human Decision 2026-09-26, ``P2 = alpha``) selects
    the NEW canonical chain: the unit's dataset binding is resolved to the byte-level
    ``DatasetIdentity.dataset_identity_fingerprint`` recorded in an explicit, verified
    binding artifact instead of the legacy metadata-only ``lock.dataset_fingerprint``.
    Omitting it preserves the legacy resolution byte-for-byte; a supplied-but-invalid
    binding is fail-closed (never a fallback).
    """
    path = Path(lock_path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - malformed artifact is BLOCK
        raise ResearchUnitResolutionError("RESEARCH_UNIT_ARTIFACT_MALFORMED") from exc
    if not isinstance(document, dict):
        raise ResearchUnitResolutionError("RESEARCH_UNIT_ARTIFACT_MALFORMED")

    lock_state = str(document.get("lock_state") or document.get("status") or "")
    if (
        document.get("identity_state") != "FROZEN"
        or document.get("classification_state") != "FINAL"
        or lock_state != "LOCKED"
    ):
        raise ResearchUnitResolutionError("RESEARCH_UNIT_NOT_ADMITTED")

    lock_sha = str(document.get("lock_sha256") or "")
    if not is_hex64(lock_sha):
        raise ResearchUnitResolutionError("LOCK_FINGERPRINT_MISSING")
    expected_lock_sha = _artifact_fingerprint(
        {key: value for key, value in document.items() if key != "lock_sha256"}
    )
    if expected_lock_sha != lock_sha:
        raise ResearchUnitResolutionError("LOCK_FINGERPRINT_MISMATCH")

    identity_payload = _identity_payload(document)
    identity_sha = str(document.get("identity_sha256") or "")
    if not is_hex64(identity_sha):
        raise ResearchUnitResolutionError("IDENTITY_FINGERPRINT_MISSING")
    if _artifact_fingerprint(identity_payload) != identity_sha:
        raise ResearchUnitResolutionError("IDENTITY_FINGERPRINT_MISMATCH")

    admission = _load_admission(admission_path) if admission_path is not None else None
    if admission is not None:
        _verify_admission_binding(document, admission)

    refs = _dataset_refs(document)
    if not refs:
        raise ResearchUnitResolutionError("DATASET_DECLARATION_MISSING")
    if dataset_root is not None:
        _verify_dataset_files(refs, Path(dataset_root))

    evaluation_contract = document.get("evaluation_contract")
    if not isinstance(evaluation_contract, dict) or not evaluation_contract:
        raise ResearchUnitResolutionError("EVALUATION_CONTRACT_MISSING")
    universe = (
        document.get("universe")
        or document.get("research_unit")
        or document.get("data_universe")
        or (admission or {}).get("data_universe")
    )
    if not isinstance(universe, dict) or not universe:
        raise ResearchUnitResolutionError("RESEARCH_UNIVERSE_MISSING")

    hypothesis_ref = str(
        document.get("hypothesis_ref") or document.get("hypothesis_family_id") or ""
    )
    if not hypothesis_ref:
        raise ResearchUnitResolutionError("HYPOTHESIS_REF_MISSING")

    research_timeframe = str(document.get("research_timeframe") or "")
    strategy_timeframe = str(document.get("strategy_timeframe") or "")
    if not research_timeframe or not strategy_timeframe:
        raise ResearchUnitResolutionError("TIMEFRAME_MISSING")

    dataset_declared = str(document.get("dataset_fingerprint") or "")
    if not is_hex64(dataset_declared):
        raise ResearchUnitResolutionError("DATASET_DECLARATION_FINGERPRINT_MISSING")

    if dataset_identity_binding is not None:
        dataset_declared = _resolve_dataset_identity_binding(
            dataset_identity_binding,
            unit_ref=str(document.get("research_unit_id") or ""),
            lock_sha=lock_sha,
            identity_sha=identity_sha,
            root=dataset_root,
        )

    economic_unit_version = str(
        document.get("economic_unit_version")
        or evaluation_contract.get("economic_unit_version")
        or ""
    )
    if not economic_unit_version:
        raise ResearchUnitResolutionError("ECONOMIC_UNIT_VERSION_MISSING")

    cost_model_ref = str(document.get("cost_model_ref") or "")
    if not cost_model_ref:
        cost_payload = {
            key: evaluation_contract[key]
            for key in ("cost_rt_bps", "cost_composition")
            if key in evaluation_contract
        }
        cost_model_ref = (
            "cost-" + fingerprint(cost_payload)
            if cost_payload
            else _economic_measurement_cost_ref(evaluation_contract)
        )

    evaluation_contract_ref = str(
        document.get("evaluation_contract_ref")
        or evaluation_contract.get("version")
        or evaluation_contract.get("procedure_contract_version")
        or ""
    )
    if not evaluation_contract_ref:
        evaluation_contract_ref = "evaluation-" + fingerprint(evaluation_contract)

    return ResearchUnit(
        research_unit_ref=str(document.get("research_unit_id") or ""),
        research_unit_identity_sha256=identity_sha,
        research_unit_lock_sha256=lock_sha,
        hypothesis_ref=hypothesis_ref,
        hypothesis_identity_fingerprint=_hypothesis_fingerprint(document),
        dataset_declaration_fingerprint=dataset_declared,
        dataset_refs=refs,
        universe=dict(universe),
        research_timeframe=research_timeframe,
        strategy_timeframe=strategy_timeframe,
        cost_model_ref=cost_model_ref,
        evaluation_contract_ref=evaluation_contract_ref,
        economic_unit_version=economic_unit_version,
        lifecycle_state="LOCKED",
        identity_payload=identity_payload,
        classification=str(document.get("classification") or ""),
        producer_identity=str(document.get("producer_identity") or ""),
        produced_at_utc=str(document.get("locked_at_utc") or ""),
    )


def _identity_payload(document: dict[str, Any]) -> dict[str, Any]:
    basis = document.get("identity_payload_basis") or {}
    if basis.get("identity_payload_version") == "ru-identity-v1+economic-edge":
        from sigforge.contracts.bootstrap_measurement_dataset import (
            economic_edge_identity_payload,
        )

        try:
            return economic_edge_identity_payload(
                hypothesis_family_id=str(document["hypothesis_family_id"]),
                factor_family_ids=tuple(document["factor_family_ids"]),
                strategy_logic_fingerprint=str(document["strategy_logic_fingerprint"]),
                research_timeframe=str(document["research_timeframe"]),
                strategy_timeframe=str(document["strategy_timeframe"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ResearchUnitResolutionError("IDENTITY_PAYLOAD_INCOMPLETE") from exc
    base_fields = basis.get("base_fields")
    if not isinstance(base_fields, list) or not base_fields:
        base_fields = [
            "hypothesis_family_id",
            "factor_family_ids",
            "strategy_logic_fingerprint",
            "research_timeframe",
            "strategy_timeframe",
        ]
    payload = {key: document.get(key) for key in base_fields}
    if any(value is None for value in payload.values()):
        raise ResearchUnitResolutionError("IDENTITY_PAYLOAD_INCOMPLETE")
    extension_fields = basis.get("extension_fields") or []
    if not isinstance(extension_fields, list):
        raise ResearchUnitResolutionError("IDENTITY_PAYLOAD_BASIS_MALFORMED")
    for key in extension_fields:
        if key not in document:
            raise ResearchUnitResolutionError("IDENTITY_PAYLOAD_INCOMPLETE")
        payload[key] = document[key]
    return payload

def _resolve_dataset_identity_binding(
    binding: str | Path | dict[str, Any],
    *,
    unit_ref: str,
    lock_sha: str,
    identity_sha: str,
    root: str | Path | None,
) -> str:
    """P2 = alpha: consume the explicit binding, return the byte-level identity.

    Every link is verified before the value is used; an unusable binding never
    degrades into the legacy metadata fingerprint.

    The binding's ``hypothesis_mapping_fingerprint`` is deliberately NOT compared
    with the lock's legacy ``hypothesis_identity_fingerprint``: those are two
    different, already-recorded identities (the pre-2026-09-25 unit field vs the
    ACTIVE production mapping carried by the real measurement).  The mapping is
    verified where it is authoritative: the ResearchRun builder re-reads it from
    the registered mapping store.
    """
    from sigforge.application.research_dataset_identity_binding import (
        ResearchDatasetIdentityBindingError,
        binding_from_document,
        verify_binding,
    )

    try:
        document = binding_from_document(binding)
    except ResearchDatasetIdentityBindingError as exc:
        raise ResearchUnitResolutionError(
            f"DATASET_IDENTITY_BINDING_INVALID:{exc}"
        ) from exc
    ok, reasons = verify_binding(document, root=root)
    if not ok:
        raise ResearchUnitResolutionError(
            "DATASET_IDENTITY_BINDING_INVALID:" + ",".join(reasons)
        )
    for name, actual, expected in (
        ("research_unit_ref", unit_ref, document.get("research_unit_ref")),
        (
            "research_unit_lock_sha256",
            lock_sha,
            document.get("research_unit_lock_sha256"),
        ),
        (
            "research_unit_identity_sha256",
            identity_sha,
            document.get("research_unit_identity_sha256"),
        ),
    ):
        if actual != expected:
            raise ResearchUnitResolutionError(
                f"DATASET_IDENTITY_BINDING_{name.upper()}_MISMATCH"
            )
    return str(document.get("research_dataset_identity_fingerprint") or "")


def _economic_measurement_cost_ref(evaluation_contract: dict[str, Any]) -> str:
    """D-RC-02 [A2]: declared economic measurement contract identity -> canonical cost ref.

    The lock binds its cost semantics by identity instead of carrying numeric cost
    fields.  Fail-closed rules: the declared identity must be a hex64 fingerprint and
    must equal the canonical recomputation of
    ``economic_measurement_contract_payload()``; the payload must expose the expected
    cost semantics keys.  There is no fallback (never a legacy RG-05 cost, a hard-coded
    value, a filename, a zero-fill or a heuristic).
    """
    declared = str(evaluation_contract.get("economic_measurement_contract_identity") or "")
    if not declared:
        raise ResearchUnitResolutionError("COST_MODEL_REF_MISSING")
    if not is_hex64(declared):
        raise ResearchUnitResolutionError(
            "ECONOMIC_MEASUREMENT_CONTRACT_IDENTITY_MALFORMED"
        )
    from sigforge.contracts.bootstrap_measurement_dataset import (
        economic_measurement_contract_identity,
        economic_measurement_contract_payload,
    )

    if economic_measurement_contract_identity() != declared:
        raise ResearchUnitResolutionError(
            "ECONOMIC_MEASUREMENT_CONTRACT_IDENTITY_MISMATCH"
        )
    payload = economic_measurement_contract_payload()
    for key in ("cost_components", "net_bps_formula", "cost_missing_rule"):
        if not payload.get(key):
            raise ResearchUnitResolutionError(
                "ECONOMIC_MEASUREMENT_CONTRACT_SEMANTICS_MISSING"
            )
    return "economic-measurement-contract:" + declared


def _hypothesis_fingerprint(document: dict[str, Any]) -> str:
    explicit = str(document.get("hypothesis_identity_fingerprint") or "")
    if explicit:
        if not is_hex64(explicit):
            raise ResearchUnitResolutionError("HYPOTHESIS_FINGERPRINT_MALFORMED")
        return explicit
    payload = {
        key: document.get(key)
        for key in (
            "hypothesis_family_id",
            "factor_family_ids",
            "strategy_logic_fingerprint",
        )
    }
    if any(value is None for value in payload.values()):
        raise ResearchUnitResolutionError("HYPOTHESIS_FINGERPRINT_MISSING")
    return fingerprint(payload)


def _dataset_refs(document: dict[str, Any]) -> tuple[str, ...]:
    refs: list[str] = []
    for item in document.get("dataset_refs") or ():
        if not isinstance(item, dict):
            raise ResearchUnitResolutionError("DATASET_DECLARATION_MALFORMED")
        value = item.get("path") or item.get("ref")
        if not value or not str(value).strip():
            raise ResearchUnitResolutionError("DATASET_DECLARATION_MALFORMED")
        refs.append(str(value))
    return tuple(sorted(dict.fromkeys(refs)))


def _load_admission(path: Path) -> dict[str, Any]:
    # D-RC-02 [A1]: accept str | Path with identical semantics (no caller-typing
    # dependent behaviour, no schema or validation change).
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ResearchUnitResolutionError("ADMISSION_ARTIFACT_MALFORMED") from exc
    if not isinstance(document, dict):
        raise ResearchUnitResolutionError("ADMISSION_ARTIFACT_MALFORMED")
    return document


def _verify_admission_binding(lock: dict[str, Any], admission: dict[str, Any]) -> None:
    admission_sha = str(admission.get("admission_sha256") or "")
    if not is_hex64(admission_sha):
        raise ResearchUnitResolutionError("ADMISSION_FINGERPRINT_MISSING")
    expected = _artifact_fingerprint(
        {key: value for key, value in admission.items() if key != "admission_sha256"}
    )
    if expected != admission_sha:
        raise ResearchUnitResolutionError("ADMISSION_FINGERPRINT_MISMATCH")
    if admission.get("research_unit_id") != lock.get("research_unit_id"):
        raise ResearchUnitResolutionError("ADMISSION_UNIT_MISMATCH")
    declared = str(lock.get("admission_sha256") or "")
    if declared and declared != admission_sha:
        raise ResearchUnitResolutionError("ADMISSION_LOCK_BINDING_MISMATCH")


def _verify_dataset_files(refs: tuple[str, ...], root: Path) -> None:
    for ref in refs:
        if "/" not in ref and "\\" not in ref:
            continue
        candidate = root / Path(ref)
        if not candidate.is_file():
            raise ResearchUnitResolutionError(f"DATASET_FILE_MISSING:{ref}")


def _artifact_fingerprint(payload: dict[str, Any]) -> str:
    """Hash the governance artifact S3/S5 JSON form, including JSON numbers."""
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


# Research-unit layer binding surface (Step 1: zero-semantic-change public wrappers)
# Thin wrappers exposing the private verification semantics above to the
# application layer. Each delegates 1:1 to its private counterpart; no hash
# rule, comparison, or error string is reimplemented here. Governance
# artifacts only (admission.json and lock.json).


def artifact_fingerprint(payload: dict[str, Any]) -> str:
    """Governance artifact S3/S5 fingerprint (delegates to private helper)."""
    return _artifact_fingerprint(payload)


def verify_admission_binding(lock: dict[str, Any], admission: dict[str, Any]) -> None:
    """Admission self-hash plus unit match plus lock binding (delegates)."""
    _verify_admission_binding(lock, admission)


def build_identity_payload(document: dict[str, Any]) -> dict[str, Any]:
    """Tier-2 identity payload construction (delegates to private helper)."""
    return _identity_payload(document)


def load_admission_document(path: str | Path) -> dict[str, Any]:
    """Admission artifact loading (delegates to private helper)."""
    return _load_admission(Path(path))

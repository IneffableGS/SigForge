"""Explicit canonical ResearchUnit <-> byte-level DatasetIdentity binding.

Human Decision 2026-09-26 (``P2 = alpha``): the new canonical chain resolves the
unit's dataset binding to the **byte-level**
``DatasetIdentity.dataset_identity_fingerprint`` through an explicit, typed,
persisted, verifiable, append-only binding record.

There is no implicit bridge here.  Nothing maps a filename, timestamp, run id,
hypothesis, window or measurement outcome onto a fingerprint: the binding is only
accepted when it can be *recomputed* from the actual bytes, i.e. it proves

    ResearchUnit -> Dataset Declaration -> DatasetIdentity -> Lock
                 -> Procedure / Inclusion / Exclusion / Economic Contract

Fail-closed: a malformed record, a missing file, a byte mismatch, a recomputed
fingerprint mismatch or a non-canonical contract identity is an error, never a
fallback to the legacy metadata fingerprint.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    verify_dataset_identity,
)
from sigforge.contracts.bootstrap_measurement_dataset import (
    dataset_declaration_fingerprint,
    economic_measurement_contract_identity,
    exclusion_contract_identity,
    inclusion_contract_identity,
    procedure_identity,
)
from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    fingerprint,
    is_hex64,
)

BINDING_KIND = "research_dataset_identity_binding"
BINDING_FINGERPRINT_TARGET = "research_dataset_identity_binding_v1"
BINDING_VERSION = "research-dataset-identity-binding-v1"

REASON_MALFORMED = "BINDING_MALFORMED"
REASON_FIELD_MISSING = "BINDING_FIELD_MISSING"
REASON_CONTRACT_IDENTITY_MISMATCH = "BINDING_CONTRACT_IDENTITY_MISMATCH"
REASON_DATASET_BYTES_INVALID = "BINDING_DATASET_BYTES_INVALID"
REASON_DATASET_IDENTITY_MISMATCH = "BINDING_DATASET_IDENTITY_MISMATCH"
REASON_DECLARATION_MISMATCH = "BINDING_DECLARATION_MISMATCH"

_HEX64_FIELDS = (
    "research_unit_lock_sha256",
    "research_unit_identity_sha256",
    "hypothesis_mapping_fingerprint",
    "measurement_dataset_declaration_fingerprint",
    "research_dataset_declaration_fingerprint",
    "research_dataset_identity_fingerprint",
)

_DECLARATION_BINDING_FIELDS = (
    "research_unit_ref",
    "research_unit_lock_sha256",
    "research_unit_identity_sha256",
    "hypothesis_mapping_fingerprint",
    "procedure_identity",
    "inclusion_contract_identity",
    "exclusion_contract_identity",
    "economic_measurement_contract_identity",
)


class ResearchDatasetIdentityBindingError(RuntimeError):
    """Fail-closed binding error (machine-readable reason)."""


def _canonical_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _read_mapping(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - unreadable declaration is BLOCK
        raise ResearchDatasetIdentityBindingError(
            f"{REASON_DECLARATION_MISMATCH}:{path.as_posix()}"
        ) from exc
    if not isinstance(document, dict):
        raise ResearchDatasetIdentityBindingError(
            f"{REASON_DECLARATION_MISMATCH}:{path.as_posix()}"
        )
    return document


def build_binding(
    *,
    research_unit_ref: str,
    research_unit_lock_sha256: str,
    research_unit_identity_sha256: str,
    hypothesis_mapping_fingerprint: str,
    measurement_dataset_declaration_fingerprint: str,
    measurement_declaration_ref: str,
    identity_bearing_file: str,
    dataset_ref: str,
    dataset_window: Mapping[str, str],
    created_by: str,
    created_at_utc: str,
    provenance: Mapping[str, Any],
    root: Path | str | None = None,
    supersedes: str = "",
    applies_to: str = "",
) -> dict[str, Any]:
    """Compose the binding payload from the declaration bytes (no trust in callers)."""
    base = Path(root) if root is not None else Path(".")
    declaration_path = base / identity_bearing_file
    declaration = _read_mapping(declaration_path)
    identity = build_dataset_identity(
        dataset_ref=dataset_ref,
        files=[identity_bearing_file],
        lock_sha256=research_unit_lock_sha256,
        root=root,
        dataset_window=dict(dataset_window),
    )
    return {
        "fingerprint_target": BINDING_FINGERPRINT_TARGET,
        "version": BINDING_VERSION,
        "kind": BINDING_KIND,
        "research_unit_ref": canonical_identifier(
            research_unit_ref, field="research_unit_ref"
        ),
        "research_unit_lock_sha256": research_unit_lock_sha256,
        "research_unit_identity_sha256": research_unit_identity_sha256,
        "hypothesis_mapping_fingerprint": hypothesis_mapping_fingerprint,
        "measurement_dataset_declaration_fingerprint": (
            measurement_dataset_declaration_fingerprint
        ),
        "measurement_declaration_ref": measurement_declaration_ref,
        "research_dataset_declaration_fingerprint": dataset_declaration_fingerprint(
            declaration
        ),
        "research_dataset_identity_fingerprint": (
            identity.dataset_identity_fingerprint
        ),
        "dataset_ref": dataset_ref,
        "identity_bearing_files": [identity_bearing_file],
        "dataset_files": [
            {"path": entry.path, "sha256": entry.sha256, "bytes": entry.bytes}
            for entry in identity.files
        ],
        "dataset_sha256": identity.dataset_sha256,
        "dataset_window": {
            "first": canonical_timestamp(
                dataset_window["first"], field="dataset_window.first"
            ),
            "last": canonical_timestamp(
                dataset_window["last"], field="dataset_window.last"
            ),
        },
        "procedure_identity": procedure_identity(),
        "inclusion_contract_identity": inclusion_contract_identity(),
        "exclusion_contract_identity": exclusion_contract_identity(),
        "economic_measurement_contract_identity": (
            economic_measurement_contract_identity()
        ),
        "supersedes": supersedes,
        "applies_to": applies_to,
        "created_by": created_by,
        "created_at_utc": canonical_timestamp(created_at_utc, field="created_at_utc"),
        "provenance": dict(provenance),
    }


def binding_fingerprint(payload: Mapping[str, Any]) -> str:
    """Canonical binding fingerprint (the stored field never hashes itself)."""
    return fingerprint(
        {key: value for key, value in payload.items() if key != "binding_fingerprint"}
    )


def seal_binding(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return the payload with its ``binding_fingerprint`` recorded."""
    sealed = {key: value for key, value in payload.items() if key != "binding_fingerprint"}
    sealed["binding_fingerprint"] = binding_fingerprint(sealed)
    return sealed


def binding_bytes(payload: Mapping[str, Any]) -> bytes:
    """Canonical bytes of the persisted binding record (sealed form)."""
    return (_canonical_json(payload) + "\n").encode("utf-8")


def load_binding(path: str | Path) -> dict[str, Any]:
    """Read one persisted binding record and check kind + self fingerprint."""
    document = _read_mapping(Path(path))
    if document.get("kind") != BINDING_KIND:
        raise ResearchDatasetIdentityBindingError(f"{REASON_MALFORMED}:kind")
    declared = str(document.get("binding_fingerprint") or "")
    if not is_hex64(declared):
        raise ResearchDatasetIdentityBindingError(f"{REASON_FIELD_MISSING}:binding_fingerprint")
    if declared != binding_fingerprint(document):
        raise ResearchDatasetIdentityBindingError("BINDING_FINGERPRINT_MISMATCH")
    return document


def verify_binding(
    payload: Mapping[str, Any], *, root: Path | str | None = None
) -> tuple[bool, tuple[str, ...]]:
    """Recompute the whole chain from bytes; return ``(ok, reasons)``."""
    if not isinstance(payload, Mapping):
        return False, (REASON_MALFORMED,)
    reasons: list[str] = []
    required = (
        "fingerprint_target",
        "research_unit_ref",
        "dataset_ref",
        "measurement_declaration_ref",
        "identity_bearing_files",
        "dataset_files",
        "dataset_window",
        "created_by",
        "created_at_utc",
        "provenance",
        *_HEX64_FIELDS,
    )
    for key in required:
        if payload.get(key) in (None, "", (), [], {}):
            reasons.append(f"{REASON_FIELD_MISSING}:{key}")
    if reasons:
        return False, tuple(reasons)
    if payload.get("fingerprint_target") != BINDING_FINGERPRINT_TARGET:
        reasons.append(f"{REASON_MALFORMED}:fingerprint_target")
    for key in _HEX64_FIELDS:
        if not is_hex64(str(payload.get(key))):
            reasons.append(f"{REASON_MALFORMED}:{key}")
    if reasons:
        return False, tuple(reasons)

    for key, canonical in (
        ("procedure_identity", procedure_identity()),
        ("inclusion_contract_identity", inclusion_contract_identity()),
        ("exclusion_contract_identity", exclusion_contract_identity()),
        (
            "economic_measurement_contract_identity",
            economic_measurement_contract_identity(),
        ),
    ):
        if payload.get(key) != canonical:
            reasons.append(f"{REASON_CONTRACT_IDENTITY_MISMATCH}:{key}")

    files = tuple(
        str(item.get("path") or "")
        for item in payload.get("dataset_files") or ()
        if isinstance(item, Mapping)
    )
    bearing = tuple(str(item) for item in payload.get("identity_bearing_files") or ())
    if not files or not bearing:
        reasons.append(f"{REASON_MALFORMED}:dataset_files")
        return False, tuple(reasons)
    if files != bearing:
        reasons.append("BINDING_IDENTITY_FILES_NOT_MANIFEST")

    try:
        identity = build_dataset_identity(
            dataset_ref=str(payload["dataset_ref"]),
            files=list(files),
            lock_sha256=str(payload["research_unit_lock_sha256"]),
            root=root,
            dataset_window=dict(payload.get("dataset_window") or {}),
        )
    except Exception as exc:  # noqa: BLE001 - missing/unreadable bytes are BLOCK
        return False, (f"{REASON_DATASET_BYTES_INVALID}:{exc}",)
    bytes_ok, bytes_reasons = verify_dataset_identity(identity, root=root)
    if not bytes_ok:
        reasons.extend(f"{REASON_DATASET_BYTES_INVALID}:{item}" for item in bytes_reasons)
    if identity.dataset_sha256 != str(payload.get("dataset_sha256") or ""):
        reasons.append(f"{REASON_DATASET_IDENTITY_MISMATCH}:dataset_sha256")
    if identity.dataset_identity_fingerprint != str(
        payload.get("research_dataset_identity_fingerprint") or ""
    ):
        reasons.append(f"{REASON_DATASET_IDENTITY_MISMATCH}:dataset_identity_fingerprint")

    base = Path(root) if root is not None else Path(".")
    try:
        measurement = _read_mapping(base / str(payload["measurement_declaration_ref"]))
        declaration = _read_mapping(base / bearing[0])
    except ResearchDatasetIdentityBindingError as exc:
        return False, (*reasons, str(exc))
    if measurement.get("dataset_identity_fingerprint") != str(
        payload.get("measurement_dataset_declaration_fingerprint") or ""
    ):
        reasons.append(
            f"{REASON_DECLARATION_MISMATCH}:measurement_declaration_fingerprint"
        )
    if measurement.get("research_unit_ref") != str(payload.get("research_unit_ref") or ""):
        reasons.append(f"{REASON_DECLARATION_MISMATCH}:measurement_declaration_unit")

    if dataset_declaration_fingerprint(declaration) != str(
        payload.get("research_dataset_declaration_fingerprint") or ""
    ):
        reasons.append(f"{REASON_DECLARATION_MISMATCH}:key:research_declaration")
    for field in _DECLARATION_BINDING_FIELDS:
        if declaration.get(field) != payload.get(field):
            reasons.append(f"{REASON_DECLARATION_MISMATCH}:{field}")
    return (not reasons), tuple(reasons)


def binding_from_document(document: Any) -> dict[str, Any]:
    """Accept either an already-loaded mapping or a filesystem path."""
    if isinstance(document, Mapping):
        return dict(document)
    return load_binding(Path(str(document)))

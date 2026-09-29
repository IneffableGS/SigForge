"""Append-only, identity-keyed persistence for canonical AlphaEvidence."""

from __future__ import annotations

import json
import os
import tempfile
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from sigforge.application.canonical_research_measurement import (
    EVIDENCE_TYPE_DECLARED,
    _evidence_identity_for_measurement,
    measure_admitted_run,
)
from sigforge.contracts.canonical_serialization import is_hex64
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_validation import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    validate_alpha_evidence,
)


class AlphaEvidenceStoreError(RuntimeError):
    """Canonical AlphaEvidence persistence failed closed."""


@dataclass(frozen=True)
class StoredAlphaEvidence:
    evidence: AlphaEvidence
    identity: EvidenceIdentityV1
    record: dict[str, Any]
    path: Path


def _stable_evidence(evidence: AlphaEvidence | dict[str, Any]) -> dict[str, Any]:
    payload = asdict(evidence) if isinstance(evidence, AlphaEvidence) else deepcopy(evidence)
    payload.pop("validated_at", None)
    provenance = payload.get("provenance")
    if isinstance(provenance, dict):
        provenance.pop("validation_timestamp", None)
    return payload


def _stable_record(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "timestamp"}


class AlphaEvidenceStore:
    """Persist one immutable AlphaEvidence artifact per EvidenceIdentityV1."""

    def __init__(self, root: Path | str, *, run_root: Path | str) -> None:
        self._root = Path(root)
        self._run_root = Path(run_root)

    @property
    def root(self) -> Path:
        return self._root

    def _validate(
        self,
        *,
        record: dict[str, Any],
        evidence_payload: dict[str, Any],
        identity: EvidenceIdentityV1,
        run: ResearchRun,
    ) -> AlphaEvidence:
        try:
            if not run.has_admission_binding:
                raise ValueError("ResearchRun is unbound")
            if record.get("measurement_source") != "measured":
                raise ValueError("measurement source is not measured")
            if record.get("window_returns_source") != run.dataset_identity.dataset_ref:
                raise ValueError("evidence dataset reference does not match run")
            if record.get("hypothesis_id") != run.hypothesis_identity.research_hypothesis_ref:
                raise ValueError("evidence hypothesis does not match run")
            if record.get("evidence_type") != EVIDENCE_TYPE_DECLARED:
                raise ValueError("evidence type does not match producer")
            raw_horizon = record.get("horizon")
            if not isinstance(raw_horizon, str) or not raw_horizon.isdecimal():
                raise ValueError("evidence horizon is malformed")
            horizon = int(raw_horizon)
            trace_id = record.get("_evidence_trace_id")
            if not isinstance(trace_id, str) or not trace_id:
                raise ValueError("evidence trace is missing")

            validated = validate_alpha_evidence(
                record,
                hypothesis_id=run.hypothesis_identity.research_hypothesis_ref,
                tca_bps=PRODUCTION_CONSERVATIVE_TCA_BPS,
                expected_horizon=raw_horizon,
            )
            if validated is None or validated.sample_count != record.get("sample_n"):
                raise ValueError("AlphaEvidence validation failed")
            if _stable_evidence(validated) != _stable_evidence(evidence_payload):
                raise ValueError("stored AlphaEvidence differs from validated record")

            expected_identity = _evidence_identity_for_measurement(
                run,
                horizon_bars=horizon,
                sample_n=validated.sample_count,
                trace_id=trace_id,
            )
            if identity != expected_identity:
                raise ValueError("EvidenceIdentityV1 does not match run and record")
            return validated
        except AlphaEvidenceStoreError:
            raise
        except Exception as exc:  # noqa: BLE001 - all malformed evidence fails closed
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_TAMPERED") from exc

    def append(self, measurement: Any, *, run: ResearchRun) -> StoredAlphaEvidence:
        """Append one verified measurement; exact content is idempotent."""
        try:
            evidence_payload = asdict(measurement.evidence)
            record = dict(measurement.record)
            identity = measurement.identity
            if not isinstance(identity, EvidenceIdentityV1):
                raise ValueError("measurement identity is not canonical")
            self._validate(
                record=record,
                evidence_payload=evidence_payload,
                identity=identity,
                run=run,
            )
        except AlphaEvidenceStoreError:
            raise
        except Exception as exc:  # noqa: BLE001 - malformed writes fail closed
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_INVALID") from exc

        document = {
            "kind": "alpha_evidence",
            "version": 1,
            "identity_id": identity.identity_id,
            "identity": identity.model_dump(mode="json"),
            "evidence": evidence_payload,
            "record": record,
        }
        target = self._root / f"{identity.identity_id}.json"
        try:
            self._root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_STORE_WRITE_FAILED") from exc
        temporary_path: Path | None = None
        target_exists = False
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._root,
                prefix=f".{identity.identity_id}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary_path = Path(handle.name)
                json.dump(document, handle, sort_keys=True, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(temporary_path, target)
            except FileExistsError:
                target_exists = True
        except (OSError, TypeError, ValueError) as exc:
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_STORE_WRITE_FAILED") from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        if target_exists:
            existing = self.find_by_id(identity.identity_id, run=run)
            if (
                _stable_record(existing.record) == _stable_record(record)
                and _stable_evidence(existing.evidence) == _stable_evidence(evidence_payload)
            ):
                return existing
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_IDENTITY_CONFLICT")
        return self.find_by_id(identity.identity_id, run=run)

    def find_by_id(self, identity_id: str, *, run: ResearchRun) -> StoredAlphaEvidence:
        if not is_hex64(identity_id):
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_ID_INVALID")
        path = self._root / f"{identity_id}.json"
        if not path.is_file():
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_NOT_FOUND")
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if (
                not isinstance(document, dict)
                or document.get("kind") != "alpha_evidence"
                or document.get("version") != 1
                or document.get("identity_id") != identity_id
                or not isinstance(document.get("record"), dict)
                or not isinstance(document.get("evidence"), dict)
            ):
                raise ValueError("artifact envelope is malformed")
            identity = EvidenceIdentityV1.model_validate(document["identity"])
            if identity.identity_id != identity_id:
                raise ValueError("artifact identity key mismatch")
            evidence = self._validate(
                record=document["record"],
                evidence_payload=document["evidence"],
                identity=identity,
                run=run,
            )
            measured = measure_admitted_run(
                run=run,
                dataset_dir=self._run_root / "dataset",
                run_root=self._run_root,
                hypothesis_id=run.hypothesis_identity.research_hypothesis_ref,
                dataset_ref=run.dataset_identity.dataset_ref,
                persist_artifacts=False,
            )
            if (
                measured.identity != identity
                or _stable_record(measured.record) != _stable_record(document["record"])
                or _stable_evidence(measured.evidence) != _stable_evidence(evidence)
            ):
                raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_TAMPERED")
        except AlphaEvidenceStoreError:
            raise
        except Exception as exc:  # noqa: BLE001 - malformed artifacts fail closed
            raise AlphaEvidenceStoreError("ALPHA_EVIDENCE_STORE_CORRUPT") from exc
        return StoredAlphaEvidence(
            evidence=evidence,
            identity=identity,
            record=document["record"],
            path=path,
        )

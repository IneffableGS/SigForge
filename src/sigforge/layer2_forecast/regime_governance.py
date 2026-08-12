"""Sprint 24: regime / HMM detector governance.

Governs regime DETECTOR versions and evidence only. Never adds regime routing,
never changes forecast weights, never changes trading direction. HMM is a
registered engine_type slot that requires explicit evidence before it is
considered available (fail-closed; no pretend HMM).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.persistence.sqlite import connect


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


@dataclass(frozen=True)
class RegimeDetector:
    version: int
    engine_type: str
    params_fingerprint: str
    trained_on: str
    registered_by: str
    created_at: str
    detector_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "engine_type": self.engine_type,
            "params_fingerprint": self.params_fingerprint,
            "trained_on": self.trained_on,
            "registered_by": self.registered_by,
            "created_at": self.created_at,
            "detector_fingerprint": self.detector_fingerprint,
        }


@dataclass(frozen=True)
class RegimeEvidenceReport:
    detector_version: int
    engine_type: str
    dominant_regime: str
    confidence: float
    regime_probability: dict[str, float]
    transition_matrix_fingerprint: str | None = None
    simulated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "detector_version": self.detector_version,
            "engine_type": self.engine_type,
            "dominant_regime": self.dominant_regime,
            "confidence": float(self.confidence),
            "regime_probability": dict(self.regime_probability),
            "transition_matrix_fingerprint": self.transition_matrix_fingerprint,
            "simulated": bool(self.simulated),
        }


class RegimeModelRegistry:
    """Append-only detector + evidence ledger (INSERT + SELECT only)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._path)
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS regime_detectors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version INTEGER NOT NULL, engine_type TEXT NOT NULL,
                    params_fingerprint TEXT NOT NULL, trained_on TEXT NOT NULL,
                    registered_by TEXT NOT NULL, created_at TEXT NOT NULL,
                    detector_fingerprint TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS regime_evidence (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    detector_version INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL, created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def register(
        self,
        *,
        engine_type: str,
        params_fingerprint: str,
        trained_on: str,
        registered_by: str,
        created_at: str | None = None,
    ) -> RegimeDetector:
        if engine_type not in {"regime_engine_v2", "hmm"}:
            raise ValueError(f"unsupported engine_type: {engine_type}")
        core = {
            "engine_type": engine_type,
            "params_fingerprint": params_fingerprint,
            "trained_on": trained_on,
            "registered_by": registered_by,
        }
        fingerprint = hashlib.sha256(
            _canonical_json(core).encode("utf-8")
        ).hexdigest()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version "
                "FROM regime_detectors"
            ).fetchone()
            version = int(row["next_version"])
            detector = RegimeDetector(
                version=version,
                engine_type=engine_type,
                params_fingerprint=params_fingerprint,
                trained_on=trained_on,
                registered_by=registered_by,
                created_at=created_at or datetime.now(timezone.utc).isoformat(),
                detector_fingerprint=fingerprint,
            )
            conn.execute(
                """
                INSERT INTO regime_detectors
                    (version, engine_type, params_fingerprint, trained_on,
                     registered_by, created_at, detector_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    detector.version,
                    detector.engine_type,
                    detector.params_fingerprint,
                    detector.trained_on,
                    detector.registered_by,
                    detector.created_at,
                    detector.detector_fingerprint,
                ),
            )
            conn.commit()
        return detector

    def history(self) -> list[RegimeDetector]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM regime_detectors ORDER BY id ASC"
            ).fetchall()
        return [
            RegimeDetector(
                version=int(r["version"]),
                engine_type=r["engine_type"],
                params_fingerprint=r["params_fingerprint"],
                trained_on=r["trained_on"],
                registered_by=r["registered_by"],
                created_at=r["created_at"],
                detector_fingerprint=r["detector_fingerprint"],
            )
            for r in rows
        ]

    def latest(self) -> RegimeDetector | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM regime_detectors ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return RegimeDetector(
            version=int(row["version"]),
            engine_type=row["engine_type"],
            params_fingerprint=row["params_fingerprint"],
            trained_on=row["trained_on"],
            registered_by=row["registered_by"],
            created_at=row["created_at"],
            detector_fingerprint=row["detector_fingerprint"],
        )

    def record_evidence(
        self,
        detector_version: int,
        fingerprint: str,
        created_at: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO regime_evidence
                    (detector_version, fingerprint, created_at)
                VALUES (?, ?, ?)
                """,
                (
                    int(detector_version),
                    fingerprint,
                    created_at or datetime.now(timezone.utc).isoformat(),
                ),
            )
            conn.commit()

    def evidence_for(self, detector_version: int) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT fingerprint FROM regime_evidence "
                "WHERE detector_version = ? ORDER BY id ASC",
                (int(detector_version),),
            ).fetchall()
        return [str(r["fingerprint"]) for r in rows]


def emit_regime_evidence_envelope(
    report: RegimeEvidenceReport,
    *,
    evidence_dir: str | Path,
    produced_at: str | None = None,
) -> str:
    """Write a regime_evidence envelope (advisory; scope=system)."""
    from sigforge.contracts.evidence_envelope import make_envelope
    from sigforge.layer7_evolution.promotion.evidence import write_evidence_envelope

    envelope = make_envelope(
        model_id="",
        manifest_fingerprint="",
        evidence_name="regime_evidence",
        stage="system",
        scope="system",
        data=report.to_dict(),
        research_only=report.simulated,
        produced_at=produced_at,
    )
    path = write_evidence_envelope(envelope, evidence_dir)
    payload = json.loads(path.read_text(encoding="utf-8"))
    return str(payload["envelope_fingerprint"])


@dataclass(frozen=True)
class RegimeGovernanceStatus:
    available: bool
    latest_available: bool
    latest: RegimeDetector | None
    evidence_count: int
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "latest_available": self.latest_available,
            "latest": self.latest.to_dict() if self.latest is not None else None,
            "evidence_count": self.evidence_count,
            "reasons": list(self.reasons),
        }


def build_regime_governance_status(
    registry: RegimeModelRegistry,
) -> RegimeGovernanceStatus:
    latest = registry.latest()
    reasons: list[str] = []
    if latest is None:
        return RegimeGovernanceStatus(
            available=False,
            latest_available=False,
            latest=None,
            evidence_count=0,
            reasons=("no regime detector registered",),
        )
    evidence = registry.evidence_for(latest.version)
    latest_available = bool(evidence)
    if latest.engine_type == "hmm" and not evidence:
        reasons.append("hmm detector registered without evidence (fail-closed)")
    elif not evidence:
        reasons.append("latest detector has no evidence")
    return RegimeGovernanceStatus(
        available=latest_available,
        latest_available=latest_available,
        latest=latest,
        evidence_count=len(evidence),
        reasons=tuple(reasons),
    )

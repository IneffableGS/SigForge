"""Pre-LOCK exploration accounting (Multiplicity Option A ledger).

Exploratory hypothesis search (feature/threshold/direction/horizon/estimator /
conditional-return checks) is legal pre-LOCK only when every attempt - success
or failure - is recorded and counted under the existing MultiplicityStatus
semantics from research.governance. Exploration records never produce formal
Alpha / net edge / CI / certification evidence; formal names are rejected.

Ledger: append-only JSONL next to an optional lock marker. Once lock.json
exists (LOCK reached), exploration append fails closed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from sigforge.layer7_evolution.research.governance import MultiplicityStatus

_FORBIDDEN_FORMAL_NAMES = (
    "net_edge",
    "ci_low",
    "ci_high",
    "alpha",
    "certified",
    "candidate",
    "strategy_authority",
)


class ExplorationLockedError(RuntimeError):
    """Exploration is closed once the unit is LOCKed."""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_parameter_names(mapping: dict[str, Any], *, scope: str) -> None:
    lowered = {str(k).lower(): k for k in mapping}
    for forbidden in _FORBIDDEN_FORMAL_NAMES:
        if forbidden in lowered:
            raise ValueError(
                f"{scope} must not carry formal name {lowered[forbidden]!r} "
                "(exploratory result is not formal evidence)"
            )


@dataclass(frozen=True)
class ExplorationRecord:
    """One exploratory attempt under Multiplicity Option A accounting."""

    exploration_id: str
    unit_id: str
    utc_day: str
    description: str
    outcome: Literal["SUCCESS", "FAILED", "RECORDED"]
    tests_conducted: int = 1
    parameters: dict[str, Any] = None  # type: ignore[assignment]
    exploratory_stat: dict[str, Any] = None  # type: ignore[assignment]
    created_at_utc: str = ""
    exploration_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.exploration_id or not self.unit_id:
            raise ValueError("exploration_id and unit_id must not be empty")
        if self.tests_conducted < 1:
            raise ValueError("tests_conducted must be >= 1")
        if self.outcome not in ("SUCCESS", "FAILED", "RECORDED"):
            raise ValueError(f"invalid outcome: {self.outcome!r}")
        parameters = self.parameters if self.parameters is not None else {}
        exploratory_stat = (
            self.exploratory_stat if self.exploratory_stat is not None else {}
        )
        _check_parameter_names(parameters, scope="parameters")
        _check_parameter_names(exploratory_stat, scope="exploratory_stat")
        stat_kind = exploratory_stat.get("stat_kind")
        if stat_kind is not None and stat_kind != "EXPLORATORY":
            raise ValueError(
                "pre-LOCK statistics must be marked stat_kind=EXPLORATORY, "
                f"got {stat_kind!r}"
            )
        if not self.created_at_utc:
            object.__setattr__(
                self, "created_at_utc", datetime.now(timezone.utc).isoformat()
            )
        if not self.exploration_fingerprint:
            object.__setattr__(
                self, "exploration_fingerprint", self._compute_fingerprint()
            )

    @property
    def kind(self) -> str:
        return "EXPLORATION"

    def _canonical_content(self) -> str:
        payload = {
            k: v
            for k, v in asdict(self).items()
            if k not in ("created_at_utc", "exploration_fingerprint")
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def _compute_fingerprint(self) -> str:
        return _sha256(self._canonical_content())

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            **asdict(self),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExplorationRecord":
        return cls(**payload)


def append_exploration(
    record: ExplorationRecord,
    ledger_path: str | Path,
    *,
    lock_marker: str | Path | None = None,
) -> Path:
    """Append one exploration attempt; fail closed once LOCKed."""
    path = Path(ledger_path)
    marker = (
        Path(lock_marker)
        if lock_marker is not None
        else path.parent / "lock.json"
    )
    if marker.exists():
        raise ExplorationLockedError(
            f"exploration closed after LOCK marker exists: {marker}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record.to_dict(), sort_keys=True) + "\n")
    return path


def _read_all(path: str | Path, *, require_provenance: bool = False) -> list[dict[str, Any]]:
    ledger = Path(path)
    if not ledger.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        body = json.loads(line)
        if not isinstance(body, dict):
            raise ValueError("expected exploration record")
        if require_provenance and (
            body.get("kind") != "EXPLORATION" or not body.get("exploration_fingerprint")
            or type(body.get("tests_conducted")) is not int
            or not isinstance(body.get("parameters"), dict)
            or not isinstance(body.get("exploration_id"), str)
            or not isinstance(body.get("unit_id"), str)
        ):
            raise ValueError("missing trial provenance")
        body.pop("kind", None)
        record = ExplorationRecord(**body)
        if record.exploration_fingerprint != record._compute_fingerprint():
            raise ValueError(f"exploration record fingerprint mismatch: {line}")
        rows.append(record.to_dict())
    return rows


def prior_trials_for_kind(ledger_path: Path, kind: str, record_id: str) -> int | None:
    """Read one verified ledger snapshot. A retry after append has ambiguous provenance."""
    seen: set[str] = set()
    prior = 0
    for row in _read_all(ledger_path, require_provenance=True):
        params = row["parameters"]
        if row["exploration_id"] in seen or record_id in (row["unit_id"], params.get("record_id")):
            return None
        seen.add(row["exploration_id"])
        if not isinstance(params.get("kind"), str) or not params["kind"].strip():
            return None
        if params["kind"] == kind:
            prior += row["tests_conducted"]  # FAILED is an attempt too.
    return prior or None


def exploration_summary(ledger_path: str | Path) -> dict[str, int | str | None]:
    rows = _read_all(ledger_path)
    tests = sum(int(row.get("tests_conducted") or 0) for row in rows)
    successes = sum(
        1 for row in rows if row.get("outcome") == "SUCCESS"
    )
    failures = sum(1 for row in rows if row.get("outcome") == "FAILED")
    return {
        "entries": len(rows),
        "tests_conducted": tests,
        "successes": successes,
        "failures": failures,
    }


def build_multiplicity_status(ledger_path: str | Path) -> MultiplicityStatus:
    """LOCK-time Option A accounting: total exploratory tests conducted."""
    summary = exploration_summary(ledger_path)
    return MultiplicityStatus(tests_conducted=int(summary["tests_conducted"]))

"""Pre-LOCK Discovery Observation evidence (research plane only).

One immutable, per-UTC-day record of market-data / data-quality facts for a
Discovery unit. It is OBSERVATION, never Alpha: the model deliberately has no
direction, net edge, CI, signal, hypothesis, certification or strategy
fields, and this module must never import certification/execution planes.

Immutable persistence: one JSON file per UTC day, refuse-overwrite, canonical
sha256 fingerprint verified on load (fail-closed on tamper).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_UTC_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FORBIDDEN_KEYS = (
    "alpha",
    "net_edge",
    "ci_low",
    "ci_high",
    "direction",
    "certified",
    "candidate",
    "strategy_authority",
    "signal",
    "hypothesis",
)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_no_formal_names(mapping: dict[str, Any], *, scope: str) -> None:
    lowered = {str(k).lower(): v for k, v in mapping.items()}
    for forbidden in _FORBIDDEN_KEYS:
        if forbidden in lowered:
            raise ValueError(
                f"{scope} must not carry formal name {forbidden!r} "
                "(pre-LOCK observation is not Alpha)"
            )


@dataclass(frozen=True)
class DiscoveryObservation:
    """One immutable Discovery observation day record (OBSERVATION only)."""

    utc_day: str
    unit_id: str
    symbol: str
    source: str
    window_start: str
    window_end: str
    raw_message_count: int
    observed_coverage: float | None
    completeness: float | None
    first_ts: str
    last_ts: str
    heartbeat_status: str
    reconnect_attempts: int
    clock_status: str
    data_integrity_status: str
    source_config_contract_fingerprint: str
    raw_evidence_ref: str
    status: str = "OBSERVATION"
    expected_coverage: float | None = None
    descriptive_stats: dict[str, float | int | str | None] = field(
        default_factory=dict
    )
    created_at_utc: str = ""
    observation_fingerprint: str = ""

    def __post_init__(self) -> None:
        if _UTC_DAY_RE.fullmatch(self.utc_day) is None:
            raise ValueError(f"utc_day must be YYYY-MM-DD: {self.utc_day!r}")
        for name in ("unit_id", "symbol", "source", "raw_evidence_ref"):
            if not getattr(self, name):
                raise ValueError(f"{name} must not be empty")
        if self.status != "OBSERVATION":
            raise ValueError("pre-LOCK observation status must be OBSERVATION")
        if self.raw_message_count < 0 or self.reconnect_attempts < 0:
            raise ValueError("counts must be non-negative")
        for label, value in (
            ("observed_coverage", self.observed_coverage),
            ("expected_coverage", self.expected_coverage),
            ("completeness", self.completeness),
        ):
            if value is not None and not (0.0 <= value <= 1.0):
                raise ValueError(f"{label} must be in [0, 1]")
        _check_no_formal_names(self.descriptive_stats, scope="descriptive_stats")
        if not self.created_at_utc:
            object.__setattr__(
                self, "created_at_utc", datetime.now(timezone.utc).isoformat()
            )
        if not self.observation_fingerprint:
            object.__setattr__(
                self, "observation_fingerprint", self._compute_fingerprint()
            )

    @property
    def kind(self) -> str:
        return "DISCOVERY_OBSERVATION"

    def _canonical_content(self) -> str:
        payload = {
            k: v
            for k, v in asdict(self).items()
            if k not in ("created_at_utc", "observation_fingerprint")
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def _compute_fingerprint(self) -> str:
        return _sha256(self._canonical_content())

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            **asdict(self),
        }


def build_discovery_observation(**facts: Any) -> DiscoveryObservation:
    """Build an immutable observation from daily data-quality facts."""
    return DiscoveryObservation(**facts)


def write_discovery_observation(
    record: DiscoveryObservation, root: str | Path
) -> Path:
    """Write one immutable per-day observation file; refuse overwrite."""
    target_dir = Path(root) / "discovery_observations"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{record.utc_day}.json"
    if target.exists():
        raise FileExistsError(
            f"refusing to overwrite immutable discovery observation: {target}"
        )
    target.write_text(
        json.dumps(record.to_dict(), indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    load_discovery_observation(target)  # verify before returning
    return target


def load_discovery_observation(path: str | Path) -> DiscoveryObservation:
    """Load and verify the canonical fingerprint; tamper fails closed."""
    body = json.loads(Path(path).read_text(encoding="utf-8"))
    body.pop("kind", None)
    record = DiscoveryObservation(**body)
    if record.observation_fingerprint != record._compute_fingerprint():
        raise ValueError(f"discovery observation fingerprint mismatch: {path}")
    return record

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from sigforge.governance.model import GovernanceError


class GovernanceConfigError(GovernanceError):
    """Invalid or incomplete governance configuration."""


_REQUIRED = {
    "version",
    "checks_enabled",
    "frozen_paths",
    "exceptions",
    "live_profiles",
    "thresholds",
    "coverage",
    "inputs",
    "architecture_baseline",
}


@dataclass(frozen=True)
class ExceptionRecord:
    check_id: str
    approved_id: str
    reason: str
    approved_at: str
    approver: str
    paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class BaselineEdge:
    src: str
    dst: str
    reason: str
    owner: str
    approved_id: str


@dataclass(frozen=True)
class ArchitectureBaseline:
    generated_at: str | None
    approved_at: str | None
    edges: tuple[BaselineEdge, ...]


@dataclass(frozen=True)
class ImportCycleCeiling:
    """Human Gate approved ceiling for the largest import cycle (strongly connected
    component of packages); it may only be lowered."""

    max_largest_scc_size: int
    approved_id: str
    approved_at: str


@dataclass(frozen=True)
class GovernanceConfig:
    version: int
    checks_enabled: dict[str, bool]
    frozen_paths: tuple[str, ...]
    exceptions: tuple[ExceptionRecord, ...]
    live_profiles: tuple[str, ...]
    thresholds: dict[str, float]
    coverage: dict[str, Any]
    inputs: dict[str, str]
    architecture_baseline: ArchitectureBaseline
    import_cycle_ceiling: ImportCycleCeiling | None = None

    @classmethod
    def load(cls, path: str | Path) -> "GovernanceConfig":
        path = Path(path)
        if not path.is_file():
            raise GovernanceConfigError(f"governance config missing: {path}")
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        missing = _REQUIRED - set(raw)
        if missing:
            raise GovernanceConfigError(f"config missing keys: {sorted(missing)}")
        if not isinstance(raw["checks_enabled"], dict) or not all(
            isinstance(v, bool) for v in raw["checks_enabled"].values()
        ):
            raise GovernanceConfigError("checks_enabled must map to booleans")
        if not raw["frozen_paths"]:
            raise GovernanceConfigError("frozen_paths must not be empty")
        exceptions = tuple(
            _parse_exception(item, i) for i, item in enumerate(raw["exceptions"])
        )
        baseline = _parse_baseline(raw["architecture_baseline"])
        return cls(
            version=int(raw["version"]),
            checks_enabled=dict(raw["checks_enabled"]),
            frozen_paths=tuple(str(p) for p in raw["frozen_paths"]),
            exceptions=exceptions,
            live_profiles=tuple(str(p) for p in raw["live_profiles"]),
            thresholds={str(k): float(v) for k, v in raw["thresholds"].items()},
            coverage=dict(raw["coverage"]),
            inputs={str(k): str(v) for k, v in raw["inputs"].items()},
            architecture_baseline=baseline,
            import_cycle_ceiling=_parse_cycle_ceiling(raw.get("import_cycle_ceiling")),
        )


def _parse_exception(item: Any, index: int) -> ExceptionRecord:
    if not isinstance(item, dict):
        raise GovernanceConfigError(f"exception[{index}] must be a mapping")
    for key in ("check_id", "approved_id", "reason", "approved_at", "approver"):
        if not item.get(key):
            raise GovernanceConfigError(
                f"exception[{index}] missing required field: {key}"
            )
    try:
        datetime.fromisoformat(str(item["approved_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise GovernanceConfigError(
            f"exception[{index}] approved_at not ISO8601: {item['approved_at']}"
        ) from exc
    return ExceptionRecord(
        check_id=str(item["check_id"]),
        approved_id=str(item["approved_id"]),
        reason=str(item["reason"]),
        approved_at=str(item["approved_at"]),
        approver=str(item["approver"]),
        paths=tuple(str(p) for p in (item.get("paths") or [])),
    )


def _parse_cycle_ceiling(item: Any) -> ImportCycleCeiling | None:
    if item is None:
        return None
    if not isinstance(item, dict):
        raise GovernanceConfigError("import_cycle_ceiling must be a mapping")
    for key in ("max_largest_scc_size", "approved_id", "approved_at"):
        if item.get(key) in (None, ""):
            raise GovernanceConfigError(
                f"import_cycle_ceiling missing required field: {key} (Human Gate required)"
            )
    try:
        datetime.fromisoformat(str(item["approved_at"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise GovernanceConfigError(
            f"import_cycle_ceiling approved_at not ISO8601: {item['approved_at']}"
        ) from exc
    return ImportCycleCeiling(
        max_largest_scc_size=int(item["max_largest_scc_size"]),
        approved_id=str(item["approved_id"]),
        approved_at=str(item["approved_at"]),
    )


def _parse_baseline(item: Any) -> ArchitectureBaseline:
    if not isinstance(item, dict):
        raise GovernanceConfigError("architecture_baseline must be a mapping")
    edges = tuple(_parse_edge(e, i) for i, e in enumerate(item.get("edges") or []))
    if edges and not item.get("approved_at"):
        raise GovernanceConfigError(
            "architecture_baseline has edges but no approved_at (Human Gate required)"
        )
    return ArchitectureBaseline(
        generated_at=item.get("generated_at"),
        approved_at=item.get("approved_at"),
        edges=edges,
    )


def _parse_edge(item: Any, index: int) -> BaselineEdge:
    if not isinstance(item, dict):
        raise GovernanceConfigError(f"baseline edge[{index}] must be a mapping")
    for key in ("src", "dst", "reason", "owner", "approved_id"):
        if not item.get(key):
            raise GovernanceConfigError(
                f"baseline edge[{index}] missing required field: {key}"
            )
    return BaselineEdge(
        src=str(item["src"]),
        dst=str(item["dst"]),
        reason=str(item["reason"]),
        owner=str(item["owner"]),
        approved_id=str(item["approved_id"]),
    )

"""Runtime disk watermark for the research bookTicker collector (fail-closed).

Two distinct concepts (never conflated):

1. **System disk watermark** - fraction of the drive that is used,
   ``used / (used + free)``.  This is a machine-level storage safety gate.
2. **Research storage budget** - bytes used under the research root vs the
   unit's allocatable budget (~22 GB per the Binding Contract).  The budget
   is NOT the disk capacity.

States (both scopes):

    SAFE            (< 70% used)
    WARNING         (>= 70% used; warn, keep writing)
    THROTTLE / STOP (>= 85% used; stop writing new evidence)
    PAUSED          (>= 95% used; stop writing new evidence)

The collector NEVER deletes evidence: this module only classifies usage and
fails closed by raising :class:`StorageWatermarkError` when writes are not
allowed.  There is no deletion path of any kind in this module or the
collector.
"""

from __future__ import annotations

import shutil
from pathlib import Path

WARNING_FRACTION = 0.70
THROTTLE_FRACTION = 0.85
PAUSED_FRACTION = 0.95
GB = 1024.0 ** 3


class StorageWatermarkError(RuntimeError):
    """Fail-closed signal: evidence writes are paused for storage safety."""


def classify(fraction: float) -> str:
    """Classify a used-capacity fraction into a watermark state."""
    if fraction >= PAUSED_FRACTION:
        return "PAUSED"
    if fraction >= THROTTLE_FRACTION:
        return "THROTTLE"
    if fraction >= WARNING_FRACTION:
        return "WARNING"
    return "SAFE"


def write_allowed(state: str) -> bool:
    """SAFE and WARNING may write; THROTTLE/STOP and PAUSED may not."""
    return state in ("SAFE", "WARNING")


def _state(scope: str, used_gb: float, capacity_gb: float) -> dict:
    """Shared structured state builder for a watermark scope."""
    fraction = used_gb / capacity_gb if capacity_gb > 0 else float("inf")
    state = classify(fraction)
    return {
        "scope": scope,
        "state": state,
        "used_gb": round(float(used_gb), 4),
        "capacity_gb": round(float(capacity_gb), 4),
        "fraction": round(float(fraction), 6),
        "write_allowed": write_allowed(state),
        "alert": "critical" if state in ("THROTTLE", "PAUSED") else (
            "warning" if state == "WARNING" else "none"
        ),
        "auto_delete": False,
    }


def drive_state_from(used_gb: float, free_gb: float) -> dict:
    """System disk watermark from drive usage (used/(used+free))."""
    return _state("system_disk", used_gb, used_gb + free_gb)


def budget_state_from(used_budget_gb: float, budget_gb: float) -> dict:
    """Research storage budget watermark (root bytes vs allocatable budget)."""
    return _state("research_budget", used_budget_gb, budget_gb)


def _nearest_existing(path: str | Path) -> Path:
    """Nearest existing ancestor (disk_usage needs an existing path)."""
    p = Path(path)
    while not p.exists():
        parent = p.parent
        if parent == p:
            return p
        p = parent
    return p


def drive_usage(path: str | Path) -> tuple[float, float, float]:
    """(used_gb, free_gb, total_gb) for the filesystem containing ``path``."""
    usage = shutil.disk_usage(str(_nearest_existing(path)))
    total = usage.total / GB
    return (total - usage.free / GB), (usage.free / GB), total


def drive_state(path: str | Path) -> dict:
    """System disk watermark for the filesystem containing ``path``."""
    used, free, _ = drive_usage(path)
    return drive_state_from(used, free)


def research_budget_bytes_gb(path: str | Path) -> float:
    """Bytes used under the research root (GB); missing root counts as 0."""
    p = Path(path)
    if not p.exists():
        return 0.0
    total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return total / GB


def assert_writable(path: str | Path, capacity_gb: float | None = None) -> dict:
    """Fail-closed storage gate.

    - ``capacity_gb=None``: system disk watermark only.
    - ``capacity_gb`` set: additionally enforce the research storage budget
      (bytes under ``path`` vs the budget).  ``capacity_gb`` is the research
      budget, never the disk capacity.

    Never deletes anything.  Raising stops the collector without touching
    existing evidence (WORM semantics preserved).
    """
    system = drive_state(path)
    if not system["write_allowed"]:
        raise StorageWatermarkError(
            "collector storage watermark reached "
            f"{system['state']} on the system disk "
            f"(drive used {system['fraction']:.1%}). "
            "Evidence writes are stopped. "
            "NO AUTO-DELETE: the collector never deletes evidence; "
            "an operator/Human Gate must resolve capacity."
        )
    budget = None
    if capacity_gb is not None:
        budget = budget_state_from(research_budget_bytes_gb(path), capacity_gb)
        if not budget["write_allowed"]:
            raise StorageWatermarkError(
                "research storage budget watermark reached "
                f"{budget['state']} (root uses {budget['fraction']:.1%} of "
                f"budget {budget['capacity_gb']} GB). "
                "Evidence writes are stopped. "
                "NO AUTO-DELETE: the collector never deletes evidence; "
                "an operator/Human Gate must resolve capacity."
            )
    return {"system_disk": system, "research_budget": budget}

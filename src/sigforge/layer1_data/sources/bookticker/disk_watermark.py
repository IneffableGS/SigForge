"""Runtime disk watermark for the research bookTicker collector (fail-closed).

Contract (docs/research/2026-09-05-btc-only-current-data-contract-draft.md
section 18) defines allocatable local capacity ~22 GB and the states:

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


def check_capacity(used_gb: float, capacity_gb: float) -> dict:
    """Return a structured watermark state for ``used_gb`` of ``capacity_gb``."""
    fraction = used_gb / capacity_gb if capacity_gb > 0 else float("inf")
    state = classify(fraction)
    return {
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


def used_gb(path: str | Path) -> float:
    """Used bytes on the filesystem containing ``path`` (GB)."""
    usage = shutil.disk_usage(str(path))
    return (usage.total - usage.free) / GB


def assert_writable(path: str | Path, capacity_gb: float) -> dict:
    """Fail-closed storage gate: raise when the watermark forbids writes.

    Never deletes anything.  Raising stops the collector without touching
    existing evidence (WORM semantics preserved).
    """
    state = check_capacity(used_gb(path), capacity_gb)
    if not state["write_allowed"]:
        raise StorageWatermarkError(
            "collector storage watermark reached "
            f"{state['state']} (used {state['fraction']:.1%} of "
            f"{state['capacity_gb']} GB). Evidence writes are stopped. "
            "NO AUTO-DELETE: the collector never deletes evidence; "
            "an operator/Human Gate must resolve capacity."
        )
    return state

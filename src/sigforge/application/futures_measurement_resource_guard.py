"""Pre-order local-resource guard for the real measurement plane.

HG-1 Attempt #3 (#r5) filled its entry order and *then* failed with SQLITE_FULL
("database or disk is full"), because the host temp volume was full: the store, the
capture and the arrival-BBO binding all need local SQLite spill/journal space.  F3
flattened the position correctly, but the attempt was consumed with no sample.

This guard runs BEFORE any entry order (and before the bounded capture starts) and fails
closed when the local resources the measurement needs are obviously unusable:

* free space on the temp volume (SQLite spill files land there),
* temp-volume writability (a real write + fsync + delete probe),
* store-directory writability (SQLite must create its journal/WAL next to the store),
* the arrival-BBO store's SQLite health (``PRAGMA quick_check``) when it already exists.

It touches nothing on a venue, never consumes an attempt, and changes no contract:
BBO freshness, funding, F3, attempt consumption and EconomicSample semantics are untouched.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path

REASON_LOCAL_RESOURCE_UNAVAILABLE = "LOCAL_RESOURCE_UNAVAILABLE"

#: Minimum free space on the temp volume before a real measurement may start.
DEFAULT_MIN_FREE_BYTES = 256 * 1024 * 1024
#: Size of the real spill probe written to (and removed from) the temp volume.
RESOURCE_PROBE_BYTES = 1024 * 1024
_PROBE_NAME = ".sigforge-resource-probe"


class LocalResourceGuardError(RuntimeError):
    """Fail-closed local-resource error (message starts with a code)."""


@dataclass(frozen=True)
class LocalResourceReport:
    """Evidence of the pre-order resource check (values, never assumptions)."""

    temp_dir: str
    temp_free_bytes: int
    min_free_bytes: int
    temp_probe_bytes: int
    store_path: str
    store_dir: str
    store_dir_writable: bool
    store_checked: bool
    store_quick_check: str

    def to_payload(self) -> dict[str, object]:
        return {
            "temp_dir": self.temp_dir,
            "temp_free_bytes": self.temp_free_bytes,
            "min_free_bytes": self.min_free_bytes,
            "temp_probe_bytes": self.temp_probe_bytes,
            "store_path": self.store_path,
            "store_dir": self.store_dir,
            "store_dir_writable": self.store_dir_writable,
            "store_checked": self.store_checked,
            "store_quick_check": self.store_quick_check,
        }


def _probe_write(directory: Path, *, size_bytes: int, tag: str) -> None:
    """Write+fsync+delete one probe file; any failure means "not usable"."""
    probe = directory / f"{_PROBE_NAME}-{tag}-{os.getpid()}"
    try:
        with open(probe, "wb") as handle:
            handle.write(b"\0" * int(size_bytes))
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        try:
            probe.unlink()
        except OSError:
            pass


def guard_local_resources(
    *,
    store_path: str | Path,
    temp_dir: str | Path | None = None,
    min_free_bytes: int = DEFAULT_MIN_FREE_BYTES,
    probe_bytes: int = RESOURCE_PROBE_BYTES,
) -> LocalResourceReport:
    """Check local resources; raise :class:`LocalResourceGuardError` when unusable."""
    temp = Path(temp_dir or tempfile.gettempdir())
    try:
        free = int(shutil.disk_usage(str(temp)).free)
    except OSError as exc:
        raise LocalResourceGuardError(
            f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:TEMP_VOLUME_UNREADABLE:{exc}"
        ) from exc
    if free < int(min_free_bytes):
        raise LocalResourceGuardError(
            f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:TEMP_VOLUME_LOW:free={free}:"
            f"required={int(min_free_bytes)}"
        )
    try:
        _probe_write(temp, size_bytes=probe_bytes, tag="temp")
    except OSError as exc:
        raise LocalResourceGuardError(
            f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:TEMP_VOLUME_NOT_WRITABLE:{exc}"
        ) from exc

    store = Path(store_path)
    store_dir = store.parent
    try:
        store_dir.mkdir(parents=True, exist_ok=True)
        _probe_write(store_dir, size_bytes=1, tag="store")
    except OSError as exc:
        raise LocalResourceGuardError(
            f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:STORE_NOT_WRITABLE:{store_dir}:{exc}"
        ) from exc

    store_checked = store.is_file()
    quick_check = "ABSENT"
    if store_checked:
        try:
            with sqlite3.connect(f"file:{store.as_posix()}?mode=ro", uri=True) as conn:
                row = conn.execute("PRAGMA quick_check").fetchone()
        except sqlite3.Error as exc:
            raise LocalResourceGuardError(
                f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:STORE_INTEGRITY_UNREADABLE:{exc}"
            ) from exc
        quick_check = str(row[0] if row else "")
        if quick_check != "ok":
            raise LocalResourceGuardError(
                f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:STORE_INTEGRITY_FAILED:{quick_check}"
            )

    return LocalResourceReport(
        temp_dir=str(temp),
        temp_free_bytes=free,
        min_free_bytes=int(min_free_bytes),
        temp_probe_bytes=int(probe_bytes),
        store_path=str(store),
        store_dir=str(store_dir),
        store_dir_writable=True,
        store_checked=bool(store_checked),
        store_quick_check=quick_check,
    )

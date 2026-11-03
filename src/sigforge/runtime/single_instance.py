"""Single-instance protection for long-running runtimes.

The lock lives inside the runtime data directory, so it is naturally scoped
per data-dir: two ``serve`` / ``serve-trading`` processes pointed at the same
data directory must never run concurrently (they would race on the same
SQLite databases, heartbeat and audit files).

Safety properties (Production Hardening P1-2):
  * refusal is fail-closed: an unparsable lock is NOT silently broken;
  * a lock held by a live PID is never broken;
  * stale locks (dead PID, or a PID reused by a process created after the
    lock was written) are replaced atomically;
  * concurrent acquisition races converge to exactly one winner.

The lock is observability/orchestration state only: it never gates, blocks or
mutates execution / risk / safety / truth state.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOCK_FILE_NAME = ".sigforge_runtime.lock"
_UNPARSEABLE_STALE_AFTER_SEC = 60
_HEARTBEAT_MAX_AGE_SEC = 60
# Clock / serialization slack when comparing process creation to the lock write.
_PID_REUSE_TOLERANCE_SEC = 5


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pid_alive(pid: int) -> bool:
    """Best-effort process liveness check (psutil primary, os.kill fallback)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        import psutil  # type: ignore

        return psutil.pid_exists(pid)
    except Exception:  # noqa: BLE001 - fall back to os.kill probe
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False


def _pid_reused_since(pid: int, started_at: Any) -> bool:
    """True when ``pid`` is now a process created after the lock was written.

    The lock is written after its owner process starts, so a live process whose
    creation time is later than the lock's ``started_at`` cannot be the owner:
    the owner died without releasing and the OS reused its PID (e.g. after a
    reboot). Any probe failure returns False (keep the lock: fail-closed).
    """
    if not isinstance(started_at, str):
        return False
    try:
        import psutil  # type: ignore

        created = datetime.fromtimestamp(psutil.Process(pid).create_time(), tz=timezone.utc)
        locked = datetime.fromisoformat(started_at)
        if locked.tzinfo is None:
            locked = locked.replace(tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001 - missing psutil / AccessDenied / bad timestamp
        return False
    return (created - locked).total_seconds() > _PID_REUSE_TOLERANCE_SEC


def read_lock(data_dir: str | Path) -> dict[str, Any] | None:
    """Read the lock file (None when absent or unparsable)."""
    path = Path(data_dir) / LOCK_FILE_NAME
    if not path.exists():
        return None
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return None
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return None
        return payload
    except (OSError, ValueError):
        return None


class SingleInstanceLock:
    """Per-data-dir exclusive runtime lock (O_EXCL create + stale recovery)."""

    def __init__(self, data_dir: str | Path, *, runtime: str = "serve") -> None:
        self.data_dir = Path(data_dir)
        self.runtime = runtime
        self.lock_path = self.data_dir / LOCK_FILE_NAME
        self._instance_id = uuid.uuid4().hex[:12]
        self._acquired = False

    @property
    def instance_id(self) -> str:
        return self._instance_id

    def _payload(self) -> dict[str, Any]:
        return {
            "pid": os.getpid(),
            "instance_id": self._instance_id,
            "runtime": self.runtime,
            "data_dir": str(self.data_dir.resolve()),
            "started_at": _now_iso(),
        }

    def _write_exclusive(self) -> bool:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(
                self.lock_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o644,
            )
        except FileExistsError:
            return False
        try:
            os.write(fd, json.dumps(self._payload(), ensure_ascii=False).encode("utf-8"))
        finally:
            os.close(fd)
        self._acquired = True
        return True

    def _is_stale(self, payload: dict[str, Any] | None) -> bool:
        """A lock is stale only when its owner PID is provably dead or reused."""

        if payload is None:
            # Unparsable / empty lock: fail-closed unless it is old enough that
            # a crashed writer can be safely discarded.
            try:
                age = time.time() - self.lock_path.stat().st_mtime
            except OSError:
                return True
            return age > _UNPARSEABLE_STALE_AFTER_SEC
        pid = payload.get("pid")
        if not isinstance(pid, int) or pid <= 0:
            return True
        return not _pid_alive(pid) or _pid_reused_since(pid, payload.get("started_at"))

    def _heartbeat_owner_pid(self) -> int | None:
        """PID of a live process whose heartbeat file claims the data dir.

        Secondary guard for runtimes that predate the lock file: a fresh,
        live heartbeat is treated as ownership evidence even when no lock
        file exists (or the lock file is stale from a crashed predecessor).
        """

        hb = self.data_dir / "health" / "sigforge_heartbeat.json"
        try:
            payload = json.loads(hb.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        pid = payload.get("pid")
        if not isinstance(pid, int) or pid <= 0:
            return None
        try:
            last = datetime.fromisoformat(payload["last_heartbeat_at"])
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - last).total_seconds()
        except (KeyError, TypeError, ValueError):
            age = float("inf")
        if age > _HEARTBEAT_MAX_AGE_SEC:
            return None
        return pid

    def acquire(self) -> bool:
        """Acquire the runtime lock. Returns True only for the winner."""

        if self._acquired:
            return True
        for _ in range(3):
            owner_pid = self._heartbeat_owner_pid()
            if owner_pid is not None and owner_pid != os.getpid() and _pid_alive(owner_pid):
                # A live heartbeat owns this data dir even without a lock file.
                return False
            if self._write_exclusive():
                return True
            payload = read_lock(self.data_dir)
            if payload is not None and payload.get("instance_id") == self._instance_id:
                # Re-entrant acquisition by the same owner in this process.
                self._acquired = True
                return True
            if self._is_stale(payload):
                try:
                    self.lock_path.unlink()
                except OSError:
                    pass
                continue  # retry exclusive create
            return False
        return False

    def release(self) -> None:
        """Release the lock only when we still own it."""

        if not self._acquired:
            return
        try:
            payload = read_lock(self.data_dir)
            if payload is not None and payload.get("instance_id") == self._instance_id:
                self.lock_path.unlink()
        finally:
            self._acquired = False

    def holder(self) -> dict[str, Any] | None:
        return read_lock(self.data_dir)


def lock_summary(payload: dict[str, Any] | None) -> str:
    if payload is None:
        return "unknown"
    return (
        f"pid={payload.get('pid')} instance={payload.get('instance_id')} "
        f"runtime={payload.get('runtime')} started_at={payload.get('started_at')}"
    )

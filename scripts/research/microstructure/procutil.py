"""Research-only process / JSON helpers for the Phase 13 supervisor chain.

No production, execution, OMS or Layer5 imports; data collection only.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259
# Windows sharing violations: another process holds the file open (a reader
# racing an atomic replace). Transient by nature.
TRANSIENT_WINERRORS = (5, 32)  # ERROR_ACCESS_DENIED, ERROR_SHARING_VIOLATION
TRANSIENT_RETRY_ATTEMPTS = 6
TRANSIENT_RETRY_BASE_DELAY_SEC = 0.05


def _is_transient_share_error(exc: BaseException) -> bool:
    if isinstance(exc, PermissionError):
        return True
    return getattr(exc, "winerror", None) in TRANSIENT_WINERRORS


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_ts(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp; return None when unusable."""
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def age_seconds(value: str | None, now: datetime) -> float | None:
    parsed = parse_ts(value)
    if parsed is None:
        return None
    return (now - parsed).total_seconds()


def read_json(path: Path) -> dict | None:
    """Read a status file; a transient sharing violation is retried.

    Returning None for a *transient* failure would look like "file missing" to
    the watchdog and could trigger a spurious recovery.
    """
    for attempt in range(TRANSIENT_RETRY_ATTEMPTS):
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except json.JSONDecodeError:
            return None
        except OSError as exc:
            if not _is_transient_share_error(exc):
                return None
            if attempt < TRANSIENT_RETRY_ATTEMPTS - 1:
                time.sleep(TRANSIENT_RETRY_BASE_DELAY_SEC * (attempt + 1))
                continue
            return None
        return payload if isinstance(payload, dict) else None
    return None


def write_json(path: Path, payload: dict) -> None:
    """Atomic-ish write so a reader never sees a half-written status file.

    Windows can reject ``os.replace`` with ERROR_ACCESS_DENIED (WinError 5)
    while a reader holds the destination open. Incident 2026-09-13: that
    transient failure killed a live 48h window, so it is retried with backoff
    and, as a last resort, written directly — a status file must never be able
    to fail the collection window.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    for attempt in range(TRANSIENT_RETRY_ATTEMPTS):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:
            if not _is_transient_share_error(exc):
                raise
            if attempt == TRANSIENT_RETRY_ATTEMPTS - 1:
                break
            time.sleep(TRANSIENT_RETRY_BASE_DELAY_SEC * (attempt + 1))
    path.write_text(text, encoding="utf-8")
    try:
        tmp.unlink(missing_ok=True)
    except OSError:
        pass


def append_jsonl(path: Path, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def pid_alive(pid: int | None) -> bool | None:
    """Return True/False, or None when liveness cannot be determined."""
    if pid is None:
        return False
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, pid
            )
            if not handle:
                return True if ctypes.get_last_error() == 5 else False
            try:
                code = ctypes.c_ulong(0)
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return None
                return code.value == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001 - never fail the caller on probe errors
            return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:  # noqa: BLE001
        return None
    return True


def terminate_pid(pid: int | None, *, timeout: float = 10.0) -> bool:
    """Best-effort terminate of a process tree; True when it is no longer alive."""
    if pid_alive(pid) is not True:
        return True
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except Exception:  # noqa: BLE001
            pass
    else:
        try:
            os.kill(int(pid), 15)
        except OSError:
            pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pid_alive(pid) is not True:
            return True
        time.sleep(0.25)
    return pid_alive(pid) is not True


@contextlib.contextmanager
def single_instance_lock(path: Path) -> Iterator[bool]:
    """Yield True only for the process that holds an exclusive OS lock.

    The lock is released by the OS when the holding process dies, so no stale
    lock file can block a restart.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.stat().st_size == 0:
        path.write_text("0", encoding="utf-8")
    handle = path.open("r+")
    locked = False
    try:
        try:
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            locked = True
        except ImportError:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError:
                locked = False
        except OSError:
            locked = False
        yield locked
    finally:
        if locked:
            try:
                handle.seek(0)
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            except Exception:  # noqa: BLE001
                pass
        handle.close()

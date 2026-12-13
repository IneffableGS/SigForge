"""Offline single-database snapshots and isolated recovery. Never starts a SigForge service."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

_SIDECARS = ("-wal", "-shm", "-journal")


def _has_sidecars(path: Path) -> bool:
    return any(os.path.lexists(str(path) + suffix) for suffix in _SIDECARS)


def _require_new(path: Path) -> None:
    if os.path.lexists(path) or _has_sidecars(path):
        raise FileExistsError("destination or journal already exists")


def _source(path: Path) -> Path:
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("expected an existing regular file")
    if not path.stat().st_size:
        raise ValueError("empty database")
    return path.resolve(strict=True)


def _publish(staged: Path, destination: Path, expected: str | None = None) -> dict:
    with staged.open("rb+") as stream:
        os.fsync(stream.fileno())
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("snapshot digest mismatch")
    if not staged.stat().st_size or _has_sidecars(staged):
        raise ValueError("snapshot must be self-contained")
    with closing(sqlite3.connect(staged.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check(1)").fetchall() != [("ok",)]:
            raise ValueError("integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("foreign key check failed")
        pages = db.execute("PRAGMA page_count").fetchone()[0]
    receipt = {"sha256": digest, "bytes": staged.stat().st_size, "pages": pages}
    _require_new(destination)
    # Same volume, no replacement race and no fallback to overwriting rename.
    os.link(staged, destination)
    if os.name == "posix":
        fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    return receipt


def backup(source: Path, destination: Path, *, timeout: float = 60.0) -> dict:
    """Copy a trusted offline SQLite source with the online backup API, including committed WAL."""
    source = _source(source)
    _require_new(destination)
    deadline = time.monotonic() + timeout

    def progress(_status: int, _remaining: int, _total: int) -> None:
        if time.monotonic() >= deadline:
            raise TimeoutError("snapshot copy deadline exceeded")

    with TemporaryDirectory(dir=destination.parent.resolve()) as temp:
        staged = Path(temp) / "snapshot.db"
        staged.touch(mode=0o600)
        with (
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=0)) as src,
            closing(sqlite3.connect(staged)) as out,
        ):
            src.backup(out, pages=256, progress=progress, sleep=0.02)
            # A portable image must open without journals or any companion files.
            out.execute("PRAGMA journal_mode=DELETE")
        return _publish(staged, destination)


def restore(snapshot: Path, destination: Path, expected_sha256: str) -> dict:
    """Publish a verified copy at a new, inactive path using a separately retained digest."""
    snapshot = _source(snapshot)
    if _has_sidecars(snapshot):
        raise ValueError("unexpected snapshot journal")
    _require_new(destination)
    with TemporaryDirectory(dir=destination.parent.resolve()) as temp:
        staged = Path(temp) / "restore.db"
        staged.touch(mode=0o600)
        shutil.copyfile(snapshot, staged)
        return _publish(staged, destination, expected_sha256)


def check_sandbox(proc: Path = Path("/proc/self"), cgroups: Path = Path("/sys/fs/cgroup")) -> dict:
    """Verify the actual service limits, not just the unit file. Reject unknown layouts."""
    if sys.platform != "linux":
        raise RuntimeError("Linux sandbox required")
    status = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines() if ":" in line)
    if (os.geteuid() == 0 or status.get("NoNewPrivs", "").strip() != "1"
            or int(status.get("CapEff", "-1"), 16) != 0):
        raise RuntimeError("unexpected process privileges")
    interfaces = {line.split(":", 1)[0].strip() for line in (proc / "net/dev").read_text().splitlines()
                  if ":" in line}
    if interfaces != {"lo"}:
        raise RuntimeError("expected an isolated loopback interface")
    group = next((line[3:] for line in (proc / "cgroup").read_text().splitlines() if line.startswith("0::")), "")
    if not group.startswith("/") or ".." in Path(group).parts:
        raise RuntimeError("unified cgroup required")
    directory = cgroups / group.lstrip("/")
    memory = int((directory / "memory.max").read_text())
    quota, period = map(int, (directory / "cpu.max").read_text().split())
    tasks = int((directory / "pids.max").read_text())
    if not (0 < memory <= 256 * 1024**2 and 0 < quota <= period and 0 < tasks <= 16):
        raise RuntimeError("unexpected resource limits")
    return {"memory_bytes": memory, "cpu_cores": quota / period, "tasks": tasks}


def self_test(*, require_sandbox: bool = False) -> dict:
    """Write ephemeral synthetic rows and verify that a reader observes only the last commit."""
    limits = check_sandbox() if require_sandbox else None
    started = time.monotonic()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        source, image, recovered = (root / name for name in ("fixture.db", "image.db", "recovered.db"))
        with closing(sqlite3.connect(source)) as db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("WAL unavailable")
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("CREATE TABLE fixture(id INTEGER PRIMARY KEY, sample BLOB)")
            db.executemany("INSERT INTO fixture VALUES (?, zeroblob(1024))", ((i,) for i in range(4096)))
            db.commit()
            db.execute("DELETE FROM fixture")
            receipt = backup(source, image)
            db.commit()
        copied = time.monotonic()
        restore(image, recovered, receipt["sha256"])
        with closing(sqlite3.connect(recovered.as_uri() + "?mode=ro", uri=True)) as readback:
            if readback.execute("SELECT count(*), sum(length(sample)) FROM fixture").fetchone() != (4096, 4194304):
                raise RuntimeError("unexpected recovery contents")
        finished = time.monotonic()
    return {
        **receipt, "scope": "SYNTHETIC_ONLY", "platform": sys.platform, "sqlite": sqlite3.sqlite_version,
        "sandbox": limits, "fixture_and_backup_ms": round(1000 * (copied - started), 2),
        "recovery_and_readback_ms": round(1000 * (finished - copied), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("self-test").add_argument("--require-sandbox", action="store_true")
    for name in ("backup", "restore"):
        command = commands.add_parser(name)
        command.add_argument("source", type=Path)
        command.add_argument("destination", type=Path)
        if name == "restore":
            command.add_argument("--sha256", required=True)
    args = parser.parse_args()
    summary = {"command": args.command, "authorizes_orders": False}
    try:
        if args.command == "self-test":
            receipt = self_test(require_sandbox=args.require_sandbox)
        else:
            root = Path(__file__).resolve().parents[2]
            if any(path.resolve().is_relative_to(root) for path in (args.source, args.destination)):
                raise ValueError("use isolated copies outside the repository")
            if args.command == "backup":
                receipt = backup(args.source, args.destination)
            else:
                receipt = restore(args.source, args.destination, args.sha256)
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        print(json.dumps({**summary, "status": "FAIL", "error": type(exc).__name__}))
        return 1
    print(json.dumps({**summary, **receipt, "status": "PASS"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

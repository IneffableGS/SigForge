"""Synthetic-only checks for the offline recovery CLI. No SigForge runtime imports."""
from __future__ import annotations

import configparser
import hashlib
import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.ops import sqlite_snapshot as snapshot


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "research #1.db"
        self.snap = self.root / "backup.db"
        self.copy = self.root / "restored.db"

    def _sample(self):
        db = sqlite3.connect(self.src)
        self.addCleanup(db.close)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("CREATE TABLE samples(i INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO samples VALUES (11)")
        db.commit()
        return db

    def test_open_wal_and_uncommitted_changes(self):
        db = self._sample()
        db.execute("INSERT INTO samples VALUES (12)")
        self.assertGreater(Path(str(self.src) + "-wal").stat().st_size, 0)
        receipt = snapshot.backup(self.src, self.snap)
        db.commit()
        self.assertEqual(receipt["sha256"], hashlib.sha256(self.snap.read_bytes()).hexdigest())
        restored = snapshot.restore(self.snap, self.copy, receipt["sha256"])
        self.assertEqual(receipt["sha256"], restored["sha256"])
        with closing(sqlite3.connect(self.copy.as_uri() + "?mode=ro", uri=True)) as copy:
            self.assertEqual(copy.execute("SELECT i FROM samples").fetchall(), [(11,)])
        self.assertEqual(db.execute("SELECT count(*) FROM samples").fetchone()[0], 2)

    def test_never_open_a_missing_source_for_write(self):
        with self.assertRaises(OSError):
            snapshot.backup(self.src, self.snap)
        self.assertFalse(self.src.exists())
        self.assertFalse(self.snap.exists())

    def test_no_overwrite_even_with_orphan_sidecars(self):
        self._sample()
        for suffix in ("-journal", "-shm", "-wal", ""):
            with self.subTest(suffix=suffix):
                existing = self.root / ("copy" + suffix + ".db")
                sentinel = Path(str(existing) + suffix)
                sentinel.write_bytes(b"keep")
                with self.assertRaises(FileExistsError):
                    snapshot.backup(self.src, existing)
                self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_corrupt_or_wrong_digest_never_published(self):
        self._sample()
        digest = snapshot.backup(self.src, self.snap)["sha256"]
        with self.assertRaises(ValueError):
            snapshot.restore(self.snap, self.copy, "0" * 64)
        self.snap.write_bytes(b"truncated")
        with self.assertRaises(ValueError):
            snapshot.restore(self.snap, self.copy, digest)
        with self.assertRaises((ValueError, sqlite3.Error)):
            snapshot.restore(self.snap, self.copy, hashlib.sha256(b"truncated").hexdigest())
        self.assertFalse(self.copy.exists())

    def test_no_stale_wal_replayed_on_restore(self):
        self._sample()
        digest = snapshot.backup(self.src, self.snap)["sha256"]
        Path(str(self.snap) + "-wal").write_bytes(b"unexpected")
        with self.assertRaises(ValueError):
            snapshot.restore(self.snap, self.copy, digest)
        self.assertFalse(self.copy.exists())

    def test_failed_publication_leaves_no_artifact(self):
        self._sample()
        before = set(self.root.iterdir())
        with patch.object(snapshot.os, "link", side_effect=OSError("volume full")):
            with self.assertRaises(OSError):
                snapshot.backup(self.src, self.snap)
        self.assertEqual(set(self.root.iterdir()), before)

    def test_foreign_key_violation_is_rejected(self):
        db = self._sample()
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("CREATE TABLE child(i INTEGER REFERENCES samples(i))")
        db.execute("INSERT INTO child VALUES (15)")
        db.commit()
        with self.assertRaises(ValueError):
            snapshot.backup(self.src, self.snap)
        self.assertFalse(self.snap.exists())

    def test_busy_source_times_out(self):
        db = sqlite3.connect(self.src)
        self.addCleanup(db.close)
        db.execute("CREATE TABLE locked(i INTEGER)")
        db.execute("BEGIN EXCLUSIVE")
        with self.assertRaises((TimeoutError, sqlite3.OperationalError)):
            snapshot.backup(self.src, self.snap, timeout=0.1)
        self.assertFalse(self.snap.exists())

    def test_isolated_cli(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(snapshot.__file__).resolve()), "self-test"],
            cwd=self.root, capture_output=True, text=True, timeout=30, check=True,
        )
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["scope"], "SYNTHETIC_ONLY")
        self.assertFalse(payload["authorizes_orders"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_sandbox_enforcement_requires_linux_evidence(self):
        with patch.object(snapshot.sys, "platform", "win32"):
            with self.assertRaises(RuntimeError):
                snapshot.check_sandbox()

    def test_cli_does_not_open_files_under_the_checkout(self):
        # Same path as a known source file, never an actual data location.
        source = Path(snapshot.__file__).resolve()
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(source), "backup", str(source), str(self.copy)],
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["error"], "ValueError")
        self.assertFalse(self.copy.exists())

    def test_crashed_writer_recovers_only_committed_events(self):
        code = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute('PRAGMA journal_mode=WAL')
db.execute('PRAGMA wal_autocheckpoint=0')
db.execute('CREATE TABLE fixture(id INTEGER PRIMARY KEY)')
db.execute('INSERT INTO fixture VALUES (1)')
db.commit()
db.execute('INSERT INTO fixture VALUES (2)')
os._exit(27)
"""
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(self.src)], timeout=20)
        self.assertEqual(result.returncode, 27)
        self.assertGreater(Path(str(self.src) + "-wal").stat().st_size, 0)
        receipt = snapshot.backup(self.src, self.snap)
        snapshot.restore(self.snap, self.copy, receipt["sha256"])
        with closing(sqlite3.connect(self.copy.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT id FROM fixture").fetchall(), [(1,)])

    def test_service_is_isolated_and_nonpersistent(self):
        unit = configparser.ConfigParser(interpolation=None)
        path = Path(__file__).resolve().parents[1] / "deploy/systemd/sigforge-offline-recovery.service"
        unit.read(path, encoding="utf-8")
        self.assertEqual(unit.sections(), ["Unit", "Service"])
        service = unit["Service"]
        self.assertEqual(
            service["ExecStart"].split(),
            ["/usr/bin/python3", "-I", "-B", "/opt/sigforge/tools/ops/sqlite_snapshot.py",
             "self-test", "--require-sandbox"],
        )
        for key in ("PrivateTmp", "PrivateNetwork", "NoNewPrivileges", "DynamicUser"):
            self.assertTrue(service.getboolean(key))
        self.assertEqual(service["Type"], "oneshot")
        self.assertEqual(service["Restart"], "no")
        self.assertEqual(service["ProtectSystem"], "strict")
        self.assertEqual(service["CapabilityBoundingSet"], "")
        self.assertEqual(service["CPUQuota"], "100%")
        self.assertEqual(service["MemoryMax"], "256M")
        self.assertEqual(service["TasksMax"], "16")

    def test_linux_sandbox_rejects_network_access_and_unbounded_controller(self):
        proc = self.root / "proc"
        limits = self.root / "example.service"
        (proc / "net").mkdir(parents=True)
        limits.mkdir()
        (proc / "status").write_text("NoNewPrivs:\t1\nCapEff:\t0\n")
        (proc / "cgroup").write_text("0::/example.service\n")
        (proc / "net/dev").write_text("  lo: 0 0\n")
        (limits / "memory.max").write_text("268435456\n")
        (limits / "cpu.max").write_text("100000 100000\n")
        (limits / "pids.max").write_text("16\n")
        with (
            patch.object(snapshot.sys, "platform", "linux"),
            patch.object(snapshot.os, "geteuid", return_value=123, create=True),
        ):
            self.assertEqual(snapshot.check_sandbox(proc, self.root)["cpu_cores"], 1)
            (proc / "net/dev").write_text("  lo: 0 0\n  eth0: 0 0\n")
            with self.assertRaises(RuntimeError):
                snapshot.check_sandbox(proc, self.root)
            (proc / "net/dev").write_text("  lo: 0 0\n")
            (limits / "cpu.max").write_text("max 100000\n")
            with self.assertRaises((RuntimeError, ValueError)):
                snapshot.check_sandbox(proc, self.root)


if __name__ == "__main__":
    unittest.main()

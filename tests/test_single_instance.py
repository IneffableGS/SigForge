"""Production Hardening P1-2: single-instance runtime protection."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from argparse import Namespace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.runtime.single_instance import (
    SingleInstanceLock,
    read_lock,
)


def _dead_pid() -> int:
    """Spawn a short-lived process and return its (now dead) PID."""

    proc = subprocess.Popen(
        [sys.executable, "-c", "pass"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    proc.wait(timeout=30)
    return proc.pid


def test_acquire_release_roundtrip(tmp_path) -> None:
    lock = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
    assert lock.acquire() is True
    payload = read_lock(tmp_path)
    assert payload is not None
    assert payload["pid"] == os.getpid()
    assert payload["runtime"] == "serve-trading:demo"
    assert payload["data_dir"] == str(tmp_path.resolve())
    lock.release()
    assert read_lock(tmp_path) is None


def test_second_instance_refused_on_same_data_dir(tmp_path) -> None:
    first = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
    assert first.acquire() is True
    second = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
    try:
        assert second.acquire() is False
        holder = second.holder()
        assert holder is not None
        assert holder["instance_id"] == first.instance_id
    finally:
        first.release()
        second.release()


def test_stale_lock_with_dead_pid_is_replaced(tmp_path) -> None:
    dead = _dead_pid()
    lock_path = tmp_path / ".sigforge_runtime.lock"
    lock_path.write_text(
        json.dumps(
            {
                "pid": dead,
                "instance_id": "dead-owner",
                "runtime": "serve-trading:testnet",
                "started_at": "2026-08-07T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    lock = SingleInstanceLock(tmp_path, runtime="serve-trading:testnet")
    assert lock.acquire() is True
    payload = read_lock(tmp_path)
    assert payload is not None
    assert payload["pid"] == os.getpid()
    assert payload["instance_id"] == lock.instance_id
    lock.release()


def _live_unrelated_process() -> subprocess.Popen:
    """A live process that is NOT the lock owner (stands in for a reused PID)."""

    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def test_lock_with_reused_pid_is_replaced(tmp_path) -> None:
    """The owner died without releasing; after a reboot its PID now belongs to an
    unrelated process created long after the lock was written -> stale."""
    pytest.importorskip("psutil")
    other = _live_unrelated_process()
    try:
        (tmp_path / ".sigforge_runtime.lock").write_text(
            json.dumps(
                {
                    "pid": other.pid,
                    "instance_id": "crashed-owner",
                    "runtime": "serve-trading:demo",
                    "started_at": "2026-10-31T15:56:25+00:00",
                }
            ),
            encoding="utf-8",
        )
        lock = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
        assert lock.acquire() is True
        assert read_lock(tmp_path)["instance_id"] == lock.instance_id
        lock.release()
    finally:
        other.kill()
        other.wait(timeout=30)


def test_lock_held_by_live_owner_started_before_lock_is_kept(tmp_path) -> None:
    """A live PID whose process predates the lock write is the genuine owner."""
    pytest.importorskip("psutil")
    other = _live_unrelated_process()
    try:
        time.sleep(0.5)
        (tmp_path / ".sigforge_runtime.lock").write_text(
            json.dumps(
                {
                    "pid": other.pid,
                    "instance_id": "live-owner",
                    "runtime": "serve-trading:demo",
                    "started_at": datetime.now(timezone.utc).isoformat(),
                }
            ),
            encoding="utf-8",
        )
        lock = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
        assert lock.acquire() is False
        assert read_lock(tmp_path)["instance_id"] == "live-owner"
    finally:
        other.kill()
        other.wait(timeout=30)


def test_different_data_dirs_are_independent(tmp_path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    first = SingleInstanceLock(a, runtime="serve")
    second = SingleInstanceLock(b, runtime="serve")
    try:
        assert first.acquire() is True
        assert second.acquire() is True
    finally:
        first.release()
        second.release()


def test_recent_unparsable_lock_fails_closed(tmp_path) -> None:
    lock_path = tmp_path / ".sigforge_runtime.lock"
    lock_path.write_text("{broken json", encoding="utf-8")
    lock = SingleInstanceLock(tmp_path, runtime="serve")
    assert lock.acquire() is False


def test_old_unparsable_lock_is_replaced(tmp_path) -> None:
    lock_path = tmp_path / ".sigforge_runtime.lock"
    lock_path.write_text("{broken json", encoding="utf-8")
    old = time.time() - 300
    os.utime(lock_path, (old, old))
    lock = SingleInstanceLock(tmp_path, runtime="serve")
    try:
        assert lock.acquire() is True
        payload = read_lock(tmp_path)
        assert payload is not None and payload["pid"] == os.getpid()
    finally:
        lock.release()


def test_fresh_heartbeat_blocks_without_lock_file(tmp_path) -> None:
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    hb = tmp_path / "health" / "sigforge_heartbeat.json"
    hb.parent.mkdir(parents=True, exist_ok=True)
    hb.write_text(
        json.dumps(
            {
                "pid": proc.pid,
                "last_heartbeat_at": datetime.now(timezone.utc).isoformat(),
            }
        ),
        encoding="utf-8",
    )
    lock = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
    try:
        assert lock.acquire() is False
    finally:
        proc.kill()
        proc.wait(timeout=30)


def test_stale_heartbeat_does_not_block(tmp_path) -> None:
    hb = tmp_path / "health" / "sigforge_heartbeat.json"
    hb.parent.mkdir(parents=True, exist_ok=True)
    stale = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    hb.write_text(
        json.dumps({"pid": os.getpid(), "last_heartbeat_at": stale}),
        encoding="utf-8",
    )
    lock = SingleInstanceLock(tmp_path, runtime="serve-trading:demo")
    try:
        assert lock.acquire() is True
    finally:
        lock.release()


def _serve_args(tmp_path: Path) -> Namespace:
    return Namespace(
        data_dir=str(tmp_path),
        host="127.0.0.1",
        port=8000,
        config_dir="config/soak_demo",
        env="demo",
        mode=None,
        confirm_live=False,
        watch=False,
    )


def test_cli_serve_trading_refuses_when_lock_held(
    tmp_path,
    monkeypatch,
) -> None:
    from sigforge.cli.analysis import cmd_serve_trading

    held = SingleInstanceLock(tmp_path, runtime="serve-trading:testnet")
    assert held.acquire() is True
    try:
        rc = cmd_serve_trading(_serve_args(tmp_path))
        assert rc == 2  # F-6 SAFETY_BLOCK: lock refusal must not restart-loop
    finally:
        held.release()


def test_cli_serve_refuses_when_lock_held(tmp_path, monkeypatch) -> None:
    pytest.importorskip("uvicorn")
    from sigforge.cli.analysis import cmd_serve

    held = SingleInstanceLock(tmp_path, runtime="serve")
    assert held.acquire() is True
    try:
        args = Namespace(
            data_dir=str(tmp_path),
            host="127.0.0.1",
            port=8001,
            config_dir="config",
            no_watch=True,
        )
        rc = cmd_serve(args)
        assert rc == 1  # observation serve: unchanged generic failure
    finally:
        held.release()

"""Disk watermark (system disk vs research budget) - fail-closed, no delete."""

from __future__ import annotations

import asyncio

import pytest

import sigforge.layer1_data.sources.bookticker.disk_watermark as wm
from sigforge.layer1_data.sources.bookticker.disk_watermark import (
    PAUSED_FRACTION,
    THROTTLE_FRACTION,
    StorageWatermarkError,
    assert_writable,
    budget_state_from,
    classify,
    drive_state_from,
    write_allowed,
)


@pytest.mark.parametrize(
    ("fraction", "state"),
    [
        (0.0, "SAFE"),
        (0.69, "SAFE"),
        (0.70, "WARNING"),
        (0.84, "WARNING"),
        (0.85, "THROTTLE"),
        (0.94, "THROTTLE"),
        (0.95, "PAUSED"),
        (1.0, "PAUSED"),
    ],
)
def test_classify_boundaries(fraction: float, state: str) -> None:
    assert classify(fraction) == state


def test_write_allowed_semantics() -> None:
    assert write_allowed("SAFE") is True
    assert write_allowed("WARNING") is True
    assert write_allowed("THROTTLE") is False
    assert write_allowed("PAUSED") is False


def test_drive_state_uses_drive_fraction() -> None:
    rec = drive_state_from(used_gb=10.0, free_gb=90.0)
    assert rec["scope"] == "system_disk"
    assert rec["state"] == "SAFE"
    assert rec["write_allowed"] is True
    assert rec["auto_delete"] is False
    rec_warn = drive_state_from(used_gb=70.0, free_gb=30.0)
    assert rec_warn["state"] == "WARNING"
    assert rec_warn["write_allowed"] is True
    rec_pause = drive_state_from(used_gb=95.0, free_gb=5.0)
    assert rec_pause["state"] == "PAUSED"
    assert rec_pause["write_allowed"] is False


def test_budget_state_is_separate_scope() -> None:
    rec = budget_state_from(used_budget_gb=11.0, budget_gb=22.0)
    assert rec["scope"] == "research_budget"
    assert rec["state"] == "SAFE"
    rec_overflow = budget_state_from(used_budget_gb=21.0, budget_gb=22.0)
    assert rec_overflow["state"] == "PAUSED"
    assert rec_overflow["write_allowed"] is False


def test_assert_writable_system_warning_allows_write(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        wm,
        "drive_state",
        lambda path: drive_state_from(used_gb=70.0, free_gb=30.0),
    )
    res = assert_writable(tmp_path)
    assert res["system_disk"]["state"] == "WARNING"
    assert res["research_budget"] is None


@pytest.mark.parametrize(
    ("state", "used", "free"),
    [
        ("THROTTLE", THROTTLE_FRACTION * 100.0, 100.0 * (1 - THROTTLE_FRACTION)),
        ("PAUSED", PAUSED_FRACTION * 100.0, 100.0 * (1 - PAUSED_FRACTION)),
    ],
)
def test_assert_writable_system_fails_closed(
    tmp_path, monkeypatch, state: str, used: float, free: float
) -> None:
    monkeypatch.setattr(wm, "drive_state", lambda path: drive_state_from(used, free))
    with pytest.raises(StorageWatermarkError) as exc:
        assert_writable(tmp_path)
    assert state in str(exc.value)
    assert "NO AUTO-DELETE" in str(exc.value)


def test_assert_writable_budget_fails_closed(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        wm,
        "drive_state",
        lambda path: drive_state_from(used_gb=10.0, free_gb=90.0),
    )
    monkeypatch.setattr(wm, "research_budget_bytes_gb", lambda path: 21.0)
    with pytest.raises(StorageWatermarkError) as exc:
        assert_writable(tmp_path, capacity_gb=22.0)
    assert "research storage budget" in str(exc.value)
    assert "NO AUTO-DELETE" in str(exc.value)


def test_module_has_no_delete_path() -> None:
    text = open(wm.__file__, encoding="utf-8").read()
    for token in ("unlink", "os.remove", "rmtree", "purge"):
        assert token not in text, f"{token} must not appear in disk_watermark"


def test_collector_start_gate_fails_closed_when_guard_enabled(
    tmp_path, monkeypatch
) -> None:
    from sigforge.layer1_data.sources.bookticker.collector import run_collector

    monkeypatch.setattr(
        wm, "drive_state", lambda path: drive_state_from(used_gb=90.0, free_gb=10.0)
    )
    with pytest.raises(StorageWatermarkError):
        asyncio.run(
            run_collector(
                symbols=["BTCUSDT"],
                root=tmp_path,
                storage_guard=True,
                capacity_gb=22.0,
                max_seconds=1.0,
            )
        )
    assert not list(tmp_path.rglob("*.jsonl.gz"))


def test_collector_without_guard_preserves_legacy(tmp_path, monkeypatch) -> None:
    """Without storage_guard the storage gate is not invoked (legacy behavior)."""
    import sigforge.layer1_data.sources.bookticker.collector as collector_mod
    from sigforge.layer1_data.sources.bookticker.collector import run_collector

    def _should_not_be_called(*args, **kwargs):
        raise AssertionError("storage gate must not run without storage_guard")

    monkeypatch.setattr(collector_mod, "assert_writable", _should_not_be_called)
    stop = asyncio.Event()
    stop.set()
    summary = asyncio.run(
        run_collector(
            symbols=["BTCUSDT"],
            root=tmp_path,
            capacity_gb=22.0,
            stop_event=stop,
        )
    )
    assert summary["messages_seen"] == 0

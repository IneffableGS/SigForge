"""Disk watermark (Contract section 18) - fail-closed, no auto-delete."""

from __future__ import annotations

import pytest

import sigforge.layer1_data.sources.bookticker.disk_watermark as wm
from sigforge.layer1_data.sources.bookticker.disk_watermark import (
    PAUSED_FRACTION,
    THROTTLE_FRACTION,
    WARNING_FRACTION,
    StorageWatermarkError,
    assert_writable,
    check_capacity,
    classify,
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


def test_check_capacity_record_shape() -> None:
    rec = check_capacity(used_gb=10.0, capacity_gb=22.0)
    assert rec["state"] == "SAFE"
    assert rec["write_allowed"] is True
    assert rec["auto_delete"] is False
    assert rec["alert"] == "none"
    rec = check_capacity(used_gb=20.9, capacity_gb=22.0)  # 95%
    assert rec["state"] == "PAUSED"
    assert rec["write_allowed"] is False
    assert rec["alert"] == "critical"


def test_assert_writable_allows_safe_and_warning(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(wm, "used_gb", lambda path: WARNING_FRACTION * 22.0)
    rec = assert_writable(tmp_path, 22.0)
    assert rec["state"] == "WARNING"
    assert rec["write_allowed"] is True


@pytest.mark.parametrize(
    ("fraction", "state"),
    [
        (THROTTLE_FRACTION, "THROTTLE"),
        (PAUSED_FRACTION, "PAUSED"),
    ],
)
def test_assert_writable_fails_closed_at_throttle_and_paused(
    tmp_path, monkeypatch, fraction: float, state: str
) -> None:
    monkeypatch.setattr(wm, "used_gb", lambda path: fraction * 22.0)
    with pytest.raises(StorageWatermarkError) as exc:
        assert_writable(tmp_path, 22.0)
    assert state in str(exc.value)
    assert "NO AUTO-DELETE" in str(exc.value)


def test_module_has_no_delete_path() -> None:
    src = wm.__file__
    text = open(src, encoding="utf-8").read()
    for token in ("unlink", "os.remove", "rmtree", "purge"):
        assert token not in text, f"{token} must not appear in disk_watermark"


def test_collector_start_gate_fails_closed_on_paused(tmp_path, monkeypatch) -> None:
    import asyncio

    import sigforge.layer1_data.sources.bookticker.disk_watermark as wm_mod
    from sigforge.layer1_data.sources.bookticker.collector import run_collector

    monkeypatch.setattr(wm_mod, "used_gb", lambda path: 22.0)  # 100% used
    with pytest.raises(StorageWatermarkError):
        asyncio.run(
            run_collector(
                symbols=["BTCUSDT"],
                root=tmp_path,
                capacity_gb=22.0,
                max_seconds=1.0,
            )
        )
    # no evidence files may have been created before the gate raised
    assert not list(tmp_path.rglob("*.jsonl.gz"))

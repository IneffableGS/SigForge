"""Offline tests for shared research_data evidence helpers."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.research_data.evidence import (  # noqa: E402
    assert_not_completeness_claim,
    build_manifest,
    declare_levels,
    fingerprint_of,
    sha256_bytes,
    sha256_file,
    verify_rebuild,
)


def test_fingerprint_deterministic_and_stable():
    m = {"symbols": {"X": {"d": {"sha256": "a" * 64, "rows": 1}}}, "days": ["d"]}
    assert fingerprint_of(m) == fingerprint_of(dict(m))
    assert len(fingerprint_of(m)) == 64


def test_sha256_bytes_and_file(tmp_path):
    data = b"hello evidence"
    h = sha256_bytes(data)
    assert len(h) == 64
    p = tmp_path / "x.bin"
    p.write_bytes(data)
    assert sha256_file(p) == h


def test_verify_rebuild_mismatch_raises(tmp_path, monkeypatch):
    calls = {"n": 0}

    def _builder():
        calls["n"] += 1
        if calls["n"] == 1:
            return {"v": 1}
        return {"v": 2}

    with pytest.raises(RuntimeError):
        verify_rebuild(_builder)
    assert calls["n"] == 2


def test_verify_rebuild_forwarded_args() -> None:
    """Plan interface: ``verify_rebuild(manifest_builder, *, args)``."""
    calls = {"n": 0}

    def _builder(value: int):
        calls["n"] += 1
        return {"v": value}

    fp1, fp2 = verify_rebuild(_builder, args=(7,))
    assert fp1 == fp2
    assert calls["n"] == 2


def test_verify_rebuild_mismatch_raises_with_args() -> None:
    calls = {"n": 0}

    def _builder(value: int):
        calls["n"] += 1
        return {"v": value if calls["n"] == 1 else value + 1}

    with pytest.raises(RuntimeError, match="rebuild fingerprint mismatch"):
        verify_rebuild(_builder, args=(1,))


def test_build_manifest_generic_roundtrip(tmp_path) -> None:
    """Plan interface: build_manifest(symbols, days, root, reader, validator)."""

    root = tmp_path / "data"
    (root / "zips").mkdir(parents=True)
    p1 = root / "zips" / "BTCUSDT-2026-01-01.zip"
    p1.write_bytes(b"payload-1")
    p2 = root / "zips" / "ETHUSDT-2026-01-02.zip"
    p2.write_bytes(b"payload-22")

    def _reader(symbol, day, root):
        fp = root / "zips" / f"{symbol}-{day}.zip"
        return (fp, fp.read_bytes()) if fp.exists() else None

    def _validator(payload, label):
        if not payload:
            raise ValueError(f"{label}: empty payload")
        return {"rows": len(payload), "label": label}

    manifest = build_manifest(
        ["BTCUSDT", "ETHUSDT"],
        ["2026-01-01", "2026-01-02"],
        root,
        _reader,
        _validator,
    )
    assert manifest["days"] == ["2026-01-01", "2026-01-02"]
    assert manifest["symbols"]["BTCUSDT"]["2026-01-01"]["rows"] == len(b"payload-1")
    assert manifest["symbols"]["ETHUSDT"]["2026-01-02"]["rows"] == len(b"payload-22")
    assert len(manifest["symbols"]["BTCUSDT"]["2026-01-01"]["sha256"]) == 64
    assert manifest["symbols"]["BTCUSDT"]["2026-01-01"]["label"] == "BTCUSDT-2026-01-01"
    assert manifest["total_rows"] == len(b"payload-1") + len(b"payload-22")
    # Missing object is skipped, not failed.
    assert "2026-01-02" not in manifest["symbols"]["BTCUSDT"]


def test_build_manifest_fail_closed_on_invalid_payload(tmp_path) -> None:
    root = tmp_path / "data"
    (root / "zips").mkdir(parents=True)
    (root / "zips" / "BTCUSDT-2026-01-01.zip").write_bytes(b"")

    def _reader(symbol, day, root):
        fp = root / "zips" / f"{symbol}-{day}.zip"
        return (fp, fp.read_bytes()) if fp.exists() else None

    def _validator(payload, label):
        if not payload:
            raise ValueError(f"{label}: empty payload")
        return {"rows": len(payload)}

    with pytest.raises(ValueError, match="empty payload"):
        build_manifest(["BTCUSDT"], ["2026-01-01"], root, _reader, _validator)


def test_declare_levels_l3_requires_proof():
    with pytest.raises(ValueError):
        declare_levels({"L2": True, "L3": True})
    with pytest.raises(ValueError):
        declare_levels({"L2": True, "L3": True, "L4": True})  # Decision layer without proof
    ok = declare_levels({"L2": True, "L3": True, "L4": True},
                        event_completeness_proof=True, source_completeness_proof=True)
    assert ok["L3"] is True and ok["L4"] is True


def test_assert_not_completeness_claim():
    # book invariants alone must never be presented as completeness evidence.
    assert_not_completeness_claim(invariants_ok=True)  # no raise: forecast layer only claim

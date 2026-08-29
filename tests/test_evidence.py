"""Offline tests for shared research_data evidence helpers."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.research_data.evidence import (  # noqa: E402
    assert_not_completeness_claim,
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


def test_declare_levels_l3_requires_proof():
    with pytest.raises(ValueError):
        declare_levels({"L2": True, "L3": True})
    with pytest.raises(ValueError):
        declare_levels({"L2": True, "L3": True, "L4": True})  # L4 without proof
    ok = declare_levels({"L2": True, "L3": True, "L4": True},
                        event_completeness_proof=True, source_completeness_proof=True)
    assert ok["L3"] is True and ok["L4"] is True


def test_assert_not_completeness_claim():
    # book invariants alone must never be presented as completeness evidence.
    assert_not_completeness_claim(invariants_ok=True)  # no raise: L2 only claim

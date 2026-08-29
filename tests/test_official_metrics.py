"""Offline tests for OI/basis official-archive infra (no network)."""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.research_data.official_metrics import (  # noqa: E402
    build_metrics_manifest,
    fetch_official_archive,
    official_metrics_object_key,
)


def test_object_key_formats():
    assert official_metrics_object_key("BTCUSDT", "2026-01-01", "metrics") == (
        "data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-01-01.zip"
    )
    assert official_metrics_object_key("BTCUSDT", "2026-01-01", "premiumIndexKlines", interval="4h") == (
        "data/futures/um/daily/premiumIndexKlines/BTCUSDT/4h/BTCUSDT-4h-2026-01-01.zip"
    )


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("metrics.csv", "create_time,symbol,sum_open_interest\n1,BTCUSDT,100\n")
    return buf.getvalue()


def test_build_manifest_missing_object_fails(tmp_path, monkeypatch):
    import urllib.error

    def _boom(req, **kw):
        url = getattr(req, "full_url", req)
        raise urllib.error.HTTPError(url, 404, "missing", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    with pytest.raises(RuntimeError, match="missing"):
        build_metrics_manifest(["BTCUSDT"], ["2026-01-01"], ["metrics"], tmp_path)


def test_build_manifest_success_and_resume(tmp_path, monkeypatch):
    import hashlib

    payload = _zip_bytes()
    checksum = hashlib.sha256(payload).hexdigest()
    calls = {"n": 0}

    def _fake(req, **kw):
        url = getattr(req, "full_url", req)
        calls["n"] += 1
        if url.endswith(".CHECKSUM"):
            return _FakeResp(checksum.encode())
        return _FakeResp(payload)

    monkeypatch.setattr("urllib.request.urlopen", _fake)
    m1 = build_metrics_manifest(["BTCUSDT"], ["2026-01-01"], ["metrics"], tmp_path)
    assert m1["files"] == 1
    assert calls["n"] == 2
    # resume: second run must skip downloads for already-verified objects
    calls["n"] = 0
    m2 = build_metrics_manifest(["BTCUSDT"], ["2026-01-01"], ["metrics"], tmp_path)
    assert m2["files"] == 1
    assert calls["n"] == 0


def test_checksum_mismatch_fails(tmp_path, monkeypatch):
    payload = _zip_bytes()

    def _fake(req, **kw):
        url = getattr(req, "full_url", req)
        if url.endswith(".CHECKSUM"):
            return _FakeResp(b"0" * 64)
        return _FakeResp(payload)

    monkeypatch.setattr("urllib.request.urlopen", _fake)
    with pytest.raises(RuntimeError, match="sha256"):
        build_metrics_manifest(["BTCUSDT"], ["2026-01-01"], ["metrics"], tmp_path)


class _FakeResp:
    def __init__(self, data: bytes):
        self._data = data
        self._pos = 0

    def read(self, size: int = -1):
        if self._pos >= len(self._data):
            return b""
        if size is None or size < 0:
            out = self._data[self._pos:]
            self._pos = len(self._data)
            return out
        out = self._data[self._pos : self._pos + size]
        self._pos += len(out)
        return out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

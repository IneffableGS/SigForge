"""WP-02: /health endpoint exposes structured runtime status (read-only)."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_app


def test_health_exposes_runtime_sections(tmp_path):
    app = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=True,
        static_data=True,
    )
    client = TestClient(create_app(app), headers={"X-API-Key": "test-secret-key"})
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert "health_status" in body
    assert "process" in body
    assert "profile" in body
    assert "runtime" in body
    assert "safety" in body
    assert "approval" in body
    assert body["profile"]["profile_role"] in {"analysis", "trading"}
    assert "safety_state" in body["safety"]
    assert body["approval"]["pending_count"] is not None
    assert body["health_status"] in {"healthy", "degraded", "blocked"}


def test_health_never_modifies_state(tmp_path):
    """/health must stay read-only: repeated calls do not change truth/safety."""
    app = build_app(
        "paper",
        data_dir=tmp_path / "data",
        with_execution=True,
        static_data=True,
    )
    client = TestClient(create_app(app), headers={"X-API-Key": "test-secret-key"})
    before = client.get("/health").json()
    client.get("/health")
    after = client.get("/health").json()
    assert before["safety"]["safety_state"] == after["safety"]["safety_state"]
    assert before["approval"]["pending_count"] == after["approval"]["pending_count"]

"""Stage-numbered /api paths (``/p1/``..``/p4/``, ``*-d7``, ``*-d8``) were renamed to
semantic paths (docs/architecture/naming-conventions.md §6). The temporary hidden
aliases are gone: the old paths must not answer, the semantic ones must exist."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

API_KEY = "alias-key"

# (method, removed legacy path, semantic path)
LEGACY_ALIASES = [
    ("GET", "/api/lifecycle/p3/decay", "/api/lifecycle/decay"),
    ("POST", "/api/lifecycle/p3/decay-record", "/api/lifecycle/decay-record"),
    ("GET", "/api/lifecycle/p3/drift", "/api/lifecycle/drift"),
    ("GET", "/api/lifecycle/p3/knowledge-base", "/api/lifecycle/knowledge-base"),
    ("GET", "/api/lifecycle/p3/recommendations", "/api/lifecycle/recommendations"),
    ("POST", "/api/lifecycle/p3/recommendations/approve", "/api/lifecycle/recommendations/approve"),
    ("GET", "/api/research/p1/pre-registered", "/api/research/pre-registered"),
    ("GET", "/api/research/p1/evidence-chain/H01", "/api/research/evidence-chain/H01"),
    ("POST", "/api/research/p1/deflated-sharpe", "/api/research/deflated-sharpe"),
    ("POST", "/api/research/p1/walk-forward", "/api/research/walk-forward"),
    ("GET", "/api/simulation/p2/wal-records", "/api/simulation/wal-records"),
    ("GET", "/api/simulation/p2/ledger-state", "/api/simulation/ledger-state"),
    ("GET", "/api/simulation/p2/research-feedback", "/api/simulation/research-feedback"),
    ("GET", "/api/infra/p4/artifacts", "/api/infra/artifacts"),
    ("GET", "/api/infra/p4/workers/status", "/api/infra/workers/status"),
    ("GET", "/api/infra/p4/jobs", "/api/infra/jobs"),
    ("POST", "/api/infra/p4/jobs/submit", "/api/infra/jobs/submit"),
    ("POST", "/api/infra/p4/unified/infer", "/api/infra/unified/infer"),
    ("POST", "/api/infra/p4/unified/evaluate", "/api/infra/unified/evaluate"),
    ("POST", "/api/infra/p4/unified/train", "/api/infra/unified/train"),
    ("POST", "/api/governance/issue-d7", "/api/governance/production-execution-authorization/issue"),
    ("POST", "/api/governance/revoke-d7", "/api/governance/production-execution-authorization/revoke"),
    ("POST", "/api/governance/evaluate-d8", "/api/governance/production-execution-eligibility/evaluate"),
]


@pytest.fixture
def app(tmp_path):
    return create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True), api_key=API_KEY)


def test_semantic_routes_are_documented_and_legacy_paths_are_not(app):
    paths = app.openapi()["paths"]
    for method, legacy, semantic in LEGACY_ALIASES:
        assert legacy.replace("H01", "{hypothesis_id}") not in paths
        assert method.lower() in paths[semantic.replace("H01", "{hypothesis_id}")]


@pytest.mark.parametrize("method,legacy,semantic", LEGACY_ALIASES)
def test_legacy_path_is_gone(app, method, legacy, semantic):
    with TestClient(app, headers={"X-API-Key": API_KEY}) as client:
        assert client.request(method, legacy, json={}).status_code == 404, legacy

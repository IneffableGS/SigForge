"""The factor proposal bridge (HG-FACTOR-PROPOSAL-1111, CHG-2026-11-069): the read is public, every write needs
the API key, and approving, declining or retiring needs the entry id typed again and a name."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application import factor_proposals as fp
from sigforge.application.factory import build_paper_app
from sigforge.layer7_evolution.research import weekly_discovery as wd
from tests.conftest import REPO_ROOT
from tests.test_factor_proposals import ok_report, payload, repo_copy

KEY = {"X-API-Key": "k"}
BASE = "/api/research/factor-proposals"


@pytest.fixture
def api(tmp_path, monkeypatch):
    """A client whose proposal routes write to a copy of the repository, never to the tracked library file."""
    root = repo_copy(tmp_path)
    monkeypatch.setattr(fp, "REPO_ROOT", root)
    monkeypatch.setattr(fp, "run_validation", lambda data_dir, expression, version, **kw: ok_report(
        data_dir, expression, version))
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k")), data_dir, root


def _decision(**over):
    return {"confirm": "OICHG-28D-1W", "approved_by": "IneffableGS", "note": "", **over}


def test_the_read_is_public_and_lists_the_language_and_the_cost(api):
    client, _, _ = api
    body = client.get(BASE).json()
    assert body["proposals"] == [] and body["pending"] == 0 and body["source"]
    assert len(body["language"]["fields"]) == 8 and len(body["language"]["functions"]) == 14
    assert body["cost"]["trials_after"] == body["cost"]["trials_now"] + 1 and body["cost"]["library_entries"] == 16


@pytest.mark.parametrize("path, body", [
    (BASE, payload()), (f"{BASE}/FP-20261116-01/approve", _decision()), (f"{BASE}/FP-20261116-01/decline", _decision()),
    (f"{BASE}/FP-20261116-01/withdraw", {"by": "someone"}),
    ("/api/research/factors/REV-7D-1W/retire", {"confirm": "REV-7D-1W", "decided_by": "o", "reason": "r"}),
])
def test_every_write_needs_the_api_key(api, path, body):
    client, data_dir, root = api
    before = (root / wd.LIBRARY_PATH).read_bytes()
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert (root / wd.LIBRARY_PATH).read_bytes() == before and not (data_dir / fp.PROPOSALS_RELPATH).exists()


def test_a_check_returns_the_report_and_saves_nothing(api):
    client, data_dir, _ = api
    response = client.post(BASE, json={**payload(), "dry_run": True}, headers=KEY)
    body = response.json()
    assert response.status_code == 200 and body["dry_run"] is True and body["report"]["ok"] is True
    assert body["report"]["static"]["family"] == "derivative_metrics"
    bad = client.post(BASE, json={**payload(expression="close.real"), "dry_run": True}, headers=KEY).json()
    assert bad["report"]["ok"] is False and [p["code"] for p in bad["report"]["problems"]] == ["NOT_ALLOWED"]
    assert not (data_dir / fp.PROPOSALS_RELPATH).exists()


def test_propose_approve_and_the_entry_is_in_the_library(api):
    client, data_dir, root = api
    before = (root / wd.LIBRARY_PATH).read_bytes()
    created = client.post(BASE, json=payload(), headers=KEY)
    proposal = created.json()["proposal"]
    assert created.status_code == 200 and proposal["status"] == "PROPOSED" and proposal["proposal_id"].startswith("FP-")
    assert client.get(BASE).json()["pending"] == 1
    assert client.get("/api/research/workflow").json()["queue"]["pending_proposals"][0]["entry_id"] == "OICHG-28D-1W"
    url = f"{BASE}/{proposal['proposal_id']}"

    wrong = client.post(f"{url}/approve", json=_decision(confirm="OICHG"), headers=KEY)
    assert wrong.status_code == 422 and wrong.json()["detail"]["code"] == "CONFIRM"
    assert client.post(f"{url}/approve", json=_decision(approved_by=""), headers=KEY).json()["detail"]["code"] == "DECIDED_BY"
    assert (root / wd.LIBRARY_PATH).read_bytes() == before

    approved = client.post(f"{url}/approve", json=_decision(note="one quarter"), headers=KEY)
    assert approved.status_code == 200 and approved.json()["status"] == "APPROVED"
    library = wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)
    assert library["entries"][-1]["id"] == "OICHG-28D-1W" and library["entries"][-1]["proposal"]["approved_by"] == "IneffableGS"
    assert wd.load_factor_library(REPO_ROOT / wd.LIBRARY_PATH)["entries"][-1]["id"] != "OICHG-28D-1W"  # the real file
    again = client.post(f"{url}/approve", json=_decision(), headers=KEY)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "NOT_PROPOSED"
    listed = client.get(BASE).json()
    assert listed["pending"] == 0 and listed["proposals"][0]["decided_by"] == "IneffableGS"
    assert listed["cost"]["library_entries"] == 17


def test_a_refused_proposal_carries_its_report(api, monkeypatch):
    client, data_dir, _ = api
    refused = client.post(BASE, json=payload(entry_id="MOM-28D-1W"), headers=KEY)
    detail = refused.json()["detail"]
    assert refused.status_code == 422 and detail["code"] == "PROPOSAL_INVALID"
    assert [p["code"] for p in detail["report"]["problems"]] == ["ENTRY_ID_TAKEN"]
    assert client.post(BASE, json=payload(submitted_by=""), headers=KEY).json()["detail"]["code"] == "SUBMITTED_BY"
    assert client.post(BASE, json={"expression": "close"}, headers=KEY).status_code == 422  # the body's own schema
    assert not (data_dir / fp.PROPOSALS_RELPATH).exists()


def test_decline_and_withdraw_are_recorded_and_unknown_ids_are_404(api):
    client, _, root = api
    before = (root / wd.LIBRARY_PATH).read_bytes()
    first = client.post(BASE, json=payload(), headers=KEY).json()["proposal"]["proposal_id"]
    declined = client.post(f"{BASE}/{first}/decline", json=_decision(note="too close to OI-CHG-7D"), headers=KEY)
    assert declined.status_code == 200 and declined.json()["status"] == "DECLINED"
    second = client.post(BASE, json=payload(), headers=KEY).json()["proposal"]["proposal_id"]
    withdrawn = client.post(f"{BASE}/{second}/withdraw", json={"by": "research session"}, headers=KEY)
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "WITHDRAWN"
    assert client.post(f"{BASE}/{second}/approve", json=_decision(), headers=KEY).status_code == 409
    missing = client.post(f"{BASE}/FP-20990101-01/approve", json=_decision(), headers=KEY)
    assert missing.status_code == 404 and missing.json()["detail"]["code"] == "UNKNOWN_PROPOSAL"
    assert [p["status"] for p in client.get(BASE).json()["proposals"]] == ["WITHDRAWN", "DECLINED"]
    assert (root / wd.LIBRARY_PATH).read_bytes() == before


def test_retiring_an_entry_over_the_bridge(api):
    client, _, root = api
    url = "/api/research/factors/REV-7D-1W/retire"
    body = {"confirm": "REV-7D-1W", "decided_by": "IneffableGS", "reason": "never close in three quarters"}
    assert client.post(url, json={**body, "confirm": "REV"}, headers=KEY).json()["detail"]["code"] == "CONFIRM"
    assert client.post("/api/research/factors/NOPE/retire", json={**body, "confirm": "NOPE"}, headers=KEY).status_code == 404
    done = client.post(url, json=body, headers=KEY)
    assert done.status_code == 200 and done.json()["retired"]["by"] == "IneffableGS"
    library = wd.load_factor_library(root / wd.LIBRARY_PATH, root=root)
    assert wd.retired_ids(library) == {"REV-7D-1W"} and len(library["entries"]) == 16
    assert client.post(url, json=body, headers=KEY).json()["detail"]["code"] == "ALREADY_RETIRED"
    assert client.get(BASE).json()["cost"]["library_retired"] == 1
    assert json.loads((root / wd.LIBRARY_PATH).read_text(encoding="utf-8"))["retired"][0]["reason"].startswith("never")

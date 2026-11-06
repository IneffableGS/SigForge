"""One-click preregistration of discovery candidates (HG-UNIVERSE-DISCOVERY-1105 item 4, CHG-2026-11-023): the
owner approves or declines a pending candidate on the research screening page; the API key and a typed
confirmation of the candidate id are required; a unit is frozen once and never overwritten."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer7_evolution.research import weekly_discovery as wd

KEY = {"X-API-Key": "k"}


def _client(tmp_path):
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k")), data_dir


def _candidates(data_dir, status=wd.STATUS_PENDING):
    path = data_dir / "research" / "discovery" / "candidates.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    screen = {"batch_id": "DISCOVERY-WEEKLY-20261108", "passed": True, "status": "OK", "n_periods": 300,
              "scaled_net_boot_lo_bps": 2.0, "deflated_sharpe_probability": 0.97}
    path.write_text(json.dumps({"updated_at": "2026-11-08T02:00:00+00:00", "candidates": {"MOM-28D-1W": {
        "candidate_id": "MOM-28D-1W", "factor": "ret_28d", "panel": "1w", "direction": "long", "status": status,
        "first_batch": "DISCOVERY-WEEKLY-20261108", "screens": [screen], "latest": screen}}}), encoding="utf-8")
    return path


def _approve(client, cid="MOM-28D-1W", **body):
    payload = {"confirm": cid, "approved_by": "IneffableGS", "note": "looks worth a forward test", **body}
    return client.post(f"/api/research/candidates/{cid}/preregister", json=payload, headers=KEY)


def test_the_screening_view_lists_candidates_and_the_weekly_run(tmp_path):
    client, data_dir = _client(tmp_path)
    _candidates(data_dir)
    status = data_dir / "research" / "discovery" / "weekly_status.json"
    status.write_text(json.dumps({"ran_at": "2026-11-08T02:00:00+00:00", "outcome": "SCREENED", "screened": 10}),
                      encoding="utf-8")
    body = client.get("/api/research/screening").json()
    assert [c["candidate_id"] for c in body["candidates"]] == ["MOM-28D-1W"]
    assert body["candidates"][0]["status"] == wd.STATUS_PENDING and body["candidates"][0]["latest"]["n_periods"] == 300
    assert body["weekly_discovery"]["outcome"] == "SCREENED" and body["preregistrations"] == []


def test_approval_needs_the_api_key(tmp_path):
    client, data_dir = _client(tmp_path)
    _candidates(data_dir)
    response = client.post("/api/research/candidates/MOM-28D-1W/preregister",
                           json={"confirm": "MOM-28D-1W", "approved_by": "IneffableGS"})
    assert response.status_code in (401, 403)


def test_approval_needs_the_typed_candidate_id_and_the_approvers_name(tmp_path):
    client, data_dir = _client(tmp_path)
    _candidates(data_dir)
    assert _approve(client, confirm="MOM-28D").status_code == 422
    assert _approve(client, approved_by="  ").status_code == 422
    assert not (data_dir / "research" / "preregistrations").exists()


def test_an_approved_candidate_becomes_a_frozen_forward_unit_once(tmp_path):
    client, data_dir = _client(tmp_path)
    path = _candidates(data_dir)
    response = _approve(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["unit_id"] == "H-U100-MOM-28D-1W" and body["forward_start"].endswith("T00:00:00+00:00")
    spec = json.loads((data_dir / "research" / "preregistrations" / "H-U100-MOM-28D-1W.json").read_text(encoding="utf-8"))
    assert spec["approved_by"] == "IneffableGS" and spec["approval_note"] == "looks worth a forward test"
    assert (data_dir / "research" / "preregistrations" / "H-U100-MOM-28D-1W-lock.json").is_file()
    candidate = json.loads(path.read_text(encoding="utf-8"))["candidates"]["MOM-28D-1W"]
    assert candidate["status"] == wd.STATUS_PREREGISTERED and candidate["unit_id"] == "H-U100-MOM-28D-1W"
    assert _approve(client).status_code == 409  # no longer pending; the unit is never rewritten
    listed = client.get("/api/research/screening").json()["preregistrations"]
    assert [(p["unit_id"], p["approved_by"]) for p in listed] == [("H-U100-MOM-28D-1W", "IneffableGS")]


def test_unknown_or_not_pending_candidates_are_refused(tmp_path):
    client, data_dir = _client(tmp_path)
    assert _approve(client).status_code == 404  # no candidates file
    _candidates(data_dir, status=wd.STATUS_LAPSED)
    assert _approve(client).status_code == 409
    assert _approve(client, cid="NOPE-1W").status_code == 404


def test_a_declined_candidate_is_recorded_and_not_preregistered(tmp_path):
    client, data_dir = _client(tmp_path)
    path = _candidates(data_dir)
    response = client.post("/api/research/candidates/MOM-28D-1W/decline",
                           json={"confirm": "MOM-28D-1W", "approved_by": "IneffableGS", "note": "too crowded"},
                           headers=KEY)
    assert response.status_code == 200, response.text
    candidate = json.loads(path.read_text(encoding="utf-8"))["candidates"]["MOM-28D-1W"]
    assert candidate["status"] == wd.STATUS_DECLINED and candidate["decided_by"] == "IneffableGS"
    assert not (data_dir / "research" / "preregistrations").exists()

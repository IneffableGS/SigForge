"""The research authoring bridge (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071): reads are public, every write
needs the API key, and a hypothesis record is written once and never edited."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application import factor_proposals as fp
from sigforge.application import research_hypotheses as rh
from sigforge.application.factory import build_paper_app
from tests.test_factor_proposals import ok_report, repo_copy
from tests.test_factor_proposals import payload as proposal_payload
from tests.test_research_hypotheses import payload

KEY = {"X-API-Key": "k"}
BASE = "/api/research/hypotheses"


@pytest.fixture
def api(tmp_path, monkeypatch):
    root = repo_copy(tmp_path)
    monkeypatch.setattr(fp, "REPO_ROOT", root)
    monkeypatch.setattr(fp, "run_validation", lambda data_dir, expression, version, **kw: ok_report(
        data_dir, expression, version))
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k")), data_dir


def test_the_read_is_public_and_lists_what_the_form_offers(api):
    client, _ = api
    body = client.get(BASE).json()
    assert body["hypotheses"] == [] and body["open"] == 0 and body["detail"] is None
    assert [p["id"] for p in body["plan_paths"]] == ["factor_screen", "forward_unit", "exploration_backtest", "incubation"]
    assert body["kinds"] == ["factor", "strategy"] and len(body["families"]) == 3 and body["literature"]


@pytest.mark.parametrize("path, body", [
    (BASE, payload()), (f"{BASE}/HY-20261116-01/drop", {"by": "o", "reason": "r"}),
])
def test_every_write_needs_the_api_key(api, path, body):
    client, data_dir = api
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert not (data_dir / rh.STORE.relpath).exists()


def test_record_then_drop(api):
    client, _ = api
    created = client.post(BASE, json=payload(), headers=KEY)
    record = created.json()["hypothesis"]
    assert created.status_code == 200 and record["hypothesis_id"].startswith("HY-") and record["status"] == "OPEN"
    assert client.get(BASE).json()["open"] == 1
    refused = client.post(BASE, json=payload(plan=["free_text_rule"]), headers=KEY)
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "PLAN"
    dropped = client.post(f"{BASE}/{record['hypothesis_id']}/drop", json={"by": "o", "reason": "r"}, headers=KEY)
    assert dropped.status_code == 200 and dropped.json()["status"] == "DROPPED"
    assert client.post(f"{BASE}/{record['hypothesis_id']}/drop", json={"by": "o", "reason": "r"},
                       headers=KEY).status_code == 409
    assert client.post(f"{BASE}/HY-20990101-01/drop", json={"by": "o", "reason": "r"}, headers=KEY).status_code == 404


def test_there_is_no_route_that_edits_a_record(api):
    client, _ = api
    record = client.post(BASE, json=payload(), headers=KEY).json()["hypothesis"]
    for method in (client.put, client.patch):
        assert method(f"{BASE}/{record['hypothesis_id']}", json=payload(statement="reworded"),
                      headers=KEY).status_code in (404, 405)
    assert client.get(BASE).json()["hypotheses"][0]["statement"] == payload()["statement"]


def test_a_factor_proposal_can_name_the_hypothesis_it_quantifies(api):
    client, _ = api
    record = client.post(BASE, json=payload(), headers=KEY).json()["hypothesis"]
    proposals = "/api/research/factor-proposals"
    unknown = client.post(proposals, json={**proposal_payload(), "hypothesis_id": "HY-20990101-01"}, headers=KEY)
    assert unknown.status_code == 422 and unknown.json()["detail"]["code"] == "HYPOTHESIS"
    created = client.post(proposals, json={**proposal_payload(), "hypothesis_id": record["hypothesis_id"]}, headers=KEY)
    assert created.status_code == 200 and created.json()["proposal"]["hypothesis_id"] == record["hypothesis_id"]
    row = client.get(BASE).json()["hypotheses"][0]
    assert row["stage"] == "QUANTIFIED" and row["links"][0]["type"] == "factor_proposal"
    assert row["links"][0]["entry_id"] == proposal_payload()["entry_id"]
    wf = {h["id"]: h for h in client.get("/api/research/workflow").json()["hypotheses"]}
    assert wf[record["hypothesis_id"]]["quantified_as"] == {"type": "factor_proposal",
                                                            "id": created.json()["proposal"]["proposal_id"]}


# --- strategy specs --------------------------------------------------------------------------------------------------

SPECS = "/api/research/strategy-specs"


def _spec(**over):
    return {"name": "trend book", "universe": "u100", "signal": None,
            "rule": {"kind": "trend_sign", "lookbacks_days": [28, 84]}, "start": "2021-01-04", "end": "2022-01-03",
            "submitted_by": "research session", **over}


def _owner(record_id, **over):
    return {"confirm": record_id, "approved_by": "IneffableGS", "note": "", **over}


def test_the_spec_read_is_public_and_shows_the_form_the_budget_and_the_cost(api):
    client, _ = api
    body = client.get(SPECS).json()
    assert body["records"] == [] and body["pending"] == 0 and body["kind"] == "strategy_spec"
    assert body["form"]["rules"]["kinds"] == ["quantile_long_short", "count_long_short", "trend_sign"]
    assert body["form"]["cost_bps_per_side"] == 8.5 and body["budget"]["limit"] == 12 and body["active_run"] is None
    assert body["cost"]["trials_after"] == body["cost"]["trials_now"] + 1 and body["stat_kind"] == "EXPLORATORY"
    assert client.get(f"{SPECS}/SP-20990101-01").status_code == 404


@pytest.mark.parametrize("path, body", [
    (SPECS, _spec()), (f"{SPECS}/SP-20261111-01/approve", _owner("SP-20261111-01")),
    (f"{SPECS}/SP-20261111-01/decline", _owner("SP-20261111-01")),
    (f"{SPECS}/SP-20261111-01/withdraw", {"by": "someone"}),
    (f"{SPECS}/SP-20261111-01/retry", _owner("SP-20261111-01")),
])
def test_every_spec_write_needs_the_api_key(api, path, body):
    client, data_dir = api
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert not (data_dir / "research" / "strategy_specs.json").exists()


def test_check_propose_and_the_owner_decides(api, monkeypatch):
    from sigforge.application import research_authoring as ra

    client, data_dir = api
    started = []
    monkeypatch.setattr(ra.runs, "start", lambda d, kind, rid, *, root=None: started.append((kind, rid)) or {
        "state": "QUEUED", "record_id": rid})
    checked = client.post(SPECS, json={**_spec(), "dry_run": True}, headers=KEY)
    assert checked.status_code == 200 and checked.json()["report"]["spec"]["cost_bps_per_side"] == 8.5
    assert not (data_dir / "research" / "strategy_specs.json").exists()
    bad = client.post(SPECS, json=_spec(rule={"kind": "martingale"}), headers=KEY)
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "RULE"

    record = client.post(SPECS, json=_spec(), headers=KEY).json()["record"]
    rid = record["record_id"]
    assert record["status"] == "PROPOSED" and client.get(SPECS).json()["pending"] == 1
    assert client.post(SPECS, json=_spec(name="again"), headers=KEY).json()["detail"]["code"] == "DUPLICATE_SPEC"
    wrong = client.post(f"{SPECS}/{rid}/approve", json=_owner("SP-00000000-00"), headers=KEY)
    assert wrong.status_code == 422 and wrong.json()["detail"]["code"] == "CONFIRM" and started == []
    approved = client.post(f"{SPECS}/{rid}/approve", json=_owner(rid), headers=KEY)
    assert approved.status_code == 200 and approved.json()["run"]["state"] == "QUEUED"
    assert started == [("strategy_spec", rid)]
    assert client.post(f"{SPECS}/{rid}/approve", json=_owner(rid), headers=KEY).status_code == 409
    assert client.get(f"{SPECS}/{rid}").json()["decided_by"] == "IneffableGS"

    other = client.post(SPECS, json=_spec(end="2022-01-10"), headers=KEY).json()["record"]["record_id"]
    assert client.post(f"{SPECS}/{other}/withdraw", json={"by": "research session"}, headers=KEY).json()[
        "status"] == "WITHDRAWN"
    waiting = client.get("/api/research/workflow").json()["queue"]["pending_runs"]
    assert waiting == []  # one approved, one withdrawn: nothing waits for the owner


def test_hypothesis_assist_endpoint_and_strategy_symbol_selection(api, monkeypatch):
    client, _ = api
    # Requires API key just like all POST /api/research/* endpoints
    assert client.post("/api/research/hypotheses/assist", json={"idea_text": "BTC 5m MACD divergence"}).status_code == 401
    assist = client.post("/api/research/hypotheses/assist", json={"idea_text": "BTCUSDT 5m MACD背离反转，95000-95400阻力位"}, headers=KEY)
    assert assist.status_code == 200
    body = assist.json()
    assert body["draft"]["kind"] == "strategy"
    assert body["next_step"]["prefill"]["symbol"] == "BTCUSDT"
    assert body["next_step"]["prefill"]["preset_resistance_text"] == "95000-95400"

    # Strategy spec supports custom symbol subset cleanly via weekly_backtest_job
    from sigforge.layer7_evolution.research import weekly_backtest_job as wbj

    spec = wbj.check_spec(
        {
            "universe": "u100",
            "symbols": ["btcusdt"],
            "rule": {"kind": "trend_sign", "lookbacks_days": [28]},
            "signal": None,
            "start": "2022-01-03",
            "end": "2022-08-01",
        },
        panel_factors=[],
        done_experiments={},
        today=__import__("datetime").date(2026, 11, 16),
        universe_symbols={"u100": ["BTCUSDT", "ETHUSDT", "SOLUSDT"]},
    )
    assert spec["symbols"] == ["BTCUSDT"]

    with pytest.raises(wbj.SpecError, match="symbols not in u100"):
        wbj.check_spec(
            {
                "universe": "u100",
                "symbols": ["FAKECOIN"],
                "rule": {"kind": "trend_sign", "lookbacks_days": [28]},
                "signal": None,
                "start": "2022-01-03",
                "end": "2022-08-01",
            },
            panel_factors=[],
            done_experiments={},
            today=__import__("datetime").date(2026, 11, 16),
            universe_symbols={"u100": ["BTCUSDT", "ETHUSDT"]},
        )

    with pytest.raises(wbj.SpecError, match="at least 5 symbols"):
        wbj.check_spec(
            {
                "universe": "u100",
                "symbols": ["BTCUSDT", "ETHUSDT"],
                "rule": {"kind": "quantile_long_short", "direction": "long", "quantile": 0.2},
                "signal": {"source": "panel_factor", "factor": "ret_28d"},
                "start": "2022-01-03",
                "end": "2022-08-01",
            },
            panel_factors=["ret_28d"],
            done_experiments={},
            today=__import__("datetime").date(2026, 11, 16),
            universe_symbols={"u100": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]},
        )


def test_delete_hypothesis_http_endpoint_requires_key_and_removes_unlinked(api):
    client, _ = api
    created = client.post(BASE, json=payload(), headers=KEY).json()["hypothesis"]
    hid = created["hypothesis_id"]
    assert client.delete(f"{BASE}/{hid}").status_code == 401
    res = client.delete(f"{BASE}/{hid}", headers=KEY)
    assert res.status_code == 200 and res.json() == {"ok": True, "deleted": hid}
    assert client.get(BASE).json()["hypotheses"] == []


from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api.frontend_bridge import mount_frontend
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _client(data_dir=None, ledger=None) -> TestClient:
    app = FastAPI()

    class SF:
        pass

    sf = SF()
    if data_dir is not None:
        sf.data_dir = data_dir
    if ledger is not None:
        sf.evaluation_ledger = ledger
    app.state.sf = sf
    mount_frontend(app)
    return TestClient(app)


def _seed(path) -> EvaluationLedger:
    led = EvaluationLedger(path)
    led.append(trace_id="1", symbol="BTC/USDT", kind="live_alpha", regime="trend",
               payload={"pnl_pct": 2.0, "pnl_usdt": 20.0, "alpha_ref": "a1"})
    led.append(trace_id="2", symbol="ETH/USDT", kind="live_alpha", regime="trend",
               payload={"pnl_pct": -1.0, "pnl_usdt": -5.0, "alpha_ref": "a1"})
    led.append(trace_id="3", symbol="BTC/USDT", kind="live_alpha", payload={"note": "no pnl"})
    led.append(trace_id="4", symbol="SOL/USDT", kind="paper_alpha", regime="range",
               payload={"pnl_pct": 3.0, "pnl_usdt": 9.0, "alpha_ref": "p1"})
    return led


def test_no_ledger_and_file_not_created(tmp_path):
    r = _client(data_dir=tmp_path).get("/api/attribution/by-symbol")
    body = r.json()
    assert r.status_code == 200
    assert body["available"] is False and body["rows"] is None
    assert body["reason"] == "NO_EVALUATION_LEDGER"
    assert body["truth"] == "execution"
    assert not (tmp_path / "sigforge_evaluation.db").exists()


def test_live_and_paper_never_merged(tmp_path):
    _seed(tmp_path / "sigforge_evaluation.db")
    c = _client(data_dir=tmp_path)  # read-only sqlite fallback
    live = c.get("/api/attribution/by-symbol").json()
    assert live["truth"] == "execution" and live["source"] == "evaluation_ledger_readonly"
    assert [r["key"] for r in live["rows"]] == ["BTC/USDT", "ETH/USDT"]
    assert live["total_records"] == 3 and live["skipped"] == 1 and live["available"] is True
    paper = c.get("/api/attribution/by-symbol?kind=paper_alpha").json()
    assert paper["truth"] == "paper"
    assert [r["key"] for r in paper["rows"]] == ["SOL/USDT"]


def test_attached_ledger_by_regime_and_alpha(tmp_path):
    c = _client(ledger=_seed(tmp_path / "x.db"))
    reg = c.get("/api/attribution/by-regime").json()
    assert reg["source"] == "evaluation_ledger"
    assert [r["key"] for r in reg["rows"]] == ["trend"]
    alpha = c.get("/api/attribution/by-alpha").json()
    assert alpha["rows"][0]["alpha_ref"] == "a1" and alpha["rows"][0]["trades"] == 2


def test_no_records(tmp_path):
    body = _client(ledger=EvaluationLedger(tmp_path / "e.db")).get("/api/attribution/by-symbol").json()
    assert body["reason"] == "NO_RECORDS" and body["rows"] is None


def test_by_factor_unavailable(tmp_path):
    body = _client(data_dir=tmp_path).get("/api/attribution/by-factor").json()
    assert body["available"] is False and body["reason"] == "NO_FACTOR_TAG_ON_FILLS" and body["rows"] is None


@pytest.mark.parametrize("path", ["/api/attribution/by-symbol?kind=bogus", "/api/attribution/by-nothing"])
def test_bad_input_422(tmp_path, path):
    assert _client(data_dir=tmp_path).get(path).status_code == 422


def test_by_alpha_mixed_pnl_and_pnlless_records(tmp_path):
    led = EvaluationLedger(tmp_path / "m.db")
    led.append(trace_id="1", symbol="BTC/USDT", kind="live_alpha", payload={"pnl_pct": 2.0, "alpha_ref": "a1"})
    led.append(trace_id="2", symbol="BTC/USDT", kind="live_alpha", payload={"pnl_pct": 1.0})  # numeric, no ref
    led.append(trace_id="3", symbol="BTC/USDT", kind="live_alpha", payload={"note": "no pnl"})
    led.append(trace_id="4", symbol="BTC/USDT", kind="live_alpha", payload={"pnl_pct": True, "alpha_ref": "a1"})
    r = _client(ledger=led).get("/api/attribution/by-alpha")
    body = r.json()
    assert r.status_code == 200
    assert [x["alpha_ref"] for x in body["rows"]] == ["a1"] and body["rows"][0]["trades"] == 1
    assert body["total_records"] == 4
    assert body["skipped"] == 3  # 2 pnl-less/bool excluded + 1 unmatched (no alpha_ref)


def test_by_alpha_no_numeric_pnl(tmp_path):
    led = EvaluationLedger(tmp_path / "n.db")
    led.append(trace_id="1", symbol="BTC/USDT", kind="live_alpha", payload={"note": "x"})
    body = _client(ledger=led).get("/api/attribution/by-alpha").json()
    assert body["available"] is False and body["rows"] is None
    assert body["reason"] == "NO_NUMERIC_PNL" and body["skipped"] == 1


def test_by_alpha_numeric_pnl_without_alpha_ref(tmp_path):
    # Real fill_ingest / native_projection rows carry pnl but no payload.alpha_ref.
    led = EvaluationLedger(tmp_path / "r.db")
    led.append(trace_id="1", symbol="BTC/USDT", kind="live_alpha", payload={"pnl_pct": 1.5, "pnl_usdt": 3.0})
    led.append(trace_id="2", symbol="ETH/USDT", kind="live_alpha", payload={"pnl_pct": -0.5})
    led.append(trace_id="3", symbol="ETH/USDT", kind="live_alpha", payload={"note": "no pnl"})
    c = _client(ledger=led)
    body = c.get("/api/attribution/by-alpha").json()
    assert body["available"] is False and body["rows"] is None
    assert body["reason"] == "NO_ALPHA_REF_ON_FILLS"
    assert body["total_records"] == 3 and body["skipped"] == 3
    # The same records still attribute by symbol.
    assert c.get("/api/attribution/by-symbol").json()["available"] is True


def test_attribution_requires_the_api_key(tmp_path):
    from sigforge.api.auth import install_api_auth

    app = FastAPI()

    class SF:
        pass

    sf = SF()
    sf.data_dir = tmp_path
    app.state.sf = sf
    mount_frontend(app)
    install_api_auth(app, api_key="k-attr")
    client = TestClient(app)
    for path in ("/api/attribution/by-symbol", "/api/attribution/by-alpha?kind=paper_alpha"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"X-API-Key": "k-attr"}).status_code == 200


def test_build_alpha_attribution_contract_unchanged():
    from sigforge.layer7_evolution.alpha.attribution import build_alpha_attribution

    with pytest.raises(TypeError):
        build_alpha_attribution([{"payload": {"note": "no pnl"}}])

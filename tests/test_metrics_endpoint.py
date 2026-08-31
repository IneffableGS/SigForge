"""P1-1: /metrics Prometheus endpoint tests."""

from __future__ import annotations

from types import SimpleNamespace


def _fake_sf(truth: dict) -> SimpleNamespace:
    repo = SimpleNamespace(load_execution_truth_state=lambda: dict(truth))
    manager = SimpleNamespace(list_pending=lambda: [])
    pipeline = SimpleNamespace(approval_manager=manager)
    return SimpleNamespace(repository=repo, pipeline=pipeline)


def _fake_hb() -> SimpleNamespace:
    return SimpleNamespace(
        heartbeat_age_sec=0.1,
        uptime_sec=42.0,
        service_instance_id="i-1",
        binance_environment="demo",
        runtime_mode="testnet",
        safety_state="normal",
    )


def test_render_metrics_healthy(monkeypatch) -> None:
    from sigforge.api.metrics import render_metrics_prometheus

    truth = {
        "truth_verified": True,
        "opens_blocked": False,
        "recovery_state": "synced",
        "sev1_count": 0,
    }
    monkeypatch.setattr(
        "sigforge.api.metrics._build_heartbeat_payload", lambda sf: _fake_hb()
    )
    body = render_metrics_prometheus(_fake_sf(truth)).decode("utf-8")
    assert "sigforge_truth_verified 1.0" in body
    assert "sigforge_opens_blocked 0.0" in body
    assert "sigforge_recovery_synced 1.0" in body
    assert "sigforge_sev1_count 0.0" in body
    assert "sigforge_pending_approvals 0.0" in body
    assert "sigforge_heartbeat_age_sec 0.1" in body
    assert "sigforge_process_uptime_sec 42.0" in body
    assert 'sigforge_runtime_info{environment="demo"' in body


def test_render_metrics_blocked(monkeypatch) -> None:
    from sigforge.api.metrics import render_metrics_prometheus

    truth = {
        "truth_verified": False,
        "opens_blocked": True,
        "recovery_state": "mismatch",
        "sev1_count": 1,
    }
    monkeypatch.setattr(
        "sigforge.api.metrics._build_heartbeat_payload", lambda sf: _fake_hb()
    )
    body = render_metrics_prometheus(_fake_sf(truth)).decode("utf-8")
    assert "sigforge_truth_verified 0.0" in body
    assert "sigforge_opens_blocked 1.0" in body
    assert "sigforge_recovery_synced 0.0" in body
    assert "sigforge_sev1_count 1.0" in body


def test_render_metrics_with_ledger_projection(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.api.metrics import render_metrics_prometheus

    ledger = EvaluationLedger(Path(tmp_path) / "eval.db")
    ledger.append(
        trace_id="a", symbol="SOL/USDT", kind="paper_alpha", payload={"alpha_bps": 1.0}
    )
    ledger.append(
        trace_id="b",
        symbol="SOL/USDT",
        kind="alpha_validation",
        payload={"ic": 0.04, "ic_ir": 0.9, "decay_halflife_days": 4},
    )
    repo = SimpleNamespace(load_execution_truth_state=lambda: {})
    manager = SimpleNamespace(list_pending=lambda: [])
    pipeline = SimpleNamespace(approval_manager=manager)
    sf = SimpleNamespace(repository=repo, pipeline=pipeline, evaluation_ledger=ledger)
    monkeypatch.setattr(
        "sigforge.api.metrics._build_heartbeat_payload", lambda s: _fake_hb()
    )
    body = render_metrics_prometheus(sf).decode("utf-8")
    assert "sigforge_paper_alpha_count 1.0" in body
    assert "sigforge_alpha_validation_count 1.0" in body
    assert "sigforge_alpha_validation_ic_latest 0.04" in body
    assert "sigforge_alpha_validation_ir_latest 0.9" in body
    assert "sigforge_alpha_validation_decay_days_latest 4.0" in body
    assert "sigforge_execution_gap_count 0.0" in body


def test_metrics_endpoint_returns_prometheus(tmp_path) -> None:
    import pytest

    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app

    sf = build_app(
        "paper",
        config_dir="config",
        data_dir=str(tmp_path / "data"),
        with_execution=False,
    )
    with TestClient(create_app(sf, watch_loop=False)) as client:
        r = client.get("/metrics")
        assert r.status_code == 200
        assert r.headers.get("content-type", "").startswith("text/plain")
        assert "sigforge_truth_verified" in r.text

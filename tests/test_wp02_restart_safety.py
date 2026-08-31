"""WP-02: restart safety (in-process service lifecycle simulation).

Real SCM/reboot drills are NOT VERIFIED in this environment; these tests
prove the state that must survive a restart: submission ledger, heartbeat,
and pending approvals, plus no duplicate execution after restart.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

pytest.importorskip("fastapi")

from sigforge.application.factory import build_app
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent(intent_id: str) -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _trading_app(tmp_path):
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.core.config.center import ConfigCenter
    from sigforge.layer5_execution.risk.limits import load_risk_limits

    settings = load_sigforge_settings("config/soak_demo")
    settings = settings.model_copy(
        update={
            "execution": settings.execution.model_copy(
                update={
                    "submission_ledger_v0": True,
                    "backend": "paper",
                    "auto_confirm_modes": ["paper"],
                    "policy_spine_v1": True,
                }
            )
        }
    )
    app = build_app(
        "paper",
        config_dir="config/soak_demo",
        data_dir=str(tmp_path),
        with_execution=True,
        static_data=True,
        settings=settings,
    )
    return app


def _run(app, intent, trace_id=None):
    """U2-R migration: single-flight restart assertions via the spine seam."""
    prop = app.pipeline.propose(intent, trace_id=trace_id)
    assert prop.approval is not None
    return app.pipeline.confirm_and_execute(prop.approval.approval_id, trace_id=trace_id)


def test_submission_ledger_survives_restart(tmp_path):
    """Test 4/8: restart 鈫?ledger persists 鈫?duplicate execution blocked."""
    app1 = _trading_app(tmp_path)
    intent = _intent("sig-wp02-restart")
    first = _run(app1, intent)
    assert first.success is True

    # "Restart": new app instance over the same data dir.
    app2 = _trading_app(tmp_path)
    assert app2.pipeline.submission_ledger is not None
    entry = app2.pipeline.submission_ledger.get(intent.intent_id)
    assert entry is not None
    assert entry.state.value == "submitted"

    second = _run(app2, intent)
    assert second.success is False
    assert "[SINGLE_FLIGHT]" in second.message


def test_heartbeat_written_by_serve_lifecycle(tmp_path):
    """Test 1/2: app lifecycle writes heartbeat on startup (fastapi testclient)."""
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app

    app = _trading_app(tmp_path)
    client = TestClient(create_app(app), headers={"X-API-Key": "test-secret-key"})
    with client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["health_status"] in {"healthy", "degraded", "blocked"}

    hb = tmp_path / "health" / "sigforge_heartbeat.json"
    assert hb.exists(), "heartbeat file must be written by the serve lifecycle"


def test_pending_approval_survives_restart(tmp_path):
    """Test 5: pending approvals persist in SQLite and reload after restart."""
    app1 = _trading_app(tmp_path)
    assert app1.pipeline is not None
    intent = _intent("sig-wp02-pending")
    proposal = app1.pipeline.propose(intent, trace_id="wp02-pending")
    assert proposal.approval is not None

    app2 = _trading_app(tmp_path)
    pending = app2.pipeline.list_pending()
    assert any(p.approval_id == proposal.approval.approval_id for p in pending)


def test_analysis_profile_blocks_live(tmp_path):
    """Test 7: analysis profile 鈫?live execution impossible."""
    from sigforge.application.factory import build_live_app

    with pytest.raises(ValueError, match="LIVE BLOCKED"):
        build_live_app(config_dir="config", data_dir=str(tmp_path / "live"))

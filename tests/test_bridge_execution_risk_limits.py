"""GET /api/execution/risk-limits: the live chain's risk limits as the risk rules read them."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

import sigforge.api.frontend_bridge as bridge


def _client(config_dir) -> TestClient:
    app = FastAPI()
    app.include_router(bridge.router)
    app.state.sf = SimpleNamespace(config_dir=config_dir)
    return TestClient(app)


def test_limits_come_from_the_runtime_config_dir(tmp_path) -> None:
    (tmp_path / "sigforge_risk.yaml").write_text(
        "max_position_pct: 0.05\n"
        "max_daily_loss_pct: 0.02\n"
        "max_drawdown_pct: 0.08\n"
        "max_open_positions: 2\n"
        "approval_timeout_sec: 300\n"
        "max_leverage: 2\n"
        "max_notional_hard_cap_usdt: 1500\n",
        encoding="utf-8",
    )
    body = _client(tmp_path).get("/api/execution/risk-limits").json()
    assert body["source"] == "sigforge_risk"
    assert body["appliesTo"] == "live_order_chain"
    assert body["paperAccountEnforced"] is False
    assert body["configFile"] == f"{tmp_path.name}/sigforge_risk.yaml"
    assert body["limits"] == {
        "maxOpenPositions": 2,
        "maxPositionPct": 0.05,
        "maxLeverage": 2.0,
        "maxNotionalHardCapUsdt": 1500.0,
        "maxDailyLossPct": 0.02,
        "maxDrawdownPct": 0.08,
        "approvalTimeoutSec": 300,
    }


def test_absent_hard_cap_and_timeout_stay_null(tmp_path) -> None:
    (tmp_path / "sigforge_risk.yaml").write_text("max_daily_loss_pct: 0.03\n", encoding="utf-8")
    limits = _client(tmp_path).get("/api/execution/risk-limits").json()["limits"]
    assert limits["maxNotionalHardCapUsdt"] is None
    assert limits["approvalTimeoutSec"] is None
    # The rule engine's own defaults are what it enforces, so they are reported as such.
    assert limits["maxOpenPositions"] == 3
    assert limits["maxLeverage"] == 3.0


def test_unreadable_config_reports_an_error_not_defaults(tmp_path) -> None:
    body = _client(tmp_path / "missing").get("/api/execution/risk-limits").json()
    assert body["limits"] is None
    assert body["source"] == "sigforge_risk:error"
    assert "FileNotFoundError" in body["error"]


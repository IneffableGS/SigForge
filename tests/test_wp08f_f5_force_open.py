"""WP-08F F-5 S1: force_open explicit sample driver (Demo-only, HITL kept).

force_open=true turns a hold decision into a minimal LONG market intent that
still flows through propose -> HITL approval -> SafetyGate -> Risk -> Ledger ->
OMS -> Exchange. It is ONLY allowed for mode=demo; every other mode fails
closed. Default force_open=false keeps existing behavior untouched.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")

from sigforge.api.app import TradeRequest  # noqa: E402
from sigforge.application.trade_service import _force_open_intent  # noqa: E402
from sigforge.contracts.intent import IntentType  # noqa: E402


# ---------------------------------------------------------------------------
# RED: force_open field + intent construction
# ---------------------------------------------------------------------------


def test_trade_request_force_open_default_false():
    assert TradeRequest(symbol="BTC/USDT", mode="demo").force_open is False
    assert TradeRequest(symbol="BTC/USDT", mode="demo", force_open=True).force_open is True


def test_force_open_intent_is_minimal_long_market():
    from datetime import datetime, timezone

    intent = _force_open_intent("BTC/USDT")
    assert intent.symbol == "BTC/USDT"
    assert intent.intent_type == IntentType.OPEN_LONG
    assert intent.entry is not None
    assert intent.entry.type == "market"
    # 2% keeps the notional above the venue min (50 USDT) after precision floor.
    assert intent.entry.size_pct_equity == Decimal("0.02")
    assert intent.valid_until > datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# RED: force_open must be demo-only (API layer fail-closed)
# ---------------------------------------------------------------------------


def test_force_open_non_demo_fails_closed(monkeypatch, tmp_path):
    # Plain app (no _runtime_mode pin): force_open + non-demo mode must 400.
    monkeypatch.setenv("SIGFORGE_API_KEY", "test-secret-key")
    # S1: legacy testnet construction is retired; build the app on DEMO.
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "force-open-fake-demo-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "force-open-fake-demo-secret")
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment

    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir=str(tmp_path / "data"),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
    )
    with TestClient(create_app(sf, watch_loop=False)) as client:
        resp = client.post(
            "/trade",
            json={"symbol": "BTC/USDT", "mode": "testnet", "force_open": True},
            headers={"X-API-Key": "test-secret-key"},
        )
        assert resp.status_code == 400
        assert "demo" in str(resp.json())


# ---------------------------------------------------------------------------
# RED: hold + force_open produces an approval (HITL), no direct execution
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_force_open_hold_creates_approval_not_execution(
    monkeypatch, tmp_path, binance_fake_demo_credentials
):
    from sigforge.application.factory import build_app
    from sigforge.application.trade_service import TradeService
    from sigforge.contracts.trading_context import TradingMode
    from sigforge.core.config.binance_env import BinanceEnvironment
    from tests.conftest import seed_execution_truth_ok, seed_safety_normal

    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir=str(tmp_path / "data"),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
        confirm_live=False,
        env=__import__("sigforge.core.config.settings", fromlist=["EnvSettings"]).EnvSettings(
            api_key="k", api_secret="s"
        ),
    )
    # No network: mock read-only exchange price/equity used by risk pre_check.
    monkeypatch.setattr(sf.pipeline.exchange, "fetch_balance_usdt", lambda: Decimal("5000"))
    monkeypatch.setattr(sf.pipeline.exchange, "fetch_ticker_price", lambda s: Decimal("65000"))
    monkeypatch.setattr(sf.pipeline.exchange, "fetch_position_size", lambda s: Decimal("0"))
    # Safety Gate requires verified truth + Safety NORMAL to allow opens.
    seed_execution_truth_ok(sf.repository)
    seed_safety_normal(sf.repository)
    # PositionSync latch: recovery_v0 + testnet starts opens_blocked=True;
    # a successful sync (venue flat == internal flat) clears it.
    ps = sf.pipeline.position_sync
    sync = ps.sync("BTC/USDT", venue_size=Decimal("0"), mode=TradingMode.TESTNET)
    assert sync.matched and not ps.opens_blocked

    class _HoldAnalyze:
        async def analyze(self, *a, **k):
            return SimpleNamespace(
                trace_id="t-force",
                symbol="BTC/USDT",
                snapshot=None,
                forecast=None,
                research=None,
                decision=None,
                intent=None,
                regime="",
                reasoning_steps=0,
                event_count=0,
                report=None,
                state={},
                layer_health=None,
            )

    svc = TradeService(sf)
    svc._analyze = _HoldAnalyze()  # type: ignore[attr-defined]
    result = await svc.trade("BTC/USDT", force_open=True, horizon=6)
    # HITL: approval must be created, order must NOT be executed.
    assert result.proposal is not None
    assert result.proposal.approval is not None
    assert result.order is None


# ---------------------------------------------------------------------------
# Default force_open=false behavior unchanged
# ---------------------------------------------------------------------------


def test_default_force_open_false_request_accepted_without_demo_restriction(
    monkeypatch, tmp_path
):
    # mode=testnet without force_open must NOT hit the demo-only check.
    monkeypatch.setenv("SIGFORGE_API_KEY", "test-secret-key")
    # S1: legacy testnet construction is retired; build the app on DEMO.
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "force-open-fake-demo-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "force-open-fake-demo-secret")
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment

    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir=str(tmp_path / "data"),
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
    )
    with TestClient(create_app(sf, watch_loop=False)) as client:
        resp = client.post(
            "/trade",
            json={"symbol": "BTC/USDT", "mode": "testnet"},
            headers={"X-API-Key": "test-secret-key"},
        )
        # Not a force_open schema rejection; downstream gate may 503/other.
        assert resp.status_code != 400 or "demo" not in str(resp.json())

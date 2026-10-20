"""First Order Blocker B - live startup Truth/Risk hardening seam tests.

Covers ``ensure_live_startup_truth_and_risk`` + the ``cmd_trade --live``
call-site: stale testnet risk_state must be refreshed to MAINNET trusted on
live startup; any truth / reconciliation / risk failure fails closed before
an intent / approval / order can be created; non-live paths and Phase13 are
untouched.
"""

from __future__ import annotations

import argparse
import inspect
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.trading_runtime import (
    LiveStartupTruthError,
    ensure_live_startup_truth_and_risk,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk_state import RiskStateService
from sigforge.persistence.repository import Repository


ROOT = Path(__file__).resolve().parents[1]


def _seed_truth_ok(repo: Repository) -> None:
    repo.save_execution_truth_state(
        type(
            "R",
            (),
            {
                "truth_verified": True,
                "opens_blocked": False,
                "recovery_state": "synced",
                "symbols_synced": ("BTC/USDT",),
                "error": None,
            },
        )()
    )


def _sf(tmp_path: Path, *, mode: str = "live") -> SimpleNamespace:
    repo = Repository(tmp_path / "sigforge.db")
    _seed_truth_ok(repo)
    exchange = FakeExchange(
        balance=Decimal("150"),
        prices={"BTC/USDT": Decimal("65000")},
    )
    return SimpleNamespace(
        mode=mode,
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        repository=repo,
        risk_state_service=RiskStateService(
            repo, exchange, symbols=("BTC/USDT",)
        ),
        settings=SimpleNamespace(
            profile_role="trading",
            symbols=("BTC/USDT",),
            execution=SimpleNamespace(risk_halting_v0=True),
        ),
        pipeline=SimpleNamespace(
            audit=SimpleNamespace(log_risk_halting=lambda **kw: None)
        ),
    )


def _seed_stale_risk_state(sf: SimpleNamespace) -> None:
    sf.repository.save_risk_state(
        {
            "schema_version": "1",
            "mode": "testnet",
            "trusted": False,
            "degraded": True,
            "timestamp": "2026-08-11T00:00:00+00:00",
            "error": "venue_position_without_truth_entry:stale",
        }
    )


def _recovery_ready(*_args, **_kwargs) -> dict:
    return {"phase": "ready", "truth_verified": True, "reason": "ok"}


async def _risk_check_noop(sf: SimpleNamespace) -> dict:
    """Patched runtime check: REAL trusted refresh + noop verdict."""
    sf.risk_state_service.refresh(mode=sf.mode, require_trusted=True)
    return {"kind": "noop"}


def _make_fail_check(kind: str):
    async def _check(*_args, **_kwargs) -> dict:
        return {"kind": kind, "reason": f"{kind}_reason"}

    return _check


@pytest.mark.asyncio
async def test_stale_testnet_risk_state_refreshed_on_live_startup(
    tmp_path, monkeypatch
) -> None:
    sf = _sf(tmp_path)
    _seed_stale_risk_state(sf)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        _recovery_ready,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check",
        _risk_check_noop,
    )

    await ensure_live_startup_truth_and_risk(sf)

    state = sf.repository.load_risk_state()
    assert state["mode"] == "live"
    assert state["trusted"] is True
    assert state["degraded"] is False


@pytest.mark.asyncio
async def test_truth_reconciliation_failure_fails_closed(tmp_path, monkeypatch) -> None:
    sf = _sf(tmp_path)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        lambda *a, **k: {
            "phase": "blocked",
            "truth_verified": False,
            "reason": "startup recovery failed; truth unverified",
        },
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check",
        _risk_check_noop,
    )
    with pytest.raises(LiveStartupTruthError):
        await ensure_live_startup_truth_and_risk(sf)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind",
    ["untrusted_skip", "refresh_error", "evaluation_error", "halt", "skipped"],
)
async def test_risk_refresh_failure_fails_closed(tmp_path, monkeypatch, kind) -> None:
    sf = _sf(tmp_path)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        _recovery_ready,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check",
        _make_fail_check(kind),
    )
    with pytest.raises(LiveStartupTruthError):
        await ensure_live_startup_truth_and_risk(sf)


@pytest.mark.asyncio
async def test_already_fresh_state_is_idempotent(tmp_path, monkeypatch) -> None:
    sf = _sf(tmp_path)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        _recovery_ready,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check",
        _risk_check_noop,
    )
    await ensure_live_startup_truth_and_risk(sf)
    first = sf.repository.load_risk_state()
    await ensure_live_startup_truth_and_risk(sf)
    second = sf.repository.load_risk_state()
    assert second["mode"] == "live"
    assert second["trusted"] is True
    assert second["degraded"] is False
    assert second["mode"] == first["mode"]


@pytest.mark.asyncio
async def test_non_live_mode_is_noop(tmp_path, monkeypatch) -> None:
    sf = _sf(tmp_path, mode="paper")
    called: list[str] = []
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        lambda *a, **k: called.append("recovery") or {},
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check",
        lambda *a, **k: called.append("risk") or {},
    )
    await ensure_live_startup_truth_and_risk(sf)
    assert called == []


def _fake_app() -> SimpleNamespace:
    return SimpleNamespace(
        mode="live",
        settings=SimpleNamespace(
            execution=SimpleNamespace(
                auto_confirm_modes=[],
                approval_expired_v0=True,
            )
        ),
        bus=None,
        pipeline=None,
    )


def _trade_args() -> argparse.Namespace:
    return argparse.Namespace(
        symbol="BTC/USDT",
        config_dir="config/small_live",
        data_dir="data/small_live",
        confirm=False,
        dry_run=False,
        json=True,
        profile="live_credible",
        live=True,
        testnet=False,
        paper=False,
        shadow_dry_run=False,
        # argparse default of ``trade --strategy-decision-id`` (0332c95); the
        # service, not the CLI, owns the fail-closed check on a missing id.
        strategy_decision_id=None,
    )


@pytest.mark.asyncio
async def test_cmd_trade_live_startup_blocked_no_order(monkeypatch) -> None:
    from sigforge.cli import trade as trade_mod

    calls: list[str] = []

    async def _blocked_ensure(_sf) -> None:
        calls.append("ensure")
        raise LiveStartupTruthError("MAINNET truth/risk blocked")

    class _StubTradeService:
        def __init__(self, app) -> None:
            self.app = app

        async def trade(self, *_args, **_kwargs):
            calls.append("trade")
            return SimpleNamespace(
                intent=None,
                proposal=None,
                order=None,
                message="ok",
                trace_id="t",
                regime="r",
            )

    monkeypatch.setattr(
        "sigforge.application.factory.build_app",
        lambda *a, **k: _fake_app(),
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.TradeService",
        _StubTradeService,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.ensure_live_startup_truth_and_risk",
        _blocked_ensure,
    )
    monkeypatch.setattr(
        "sigforge.cli.trade.print_trade_result",
        lambda *a, **k: None,
    )

    rc = await trade_mod.cmd_trade(_trade_args())
    assert rc == 1
    assert calls == ["ensure"]


@pytest.mark.asyncio
async def test_cmd_trade_live_ensure_before_trade(monkeypatch) -> None:
    from sigforge.cli import trade as trade_mod

    calls: list[str] = []

    async def _ok_ensure(_sf) -> None:
        calls.append("ensure")

    async def _ok_readiness(_sf) -> dict:
        calls.append("readiness")
        return {"rounds": 3}

    class _StubTradeService:
        def __init__(self, app) -> None:
            self.app = app

        async def trade(self, *_args, **_kwargs):
            calls.append("trade")
            return SimpleNamespace(
                intent=None,
                proposal=None,
                order=None,
                message="ok",
                trace_id="t",
                regime="r",
            )

    monkeypatch.setattr(
        "sigforge.application.factory.build_app",
        lambda *a, **k: _fake_app(),
    )
    monkeypatch.setattr(
        "sigforge.application.trade_service.TradeService",
        _StubTradeService,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.ensure_live_startup_truth_and_risk",
        _ok_ensure,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.ensure_live_venue_readiness",
        _ok_readiness,
    )
    monkeypatch.setattr(
        "sigforge.cli.trade.print_trade_result",
        lambda *a, **k: None,
    )

    rc = await trade_mod.cmd_trade(_trade_args())
    assert rc == 0
    assert calls == ["ensure", "readiness", "trade"]


@pytest.mark.asyncio
async def test_phase13_untouched(tmp_path, monkeypatch) -> None:
    status = ROOT / "data" / "phase13_accumulation_status.json"
    before = status.stat().st_mtime_ns if status.exists() else None
    sf = _sf(tmp_path)
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        _recovery_ready,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_risk_halting_check",
        _risk_check_noop,
    )
    await ensure_live_startup_truth_and_risk(sf)
    after = status.stat().st_mtime_ns if status.exists() else None
    assert after == before
    source = inspect.getsource(ensure_live_startup_truth_and_risk).lower()
    assert "phase13" not in source
    assert "h07" not in source

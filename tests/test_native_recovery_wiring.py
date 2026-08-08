"""Native Recovery Wiring — DI, Fail-Closed, CLI (OV Recovery plan)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.position_sync import (
    PositionSync,
    PositionSyncResult,
    RecoveryState,
)
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _oms(tmp_path):
    repo = Repository(tmp_path / "r.db")
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    return OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
    )


def _intent(intent_type: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-rec-1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="recovery wiring",
        leverage=1,
    )


def _trading_context():
    from sigforge.contracts.trading_context import (
        CapitalLimit,
        ExecutionBackend,
        TradingContext,
    )
    from sigforge.contracts.trading_state import TradingState

    return TradingContext(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet_default",
        approval_policy="hitl",
        capital_limit=CapitalLimit(min_usdt=Decimal("100"), max_usdt=Decimal("50000")),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )


def test_testnet_recovery_starts_blocked(tmp_path) -> None:
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.TESTNET)
    assert sync.opens_blocked is True
    assert sync.recovery_state == RecoveryState.INIT_REQUIRED


def test_dry_run_recovery_does_not_start_blocked(tmp_path) -> None:
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.DRY_RUN)
    assert sync.opens_blocked is False


def test_sync_matched_clears_block(tmp_path) -> None:
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode="testnet")
    result = sync.sync("BTC/USDT", venue_size=Decimal("0"), mode=TradingMode.TESTNET)
    assert result.matched is True
    assert sync.opens_blocked is False
    assert sync.recovery_state == RecoveryState.SYNCED


def test_sync_mismatch_blocks(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.record_fill(
        fill_id="f-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.1"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    sync = PositionSync(oms, recovery_v0=True, mode="testnet")
    result = sync.sync("BTC/USDT", venue_size=Decimal("1"), mode=TradingMode.TESTNET)
    assert result.matched is False
    assert sync.opens_blocked is True
    assert sync.recovery_state == RecoveryState.MISMATCH


def test_open_blocked_before_sync_via_guard(tmp_path) -> None:
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.TESTNET)
    guard = RiskGuard(RiskEngine(_limits()), recovery_v0=True, position_sync=sync)
    ctx = RiskContext(equity_usdt=Decimal("10000"), current_price=Decimal("100"))
    pre = guard.pre(_intent(), ctx, trading_context=_trading_context())
    assert pre.passed is False
    assert any("POSITION_SYNC" in r for r in pre.reasons)


@pytest.mark.parametrize("intent_type", [IntentType.ADD, IntentType.REVERSE])
def test_add_reverse_blocked_before_sync_via_guard(tmp_path, intent_type: IntentType) -> None:
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.TESTNET)
    guard = RiskGuard(RiskEngine(_limits()), recovery_v0=True, position_sync=sync)
    ctx = RiskContext(
        equity_usdt=Decimal("10000"),
        current_price=Decimal("100"),
        open_position_count=1,
    )
    pre = guard.pre(_intent(intent_type), ctx, trading_context=_trading_context())
    assert pre.passed is False
    assert any("POSITION_SYNC" in r for r in pre.reasons)


def test_mark_failed_keeps_blocked(tmp_path) -> None:
    sync = PositionSync(_oms(tmp_path), recovery_v0=True, mode=TradingMode.TESTNET)
    sync.mark_failed("fill_recovery_failed")
    assert sync.recovery_state == RecoveryState.FAILED
    assert sync.opens_blocked is True


def test_fake_fetch_position_size_default_zero() -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")


def test_fake_fetch_position_size_settable() -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("0.001"))
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0.001")


def test_build_testnet_app_injects_recovery_when_flag_on(tmp_path) -> None:
    """S1: legacy testnet execution construction is retired (fail-closed).

    Recovery injection coverage moves to the demo factory in S2.
    """
    from pathlib import Path

    from sigforge.application.factory import build_testnet_app
    from sigforge.core.config.binance_env import DeprecatedTestnetError
    from sigforge.core.config.settings import EnvSettings, load_sigforge_settings

    settings = load_sigforge_settings(Path("config/soak_testnet"))
    settings = settings.model_copy(deep=True)
    settings.execution = settings.execution.model_copy(update={"recovery_v0": True})
    with pytest.raises(DeprecatedTestnetError):
        build_testnet_app(
            config_dir=Path("config/soak_testnet"),
            data_dir=tmp_path,
            settings=settings,
            env=EnvSettings(api_key="k", api_secret="s"),
        )


def test_build_testnet_app_no_recovery_when_flag_off(tmp_path) -> None:
    """S1: legacy testnet execution construction is retired (fail-closed)."""
    from pathlib import Path

    from sigforge.application.factory import build_testnet_app
    from sigforge.core.config.binance_env import DeprecatedTestnetError
    from sigforge.core.config.settings import EnvSettings, load_sigforge_settings

    settings = load_sigforge_settings(Path("config"))
    settings = settings.model_copy(deep=True)
    settings.execution = settings.execution.model_copy(update={"recovery_v0": False})
    with pytest.raises(DeprecatedTestnetError):
        build_testnet_app(
            config_dir=Path("config"),
            data_dir=tmp_path,
            settings=settings,
            env=EnvSettings(api_key="k", api_secret="s"),
        )


def test_build_testnet_app_rejects_recovery_without_risk_guard(tmp_path) -> None:
    """S1: retirement guard fires before interlock validation (fail-closed);
    interlock coverage moves to the demo factory in S2."""
    from pathlib import Path

    from sigforge.application.factory import build_testnet_app
    from sigforge.core.config.binance_env import DeprecatedTestnetError
    from sigforge.core.config.settings import EnvSettings, load_sigforge_settings

    settings = load_sigforge_settings(Path("config/soak_testnet"))
    settings = settings.model_copy(deep=True)
    settings.execution = settings.execution.model_copy(
        update={"recovery_v0": True, "risk_guard_v0": False}
    )
    with pytest.raises(DeprecatedTestnetError):
        build_testnet_app(
            config_dir=Path("config/soak_testnet"),
            data_dir=tmp_path,
            settings=settings,
            env=EnvSettings(api_key="k", api_secret="s"),
        )


def test_native_recovery_cli_pass_empty_exposure(tmp_path, monkeypatch) -> None:
    from sigforge.cli.admin_native_recovery import run_native_recovery

    class _Ex:
        def fetch_position_size(self, symbol: str) -> Decimal:
            return Decimal("0")

    class _Sync:
        opens_blocked = True
        recovery_state = RecoveryState.INIT_REQUIRED
        last_alert = None

        def mark_empty_exposure_synced(self) -> None:
            self.opens_blocked = False
            self.recovery_state = RecoveryState.SYNCED

        def mark_failed(self, reason: str) -> None:
            pass

    class _Recover:
        def recover_open_orders(self) -> int:
            return 0

    class _Repo:
        def list_open_positions(self):
            return []

        def list_orders(self, *, statuses=None):
            return []

        def save_execution_truth_state(self, result) -> None:
            self.last_truth = result

    class _Oms:
        def __init__(self) -> None:
            self.exchange = _Ex()
            self.repository = _Repo()

        def recompute_position(self, symbol: str):
            return None

    class _Pipe:
        signal_bridge = None
        recovery_v0 = True
        oms = _Oms()
        position_sync = _Sync()
        fill_recovery = _Recover()
        repo = oms.repository

    class _FakeApp:
        mode = "testnet"
        settings = type(
            "S",
            (),
            {
                "execution": type(
                    "E",
                    (),
                    {
                        "backend": "native",
                        "recovery_v0": True,
                        "oms_lifecycle_v0": True,
                        "fill_immutable_v0": True,
                        "native_alpha_projection_v0": True,
                    },
                )(),
                "symbols": ["BTC/USDT"],
            },
        )()
        pipeline = _Pipe()

    monkeypatch.setattr(
        "sigforge.application.factory.build_testnet_app",
        lambda **kwargs: _FakeApp(),
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="testnet",
    )
    assert code == 0
    assert report["verdict"] == "PASS"
    assert report.get("empty_exposure_pass") is True


def test_native_recovery_cli_blocked_on_mismatch(tmp_path, monkeypatch) -> None:
    from sigforge.cli.admin_native_recovery import run_native_recovery

    class _Pos:
        symbol = "BTC/USDT"
        size = Decimal("0.1")
        side = "long"

    class _Ex:
        def fetch_position_size(self, symbol: str) -> Decimal:
            return Decimal("0.5")

    class _Sync:
        def __init__(self) -> None:
            self.opens_blocked = True
            self.recovery_state = RecoveryState.INIT_REQUIRED
            self.last_alert = None

        def mark_failed(self, reason: str) -> None:
            pass

        def mark_empty_exposure_synced(self) -> None:
            pass

        def sync(self, symbol, *, venue_size, mode):
            self.opens_blocked = True
            self.recovery_state = RecoveryState.MISMATCH
            self.last_alert = "position mismatch"
            return PositionSyncResult(
                matched=False,
                oms_size=Decimal("0.1"),
                venue_size=venue_size,
                alert=self.last_alert,
                opens_blocked=True,
            )

    class _Recover:
        def recover_open_orders(self) -> int:
            return 0

    class _Repo:
        def list_open_positions(self):
            return [_Pos()]

        def list_orders(self, *, statuses=None):
            return []

        def save_execution_truth_state(self, result) -> None:
            self.last_truth = result

    class _Oms:
        def __init__(self) -> None:
            self.exchange = _Ex()
            self.repository = _Repo()

        def recompute_position(self, symbol: str):
            return None

    class _Pipe:
        signal_bridge = None
        recovery_v0 = True
        oms = _Oms()
        position_sync = _Sync()
        fill_recovery = _Recover()
        repo = oms.repository

    class _FakeApp:
        mode = "testnet"
        settings = type(
            "S",
            (),
            {
                "execution": type(
                    "E",
                    (),
                    {
                        "backend": "native",
                        "recovery_v0": True,
                        "oms_lifecycle_v0": True,
                        "fill_immutable_v0": True,
                        "native_alpha_projection_v0": True,
                    },
                )(),
                "symbols": ["BTC/USDT"],
            },
        )()
        pipeline = _Pipe()

    monkeypatch.setattr(
        "sigforge.application.factory.build_testnet_app",
        lambda **kwargs: _FakeApp(),
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="testnet",
    )
    assert code == 2
    assert report["verdict"] == "BLOCKED"
    assert report["opens_blocked"] is True


def test_native_recovery_cli_error_not_native_path(tmp_path, monkeypatch) -> None:
    from sigforge.cli.admin_native_recovery import run_native_recovery

    class _Pipe:
        signal_bridge = None
        recovery_v0 = True
        position_sync = object()
        fill_recovery = object()
        oms = type("O", (), {"exchange": type("E", (), {})()})()

    class _FakeApp:
        mode = "testnet"
        settings = type(
            "S",
            (),
            {
                "execution": type(
                    "E",
                    (),
                    {
                        "backend": "freqtrade",
                        "recovery_v0": True,
                        "oms_lifecycle_v0": True,
                        "fill_immutable_v0": True,
                        "native_alpha_projection_v0": True,
                    },
                )(),
                "symbols": ["BTC/USDT"],
            },
        )()
        pipeline = _Pipe()

    monkeypatch.setattr(
        "sigforge.application.factory.build_testnet_app",
        lambda **kwargs: _FakeApp(),
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="testnet",
    )
    assert code == 1
    assert report["verdict"] == "ERROR"
    assert report["reason"] == "not_native_path"

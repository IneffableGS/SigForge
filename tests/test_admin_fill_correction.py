"""P1-4: admin fill-correction CLI tests (immutable fill, audited VOID)."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync
from sigforge.persistence.repository import Repository


class FakeAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def log_fill_correction(self, **kwargs) -> None:
        self.events.append(kwargs)


def _seed(oms) -> None:
    oms.record_execution(
        fill_id="28531120445:1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.0008"),
        price=Decimal("64995.1"),
        client_order_id="g6-entry",
        exchange_order_id="28531120445",
        intent_type="open_long",
    )
    oms.record_execution(
        fill_id="28529624801:1",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("0.0008"),
        price=Decimal("65183.5"),
        client_order_id="f1-cleanup-reduce",
        exchange_order_id="28529624801",
        intent_type="close",
    )
    oms.record_execution(
        fill_id="28531153265:1",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("0.0008"),
        price=Decimal("64984.9"),
        client_order_id="g6-recovery-close",
        exchange_order_id="28531153265",
        intent_type="close",
    )


def _fake_sf(tmp_path):
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    repo = Repository(tmp_path / "cli.db")
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    ps = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    fr = FillRecovery(oms, ex, recovery_v0=True)
    audit = FakeAudit()
    pipeline = SimpleNamespace(
        oms=oms,
        audit=audit,
        position_sync=ps,
        fill_recovery=fr,
        recovery_v0=True,
        submission_ledger=None,
        exchange=ex,
        repo=repo,
    )
    settings = SimpleNamespace(
        profile_role="trading",
        execution=SimpleNamespace(fill_immutable_v0=True),
        symbols=["BTC/USDT"],
    )
    return (
        SimpleNamespace(
            pipeline=pipeline,
            mode="testnet",
            settings=settings,
            repository=repo,
            data_dir=tmp_path,
        ),
        repo,
        oms,
        ex,
    )


def test_admin_fill_correction_void(tmp_path) -> None:
    from sigforge.cli.admin_fill_correction import run_fill_correction

    sf, repo, oms, ex = _fake_sf(tmp_path)
    _seed(oms)
    assert repo.get_open_position_for_symbol("BTC/USDT").side == "short"

    code, report = run_fill_correction(
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path),
        fill_id="28529624801:1",
        reason="G6 idempotency collision historical order reused",
        source="g6-rca",
        evidence="admin cli test",
        _sf=sf,
    )
    assert code == 0
    assert report["ok"] is True
    assert report["correction"]["original_fill_id"] == "28529624801:1"
    assert report["correction"]["correction_type"] == "VOID"
    assert repo.get_fill("28529624801:1") is not None
    assert repo.get_open_position_for_symbol("BTC/USDT") is None
    assert report["reconciliation"]["phase"] == "ready"
    assert report["reconciliation"]["truth_verified"] is True


def test_admin_fill_correction_unknown_fill(tmp_path) -> None:
    from sigforge.cli.admin_fill_correction import run_fill_correction

    sf, repo, oms, ex = _fake_sf(tmp_path)
    code, report = run_fill_correction(
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path),
        fill_id="nope:1",
        reason="r",
        source="s",
        _sf=sf,
    )
    assert code == 1
    assert report["ok"] is False
    assert "unknown fill_id" in report["error"]


def test_admin_fill_correction_double_void(tmp_path) -> None:
    from sigforge.cli.admin_fill_correction import run_fill_correction

    sf, repo, oms, ex = _fake_sf(tmp_path)
    _seed(oms)
    run_fill_correction(
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path),
        fill_id="28529624801:1",
        reason="r1",
        source="s1",
        _sf=sf,
    )
    code, report = run_fill_correction(
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path),
        fill_id="28529624801:1",
        reason="r2",
        source="s2",
        _sf=sf,
    )
    assert code == 1
    assert "already has a VOID correction" in report["error"]

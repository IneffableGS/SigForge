"""Phase 3C-1: RiskState drawdown + peak equity (no rules yet)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk_state import RiskSnapshot, RiskStateService
from sigforge.persistence.repository import Repository


def _repo(tmp_path) -> Repository:
    return Repository(tmp_path / "risk.db")


def _seed_truth_ok(repo: Repository) -> None:
    repo.save_execution_truth_state(
        type(
            "R",
            (),
            {
                "truth_verified": True,
                "opens_blocked": False,
                "recovery_state": "synced",
                "reconciliation": type("C", (), {"passed": True, "sev1_count": 0})(),
                "recover_count": 0,
                "symbols_synced": ("BTC/USDT",),
                "error": None,
            },
        )()
    )


def _flat_ex(balance: Decimal) -> FakeExchange:
    ex = FakeExchange(balance=balance, prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    return ex


def test_first_snapshot_peak_equals_equity_zero_drawdown(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    snap = RiskStateService(repo, _flat_ex(Decimal("1000")), symbols=("BTC/USDT",)).refresh(
        mode="testnet"
    )
    assert snap.peak_equity_usdt == Decimal("1000")
    assert snap.drawdown_pct == Decimal("0")


def test_peak_holds_and_drawdown_grows_same_day(tmp_path) -> None:
    path = tmp_path / "risk.db"
    repo = Repository(path)
    _seed_truth_ok(repo)
    # High-water mark
    RiskStateService(repo, _flat_ex(Decimal("1000")), symbols=("BTC/USDT",)).refresh(
        mode="testnet"
    )
    # Equity drops; peak must be retained -> drawdown = (1000-900)/1000 = 0.1
    snap = RiskStateService(repo, _flat_ex(Decimal("900")), symbols=("BTC/USDT",)).refresh(
        mode="testnet"
    )
    assert snap.peak_equity_usdt == Decimal("1000")
    assert snap.drawdown_pct == Decimal("0.1")


def test_new_high_updates_peak(tmp_path) -> None:
    path = tmp_path / "risk.db"
    repo = Repository(path)
    _seed_truth_ok(repo)
    RiskStateService(repo, _flat_ex(Decimal("1000")), symbols=("BTC/USDT",)).refresh(
        mode="testnet"
    )
    snap = RiskStateService(repo, _flat_ex(Decimal("1200")), symbols=("BTC/USDT",)).refresh(
        mode="testnet"
    )
    assert snap.peak_equity_usdt == Decimal("1200")
    assert snap.drawdown_pct == Decimal("0")


def test_degraded_snapshot_zero_drawdown(tmp_path) -> None:
    repo = _repo(tmp_path)
    # No truth seeded -> untrusted/degraded
    ex = _flat_ex(Decimal("1000"))
    snap = RiskStateService(repo, ex, symbols=("BTC/USDT",)).refresh(
        mode="testnet", require_trusted=False
    )
    assert snap.degraded is True
    assert snap.drawdown_pct == Decimal("0")
    assert snap.peak_equity_usdt == Decimal("0")


def test_drawdown_fields_roundtrip(tmp_path) -> None:
    snap = RiskSnapshot(
        timestamp=datetime.now(timezone.utc).isoformat(),
        equity_usdt=Decimal("900"),
        balance_usdt=Decimal("900"),
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure={},
        notional_exposure_usdt=Decimal("0"),
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=Decimal("0"),
        day_start_equity_usdt=Decimal("1000"),
        peak_equity_usdt=Decimal("1000"),
        drawdown_pct=Decimal("0.1"),
        trusted=True,
        degraded=False,
        mode="testnet",
    )
    back = RiskSnapshot.from_dict(snap.to_dict())
    assert back.peak_equity_usdt == Decimal("1000")
    assert back.drawdown_pct == Decimal("0.1")


def test_peak_persists_across_restart(tmp_path) -> None:
    path = tmp_path / "risk.db"
    repo = Repository(path)
    _seed_truth_ok(repo)
    RiskStateService(repo, _flat_ex(Decimal("1000")), symbols=("BTC/USDT",)).refresh(
        mode="testnet"
    )
    loaded = RiskStateService(Repository(path), FakeExchange(balance=Decimal("1"))).load()
    assert loaded is not None
    assert loaded.peak_equity_usdt == Decimal("1000")

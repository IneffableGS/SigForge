"""Phase 3B: RiskState Service — snapshot, equity, persistence (no rules)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk_state import (
    RiskSnapshot,
    RiskStateService,
    RiskStateUntrustedError,
)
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


def _seed_truth_bad(repo: Repository) -> None:
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": false, "opens_blocked": true, "recovery_state": "mismatch"}',
    )


def _record_fill(
    repo: Repository,
    *,
    fill_id: str,
    symbol: str,
    side: str,
    amount: Decimal,
    price: Decimal,
    realized: Decimal = Decimal("0"),
) -> None:
    repo.record_fill(
        fill_id=fill_id,
        symbol=symbol,
        side=side,
        amount=amount,
        price=price,
        intent_type="OPEN_LONG",
        realized_pnl=realized,
        filled_at=datetime.now(timezone.utc),
    )


def test_equity_balance_plus_unrealized(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo,
        fill_id="f1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("1"),
        price=Decimal("100"),
    )
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("110")})
    ex.set_position_size("BTC/USDT", Decimal("1"))

    snap = RiskStateService(repo, ex, symbols=("BTC/USDT",)).refresh(mode="testnet")
    assert snap.trusted is True
    assert snap.balance_usdt == Decimal("1000")
    assert snap.unrealized_pnl_usdt == Decimal("10")
    assert snap.equity_usdt == Decimal("1010")
    assert snap.exposure["BTC/USDT"] == "1"
    assert snap.timestamp


def test_flat_book_unrealized_zero(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    ex = FakeExchange(balance=Decimal("500"), prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    snap = RiskStateService(repo, ex, symbols=("BTC/USDT",)).refresh(mode="testnet")
    assert snap.trusted is True
    assert snap.unrealized_pnl_usdt == Decimal("0")
    assert snap.equity_usdt == Decimal("500")


def test_truth_untrusted_no_trusted_snapshot(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_bad(repo)
    ex = FakeExchange(balance=Decimal("1000"))
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    with pytest.raises(RiskStateUntrustedError):
        svc.refresh(mode="testnet", require_trusted=True)
    snap = svc.refresh(mode="testnet", require_trusted=False)
    assert snap.trusted is False
    assert snap.degraded is True


def test_truth_missing_fail_closed(tmp_path) -> None:
    repo = _repo(tmp_path)
    ex = FakeExchange(balance=Decimal("1000"))
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    with pytest.raises(RiskStateUntrustedError):
        svc.refresh(mode="testnet", require_trusted=True)


def test_venue_position_without_truth_entry_degraded(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("2"))
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    with pytest.raises(RiskStateUntrustedError):
        svc.refresh(mode="testnet", require_trusted=True)


def test_does_not_use_local_open_position_cache(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo,
        fill_id="f1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("1"),
        price=Decimal("100"),
    )
    repo.save_position(
        Position(
            position_id="pos-poison",
            symbol="BTC/USDT",
            side="long",
            size=Decimal("99"),
            entry_price=Decimal("100"),
            signal_id="poison",
            status="open",
            opened_at=datetime.now(timezone.utc),
        )
    )
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("1"))
    snap = RiskStateService(repo, ex, symbols=("BTC/USDT",)).refresh(mode="testnet")
    assert snap.exposure["BTC/USDT"] == "1"


def test_balance_fetch_failure_fail_closed(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    ex = MagicMock()
    ex.fetch_balance_usdt.side_effect = RuntimeError("api down")
    ex.fetch_position_size.return_value = Decimal("0")
    ex.fetch_ticker_price.return_value = Decimal("100")
    svc = RiskStateService(repo, ex, symbols=("BTC/USDT",))
    with pytest.raises(RiskStateUntrustedError):
        svc.refresh(mode="testnet", require_trusted=True)


def test_risk_state_persists_across_restart(tmp_path) -> None:
    path = tmp_path / "risk.db"
    repo1 = Repository(path)
    _seed_truth_ok(repo1)
    ex = FakeExchange(balance=Decimal("800"), prices={"BTC/USDT": Decimal("50")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    snap1 = RiskStateService(repo1, ex, symbols=("BTC/USDT",)).refresh(mode="testnet")
    assert snap1.equity_usdt == Decimal("800")

    loaded = RiskStateService(Repository(path), FakeExchange(balance=Decimal("1"))).load()
    assert loaded is not None
    assert loaded.equity_usdt == Decimal("800")
    assert loaded.timestamp == snap1.timestamp
    assert loaded.sources.get("balance") == "venue"


def test_snapshot_serialization_roundtrip() -> None:
    snap = RiskSnapshot(
        timestamp=datetime.now(timezone.utc).isoformat(),
        equity_usdt=Decimal("100"),
        balance_usdt=Decimal("100"),
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure={},
        notional_exposure_usdt=Decimal("0"),
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=Decimal("0"),
        day_start_equity_usdt=Decimal("100"),
        peak_equity_usdt=Decimal("100"),
        drawdown_pct=Decimal("0"),
        trusted=True,
        degraded=False,
        mode="testnet",
        sources={"balance": "venue", "positions": "venue+truth_fills"},
    )
    back = RiskSnapshot.from_dict(snap.to_dict())
    assert back.equity_usdt == Decimal("100")
    assert back.trusted is True
    assert back.sources["balance"] == "venue"


def test_daily_pnl_includes_realized_from_truth_fills(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth_ok(repo)
    _record_fill(
        repo,
        fill_id="f-r",
        symbol="BTC/USDT",
        side="sell",
        amount=Decimal("1"),
        price=Decimal("110"),
        realized=Decimal("5"),
    )
    ex = FakeExchange(balance=Decimal("1000"), prices={"BTC/USDT": Decimal("110")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    snap = RiskStateService(repo, ex, symbols=("BTC/USDT",)).refresh(mode="testnet")
    assert snap.realized_pnl_day_usdt == Decimal("5")
    assert snap.daily_pnl_usdt == Decimal("5")

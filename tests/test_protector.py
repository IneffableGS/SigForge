from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.position import Position
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.protector import Protector
from sigforge.persistence.repository import Repository


def _position(repo, **o):
    base = dict(
        position_id="p1", symbol="BTC/USDT", side="long", size=Decimal("0.1"),
        entry_price=Decimal("100"), signal_id="i1", opened_at=datetime.now(timezone.utc),
        stop_loss_price=Decimal("98"), take_profit_price=Decimal("106"),
    )
    base.update(o)
    pos = Position(**base)
    repo.save_position(pos)
    return pos


@pytest.fixture()
def setup(tmp_path):
    repo = Repository(tmp_path / "qf.db")
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    protector = Protector(ex, repo, liquidation_warn_pct=0.05)
    return protector, ex, repo


def test_replenishes_missing_stop_loss(setup):
    protector, ex, repo = setup
    _position(repo)
    report = protector.run_once()
    assert "p1" in report["replenished_sl"]
    assert repo.get_position("p1").stop_loss_order_id is not None


def test_replenishes_missing_take_profit(setup):
    protector, ex, repo = setup
    _position(repo)
    report = protector.run_once()
    assert "p1" in report["replenished_tp"]


def test_sync_closed_when_sl_filled(setup):
    protector, ex, repo = setup
    pos = _position(repo)
    order = ex.create_stop_loss("BTC/USDT", "sell", pos.size, Decimal("98"))
    pos.stop_loss_order_id = order["id"]
    repo.save_position(pos)
    ex.fill_order(order["id"])
    report = protector.run_once()
    assert "p1" in report["closed_positions"]
    assert repo.count_open_positions() == 0


def test_liquidation_distance_triggers_force_reduce(setup):
    protector, ex, repo = setup
    _position(repo, leverage=3, liquidation_price=Decimal("67"), stop_loss_order_id="x")
    ex.set_price("BTC/USDT", Decimal("70"))
    report = protector.run_once()
    assert "p1" in report["force_reduced"]
    assert repo.count_open_positions() == 0

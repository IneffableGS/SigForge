from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.position import Position
from sigforge.persistence.repository import Repository


@pytest.fixture()
def repo(tmp_path):
    return Repository(tmp_path / "qf.db")


def _position(**overrides):
    base = dict(
        position_id="p1",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0.1"),
        entry_price=Decimal("100"),
        signal_id="i1",
        opened_at=datetime.now(timezone.utc),
        leverage=3,
        liquidation_price=Decimal("70"),
    )
    base.update(overrides)
    return Position(**base)


def test_save_and_get_position_roundtrip(repo):
    repo.save_position(_position())
    loaded = repo.get_position("p1")
    assert loaded is not None
    assert loaded.leverage == 3
    assert loaded.liquidation_price == Decimal("70")
    assert loaded.size == Decimal("0.1")


def test_list_and_count_open_positions(repo):
    repo.save_position(_position(position_id="p1"))
    repo.save_position(_position(position_id="p2"))
    assert repo.count_open_positions() == 2
    assert {p.position_id for p in repo.list_open_positions()} == {"p1", "p2"}


def test_close_position(repo):
    repo.save_position(_position())
    repo.close_position("p1")
    assert repo.count_open_positions() == 0


def test_app_state_get_set(repo):
    assert repo.get_state("daily_pnl_pct", "0") == "0"
    repo.set_state("daily_pnl_pct", "-0.01")
    assert repo.get_state("daily_pnl_pct") == "-0.01"

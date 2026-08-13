"""G6 cleanup-integrity regression tests.

Covers the G6 Demo E2E FAIL root causes:
  * a historical clientOrderId collision must fail closed (never reuse the
    historical order result);
  * an old/stale idempotency hit must never write a fill;
  * "order filled" without an actual venue-position reduction is not a close;
  * the drill cleanup clientOrderId must be unique per run;
  * the drill final safety gate must hard-fail on venue/local mismatch;
  * a genuine close leaves venue flat, OMS flat and correct fills.

No venue order is placed outside FakeExchange.
"""

from __future__ import annotations

from datetime import datetime, timezone
import time
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.contracts.position import Position
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.exchange.binance import (
    IdempotencyCollisionError,
    stable_client_order_id,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync
from sigforge.persistence.repository import Repository


def _load_drill():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "f1_demo_order_drill.py"
    spec = importlib.util.spec_from_file_location("f1_demo_order_drill", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


drill = _load_drill()


class NoReduceExchange(FakeExchange):
    """FakeExchange whose reduce-only order does NOT reduce the position."""

    def create_entry_order(
        self,
        symbol,
        side,
        order_type,
        amount,
        price=None,
        client_order_id=None,
        *,
        reduce_only=False,
        position_side=None,
    ):
        cid = client_order_id
        if cid and self.adapter_idempotency_v0:
            cid = stable_client_order_id(cid)
        fill_price = price if price is not None else self.fetch_ticker_price(symbol)
        return self._new_order(symbol, side, amount, "closed", fill_price)


def _make_oms(tmp_path, ex):
    repo = Repository(tmp_path / "g6.db")
    oms = OrderManagementSystem(
        ex,
        None,
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    return oms, repo


def _seed_entry(oms, ex, *, amount: str = "0.0008") -> None:
    order = ex.create_entry_order(
        "BTC/USDT",
        "buy",
        "market",
        Decimal(amount),
        client_order_id=f"entry-{time.time_ns()}",
    )
    ex.set_position_size("BTC/USDT", Decimal(amount))
    oms.record_execution(
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal(amount),
        price=Decimal("65000"),
        client_order_id=order.get("clientOrderId") or "entry",
        exchange_order_id=order["id"],
        intent_type="open_long",
    )


def _seed_historical_cleanup(ex, *, client_order_id: str = "f1-cleanup-reduce") -> str:
    """Place a reduce-only order and backdate it ~10 days (historical)."""

    order = ex.create_entry_order(
        "BTC/USDT",
        "sell",
        "market",
        Decimal("0.0008"),
        client_order_id=client_order_id,
        reduce_only=True,
    )
    ex._orders[order["id"]]["timestamp"] = int(time.time() * 1000) - 10 * 24 * 3600 * 1000
    return order["id"]


def _fake_sf(tmp_path, ex):
    repo = Repository(tmp_path / "sf.db")
    pipeline = SimpleNamespace(
        exchange=ex,
        oms=SimpleNamespace(repository=repo),
    )
    return SimpleNamespace(pipeline=pipeline, repository=repo), repo


# --- 1. historical clientOrderId collision -> fail closed ---


def test_historical_client_order_id_collision_raises(tmp_path) -> None:
    ex = FakeExchange(
        prices={"BTC/USDT": Decimal("65000")},
        adapter_idempotency_v0=True,
    )
    ex.set_position_size("BTC/USDT", Decimal("0.0008"))
    _seed_historical_cleanup(ex)

    with pytest.raises(IdempotencyCollisionError):
        ex.create_entry_order(
            "BTC/USDT",
            "sell",
            "market",
            Decimal("0.0008"),
            client_order_id="f1-cleanup-reduce",
            reduce_only=True,
        )


# --- 2. old order returned -> close fails, NO fill written ---


def test_old_order_return_forbidden_no_fill(tmp_path) -> None:
    ex = FakeExchange(
        prices={"BTC/USDT": Decimal("65000")},
        adapter_idempotency_v0=True,
    )
    oms, repo = _make_oms(tmp_path, ex)
    _seed_entry(oms, ex)
    _seed_historical_cleanup(ex)
    # the historical reduce-only order reduced the fake position; restore it so
    # the close attempt sees an open venue position (the G6 collision scenario)
    ex.set_position_size("BTC/USDT", Decimal("0.0008"))
    fills_before = len(repo.list_fills())

    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id="f1-cleanup-reduce",
    )
    assert result.success is False
    assert result.close_execution_verified is False
    assert "collision" in result.message
    assert len(repo.list_fills()) == fills_before  # NO fill written
    pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None and pos.size == Decimal("0.0008")  # OMS position untouched
    row = repo.get_order("oms-ext-f1-cleanup-reduce")
    assert row is not None and row["status"] == "rejected"  # never recoverable


# --- 3. venue position not reduced -> close fails, no fill ---


def test_venue_position_not_reduced_fails_close(tmp_path) -> None:
    ex = NoReduceExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make_oms(tmp_path, ex)
    _seed_entry(oms, ex)
    fills_before = len(repo.list_fills())

    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id=f"f1-cleanup-reduce-{time.time_ns():x}",
    )
    assert result.success is False
    assert result.close_execution_verified is False
    assert "not reduced" in result.message
    assert len(repo.list_fills()) == fills_before
    pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None and pos.size == Decimal("0.0008")


# --- 4. cleanup clientOrderId is unique per run ---


def test_cleanup_unique_cid(tmp_path, capsys) -> None:
    cids = []
    for _ in range(2):
        ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
        ex.set_position_size("BTC/USDT", Decimal("0.0008"))
        oms, repo = _make_oms(tmp_path, ex)
        _seed_entry(oms, ex)
        sf = SimpleNamespace(pipeline=SimpleNamespace(oms=oms, exchange=ex), repository=repo)
        result = drill._cleanup_position(
            sf, "BTC/USDT", Decimal("0"), {"normalized_amount": Decimal("0.0008")}
        )
        assert result is not None
        out = capsys.readouterr().out
        import json as _json

        line = [l for l in out.splitlines() if l.startswith("cleanup=")]
        assert line
        cid = _json.loads(line[-1][len("cleanup="):])["client_order_id"]
        assert cid.startswith("f1-cleanup-reduce-")
        assert cid != "f1-cleanup-reduce"
        assert len(cid) <= 36
        cids.append(cid)
    assert cids[0] != cids[1]


# --- 5. drill final safety gate hard-fails on mismatch ---


def test_drill_final_gate_mismatch_fails(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0.0008"))
    sf, repo = _fake_sf(tmp_path, ex)
    repo.save_position(
        Position(
            position_id="p1",
            symbol="BTC/USDT",
            side="long",
            size=Decimal("0.0008"),
            entry_price=Decimal("65000"),
            signal_id="s1",
            opened_at=datetime.now(timezone.utc),
        )
    )
    with pytest.raises(RuntimeError, match="venue position"):
        drill._final_safety_gate(sf, "BTC/USDT", Decimal("0"))


def test_drill_final_gate_open_orders_fail(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    ex._orders["ord-open"] = {
        "id": "ord-open",
        "symbol": "BTC/USDT",
        "side": "buy",
        "amount": 0.1,
        "price": 60000.0,
        "average": 60000.0,
        "status": "open",
        "filled": 0.0,
        "timestamp": int(time.time() * 1000),
    }
    sf, _ = _fake_sf(tmp_path, ex)
    with pytest.raises(RuntimeError, match="open orders"):
        drill._final_safety_gate(sf, "BTC/USDT", Decimal("0"))


def test_drill_final_gate_pass_when_flat(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    ex.set_position_size("BTC/USDT", Decimal("0"))
    sf, _ = _fake_sf(tmp_path, ex)
    drill._final_safety_gate(sf, "BTC/USDT", Decimal("0"))  # must not raise


# --- 6. successful close: venue flat, OMS flat, fills correct ---


def test_successful_close_venue_flat_oms_flat_fills_correct(tmp_path) -> None:
    ex = FakeExchange(prices={"BTC/USDT": Decimal("65000")})
    oms, repo = _make_oms(tmp_path, ex)
    _seed_entry(oms, ex)

    result = oms.execute_reduce_only_close(
        symbol="BTC/USDT",
        amount=Decimal("0.0008"),
        client_order_id=f"f1-cleanup-reduce-{time.time_ns():x}",
    )
    assert result.success is True
    assert result.close_execution_verified is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert repo.get_open_position_for_symbol("BTC/USDT") is None
    fills = repo.list_fills_for_symbol("BTC/USDT")
    sells = [f for f in fills if f["side"] == "sell"]
    assert len(sells) == 1
    assert sells[0]["amount"] == "0.0008"
    row = repo.get_order(result.internal_order_id)
    assert row is not None and row["status"] == "filled"

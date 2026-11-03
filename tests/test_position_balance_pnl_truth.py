"""T1 Wave B — Position/Balance/PnL Truth Contract tests (ADR-0515)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.balance import BalanceObservation
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent
from sigforge.contracts.pnl_record import PnLRecord
from sigforge.contracts.position import Position
from sigforge.application.pnl_truth import derive_position_pnl
from sigforge.layer5_execution.position_service import build_position_from_execution
from sigforge.persistence.repository import Repository


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.05")),
        confidence=0.5,
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _fill(fill_id: str, side: str, amount: str, price: str, fee: str | None) -> dict:
    return {
        "fill_id": fill_id,
        "side": side,
        "amount": Decimal(amount),
        "price": Decimal(price),
        "fee_usdt": Decimal(fee) if fee is not None else None,
    }


# ---------------- Position additive fields ----------------


def test_position_additive_truth_fields_default_none() -> None:
    pos = Position(
        position_id="p-1",
        symbol="BTC/USDT",
        side="long",
        size=Decimal("0"),
        entry_price=Decimal("0"),
        signal_id="s",
        opened_at=datetime.now(timezone.utc),
    )
    assert pos.fees_usdt is None
    assert pos.funding_usdt is None
    assert pos.realized_pnl_usdt is None
    assert pos.unrealized_pnl_usdt is None


# ---------------- PnL derivation (single implementation) ----------------


def test_derive_pnl_multi_fill_complete() -> None:
    fills = [
        _fill("f1", "buy", "0.1", "60000", "1"),
        _fill("f2", "buy", "0.1", "61000", "1"),
        _fill("f3", "sell", "0.2", "62000", "2"),
    ]
    rec = derive_position_pnl(
        fills,
        position_id="p-1",
        symbol="BTC/USDT",
        funding_usdt=Decimal("3"),
    )
    assert rec.status == "complete"
    assert rec.realized_pnl_usdt == Decimal("293")  # 12400-12100-4-3
    assert rec.fees_usdt == Decimal("4")
    assert rec.funding_usdt == Decimal("3")
    assert rec.source_fill_ids == ["f1", "f2", "f3"]
    assert rec.algorithm_version == "pnl-v1"
    assert rec.missing == []


def test_derive_pnl_partial_fill_requires_mark_price_for_unrealized() -> None:
    fills = [_fill("f1", "buy", "0.1", "60000", "1")]
    rec = derive_position_pnl(fills, position_id="p-1", symbol="BTC/USDT")
    assert rec.status == "partial"
    assert "mark_price" in rec.missing
    assert rec.unrealized_pnl_usdt is None

    rec2 = derive_position_pnl(
        fills,
        position_id="p-1",
        symbol="BTC/USDT",
        funding_usdt=Decimal("0"),
        mark_price=Decimal("61000"),
    )
    assert rec2.status == "complete"
    assert rec2.unrealized_pnl_usdt == Decimal("99")  # (61000-60000)*0.1 - open fee 1
    assert rec2.realized_pnl_usdt == Decimal("0")
    assert rec2.fees_usdt == Decimal("1")


def test_derive_pnl_incomplete_fee_is_partial_not_zero() -> None:
    fills = [
        _fill("f1", "buy", "0.1", "60000", None),
        _fill("f2", "sell", "0.1", "62000", "1"),
    ]
    rec = derive_position_pnl(fills, position_id="p-1", symbol="BTC/USDT")
    assert rec.status == "partial"
    assert rec.realized_pnl_usdt is None
    assert any("f1" in m for m in rec.missing)


def test_derive_pnl_incomplete_funding_is_partial_not_zero() -> None:
    fills = [_fill("f1", "buy", "0.1", "60000", "1"), _fill("f2", "sell", "0.1", "62000", "1")]
    rec = derive_position_pnl(fills, position_id="p-1", symbol="BTC/USDT")
    assert rec.status == "partial"
    assert "funding_usdt" in rec.missing
    assert rec.realized_pnl_usdt is None


def test_derive_pnl_explicit_zero_funding_is_complete() -> None:
    fills = [_fill("f1", "buy", "0.1", "60000", "1"), _fill("f2", "sell", "0.1", "62000", "1")]
    rec = derive_position_pnl(
        fills,
        position_id="p-1",
        symbol="BTC/USDT",
        funding_usdt=Decimal("0"),
    )
    assert rec.status == "complete"
    assert rec.realized_pnl_usdt == Decimal("198")  # 200-2-0


def test_derive_pnl_no_fills_is_unknown() -> None:
    rec = derive_position_pnl([], position_id="p-1", symbol="BTC/USDT")
    assert rec.status == "unknown"
    assert rec.realized_pnl_usdt is None


def test_derive_pnl_cancel_replace_nets_to_zero_position() -> None:
    fills = [
        _fill("f1", "buy", "0.1", "60000", "1"),
        _fill("f2", "sell", "0.1", "60500", "1"),
    ]
    rec = derive_position_pnl(
        fills,
        position_id="p-1",
        symbol="BTC/USDT",
        funding_usdt=Decimal("0"),
    )
    assert rec.status == "complete"
    assert rec.realized_pnl_usdt == Decimal("48")  # 50-2-0


# ---------------- Canonical projection: repository.recompute_position ----------------


def _repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "t.db")


def test_recompute_position_multi_fill_weighted_average(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("60000"), intent_type="open_long",
    )
    repo.record_fill(
        fill_id="f2", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("61000"), intent_type="add",
    )
    pos = repo.recompute_position("BTC/USDT")
    assert pos is not None
    assert pos.size == Decimal("0.2")
    assert pos.entry_price == Decimal("60500")
    assert pos.side == "long"


def test_recompute_position_restart_deterministic(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("60000"), intent_type="open_long",
    )
    repo.record_fill(
        fill_id="f2", symbol="BTC/USDT", side="sell", amount=Decimal("0.04"),
        price=Decimal("62000"), intent_type="reduce",
    )
    a = repo.recompute_position("BTC/USDT")
    repo2 = Repository(tmp_path / "t.db")
    b = repo2.recompute_position("BTC/USDT")
    assert a is not None and b is not None
    assert a.size == b.size
    assert a.entry_price == b.entry_price
    assert a.opened_at == b.opened_at


def test_recompute_position_duplicate_fill_id_is_idempotent(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    ok1 = repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("60000"), intent_type="open_long", immutable=True,
    )
    ok2 = repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.9"),
        price=Decimal("70000"), intent_type="open_long", immutable=True,
    )
    assert ok1 is True
    assert ok2 is False
    pos = repo.recompute_position("BTC/USDT")
    assert pos is not None
    assert pos.size == Decimal("0.1")
    assert pos.entry_price == Decimal("60000")


def test_recompute_position_attaches_protection_metadata_on_first_projection(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.3"),
        price=Decimal("100"), intent_type="open_long", immutable=True,
    )
    pos = repo.recompute_position(
        "BTC/USDT",
        protection={
            "stop_loss_order_id": "sl-1",
            "take_profit_order_ids": ["tp-1"],
            "stop_loss_price": Decimal("98"),
            "take_profit_price": Decimal("106"),
            "leverage": 2,
            "liquidation_price": Decimal("55"),
        },
    )
    assert pos is not None
    assert pos.stop_loss_order_id == "sl-1"
    assert pos.take_profit_order_ids == ["tp-1"]
    assert pos.leverage == 2
    assert pos.liquidation_price == Decimal("55")


# ---------------- Preview vs canonical boundary (Wave C evidence) ----------------


def test_preview_single_fill_differs_from_canonical_multi_fill(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    repo.record_fill(
        fill_id="f1", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("60000"), intent_type="open_long",
    )
    repo.record_fill(
        fill_id="f2", symbol="BTC/USDT", side="buy", amount=Decimal("0.1"),
        price=Decimal("61000"), intent_type="add",
    )
    canonical = repo.recompute_position("BTC/USDT")
    assert canonical is not None
    assert canonical.size == Decimal("0.2")

    result = OrderResult(
        success=True,
        order_id="o1",
        fill_price=Decimal("60000"),
        amount=Decimal("0.1"),
        position_id="p-1",
    )
    preview = build_position_from_execution(_intent(), result)
    assert preview.size == Decimal("0.1")  # preview reflects a single OrderResult
    assert preview.size != canonical.size  # boundary documented: preview != canonical


# ---------------- Balance truth semantics ----------------


def test_balance_exchange_is_authoritative_local_projection_is_not() -> None:
    exchange = BalanceObservation(
        asset="USDT", free=Decimal("100"), total=Decimal("100"),
        source="exchange", observed_at=datetime.now(timezone.utc),
    )
    local = BalanceObservation(
        asset="USDT", free=Decimal("95"), total=Decimal("95"),
        source="local_projection", observed_at=datetime.now(timezone.utc),
    )
    assert exchange.is_authoritative is True
    assert local.is_authoritative is False
    assert local.total != exchange.total

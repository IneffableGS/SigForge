"""HG12-C-LIVE-EXECUTION-TRUTH tests: execution provenance + arrival BBO B3.

All fixtures are offline (stub exchange / stub ccxt recorder / tmp_path DBs).
No real Binance call, no order, no historical mutation.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.binance import BinanceExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository

SYMBOL = "BTC/USDT"
ORDER_ID = "23291391107"
VENUE_TIME_MS = 1784704080000
RISK = RiskLimits(
    max_position_pct=0.10,
    max_risk_per_trade_pct=0.02,
    max_daily_loss_pct=0.03,
    max_open_positions=1,
    approval_timeout_sec=600,
    price_drift_pct=0.005,
    max_leverage=1,
    liquidation_buffer_pct=0.2,
)
PROVENANCE_COLUMNS = (
    "venue_trade_id",
    "venue_filled_at",
    "fee_source",
    "arrival_bbo_observation_id",
    "arrival_bbo_received_at",
    "arrival_slippage_bps",
)


def _intent(intent_type: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    from datetime import datetime, timezone

    entry = None if intent_type is IntentType.CLOSE else EntrySpec(
        type="market", size_pct_equity=Decimal("0.05")
    )
    return TradeIntent(
        intent_id="intent-hg12c-1",
        symbol=SYMBOL,
        intent_type=intent_type,
        confidence=0.6,
        entry=entry,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.04")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="hg12c test intent",
    )


class _StubCcxt:
    """Minimal ccxt-shaped recorder (never touches the network)."""

    def __init__(self, *, order=None, trades=None, fail=False):
        self.order = order
        self.trades = trades or []
        self.fail = fail
        self.calls: list[tuple] = []

    def fetch_order(self, order_id, symbol):
        self.calls.append(("fetch_order", order_id, symbol))
        if self.fail:
            raise ConnectionError("venue unavailable")
        return dict(self.order or {})

    def fetch_my_trades(self, symbol, limit=None):
        self.calls.append(("fetch_my_trades", symbol, limit))
        if self.fail:
            raise ConnectionError("venue unavailable")
        return [dict(trade) for trade in self.trades]


def _adapter(**kwargs) -> BinanceExchange:
    return BinanceExchange(_StubCcxt(**kwargs))


class _StubExchange:
    """Execution-seam stub exposing only what the pipeline needs."""

    def __init__(self, provenance: dict | None = None):
        self._provenance = provenance
        self.calls: list[tuple] = []

    def resolve_execution_provenance(self, symbol, order_id):
        self.calls.append((symbol, order_id))
        return dict(self._provenance) if self._provenance is not None else {}


def _pipeline(tmp_path, exchange, **overrides) -> ExecutionPipeline:
    settings = dict(
        audit_dir=tmp_path / "audit",
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    settings.update(overrides)
    return ExecutionPipeline(
        exchange, Repository(tmp_path / "sigforge.db"), RISK, **settings
    )


def _filled_result(**overrides) -> OrderResult:
    base = dict(
        success=True,
        order_id=ORDER_ID,
        exchange_order_id=ORDER_ID,
        trade_id=None,
        fill_price=Decimal("100.5"),
        amount=Decimal("0.01"),
        fee_usdt=Decimal("0.05"),
    )
    base.update(overrides)
    return OrderResult(**base)


def _fill_row(repo: Repository, fill_id: str) -> dict:
    row = repo.get_fill(fill_id)
    assert row is not None
    return row


def _columns(repo: Repository) -> set[str]:
    with sqlite3.connect(repo.db_path) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(execution_fills)")}


# ---------------------------------------------------------------------------
# ORDERRESULT CONTRACT (additive)
# ---------------------------------------------------------------------------


def test_order_result_provenance_defaults_are_unknown() -> None:
    result = OrderResult(success=True)
    assert result.venue_trade_id is None
    assert result.venue_filled_at is None
    assert result.fee_source == ""


# ---------------------------------------------------------------------------
# SCHEMA / MIGRATION (S4)
# ---------------------------------------------------------------------------


def test_fresh_database_has_provenance_columns(tmp_path) -> None:
    repo = Repository(tmp_path / "fresh.db")
    assert set(PROVENANCE_COLUMNS).issubset(_columns(repo))
    assert {"fee_usdt", "filled_at"}.issubset(_columns(repo))


def test_legacy_database_gains_nullable_columns_without_backfill(tmp_path) -> None:
    db = tmp_path / "legacy.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            """
            CREATE TABLE execution_fills (
                fill_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL,
                amount TEXT NOT NULL, price TEXT NOT NULL, fee_usdt TEXT,
                intent_type TEXT NOT NULL, trace_id TEXT, realized_pnl TEXT,
                filled_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO execution_fills VALUES ('legacy-1','BTC/USDT','buy','0.001',"
            "'60000',NULL,'open_long','trace-legacy',NULL,'2026-07-22T03:14:20+00:00')"
        )
        conn.commit()

    repo = Repository(db)
    assert set(PROVENANCE_COLUMNS).issubset(_columns(repo))
    legacy = _fill_row(repo, "legacy-1")
    assert legacy["fee_usdt"] is None  # untouched historical value
    for column in PROVENANCE_COLUMNS:
        assert legacy[column] is None  # never backfilled


def test_record_fill_without_provenance_stays_null(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    assert repo.record_fill(
        fill_id="f-plain", symbol=SYMBOL, side="buy", amount=Decimal("1"),
        price=Decimal("100"), intent_type="open_long", immutable=True,
    )
    row = _fill_row(repo, "f-plain")
    assert row["fee_usdt"] is None
    for column in PROVENANCE_COLUMNS:
        assert row[column] is None


def test_record_fill_persists_provenance_and_keeps_explicit_zero(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    assert repo.record_fill(
        fill_id="f-prov", symbol=SYMBOL, side="buy", amount=Decimal("1"),
        price=Decimal("100"), fee_usdt=Decimal("0"), intent_type="open_long",
        immutable=True, venue_trade_id="trade-9",
        venue_filled_at="2026-07-22T03:14:20.000000Z", fee_source="EXECUTION_TRUTH",
        arrival_bbo_observation_id="obs-9",
        arrival_bbo_received_at="2026-07-22T03:14:20.500000Z",
        arrival_slippage_bps=Decimal("3.5"),
    )
    row = _fill_row(repo, "f-prov")
    assert row["fee_usdt"] == "0"  # explicit zero, distinct from NULL
    assert row["venue_trade_id"] == "trade-9"
    assert row["venue_filled_at"] == "2026-07-22T03:14:20.000000Z"
    assert row["fee_source"] == "EXECUTION_TRUTH"
    assert row["arrival_bbo_observation_id"] == "obs-9"
    assert row["arrival_slippage_bps"] == "3.5"
    assert row["filled_at"] != row["venue_filled_at"]  # local vs venue clock


def test_immutable_duplicate_fill_is_still_a_no_op(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    kwargs = dict(
        symbol=SYMBOL, side="buy", amount=Decimal("1"), price=Decimal("100"),
        intent_type="open_long", immutable=True,
    )
    assert repo.record_fill(fill_id="dup", venue_trade_id="trade-1", **kwargs)
    assert not repo.record_fill(fill_id="dup", venue_trade_id="trade-2", **kwargs)
    assert _fill_row(repo, "dup")["venue_trade_id"] == "trade-1"


# ---------------------------------------------------------------------------
# BINANCE EXECUTION TRUTH (S1)
# ---------------------------------------------------------------------------


def test_single_trade_resolves_trade_id_venue_time_and_fee() -> None:
    adapter = _adapter(
        order={"average": "60000.5", "fee": {"cost": "0.03", "currency": "USDT"},
               "lastTradeTimestamp": VENUE_TIME_MS},
        trades=[{"id": "trade-77", "order": ORDER_ID, "timestamp": VENUE_TIME_MS,
                 "price": "60000.5", "fee": {"cost": "0.03", "currency": "USDT"}}],
    )
    provenance = adapter.resolve_execution_provenance(SYMBOL, ORDER_ID)
    assert provenance["venue_trade_id"] == "trade-77"
    assert str(provenance["venue_filled_at"]).endswith("Z")
    assert provenance["fee_usdt"] == Decimal("0.03")
    assert provenance["fee_source"] == "EXECUTION_TRUTH"


def test_multiple_trades_never_synthesise_a_trade_id() -> None:
    adapter = _adapter(
        order={"average": "60000.5"},
        trades=[
            {"id": "t1", "order": ORDER_ID, "timestamp": VENUE_TIME_MS,
             "price": "60000.4", "fee": {"cost": "0.01", "currency": "USDT"}},
            {"id": "t2", "order": ORDER_ID, "timestamp": VENUE_TIME_MS + 500,
             "price": "60000.6", "fee": {"cost": "0.02", "currency": "USDT"}},
        ],
    )
    provenance = adapter.resolve_execution_provenance(SYMBOL, ORDER_ID)
    assert provenance["venue_trade_id"] is None  # ambiguous -> NULL, never invented
    assert provenance["fee_usdt"] == Decimal("0.03")
    assert provenance["fee_source"] == "EXECUTION_TRUTH"


def test_unresolvable_venue_truth_stays_unknown_never_zero() -> None:
    provenance = _adapter(fail=True).resolve_execution_provenance(SYMBOL, ORDER_ID)
    assert provenance["venue_trade_id"] is None
    assert provenance["venue_filled_at"] is None
    assert provenance["fee_usdt"] is None
    assert provenance["fee_source"] == "UNKNOWN"


# ---------------------------------------------------------------------------
# OMS PROPAGATION (S3)
# ---------------------------------------------------------------------------


def test_oms_propagates_fill_provenance(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    oms = OrderManagementSystem(exchange=_StubExchange(), risk_engine=None, repository=repo)
    assert oms.record_fill(
        fill_id="oms-1", symbol=SYMBOL, side="buy", amount=Decimal("1"),
        price=Decimal("100"), fee_usdt=Decimal("0.02"), intent_type="open_long",
        venue_trade_id="trade-oms", venue_filled_at="2026-07-22T03:14:20.000000Z",
        fee_source="EXECUTION_TRUTH",
    )
    row = _fill_row(repo, "oms-1")
    assert row["venue_trade_id"] == "trade-oms"
    assert row["fee_source"] == "EXECUTION_TRUTH"


def test_oms_record_execution_propagates_provenance(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    oms = OrderManagementSystem(exchange=_StubExchange(), risk_engine=None, repository=repo)
    oms.record_execution(
        symbol=SYMBOL, side="sell", amount=Decimal("1"), price=Decimal("105"),
        client_order_id="cid-1", exchange_order_id="ord-1", intent_type="close",
        fee_usdt=Decimal("0.03"), venue_trade_id="trade-close",
        venue_filled_at="2026-07-22T09:00:00.000000Z", fee_source="EXECUTION_TRUTH",
    )
    assert _fill_row(repo, "ord-1:1")["venue_trade_id"] == "trade-close"


# ---------------------------------------------------------------------------
# PIPELINE SEAM + ARRIVAL BBO B3 (S2 / S5)
# ---------------------------------------------------------------------------


def _observation(store, *, received_at: str, bid: str, ask: str, fixture: bool = False):
    from sigforge.application.bbo_truth import ArrivalBboObservation

    token = "FIXTURE" if fixture else "REAL_VENUE_MARKET_STREAM"
    return store.append(
        ArrivalBboObservation(
            observation_id="obs-hg12c-1",
            venue="binance_usdm",
            symbol=SYMBOL,
            observed_at_utc=received_at,
            received_at_utc=received_at,
            bid=Decimal(bid),
            ask=Decimal(ask),
            source=f"{token}@binance_usdm:bookTicker",
            capture_id="cap-hg12c",
        )
    )


def _now_utc() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def test_pipeline_seam_records_provenance_and_arrival_binding(tmp_path) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    store = ArrivalBboStore(tmp_path / "bbo.db")
    received = _now_utc()
    assert _observation(store, received_at=received, bid="100.4", ask="100.5")
    exchange = _StubExchange(
        {"venue_trade_id": "trade-1",
         "venue_filled_at": "2026-09-19T00:00:00.000000Z",
         "fee_usdt": Decimal("0.05"), "fee_source": "EXECUTION_TRUTH"}
    )
    pipeline = _pipeline(
        tmp_path, exchange, execution_provenance_v0=True, arrival_bbo_store=store
    )
    pipeline._record_fill(_intent(), _filled_result(), None, trace_id="trace-1")

    row = _fill_row(pipeline.repo, f"{ORDER_ID}:1")
    assert row["venue_trade_id"] == "trade-1"
    assert row["venue_filled_at"] == "2026-09-19T00:00:00.000000Z"
    assert row["fee_source"] == "EXECUTION_TRUTH"
    assert row["arrival_bbo_observation_id"] == "obs-hg12c-1"
    assert row["arrival_bbo_received_at"] == received
    # LONG entry priced exactly at the arrival ask -> zero adverse slippage
    assert Decimal(row["arrival_slippage_bps"]) == Decimal("0")
    # the local persistence clock stays distinct from the venue clock
    assert row["filled_at"] != row["venue_filled_at"]


def test_pipeline_seam_is_opt_in_and_defaults_to_null(tmp_path) -> None:
    exchange = _StubExchange(
        {"venue_trade_id": "trade-1",
         "venue_filled_at": "2026-09-19T00:00:00.000000Z",
         "fee_usdt": Decimal("0.05"), "fee_source": "EXECUTION_TRUTH"}
    )
    pipeline = _pipeline(tmp_path, exchange)  # both features OFF
    pipeline._record_fill(_intent(), _filled_result(), None, trace_id="trace-2")
    row = _fill_row(pipeline.repo, f"{ORDER_ID}:1")
    assert row["venue_trade_id"] is None
    assert row["venue_filled_at"] is None
    assert row["arrival_bbo_observation_id"] is None
    assert row["arrival_slippage_bps"] is None
    assert exchange.calls == []  # the seam never touched venue truth


def test_fixture_observation_can_never_back_a_fill_binding(tmp_path) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    store = ArrivalBboStore(tmp_path / "bbo.db")
    received = _now_utc()
    assert _observation(store, received_at=received, bid="100.4", ask="100.5", fixture=True)
    pipeline = _pipeline(tmp_path, _StubExchange(), arrival_bbo_store=store)
    pipeline._record_fill(_intent(), _filled_result(), None, trace_id="trace-3")
    row = _fill_row(pipeline.repo, f"{ORDER_ID}:1")
    for column in (
        "arrival_bbo_observation_id",
        "arrival_bbo_received_at",
        "arrival_slippage_bps",
    ):
        assert row[column] is None


def test_missing_observation_leaves_binding_null(tmp_path) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    store = ArrivalBboStore(tmp_path / "bbo.db")  # empty store
    pipeline = _pipeline(tmp_path, _StubExchange(), arrival_bbo_store=store)
    pipeline._record_fill(_intent(), _filled_result(), None, trace_id="trace-4")
    row = _fill_row(pipeline.repo, f"{ORDER_ID}:1")
    assert row["arrival_bbo_observation_id"] is None
    assert row["arrival_slippage_bps"] is None  # UNKNOWN, never 0


@pytest.mark.parametrize(
    "position_side, intent_type, open_position, fill_price, bid, ask",
    [
        ("long", IntentType.OPEN_LONG, False, "101.0", "100.4", "100.5"),
        ("long", IntentType.CLOSE, True, "99.0", "100.0", "100.1"),
        ("short", IntentType.OPEN_SHORT, False, "99.0", "100.0", "100.1"),
        ("short", IntentType.CLOSE, True, "101.0", "100.4", "100.5"),
    ],
)
def test_directional_binding_uses_the_executable_side(
    tmp_path, position_side, intent_type, open_position, fill_price, bid, ask
) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    store = ArrivalBboStore(tmp_path / "bbo.db")
    _observation(store, received_at=_now_utc(), bid=bid, ask=ask)
    pipeline = _pipeline(tmp_path, _StubExchange(), arrival_bbo_store=store)

    class _Position:
        """Minimal open-position projection (side + entry legs for close math)."""

        def __init__(self, side: str) -> None:
            self.side = side
            self.entry_price = Decimal("100")
            self.size = Decimal("0.01")

    position = _Position(position_side) if open_position else None
    pipeline._record_fill(
        _intent(intent_type),
        _filled_result(fill_price=Decimal(fill_price)),
        position,
        trace_id="trace-dir",
    )
    slippage = Decimal(_fill_row(pipeline.repo, f"{ORDER_ID}:1")["arrival_slippage_bps"])
    assert slippage > 0  # adverse by construction in every case above


def test_arrival_slippage_with_spread_assumption_is_double_counted() -> None:
    from sigforge.application.cost_provenance import (
        CostComponentProvenance,
        evaluate_certification_cost_provenance,
    )
    from sigforge.application.cost_semantics import (
        SOURCE_CONSERVATIVE_MODEL,
        SOURCE_EXECUTION_TRUTH,
    )

    verdict = evaluate_certification_cost_provenance(
        [
            CostComponentProvenance(
                name="execution_slippage", source_class=SOURCE_EXECUTION_TRUTH,
                value_usdt_or_bps=Decimal("3"), lifecycle_ref="s1",
            ),
            CostComponentProvenance(
                name="spread_assumption", source_class=SOURCE_CONSERVATIVE_MODEL,
                value_usdt_or_bps=Decimal("4"), lifecycle_ref="s1",
            ),
        ]
    )
    assert verdict.ok is False
    assert "COST_DOUBLE_COUNTED" in verdict.blockers


# ---------------------------------------------------------------------------
# HISTORICAL REGRESSION (read-only, no backfill)
# ---------------------------------------------------------------------------


def test_historical_fills_keep_null_fee_and_provenance() -> None:
    db = Path("data/sigforge.db")
    if not db.exists():
        pytest.skip("runtime DB not present in this checkout")
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(row) for row in conn.execute("SELECT * FROM execution_fills")]
    assert len(rows) == 2
    for row in rows:
        assert row["fee_usdt"] is None  # UNKNOWN stays NULL, never 0
        for column in PROVENANCE_COLUMNS:
            if column in row:
                assert row[column] is None  # no historical backfill

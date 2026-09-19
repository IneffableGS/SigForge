"""HG12-C-CLOSE tests: runtime enablement, safety, account-scope and ledger.

Offline only: stub exchange, tmp_path databases, no network, no order.
"""

from __future__ import annotations

import ast
import sqlite3
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.factory_pipeline import (
    _build_execution_pipeline,
    _resolve_arrival_bbo_store,
)
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import ExecutionSettings, load_sigforge_settings
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository

SYMBOL = "BTC/USDT"
ORDER_ID = "23291391107"
LEDGER = Path("docs/governance/CHANGE-LEDGER.md")
PROVENANCE_COLUMNS = (
    "venue_trade_id",
    "venue_filled_at",
    "fee_source",
    "arrival_bbo_observation_id",
    "arrival_bbo_received_at",
    "arrival_slippage_bps",
)
ORDER_FACING_COLUMNS = (
    "fill_id",
    "symbol",
    "side",
    "amount",
    "price",
    "intent_type",
    "trace_id",
    "realized_pnl",
)


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.10,
        max_risk_per_trade_pct=0.02,
        max_daily_loss_pct=0.03,
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=0.005,
        max_leverage=1,
        liquidation_buffer_pct=0.2,
    )


class _StubExchange:
    def __init__(self, provenance=None):
        self._provenance = provenance
        self.calls: list[tuple] = []

    def fetch_balance_usdt(self):
        return Decimal("100")

    def fetch_ticker_price(self, symbol):
        return Decimal("100")

    def resolve_execution_provenance(self, symbol, order_id):
        self.calls.append((symbol, order_id))
        return dict(self._provenance or {})


def _intent() -> TradeIntent:
    from datetime import datetime, timezone

    return TradeIntent(
        intent_id="intent-hg12c-close",
        symbol=SYMBOL,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.6,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.04")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="hg12c close test intent",
    )


def _result(**overrides) -> OrderResult:
    base = dict(
        success=True, order_id=ORDER_ID, exchange_order_id=ORDER_ID,
        fill_price=Decimal("100.5"), amount=Decimal("0.01"), fee_usdt=Decimal("0.05"),
    )
    base.update(overrides)
    return OrderResult(**base)


def _pipeline(tmp_path, exchange, *, provenance: bool, store=None) -> ExecutionPipeline:
    return ExecutionPipeline(
        exchange,
        Repository(tmp_path / "sigforge.db"),
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        execution_provenance_v0=provenance,
        arrival_bbo_store=store,
    )


def _row(pipeline: ExecutionPipeline) -> dict:
    row = pipeline.repo.get_fill(f"{ORDER_ID}:1")
    assert row is not None
    return row


def _now_utc(offset_ms: int = 0) -> str:
    from datetime import datetime, timedelta, timezone

    moment = datetime.now(timezone.utc) + timedelta(milliseconds=offset_ms)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def _observe(store, *, observation_id: str, received_at: str, bid="100.4", ask="100.5"):
    from sigforge.application.bbo_truth import ArrivalBboObservation

    return store.append(
        ArrivalBboObservation(
            observation_id=observation_id, venue="binance_usdm", symbol=SYMBOL,
            observed_at_utc=received_at, received_at_utc=received_at,
            bid=Decimal(bid), ask=Decimal(ask),
            source="REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker",
            capture_id="cap-close",
        )
    )


# ---------------------------------------------------------------------------
# ENABLEMENT SURFACE
# ---------------------------------------------------------------------------


def test_execution_settings_default_to_off_and_empty() -> None:
    execution = ExecutionSettings()
    assert execution.execution_provenance_v0 is False
    assert execution.arrival_bbo_store_path == ""


def test_configured_profile_enables_both_flags() -> None:
    settings = load_sigforge_settings("config")
    assert settings.execution.execution_provenance_v0 is True
    assert settings.execution.arrival_bbo_store_path == "data/orderbook_timeseries.db"
    store = _resolve_arrival_bbo_store(settings)
    assert store is not None
    assert str(store.path).replace("\\", "/") == "data/orderbook_timeseries.db"


def test_disabled_flag_resolves_no_store_whatever_the_path_says() -> None:
    """OFF keeps the pre-seam behaviour even with a configured store path."""
    settings = SimpleNamespace(
        execution=SimpleNamespace(
            execution_provenance_v0=False,
            arrival_bbo_store_path="data/orderbook_timeseries.db",
        )
    )
    assert _resolve_arrival_bbo_store(settings) is None


def test_empty_store_path_means_not_enabled() -> None:
    settings = SimpleNamespace(
        execution=SimpleNamespace(
            execution_provenance_v0=True, arrival_bbo_store_path=""
        )
    )
    assert _resolve_arrival_bbo_store(settings) is None


def test_missing_database_degrades_to_no_store_without_creating_it(tmp_path) -> None:
    """The execution seam only reads the store: it must not create one."""
    target = tmp_path / "absent" / "arrival_bbo.db"
    settings = SimpleNamespace(
        execution=SimpleNamespace(
            execution_provenance_v0=True, arrival_bbo_store_path=str(target)
        )
    )
    assert _resolve_arrival_bbo_store(settings) is None
    assert not target.exists()
    assert not target.parent.exists()


def test_construction_failure_degrades_to_no_store(tmp_path) -> None:
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"not a database")
    settings = SimpleNamespace(
        execution=SimpleNamespace(
            execution_provenance_v0=True, arrival_bbo_store_path=str(broken)
        )
    )
    assert _resolve_arrival_bbo_store(settings) is None


def test_factory_wires_enablement_without_touching_order_authority(tmp_path) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    # a real (empty) capture database: enablement must never create one
    store_path = tmp_path / "bbo.db"
    ArrivalBboStore(store_path)
    settings = load_sigforge_settings("config")
    native = settings.execution.model_copy(update={"backend": "native"})
    enabled_execution = native.model_copy(
        update={"arrival_bbo_store_path": str(store_path)}
    )
    enabled = settings.model_copy(update={"execution": enabled_execution})
    disabled_execution = native.model_copy(
        update={"execution_provenance_v0": False, "arrival_bbo_store_path": ""}
    )
    disabled = settings.model_copy(update={"execution": disabled_execution})

    on = _build_execution_pipeline(
        _StubExchange(), Repository(tmp_path / "on.db"), _limits(), enabled,
        audit_dir=tmp_path / "on_audit", mode="paper", data_dir=tmp_path / "on_data",
    )
    off = _build_execution_pipeline(
        _StubExchange(), Repository(tmp_path / "off.db"), _limits(), disabled,
        audit_dir=tmp_path / "off_audit", mode="paper", data_dir=tmp_path / "off_data",
    )
    assert on.execution_provenance_v0 is True
    assert on._arrival_bbo_store is not None
    assert Path(on._arrival_bbo_store.path) == store_path
    assert off.execution_provenance_v0 is False
    assert off._arrival_bbo_store is None
    # enabling the measurement plane must not alter the execution plane
    for attribute in (
        "mode", "oms_truth_strict", "risk_guard_v0", "kill_switch_v0",
        "auto_close_reduce", "execution_quote_v0", "protector_stops_v0",
    ):
        assert getattr(on, attribute) == getattr(off, attribute), attribute


# ---------------------------------------------------------------------------
# SAFETY: ON never changes order-facing behaviour
# ---------------------------------------------------------------------------


def test_on_and_off_record_identical_order_facing_fields(tmp_path) -> None:
    provenance = {
        "venue_trade_id": "trade-1",
        "venue_filled_at": "2026-09-19T00:00:00.000000Z",
        "fee_usdt": Decimal("0.05"),
        "fee_source": "EXECUTION_TRUTH",
    }
    # separate databases: the same fill_id written twice would be an
    # idempotent no-op under fill_immutable_v0 and would hide the comparison
    off_dir = tmp_path / "off"
    on_dir = tmp_path / "on"
    off = _pipeline(off_dir, _StubExchange(provenance), provenance=False)
    off._record_fill(_intent(), _result(), None, trace_id="trace-off")
    off_row = _row(off)

    on = _pipeline(on_dir, _StubExchange(provenance), provenance=True)
    on._record_fill(
        _intent(), _result(), None, trace_id="trace-off"
    )
    on_row = _row(on)

    for column in ORDER_FACING_COLUMNS:
        assert on_row[column] == off_row[column], column
    assert on_row["fee_usdt"] == off_row["fee_usdt"] == "0.05"
    assert off_row["venue_trade_id"] is None
    assert on_row["venue_trade_id"] == "trade-1"


def test_enabled_seam_never_calls_a_trading_endpoint() -> None:
    """AST proof: the new provenance resolver issues no order-mutating call."""
    from sigforge.layer5_execution.exchange import binance as binance_module

    tree = ast.parse(Path(binance_module.__file__).read_text(encoding="utf-8"))
    target = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "resolve_execution_provenance"
    )
    called = {
        node.func.attr
        for node in ast.walk(target)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    forbidden = {
        "create_order", "create_market_order", "cancel_order", "modify_order",
        "place_order", "set_leverage", "transfer", "withdraw",
    }
    assert called.intersection(forbidden) == set()
    assert called.issubset({"fetch_order", "fetch_my_trades", "_fee_cost_in_usdt",
                            "get", "str", "Decimal", "len", "max", "fromtimestamp",
                            "strftime", "append", "isinstance"})


# ---------------------------------------------------------------------------
# BBO BINDING THROUGH THE ENABLED SEAM
# ---------------------------------------------------------------------------


def test_enabled_seam_binds_a_valid_real_observation(tmp_path) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    store = ArrivalBboStore(tmp_path / "bbo.db")
    received = _now_utc()
    assert _observe(store, observation_id="obs-valid", received_at=received)
    pipeline = _pipeline(tmp_path, _StubExchange(), provenance=True, store=store)
    pipeline._record_fill(_intent(), _result(), None, trace_id="trace-on")
    row = _row(pipeline)
    assert row["arrival_bbo_observation_id"] == "obs-valid"
    assert row["arrival_bbo_received_at"] == received
    assert Decimal(row["arrival_slippage_bps"]) == Decimal("0")


def test_enabled_seam_rejects_future_and_stale_observations(tmp_path) -> None:
    from sigforge.application.bbo_truth import ArrivalBboStore

    future_store = ArrivalBboStore(tmp_path / "future.db")
    assert _observe(future_store, observation_id="obs-future", received_at=_now_utc(60_000))
    future_pipeline = _pipeline(
        tmp_path, _StubExchange(), provenance=True, store=future_store
    )
    future_pipeline._record_fill(_intent(), _result(), None, trace_id="t-future")
    future_row = _row(future_pipeline)
    assert future_row["arrival_bbo_observation_id"] is None
    assert future_row["arrival_slippage_bps"] is None

    stale_store = ArrivalBboStore(tmp_path / "stale.db")
    assert _observe(stale_store, observation_id="obs-stale", received_at=_now_utc(-60_000))
    stale_pipeline = _pipeline(
        tmp_path, _StubExchange(), provenance=True, store=stale_store
    )
    stale_pipeline._record_fill(_intent(), _result(), None, trace_id="t-stale")
    stale_row = _row(stale_pipeline)
    assert stale_row["arrival_bbo_observation_id"] is None
    assert stale_row["arrival_slippage_bps"] is None  # UNKNOWN, never 0


# ---------------------------------------------------------------------------
# ACCOUNT SCOPE / HISTORICAL INVARIANTS
# ---------------------------------------------------------------------------


def test_execution_fills_carries_no_account_identity(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    with sqlite3.connect(repo.db_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(execution_fills)")}
    assert set(PROVENANCE_COLUMNS).issubset(columns)
    forbidden = {
        "account_id", "account_scope", "venue_account", "account_uid", "uid",
        "api_key_fingerprint", "machine_id", "worker_id",
    }
    assert columns.intersection(forbidden) == set()
    settings = load_sigforge_settings("config")
    assert not any(
        "account" in name for name in type(settings.execution).model_fields
    )


def test_historical_rows_keep_null_provenance(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    assert repo.record_fill(
        fill_id="legacy", symbol=SYMBOL, side="buy", amount=Decimal("1"),
        price=Decimal("100"), intent_type="open_long", immutable=True,
    )
    row = repo.get_fill("legacy")
    assert row["fee_usdt"] is None
    for column in PROVENANCE_COLUMNS:
        assert row[column] is None


# ---------------------------------------------------------------------------
# GOVERNANCE REGISTRATION
# ---------------------------------------------------------------------------


def test_hg12c_frozen_zone_authorization_is_registered() -> None:
    text = LEDGER.read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| 2026-")]
    ids = [line.split("|")[2].strip() for line in rows]
    assert ids.count("CHG-2026-09-030") == 1
    row = next(line for line in rows if "CHG-2026-09-030" in line)
    # the record must name the authorized gate, the frozen files and the commits
    for needle in (
        "HG12-C-LIVE-EXECUTION-TRUTH",
        "layer5_execution/exchange/binance.py",
        "layer5_execution/oms.py",
        "layer5_execution/pipeline.py",
        "f4710bf",
        "5b89535",
        "Frozen Zone",
        "Human",
        "UNPROVEN",
    ):
        assert needle in row, needle
    # append-only ledger: the one pre-existing duplicate is not extended
    assert ids.count("CHG-2026-09-023") == 2
    assert len(ids) == len(set(ids)) + 1

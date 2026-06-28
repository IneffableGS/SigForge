import sqlite3

from sigforge.layer5_execution.bridge.schema import (
    BRIDGE_VERSION,
    IntentStatus,
    EngineTarget,
)
from sigforge.layer5_execution.bridge.store import SignalBridge


def test_signal_bridge_insert_and_consume(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    sid = bridge.insert_intent(
        trace_id="tr1",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.72,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
        metadata={"agent_votes": {}},
    )
    assert sid >= 1
    pending = bridge.list_pending(engine_target="freqtrade")
    assert len(pending) == 1
    assert pending[0]["pair"] == "BTC/USDT:USDT"
    assert pending[0]["status"] == IntentStatus.PENDING
    assert bridge.consume(pending[0]["id"]) is True
    assert bridge.list_pending(engine_target="freqtrade") == []
    assert bridge.consume(pending[0]["id"]) is False  # already consumed


def test_insert_fill_and_list(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    intent_id = bridge.insert_intent(
        trace_id="tr2",
        symbol="ETH/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.03,
        confidence=0.65,
        regime="ranging",
        expected_edge_bps=8.0,
        engine_target="freqtrade",
    )
    fill_id = bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr2",
        engine="freqtrade",
        fill_price=2500.0,
        amount=0.1,
        fee_usdt=0.25,
        slippage_bps=5.0,
        success=True,
        raw={"order_id": "ft-123"},
    )
    assert fill_id >= 1

    all_fills = bridge.list_fills(trace_id="tr2")
    assert len(all_fills) == 1
    assert all_fills[0]["fill_price"] == 2500.0
    assert all_fills[0]["engine"] == "freqtrade"
    assert all_fills[0]["raw"]["order_id"] == "ft-123"
    assert all_fills[0]["ingested_at"] is None

    uningested = bridge.list_fills(uningested=True)
    assert len(uningested) == 1
    assert uningested[0]["id"] == fill_id

    bridge.mark_fill_ingested(fill_id)
    assert bridge.list_fills(uningested=True) == []
    ingested = bridge.list_fills(trace_id="tr2")
    assert ingested[0]["ingested_at"] is not None


def test_expire_stale(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    intent_id = bridge.insert_intent(
        trace_id="tr3",
        symbol="BTC/USDT",
        intent_type="close",
        side="neutral",
        size_pct_equity=0.0,
        confidence=0.9,
        regime="trending",
        expected_edge_bps=0.0,
        engine_target="freqtrade",
    )
    with sqlite3.connect(tmp_path / "signals.db") as conn:
        conn.execute(
            "UPDATE signal_intents SET created_at = '2000-01-01T00:00:00+00:00' WHERE id = ?",
            (intent_id,),
        )

    expired_count = bridge.expire_stale(max_age_sec=60)
    assert expired_count == 1
    assert bridge.list_pending() == []

    with sqlite3.connect(tmp_path / "signals.db") as conn:
        row = conn.execute(
            "SELECT status FROM signal_intents WHERE id = ?",
            (intent_id,),
        ).fetchone()
    assert row[0] == IntentStatus.EXPIRED


def test_insert_intent_uses_ft_futures_pair(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    bridge.insert_intent(
        trace_id="tr-futures",
        symbol="ETH/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.7,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
    )
    pending = bridge.list_pending(engine_target="freqtrade")
    assert pending[0]["pair"] == "ETH/USDT:USDT"


def test_schema_constants():
    assert BRIDGE_VERSION == "sigforge-freqtrade-v2"
    assert IntentStatus.PENDING == "pending"
    assert EngineTarget.FREQTRADE == "freqtrade"

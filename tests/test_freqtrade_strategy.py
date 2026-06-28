import pytest

from sigforge.application.freqtrade_worker import (
    bridge_health,
    consume_intent,
    get_bridge_path,
    insert_fill_event,
    list_pending_intents,
    map_intent_to_signals,
    normalize_pair,
    pair_matches,
    stoploss_from_intent,
)
from sigforge.layer5_execution.bridge.store import SignalBridge


def test_get_bridge_path_env_override(monkeypatch):
    monkeypatch.setenv("SIGFORGE_SIGNAL_BRIDGE", "custom/bridge.db")
    assert get_bridge_path().as_posix() == "custom/bridge.db"


def test_get_bridge_path_default():
    assert get_bridge_path().as_posix() == "data/sigforge_signals.db"


def test_normalize_pair_and_match():
    assert normalize_pair("btc/usdt") == "BTCUSDT"
    intent = {"pair": "BTC/USDT:USDT", "symbol": "BTC/USDT"}
    assert pair_matches(intent, "BTC/USDT:USDT") is True
    assert pair_matches(intent, "BTC/USDT") is True
    legacy = {"pair": "BTCUSDT", "symbol": "BTC/USDT"}
    assert pair_matches(legacy, "BTC/USDT:USDT") is True
    assert pair_matches(intent, "ETH/USDT:USDT") is False


def test_map_intent_to_signals():
    long_sig = map_intent_to_signals("open_long")
    assert long_sig["enter_long"] is True
    assert long_sig["enter_short"] is False
    assert long_sig["exit_long"] is False

    short_sig = map_intent_to_signals("open_short")
    assert short_sig["enter_short"] is True
    assert short_sig["enter_long"] is False

    exit_sig = map_intent_to_signals("close")
    assert exit_sig["exit_long"] is True
    assert exit_sig["exit_short"] is True
    assert exit_sig["enter_long"] is False


def test_stoploss_from_intent():
    assert stoploss_from_intent({"stop_loss_pct": 0.03}) == pytest.approx(-0.03)
    assert stoploss_from_intent({"metadata": {"stop_loss_pct": 0.05}}) == pytest.approx(-0.05)
    assert stoploss_from_intent({}, default=-0.08) == pytest.approx(-0.08)


def test_list_pending_filters_by_pair(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    bridge.insert_intent(
        trace_id="t1",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.7,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
    )
    bridge.insert_intent(
        trace_id="t2",
        symbol="ETH/USDT",
        intent_type="open_short",
        side="short",
        size_pct_equity=0.03,
        confidence=0.6,
        regime="ranging",
        expected_edge_bps=8.0,
        engine_target="freqtrade",
    )
    db_path = tmp_path / "signals.db"
    all_pending = list_pending_intents(db_path)
    assert len(all_pending) == 2

    btc_only = list_pending_intents(db_path, pair="BTC/USDT")
    assert len(btc_only) == 1
    assert btc_only[0]["trace_id"] == "t1"


def test_consume_and_fill_roundtrip(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    intent_id = bridge.insert_intent(
        trace_id="t-fill",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.04,
        confidence=0.75,
        regime="trending",
        expected_edge_bps=12.0,
        engine_target="freqtrade",
        stop_loss_pct=0.025,
    )
    db_path = tmp_path / "signals.db"
    pending = list_pending_intents(db_path, pair="BTC/USDT")
    assert len(pending) == 1
    assert stoploss_from_intent(pending[0]) == pytest.approx(-0.025)

    assert consume_intent(db_path, intent_id) is True
    assert list_pending_intents(db_path) == []
    assert consume_intent(db_path, intent_id) is False

    fill_id = insert_fill_event(
        db_path,
        signal_intent_id=intent_id,
        trace_id="t-fill",
        fill_price=50000.0,
        amount=0.04,
        raw={"source": "test"},
    )
    assert fill_id >= 1
    fills = bridge.list_fills(trace_id="t-fill")
    assert len(fills) == 1
    assert fills[0]["fill_price"] == 50000.0


def test_bridge_health(tmp_path, monkeypatch):
    db_path = tmp_path / "signals.db"
    monkeypatch.delenv("SIGFORGE_SIGNAL_BRIDGE", raising=False)
    report = bridge_health(db_path)
    assert report["bridge_exists"] is True
    assert report["ok"] is True
    assert report["pending_count"] == 0

    SignalBridge(db_path).insert_intent(
        trace_id="t-health",
        symbol="BTC/USDT",
        intent_type="open",
        side="long",
        size_pct_equity=0.1,
        confidence=0.8,
        regime="trend",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
    )
    report = bridge_health(db_path)
    assert report["pending_count"] == 1

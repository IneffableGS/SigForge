import sqlite3

from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger


def test_fill_ingest_writes_live_alpha_and_marks_ingested(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "eval.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-fill",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.7,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
        metadata={"expected_price": 50_000.0},
    )
    fill_id = bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr-fill",
        engine="freqtrade",
        fill_price=50_010.0,
        amount=0.01,
        fee_usdt=0.5,
        slippage_bps=2.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    results = svc.ingest_pending()

    assert len(results) == 1
    assert results[0]["fill_id"] == fill_id
    assert results[0]["status"] == "ingested"

    rows = ledger.by_trace("tr-fill")
    kinds = [row["kind"] for row in rows]
    assert "ft_shadow_alpha" in kinds
    assert "execution_gap" in kinds

    live = next(row for row in rows if row["kind"] == "ft_shadow_alpha")
    assert live["payload"]["fill_id"] == fill_id
    assert live["payload"]["alpha_bps"] is not None

    assert bridge.list_fills(uningested=True) == []
    ingested = bridge.list_fills(trace_id="tr-fill")
    assert ingested[0]["ingested_at"] is not None


def test_fill_ingest_without_expected_price_skips_execution_gap(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "eval.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-no-gap",
        symbol="ETH/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.03,
        confidence=0.6,
        regime="ranging",
        expected_edge_bps=8.0,
        engine_target="freqtrade",
    )
    bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr-no-gap",
        engine="freqtrade",
        fill_price=2500.0,
        amount=0.1,
        fee_usdt=0.25,
        slippage_bps=1.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    svc.ingest_pending()

    rows = ledger.by_trace("tr-no-gap")
    assert [row["kind"] for row in rows] == ["ft_shadow_alpha"]


def test_fill_ingest_computes_close_pnl_from_metadata(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "eval.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-close",
        symbol="BTC/USDT",
        intent_type="close",
        side="long",
        size_pct_equity=0.0,
        confidence=0.9,
        regime="trending",
        expected_edge_bps=0.0,
        engine_target="freqtrade",
        metadata={"entry_price": 50_000.0},
    )
    bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr-close",
        engine="freqtrade",
        fill_price=50_100.0,
        amount=0.01,
        fee_usdt=0.5,
        slippage_bps=0.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    results = svc.ingest_pending()

    assert results[0]["alpha_bps"] > 0
    live = ledger.by_trace("tr-close")[0]
    assert live["payload"]["pnl_usdt"] == 0.5
    assert live["payload"]["pnl_pct"] > 0


def test_fill_ingest_propagates_regime_probability_from_metadata(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "eval.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-rp",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.7,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
        metadata={
            "expected_price": 50_000.0,
            "regime_probability": {"trending": 0.6, "ranging": 0.4},
        },
    )
    bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr-rp",
        engine="native",
        fill_price=50_010.0,
        amount=0.01,
        fee_usdt=0.5,
        slippage_bps=2.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    results = svc.ingest_pending()
    assert len(results) == 1

    live = next(r for r in ledger.by_trace("tr-rp") if r["kind"] == "live_alpha")
    assert live["payload"]["regime_probability"] == {"trending": 0.6, "ranging": 0.4}


def test_fill_ingest_defaults_regime_probability_none(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "eval.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-norp",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.7,
        regime="ranging",
        expected_edge_bps=10.0,
        engine_target="freqtrade",
        metadata={"expected_price": 50_000.0},
    )
    bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr-norp",
        engine="native",
        fill_price=50_010.0,
        amount=0.01,
        fee_usdt=0.5,
        slippage_bps=2.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    svc.ingest_pending()

    live = next(r for r in ledger.by_trace("tr-norp") if r["kind"] == "live_alpha")
    assert live["payload"].get("regime_probability") is None

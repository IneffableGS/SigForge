from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine, IntentStatus
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer7_evolution.ledger import EvaluationLedger


def test_ingest_paper_fill_writes_paper_alpha(tmp_path):
    bridge = SignalBridge(tmp_path / "bridge.db")
    ledger = EvaluationLedger(tmp_path / "ledger.db")

    intent_id = bridge.insert_intent(
        trace_id="t1",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.1,
        confidence=0.7,
        regime="bull",
        expected_edge_bps=12.0,
        engine_target=EngineTarget.PAPER,
        status=IntentStatus.PENDING,
        metadata={"expected_price": 100.0},
    )
    fill_id = bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="t1",
        engine=FillEngine.PAPER,
        fill_price=100.5,
        amount=0.01,
        fee_usdt=0.01,
        slippage_bps=5.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    results = svc.ingest_pending()

    assert len(results) == 1
    assert results[0]["status"] == "ingested"
    assert results[0]["fill_id"] == fill_id

    rows = ledger.by_trace("t1")
    kinds = [row["kind"] for row in rows]
    assert "paper_alpha" in kinds
    assert "live_alpha" not in kinds
    assert "execution_gap" in kinds

    paper = next(row for row in rows if row["kind"] == "paper_alpha")
    assert paper["payload"]["fill_id"] == fill_id
    assert paper["payload"]["engine"] == FillEngine.PAPER


def test_ingest_freqtrade_fill_writes_ft_shadow_alpha(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")
    ledger = EvaluationLedger(tmp_path / "eval.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-ft",
        symbol="BTC/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.05,
        confidence=0.7,
        regime="trending",
        expected_edge_bps=10.0,
        engine_target=EngineTarget.FREQTRADE,
        metadata={"expected_price": 50_000.0},
    )
    bridge.insert_fill(
        signal_intent_id=intent_id,
        trace_id="tr-ft",
        engine=FillEngine.FREQTRADE,
        fill_price=50_010.0,
        amount=0.01,
        fee_usdt=0.5,
        slippage_bps=2.0,
        success=True,
    )

    svc = FillIngestService(bridge, ledger)
    svc.ingest_pending()

    rows = ledger.by_trace("tr-ft")
    kinds = [row["kind"] for row in rows]
    assert "ft_shadow_alpha" in kinds
    assert "paper_alpha" not in kinds
    assert "live_alpha" not in kinds


def test_insert_intent_accepts_shadow_status(tmp_path):
    bridge = SignalBridge(tmp_path / "signals.db")

    intent_id = bridge.insert_intent(
        trace_id="tr-shadow",
        symbol="ETH/USDT",
        intent_type="open_long",
        side="long",
        size_pct_equity=0.03,
        confidence=0.6,
        regime="ranging",
        expected_edge_bps=8.0,
        engine_target=EngineTarget.SHADOW,
        status=IntentStatus.SHADOW,
    )

    intent = bridge.get_intent(intent_id)
    assert intent is not None
    assert intent["status"] == IntentStatus.SHADOW
    assert intent["engine_target"] == EngineTarget.SHADOW

"""Wave F1: alpha signal runtime bridge + additive decision/intent seams."""

from __future__ import annotations

from sigforge.contracts.intent import TradeIntent
from sigforge.layer4_decision.state import DecisionState
from sigforge.layer7_evolution.alpha.orderbook_alpha import OrderbookSignal
from sigforge.layer7_evolution.alpha.runtime_bridge import (
    AlphaGateInputs,
    AlphaSignalInput,
    AlphaSignalRuntimeBridge,
)


def _orderbook_signal() -> OrderbookSignal:
    return OrderbookSignal(
        hypothesis_id="H01",
        bias="long",
        confidence=0.7,
        composite_score=1.2,
        factors={"ob_ofi_1m": 0.8},
        symbol="BTC/USDT",
    )


def test_from_orderbook_signal_keeps_identity() -> None:
    bridge = AlphaSignalRuntimeBridge()
    signal = bridge.from_orderbook_signal(
        _orderbook_signal(), horizon=6, model_id="model_a"
    )
    assert signal.alpha_ref.startswith("ob_")
    assert signal.symbol == "BTC/USDT"
    assert signal.composite_factor_score == 1.2
    assert signal.hypothesis_id == "H01"
    assert signal.model_id == "model_a"
    assert signal.expected_edge_bps is None  # never invented


def test_gate_inputs_filters_by_symbol_and_regime() -> None:
    bridge = AlphaSignalRuntimeBridge()
    inputs = [
        AlphaSignalInput(
            alpha_ref="ob_1",
            symbol="BTC/USDT",
            horizon=6,
            expected_edge_bps=2.5,
            composite_factor_score=1.2,
            regime="trending",
            source="orderbook",
            evidence_fingerprints={"factor_ic": "e" * 64},
            model_id="model_a",
            hypothesis_id="H01",
        ),
        AlphaSignalInput(
            alpha_ref="ob_2",
            symbol="ETH/USDT",
            horizon=6,
            expected_edge_bps=3.0,
            composite_factor_score=1.0,
            regime="trending",
            source="orderbook",
            evidence_fingerprints={},
            model_id="model_b",
            hypothesis_id="H02",
        ),
    ]
    gate_inputs = bridge.gate_inputs(
        inputs, symbol="BTC/USDT", regime="trending"
    )
    assert len(gate_inputs) == 1
    assert gate_inputs[0].alpha_ref == "ob_1"
    assert gate_inputs[0].edge_bps == 2.5
    # regime mismatch -> filtered (fail-closed)
    gate_inputs = bridge.gate_inputs(
        inputs, symbol="BTC/USDT", regime="ranging"
    )
    assert gate_inputs == []


def test_gate_inputs_empty_when_no_signals() -> None:
    bridge = AlphaSignalRuntimeBridge()
    assert bridge.gate_inputs([], symbol="BTC/USDT", regime="trending") == []


def test_trade_intent_alpha_ref_additive() -> None:
    intent = TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type="open_long",
        confidence=0.6,
        exit={"stop_loss_pct": 0.01, "take_profit_pct": 0.02},
        valid_until="2026-08-10T00:00:00+00:00",
        agent_votes={},
        dissent=[],
        thesis_summary="test",
        alpha_ref="ob_1",
    )
    assert intent.alpha_ref == "ob_1"
    default = TradeIntent(
        intent_id="i2",
        symbol="BTC/USDT",
        intent_type="open_long",
        confidence=0.6,
        exit={"stop_loss_pct": 0.01, "take_profit_pct": 0.02},
        valid_until="2026-08-10T00:00:00+00:00",
        agent_votes={},
        dissent=[],
        thesis_summary="test",
    )
    assert default.alpha_ref is None


def test_decision_state_alpha_signals_key() -> None:
    state: DecisionState = {"symbol": "BTC/USDT", "alpha_signals": ["ob_1"]}
    assert state["alpha_signals"] == ["ob_1"]

from __future__ import annotations

from sigforge.core.config.settings import AlphaSettings


def test_rr_defaults():
    s = AlphaSettings()
    assert s.rr_gate_enabled is False
    assert s.min_rr_ratio == 1.5


from sigforge.layer7_evolution.alpha.gate import AlphaGate


def _gate(**over) -> AlphaGate:
    s = AlphaSettings(min_edge_bps=0.0, decay_halt_threshold=-1.0, **over)
    return AlphaGate(s)


def test_rr_off_no_change():
    g = _gate(rr_gate_enabled=False)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=0.10)
    assert r.allowed is True


def test_rr_on_blocks_low_ratio():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=0.10)
    assert r.allowed is False
    assert "rr" in r.reason.lower()


def test_rr_on_allows_high_ratio():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.05, expected_drawdown=0.02)
    assert r.allowed is True


def test_rr_none_drawdown_skips():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=None)
    assert r.allowed is True


def test_rr_zero_drawdown_allows():
    g = _gate(rr_gate_enabled=True, min_rr_ratio=1.5)
    r = g.allow(expected_edge_bps=50.0, regime="trending", symbol="BTC/USDT",
                expected_return=0.01, expected_drawdown=0.0)
    assert r.allowed is True

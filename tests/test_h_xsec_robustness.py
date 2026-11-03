"""Tests for the H-XSEC-4H-k24-h24 robustness review (non-production)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

# Real r3_window dataset is local-only (data/ gitignored); skip real-data
# robustness tests on CI checkouts without the dataset.
R3_WINDOW_AVAILABLE = (Path("data/r3_window") / "ADAUSDT-klines-4h.csv").is_file()


def _load(name: str):
    path = Path(f"scripts/{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rob = _load("h_xsec_4h_robustness")


def _trade(symbol: str, ts: int, direction: int, net: float, gross: float = 0.0):
    return PanelTrade(
        symbol=symbol,
        timestamp=ts,
        direction=direction,
        regime="ranging",
        gross_bps=gross,
        net_bps=net,
        mae_bps=None,
    )


def test_long_short_fails_when_short_leg_negative():
    trades = [_trade("A/USDT", 1, 1, 100.0), _trade("B/USDT", 1, -1, -50.0)]
    out = rob.check_long_short(trades)
    assert out["verdict"] == "FAIL"
    assert "short leg" in out["reason"]


def test_long_short_passes_when_both_legs_positive():
    trades = [_trade("A/USDT", 1, 1, 100.0), _trade("B/USDT", 1, -1, 50.0)]
    out = rob.check_long_short(trades)
    assert out["verdict"] == "PASS"


def test_cost_sensitivity_verdict_rules():
    trades = [_trade("A/USDT", 1, 1, 100.0), _trade("B/USDT", 1, -1, 50.0)]
    # At 1x/1.5x/2x, net stays positive; CI low depends on variance.
    out = rob.check_cost_sensitivity(trades, base_cost=18.1)
    assert out["verdict"] in {"PASS", "WEAK", "FAIL"}
    assert out["stressed_1_5x"]["cost_bps"] == 18.1 * 1.5


@pytest.mark.skipif(not R3_WINDOW_AVAILABLE, reason="real r3_window dataset absent")
def test_real_robustness_is_fail_closed_facts():
    """Real frozen data must reproduce the documented robustness facts."""
    panel = rob.load_panel()
    ls = rob.check_long_short(panel["oos_trades"])
    assert ls["verdict"] == "FAIL"
    assert ls["short"]["net_edge_bps"] < 0
    assert ls["short"]["ci_high_bps"] < 0  # significantly negative short leg
    cs = rob.check_cost_sensitivity(panel["oos_trades"], panel["base_cost"])
    assert cs["stressed_1_5x"]["ci_low_bps"] < 22.0  # stress breaks the gate
    dg = rob.check_degraded(panel)
    assert dg["degraded_oos"]["ci_low_bps"] <= 0
    unc = rob.check_uncertainty(panel["oos_trades"])
    assert unc["per_trade_sharpe"] < 0.2
    econ = rob.economic_interpretation(ls, rob.check_btc_exposure(panel))
    assert econ["verdict"] == "FAIL"


@pytest.mark.skipif(not R3_WINDOW_AVAILABLE, reason="real r3_window dataset absent")
def test_real_overall_verdict_is_fail():
    panel = rob.load_panel()
    checks = {
        "long_short": rob.check_long_short(panel["oos_trades"]),
        "btc_exposure": rob.check_btc_exposure(panel),
        "symbol_concentration": rob.check_symbol_concentration(panel["oos_trades"]),
        "time_concentration": rob.check_time_concentration(
            panel["oos_trades"], panel["grid"]
        ),
        "cost_sensitivity": rob.check_cost_sensitivity(
            panel["oos_trades"], panel["base_cost"]
        ),
        "degraded": rob.check_degraded(panel),
        "uncertainty": rob.check_uncertainty(panel["oos_trades"]),
        "economic_interpretation": rob.economic_interpretation(
            rob.check_long_short(panel["oos_trades"]),
            rob.check_btc_exposure(panel),
        ),
    }
    verdict = rob.overall_verdict(checks)
    assert verdict["overall"] == "FAIL"
    assert "long_short" in verdict["fail_checks"]
    assert "economic_interpretation" in verdict["fail_checks"]


def test_robustness_evidence_json_consistent():
    ev = json.loads(
        Path(
            "docs/audits/2026-08-27-h-xsec-official-evidence/robustness_result.json"
        ).read_text(encoding="utf-8")
    )
    assert ev["verdict"]["overall"] == "FAIL"
    assert ev["checks"]["long_short"]["verdict"] == "FAIL"
    assert ev["checks"]["economic_interpretation"]["verdict"] == "FAIL"
    assert ev["primary_oos"]["sample_count"] == 132


@pytest.mark.skipif(not R3_WINDOW_AVAILABLE, reason="real r3_window dataset absent")
def test_btc_exposure_is_diagnostic_not_gate():
    # Correlation below 0.7 is PASS; above is WEAK (diagnostic only).
    panel = rob.load_panel()
    out = rob.check_btc_exposure(panel)
    assert out["verdict"] in {"PASS", "WEAK"}
    assert abs(out["corr_portfolio_btc"]) < 0.7

"""Regression tests for the H-XSEC-4H-k24-h24 independent replication."""

from __future__ import annotations

import importlib.util
import json
import sys
import copy
from pathlib import Path

import pytest

from sigforge.layer1_data.models import OHLCVBar

# Real r3_window dataset is local-only (data/ gitignored); skip real-data
# replication tests on CI checkouts without the dataset.
R3_WINDOW_AVAILABLE = (Path("data/r3_window") / "ADAUSDT-klines-4h.csv").is_file()


def _load(name: str):
    path = Path(f"scripts/{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rep = _load("h_xsec_4h_replication")
disc = _load("h_xsec_4h_discovery")


def _bars(closes: list[float]) -> list[OHLCVBar]:
    step = 4 * 3600 * 1000
    return [
        OHLCVBar(
            timestamp=1_000_000 + i * step,
            open=c,
            high=c,
            low=c,
            close=c,
            volume=1.0,
        )
        for i, c in enumerate(closes)
    ]


def test_independent_signal_builder_matches_round1_builder():
    """Both builders must produce identical causal rank signals."""
    n = 80
    aligned: dict[str, list[OHLCVBar]] = {}
    for j, symbol in enumerate(rep.SYMBOLS):
        # correlated but distinct series with some ties at the end.
        closes = [100.0 + j * 0.5] * n
        for i in range(20, n):
            closes[i] = closes[i - 1] * (1 + 0.002 * ((j % 5) - 2))
        closes[n - 1] = closes[n - 2]  # force a tie at the last bar
        aligned[symbol] = _bars(closes)
    a = disc.build_rank_signals(aligned, k=6, top_n=3)
    b = rep.build_signals_independent(aligned, k=6, top_n=3)
    for symbol in rep.SYMBOLS:
        assert a[symbol] == b[symbol]


def test_independent_signal_builder_is_causal():
    n = 60
    aligned: dict[str, list[OHLCVBar]] = {}
    for j, symbol in enumerate(rep.SYMBOLS):
        closes = [100.0 + j] * n
        closes = [c * (1 + i * 0.001 * (j + 1)) for i, c in enumerate(closes)]
        aligned[symbol] = _bars(closes)
    before = rep.build_signals_independent(aligned, k=6, top_n=3)
    for symbol in rep.SYMBOLS:
        bars = aligned[symbol]
        for i in range(30, n):
            bars[i] = OHLCVBar(
                timestamp=bars[i].timestamp,
                open=9.0,
                high=9.0,
                low=9.0,
                close=9.0,
                volume=1.0,
            )
    after = rep.build_signals_independent(aligned, k=6, top_n=3)
    for symbol in rep.SYMBOLS:
        assert before[symbol][:30] == after[symbol][:30]


@pytest.mark.skipif(not R3_WINDOW_AVAILABLE, reason="real r3_window dataset absent")
def test_real_data_fingerprint_matches_frozen():
    assert rep._dataset_fingerprint_manifest() == rep.FROZEN_DATASET_FINGERPRINT


@pytest.mark.skipif(not R3_WINDOW_AVAILABLE, reason="real r3_window dataset absent")
def test_real_replication_matches_first_result():
    """End-to-end independent replication on the real frozen dataset."""
    first_all = json.loads(rep.FIRST_RESULTS.read_text(encoding="utf-8"))
    first = next(c for c in first_all["cells"] if c["cell_id"] == rep.CELL_ID)
    replicated = rep.run_replication()
    assert replicated["dataset_fingerprint"] == rep.FROZEN_DATASET_FINGERPRINT
    comp = rep.compare(first, replicated)
    assert comp["verdict"] == "PASS", comp["failures"]
    # direct gross cross-check must match the pooled gross edge.
    assert abs(
        replicated["direct_gross_oos_bps"]
        - replicated["oos"]["gross_edge_bps"]
    ) < 1e-9


def test_replication_delta_break_detection():
    """compare() must FAIL when a value drifts beyond tolerance."""
    first = {
        "oos": {
            "sample_count": 132,
            "long_count": 66,
            "short_count": 66,
            "gross_edge_bps": 242.4296287537263,
            "total_cost_bps": 18.67373636363635,
            "net_edge_bps": 223.75589239008994,
            "ci_low_bps": 23.40922111769252,
            "ci_high_bps": 374.03885875528744,
            "per_trade_sharpe": 0.1714765464053776,
            "win_rate": 0.5075757575757576,
            "long_net_bps": 638.7405666257246,
            "short_net_bps": -191.22878184554475,
        },
        "in_sample": {"sample_count": 210, "net_edge_bps": -3.3687393550637506},
    }
    replicated = copy.deepcopy(first)
    replicated["oos"]["net_edge_bps"] = 222.0
    comp = rep.compare(first, replicated)
    assert comp["verdict"] == "FAIL"
    assert any("net_edge" in f for f in comp["failures"])


@pytest.mark.parametrize("name", ["first", "replicated"])
def test_replication_evidence_fields_present(name):
    ev = json.loads(
        Path(
            "docs/audits/2026-08-27-h-xsec-official-evidence/replication_result.json"
        ).read_text(encoding="utf-8")
    )
    block = ev[f"{name}_result"]
    assert set(block.keys()) == {"in_sample", "oos"}
    assert block["oos"]["sample_count"] == 132
    assert "net_edge_bps" in block["oos"]

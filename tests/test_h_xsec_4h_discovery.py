"""Tests for the H-XSEC-4H pre-registered discovery script (non-production).

Covers the frozen pre-registration invariants: exact 3x3 cell grid, causal
cross-sectional rank signals with deterministic tie-breaking, common-grid
alignment, and the frozen 60/40 purge+embargo window bounds.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.regime_mean_reversion import _window_bounds

# Real r3_window dataset is local-only (data/ gitignored); CI checkouts have no
# data, so the frozen-fingerprint real-data test skips there instead of failing.
R3_WINDOW_AVAILABLE = (Path("data/r3_window") / "ADAUSDT-klines-4h.csv").is_file()


def _load_script():
    path = Path("scripts/h_xsec_4h_discovery.py")
    spec = importlib.util.spec_from_file_location("h_xsec_4h_discovery", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load_script()


def _bars(closes: list[float], start_ts: int = 1_000_000) -> list[OHLCVBar]:
    step = 4 * 3600 * 1000
    return [
        OHLCVBar(
            timestamp=start_ts + i * step,
            open=c,
            high=c,
            low=c,
            close=c,
            volume=1.0,
        )
        for i, c in enumerate(closes)
    ]


def test_cell_grid_is_exactly_nine_frozen_cells():
    cells = mod.cell_grid()
    assert len(cells) == 9
    assert len(set(cells)) == 9
    assert set(cells) == {
        (k, h) for k in (6, 12, 24) for h in (6, 12, 24)
    }
    assert mod.TOP_N == 3


def test_rank_signals_are_causal():
    symbols = mod.SYMBOLS
    n = 60
    aligned: dict[str, list[OHLCVBar]] = {}
    for j, symbol in enumerate(symbols):
        base = [100.0 + j] * n
        # Give each symbol a distinct trend so ranks are not degenerate.
        closes = [base[i] * (1 + i * 0.001 * (j + 1)) for i in range(n)]
        aligned[symbol] = _bars(closes)
    signals = mod.build_rank_signals(aligned, k=6, top_n=3)
    before = {s: list(signals[s]) for s in symbols}
    # Mutate future closes beyond a horizon point; signals up to that point
    # must not change (no look-ahead).
    for j, symbol in enumerate(symbols):
        bars = aligned[symbol]
        for i in range(30, n):
            bars[i] = OHLCVBar(
                timestamp=bars[i].timestamp,
                open=bars[i].close * 5.0,
                high=bars[i].close * 5.0,
                low=bars[i].close * 5.0,
                close=bars[i].close * 5.0,
                volume=1.0,
            )
    after = mod.build_rank_signals(aligned, k=6, top_n=3)
    for s in symbols:
        assert before[s][:30] == after[s][:30]
        assert all(v == 0 for v in after[s][:6])  # k=6 needs 6 prior closes


def test_rank_signals_select_exactly_top3_bottom3():
    symbols = mod.SYMBOLS
    n = 20
    aligned: dict[str, list[OHLCVBar]] = {}
    # At i=15, make returns strictly ordered by symbol index: symbol j has
    # return (j * 1e-3), so bottom-3 = first 3 symbols, top-3 = last 3.
    for j, symbol in enumerate(symbols):
        closes = [100.0] * n
        closes[15] = 100.0 * (1 + j * 1e-3)
        closes[9] = 100.0  # close[15-6]
        aligned[symbol] = _bars(closes)
    signals = mod.build_rank_signals(aligned, k=6, top_n=3)
    assert signals[symbols[0]][15] == -1
    assert signals[symbols[1]][15] == -1
    assert signals[symbols[2]][15] == -1
    assert signals[symbols[-1]][15] == 1
    assert signals[symbols[-2]][15] == 1
    assert signals[symbols[-3]][15] == 1
    assert signals[symbols[5]][15] == 0
    assert sum(signals[s][15] for s in symbols) == 0


def test_rank_signals_tie_break_is_deterministic_lexicographic():
    symbols = mod.SYMBOLS
    n = 20
    aligned: dict[str, list[OHLCVBar]] = {}
    for j, symbol in enumerate(symbols):
        # Identical returns for all symbols at i=15.
        closes = [100.0] * n
        closes[15] = 100.5
        closes[9] = 100.0
        aligned[symbol] = _bars(closes)
    signals = mod.build_rank_signals(aligned, k=6, top_n=3)
    assert signals[symbols[0]][15] == -1
    assert signals[symbols[1]][15] == -1
    assert signals[symbols[2]][15] == -1
    assert signals[symbols[-1]][15] == 1
    assert signals[symbols[-2]][15] == 1
    assert signals[symbols[-3]][15] == 1
    assert sum(signals[s][15] for s in symbols) == 0


def test_common_grid_drops_partial_symbols_and_preserves_order():
    full_ts = [1_000_000 + i * (4 * 3600 * 1000) for i in range(100)]
    bars_by_symbol: dict[str, list[OHLCVBar]] = {}
    for symbol in mod.SYMBOLS:
        bars = []
        for ts in full_ts:
            if symbol == "UNI/USDT" and ts in full_ts[40:80]:
                continue  # simulate a full interior gap
            bars.append(
                OHLCVBar(
                    timestamp=ts,
                    open=100.0,
                    high=100.0,
                    low=100.0,
                    close=100.0,
                    volume=1.0,
                )
            )
        bars_by_symbol[symbol] = bars
    grid, aligned = mod.common_grid(bars_by_symbol)
    assert grid == full_ts[:40] + full_ts[80:]
    for symbol in mod.SYMBOLS:
        assert [b.timestamp for b in aligned[symbol]] == grid
        assert [b.timestamp for b in aligned[symbol]] == sorted(
            b.timestamp for b in aligned[symbol]
        )


@pytest.mark.parametrize("horizon", [6, 12, 24])
def test_window_bounds_frozen_semantics(horizon):
    n = 1458
    min_bars, is_end, oos_start = _window_bounds(n, horizon, oos_frac=0.6)
    assert min_bars == 40
    assert is_end == int(n * 0.6) - 1
    assert oos_start == int(n * 0.6) + horizon + max(horizon, int(n * 0.01))
    assert oos_start > is_end  # purge + embargo gap


def test_base_cost_is_frozen_18_1():
    from sigforge.layer7_evolution.research.validation import (
        base_round_trip_cost_bps,
    )

    assert base_round_trip_cost_bps() == 18.1


@pytest.mark.skipif(not R3_WINDOW_AVAILABLE, reason="real r3_window dataset absent")
def test_real_dataset_fingerprint_matches_frozen_preregistration():
    """The real r3_window files must still hash to the frozen fingerprint."""
    from sigforge.layer7_evolution.research.governance import dataset_fingerprint

    bars_by_symbol = {s: mod.load_bars(mod.DATA_ROOT, s) for s in mod.SYMBOLS}
    grid, aligned = mod.common_grid(bars_by_symbol)
    assert len(grid) == 1458
    manifest = mod.panel_manifest(mod.DATA_ROOT, aligned)
    assert dataset_fingerprint(manifest) == mod.FROZEN_DATASET_FINGERPRINT

"""EP1 Phase 4 bench - measure_ic_series factor-path speedup gate (D4).

Compares the legacy factor measurement path (build_factor_report with
include_ic_series=True: 4 full-window passes) plus the factor_window_returns
pass against the lean single-pass path (factor_ic_series_with_returns) on a
fixed seed factor panel (220 timestamps x 10 symbols, seed=42).

Correctness is NOT measured here - parity is enforced by
tests/test_factor_ic_series_with_returns.py (oracle lock) and
tests/test_generic_ic_measurement.py (zero-diff parity). This bench only
checks the D4 performance gate: speedup >= --threshold (default 3.0x).

Per EP1 Phase 4 review decision: the >=3x timing is a NECESSARY gate, not the
only success criterion; correctness (parity zero diff + unchanged judgment)
remains primary and is asserted by the test suite.

Usage:
    python scripts/bench_measure_ic_series.py [--threshold 3.0] [--repeats 3]

Exit code 0 when the speedup gate passes, 1 otherwise (or on parity mismatch).
"""
from __future__ import annotations

import argparse
import gc
import random
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.measure import (
    IcPoint,
    factor_ic_series_with_returns,
)
from sigforge.layer7_evolution.alpha.validation_runner import factor_window_returns

SEED = 42
N_TS = 220
N_SYMS = 10
HORIZON = "4h"
WINDOW_DAYS = 210
EXCHANGE = "binance"
FACTOR_ID = "return_7d"


def _make_ts(t: int) -> str:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=t)
    return base.isoformat()


def _seed_panel(store: FactorPanelStore) -> None:
    rng = random.Random(SEED)
    symbols = [f"SYM{i}/USDT" for i in range(N_SYMS)]
    for t in range(N_TS):
        ts = _make_ts(t)
        panel: dict[str, dict[str, float]] = {}
        fwd: dict[str, float] = {}
        for i, sym in enumerate(symbols):
            factor_val = float(i + t * 0.1)
            panel[sym] = {FACTOR_ID: factor_val}
            noise = rng.uniform(-0.3, 0.3) * (0.25 + abs(factor_val) * 0.05)
            fwd[sym] = factor_val * 0.01 + noise
        for sym, fac in panel.items():
            store.upsert_factors(ts=ts, exchange=EXCHANGE, symbol=sym, factors=fac, tier="fast")
        for sym, ret in fwd.items():
            store.upsert_forward_returns(ts=ts, exchange=EXCHANGE, symbol=sym, returns={HORIZON: ret})


def _legacy_pass(store: FactorPanelStore) -> tuple[list[IcPoint], list[float]]:
    """Old path: build_factor_report (4 full-window passes) + wr pass."""
    report = build_factor_report(
        store,
        exchange=EXCHANGE,
        factor_id=FACTOR_ID,
        horizon=HORIZON,
        window_days=WINDOW_DAYS,
        include_ic_series=True,
    )
    points = [IcPoint(ts=p.ts, ic=p.ic) for p in report.ic_series]
    returns = factor_window_returns(
        store,
        exchange=EXCHANGE,
        horizon=HORIZON,
        ics_ts=[p.ts for p in points],
    )
    return points, returns


def _lean_pass(store: FactorPanelStore) -> tuple[list[IcPoint], list[float]]:
    """New path: single full-window pass, IC points + aligned returns."""
    return factor_ic_series_with_returns(
        store,
        exchange=EXCHANGE,
        factor_id=FACTOR_ID,
        horizon=HORIZON,
        window_days=WINDOW_DAYS,
    )


def _best_of(fn, repeats: int) -> float:
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threshold", type=float, default=3.0, help="minimum speedup gate (default 3.0)")
    parser.add_argument("--repeats", type=int, default=3, help="timing repeats, best-of used (default 3)")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        store = FactorPanelStore(str(Path(tmp) / "panel.db"))
        _seed_panel(store)

        legacy_points, legacy_returns = _legacy_pass(store)
        lean_points, lean_returns = _lean_pass(store)

        # Parity sanity (the authoritative oracle is the test suite):
        if legacy_points != lean_points:
            print(f"PARITY MISMATCH: {len(legacy_points)} legacy points vs {len(lean_points)} lean points")
            return 1
        if legacy_returns != lean_returns:
            print(f"PARITY MISMATCH: window returns differ ({len(legacy_returns)} vs {len(lean_returns)})")
            return 1
        if not lean_points:
            print("PARITY MISMATCH: no IC points measured on seeded panel")
            return 1

        legacy_time = _best_of(lambda: _legacy_pass(store), args.repeats)
        lean_time = _best_of(lambda: _lean_pass(store), args.repeats)
        speedup = legacy_time / lean_time if lean_time > 0 else float("inf")

        print(f"panel: {N_TS} ts x {N_SYMS} sym (seed={SEED}), factor={FACTOR_ID}")
        print(f"legacy path: {legacy_time * 1000:.1f} ms")
        print(f"lean path:   {lean_time * 1000:.1f} ms")
        print(f"speedup:     {speedup:.2f}x (gate: >= {args.threshold}x)")
        print(f"parity:      {len(lean_points)} IC points, window returns equal (oracle lock)")

        if speedup < args.threshold:
            print(f"FAIL: speedup {speedup:.2f}x below gate {args.threshold}x")
            gc.collect()
            return 1
        print("PASS: D4 performance gate")
        gc.collect()  # release sqlite connection cycles before tempdir cleanup
        return 0


if __name__ == "__main__":
    sys.exit(main())

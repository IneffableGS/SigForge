"""R4 candidate research: trend-momentum family (complement of failed R3 MR).

Pre-registered hypothesis space: momentum (MOM-1), regime-gated momentum
(RGMOM-1), and Donchian breakout (VOLB-1), evaluated on SOL/USDT 1h long
history and the 19-symbol 4h panel using the SAME purged-OOS split, canonical
cost model (18.1 bps round-trip + per-bar funding), and time-block bootstrap CI
as the existing Wave 2A/2D harness. No gate is relaxed; no candidate is
certified automatically.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import (
    TradeRecord,
    evaluate_signal_array,
)
from sigforge.layer7_evolution.research.features import (
    build_causal_frame,
    regime_columns,
    signal_columns,
)
from sigforge.layer7_evolution.research.validation import (
    base_round_trip_cost_bps,
    funding_bps_per_bar,
    load_funding_aligned,
    load_sol_bars,
)


SIGNALS = ("MOM-1", "RGMOM-1", "VOLB-1")
HORIZONS = (6, 12, 24)
MIN_SAMPLES = 50
MIN_NET_CI_LOW_BPS = 22.0


def _window_bounds(n: int, horizon: int, oos_frac: float = 0.6) -> tuple[int, int, int]:
    min_bars = 40
    oos_start_raw = int(n * oos_frac)
    purge = horizon
    embargo = max(horizon, int(n * 0.01))
    return (min_bars, oos_start_raw - 1, oos_start_raw + purge + embargo)


def _run_signal(
    *,
    signal_name: str,
    bars: list[OHLCVBar],
    funding_aligned: list[float | None],
    horizon: int,
    direction_scope: str = "both",
    regime_mask: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    frame = build_causal_frame(bars, funding_aligned)
    signals = signal_columns(frame)[signal_name]
    regimes = regime_columns(frame)
    mask: list[int] | None = None
    if regime_mask is not None:
        mask = [1 if r == regime_mask else 0 for r in regimes]
    cost_bps = base_round_trip_cost_bps()
    funding_bps = funding_bps_per_bar(funding_aligned, horizon, bar_hours=1)
    n = len(bars)
    min_bars, is_end, oos_start = _window_bounds(n, horizon)
    is_records: list[TradeRecord] = []
    oos_records: list[TradeRecord] = []
    evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=regimes,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=min_bars,
        sampling_interval=horizon,
        end_idx=is_end,
        mask=mask,
        direction_scope=direction_scope,
        funding_bps=funding_bps,
        records=is_records,
    )
    evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=regimes,
        horizon=horizon,
        cost_bps=cost_bps,
        start_idx=oos_start,
        sampling_interval=horizon,
        end_idx=n - 1,
        mask=mask,
        direction_scope=direction_scope,
        funding_bps=funding_bps,
        records=oos_records,
    )
    return _metrics(is_records), _metrics(oos_records)


def _metrics(records: list[TradeRecord]) -> dict[str, Any]:
    if not records:
        return {"sample_count": 0, "net_edge_bps": None, "ci_low_bps": None}
    net = [r.net_bps for r in records]
    # Time-block bootstrap over (timestamp -> net_bps) clusters.
    from collections import defaultdict

    by_ts: dict[int, list[float]] = defaultdict(list)
    for r in records:
        by_ts[r.index].append(r.net_bps)
    ts_keys = sorted(by_ts)
    mean = float(np.mean(net))
    if len(ts_keys) < 2:
        ci_low = mean
    else:
        rng = np.random.default_rng(0)
        means = np.empty(2000, dtype=float)
        for i in range(2000):
            chosen = rng.choice(ts_keys, size=len(ts_keys), replace=True)
            vals = [v for k in chosen for v in by_ts[k]]
            means[i] = float(np.mean(vals))
        ci_low = float(np.percentile(means, 2.5))
    return {
        "sample_count": int(len(records)),
        "net_edge_bps": float(np.mean(net)),
        "ci_low_bps": ci_low,
        "long_count": int(sum(1 for r in records if r.direction == 1)),
        "short_count": int(sum(1 for r in records if r.direction == -1)),
    }


def main() -> int:
    sol_bars = load_sol_bars()
    sol_funding = load_funding_aligned(sol_bars)
    rows: list[dict[str, Any]] = []

    for signal_name in SIGNALS:
        for horizon in HORIZONS:
            for direction in ("both",):
                _is, oos = _run_signal(
                    signal_name=signal_name,
                    bars=sol_bars,
                    funding_aligned=sol_funding,
                    horizon=horizon,
                    direction_scope=direction,
                )
                rows.append(
                    {
                        "signal": signal_name,
                        "dataset": "sol_1h",
                        "horizon": horizon,
                        "direction": direction,
                        "oos": oos,
                    }
                )

    out = {
        "hypothesis_family": "trend_momentum",
        "signals": list(SIGNALS),
        "horizons": list(HORIZONS),
        "min_samples": MIN_SAMPLES,
        "min_net_ci_low_bps": MIN_NET_CI_LOW_BPS,
        "cost_bps": base_round_trip_cost_bps(),
        "results": rows,
    }
    target = Path("data/r4_momentum/results.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")

    print(f"{'signal':<9}{'h':<3}{'n':<6}{'net':<12}{'ci_low':<12}certified")
    for r in rows:
        oos = r["oos"]
        n = oos.get("sample_count", 0)
        net = oos.get("net_edge_bps")
        ci = oos.get("ci_low_bps")
        cert = (
            n >= MIN_SAMPLES
            and net is not None
            and net > 0
            and ci is not None
            and ci >= MIN_NET_CI_LOW_BPS
        )
        print(
            f"{r['signal']:<9}{r['horizon']:<3}{n:<6}"
            f"{('-' if net is None else round(net,1)):<12}"
            f"{('-' if ci is None else round(ci,1)):<12}{cert}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

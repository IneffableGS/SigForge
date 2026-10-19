"""VS-02D Phase B.3 - parameter calibration (CALIBRATION ONLY).

NOT canonical evidence. NOT qualification input. Reads only existing local
artifacts and existing local market data; writes only its own results JSON.

Purpose: give the Human decision-maker empirical candidate behaviour for the
open D-R1 parameters (pass condition / minimum sample / under-populated
handling) and for the D-R2 comparison parameters, using

  * the real H03 canonical run  data/foundation_runs/vs02c-h03-foundation/
  * the existing local 1h research data  data/experiment1b_research/raw/

No network. No new dataset. No canonical artifact.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Sequence

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats  # noqa: E402
from sigforge.layer7_evolution.alpha.regime_label import (  # noqa: E402
    label_regime_from_bars,
)

H03_RUN = REPO / "data" / "foundation_runs" / "vs02c-h03-foundation"
RAW = REPO / "data" / "experiment1b_research" / "raw"
OUT_JSON = Path(__file__).resolve().parent / "h03_parameter_calibration_results.json"

COST_BPS = 17.0
HORIZON = 9
FAST, SLOW = 20, 50
LOOKBACK = 60
WINDOW = 1000


# --------------------------------------------------------------------------
# real H03 run
# --------------------------------------------------------------------------


def _load_h03() -> dict[str, Any]:
    bars = [
        json.loads(line)
        for line in (H03_RUN / "dataset" / "bars.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    out: dict[str, Any] = {"bars": bars, "dirs": {}}
    for tag, direction in (("long", 1), ("short", -1)):
        d = H03_RUN / "directional_claim" / tag
        submission = json.loads((d / "submission.json").read_text(encoding="utf-8"))
        measurement = json.loads((d / "measurement.json").read_text(encoding="utf-8"))
        ts = [str(t) for t in submission["point_timestamps"]]
        rets = [float(r) for r in measurement["signed_returns_bps"]]
        if len(ts) != len(rets):
            raise SystemExit(f"MISALIGNED:{tag}:{len(ts)}!={len(rets)}")
        if ts and ts[0] != str(measurement["first_observation_ts"]):
            raise SystemExit(f"FIRST_TS_MISMATCH:{tag}")
        if ts and ts[-1] != str(measurement["last_observation_ts"]):
            raise SystemExit(f"LAST_TS_MISMATCH:{tag}")
        out["dirs"][tag] = {
            "direction": direction,
            "timestamps": ts,
            "returns_bps": rets,
            "sample_n": int(measurement["sample_n"]),
            "edge_bps": float(measurement["edge_bps"]),
            "claim_status": json.loads(
                (d / "verdict.json").read_text(encoding="utf-8")
            ).get("status"),
        }
    return out


def _bar_index_by_ms(bars: Sequence[dict[str, Any]]) -> dict[int, int]:
    return {int(b["timestamp"]): i for i, b in enumerate(bars)}


def _ts_to_ms(ts: str) -> int:
    from datetime import datetime, timezone

    return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000)


def _pit_labels(bars: Sequence[dict[str, Any]], tss: Sequence[str]) -> list[str]:
    """PIT regime label per event: window = bars[signal-LOOKBACK+1 : signal+1]."""
    index = _bar_index_by_ms(bars)
    labels: list[str] = []
    for ts in tss:
        ms = _ts_to_ms(ts)
        idx = index.get(ms)
        if idx is None:
            # nearest bar at or before the timestamp (still PIT-safe)
            prior = [i for i, b in enumerate(bars) if int(b["timestamp"]) <= ms]
            idx = prior[-1] if prior else -1
        if idx + 1 < LOOKBACK:
            labels.append("INSUFFICIENT_WINDOW")
            continue
        window = bars[idx - LOOKBACK + 1 : idx + 1]
        labels.append(label_regime_from_bars(window, symbol="BTC/USDT"))
    return labels


# --------------------------------------------------------------------------
# R1 calibration
# --------------------------------------------------------------------------


def _partition(returns: Sequence[float], labels: Sequence[str]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for r, lab in zip(returns, labels):
        out.setdefault(lab, []).append(float(r))
    return out


def _conditions(parts: dict[str, list[float]], min_samples: int) -> dict[str, Any]:
    stats = {}
    for label, vals in sorted(parts.items()):
        s = _edge_stats(list(vals), COST_BPS, 1, 0.0) if vals else {}
        stats[label] = {
            "n": len(vals),
            "eligible": len(vals) >= min_samples,
            "edge_bps": s.get("edge_bps"),
            "ci": s.get("confidence_interval"),
        }
    eligible = {k: v for k, v in stats.items() if v["eligible"]}
    edges = [v["edge_bps"] for v in eligible.values() if v["edge_bps"] is not None]
    lows = [
        v["ci"]["low"] for v in eligible.values() if isinstance(v["ci"], dict)
    ]
    n_pos = sum(1 for e in edges if e > 0)
    return {
        "partitions": stats,
        "eligible_count": len(eligible),
        "under_populated_count": len(stats) - len(eligible),
        "cond_A_all_edge_positive": bool(edges) and n_pos == len(edges),
        "cond_B_all_ci_low_positive": bool(lows) and all(l > 0 for l in lows),
        "cond_C_sign_consistency": bool(edges) and n_pos == len(edges),
        "positive_edges": n_pos,
        "eligible_edges": len(edges),
    }


def _r1_for_direction(returns: Sequence[float], labels: Sequence[str]) -> dict[str, Any]:
    parts = _partition(returns, labels)
    grid = (5, 10, 15, 20, 25, 30, 40, 50)
    res = {}
    for ms in grid:
        c = _conditions(parts, ms)
        res[str(ms)] = {
            "eligible_count": c["eligible_count"],
            "under_populated_count": c["under_populated_count"],
            "A_all_edge_positive": c["cond_A_all_edge_positive"],
            "B_all_ci_low_positive": c["cond_B_all_ci_low_positive"],
            "C_sign_consistency": c["cond_C_sign_consistency"],
            "positive_edges": c["positive_edges"],
            "eligible_edges": c["eligible_edges"],
        }
    res["partition_sizes"] = {k: len(v) for k, v in sorted(parts.items())}
    res["n_of_m"] = {}
    for ms in (5, 10, 15):
        c = _conditions(parts, ms)
        elig = c["eligible_count"]
        pos = c["positive_edges"]
        for n, m in ((1, 2), (2, 3), (3, 4), (4, 5)):
            applicable = elig >= m
            res["n_of_m"][f"{n}-of-{m}@ms{ms}"] = {
                "eligible_partitions": elig,
                "rule_applicable": applicable,
                "would_pass": bool(applicable and pos >= n),
                "positive": pos,
            }
    return res


def _r1_null(returns: Sequence[float], labels: Sequence[str], reps: int = 1000,
             seed: int = 20261001) -> dict[str, Any]:
    """Partition-permutation and sign-permutation nulls (calibration only)."""
    rng = random.Random(seed)
    parts = _partition(returns, labels)
    sizes = {k: len(v) for k, v in parts.items()}
    out: dict[str, Any] = {}
    for ms in (5, 10, 15, 20):
        fa = fb = sa = sb = 0
        for _ in range(reps):
            shuffled = list(returns)
            rng.shuffle(shuffled)
            rebuilt: dict[str, list[float]] = {}
            i = 0
            for k, n in sizes.items():
                rebuilt[k] = shuffled[i : i + n]
                i += n
            c = _conditions(rebuilt, ms)
            fa += int(c["cond_A_all_edge_positive"])
            fb += int(c["cond_B_all_ci_low_positive"])
            flipped = [r if rng.random() < 0.5 else -r for r in returns]
            c2 = _conditions(_partition(flipped, labels), ms)
            sa += int(c2["cond_A_all_edge_positive"])
            sb += int(c2["cond_B_all_ci_low_positive"])
        out[str(ms)] = {
            "partition_permutation_FPR_A": fa / reps,
            "partition_permutation_FPR_B": fb / reps,
            "sign_permutation_FPR_A": sa / reps,
            "sign_permutation_FPR_B": sb / reps,
        }
    return out


# --------------------------------------------------------------------------
# R2 calibration on existing local 1h data
# --------------------------------------------------------------------------


def _load_closes(path: Path) -> list[float]:
    import csv

    closes: list[float] = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                closes.append(float(row["close"]))
            except (KeyError, TypeError, ValueError):
                continue
    return closes


def _ma(vals: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(vals)
    run = 0.0
    for i, v in enumerate(vals):
        run += v
        if i >= n:
            run -= vals[i - n]
        if i >= n - 1:
            out[i] = run / n
    return out


def _events(closes: Sequence[float]) -> dict[int, list[float]]:
    """H03-style EVENT rule (calibration approximation): MA fast/slow crossover,
    entry = next bar close, exit = entry + HORIZON, signal-bar return excluded."""
    fast, slow = _ma(closes, FAST), _ma(closes, SLOW)
    cfg: dict[str, Any] = {}
    for direction, tag in ((1, "long"), (-1, "short")):
        rets: list[float] = []
        for i in range(1, len(closes)):
            if fast[i] is None or slow[i] is None or fast[i - 1] is None or slow[i - 1] is None:
                continue
            cross_up = fast[i - 1] <= slow[i - 1] and fast[i] > slow[i]
            cross_dn = fast[i - 1] >= slow[i - 1] and fast[i] < slow[i]
            if direction == 1 and not cross_up:
                continue
            if direction == -1 and not cross_dn:
                continue
            entry, exit_ = i + 1, i + 1 + HORIZON
            if exit_ >= len(closes):
                continue
            if closes[entry] <= 0:
                continue
            rets.append(direction * (closes[exit_] / closes[entry] - 1.0) * 10000.0 - COST_BPS)
        cfg[tag] = rets
    return cfg


def _window_edges(closes: Sequence[float]) -> list[dict[str, Any]]:
    windows = []
    n_win = len(closes) // WINDOW
    for w in range(n_win):
        seg = closes[w * WINDOW : (w + 1) * WINDOW]
        ev = _events(seg)
        rec = {"window": w}
        for tag in ("long", "short"):
            vals = ev[tag]
            s = _edge_stats(vals, COST_BPS, 1, 0.0) if len(vals) > 1 else {}
            rec[tag] = {
                "n": len(vals),
                "edge_bps": s.get("edge_bps"),
                "ci": s.get("confidence_interval"),
            }
        windows.append(rec)
    return windows


def _accept(a: dict[str, Any], b: dict[str, Any]) -> dict[str, bool]:
    if a.get("edge_bps") is None or b.get("edge_bps") is None:
        return {"applicable": False}
    ea, eb = float(a["edge_bps"]), float(b["edge_bps"])
    delta = abs(eb - ea)
    rel = delta / abs(ea) if ea else float("inf")
    ca, cb = a.get("ci"), b.get("ci")
    overlap = bool(
        isinstance(ca, dict) and isinstance(cb, dict)
        and min(ca["high"], cb["high"]) >= max(ca["low"], cb["low"])
    )
    return {
        "applicable": True,
        "same_sign": (ea > 0) == (eb > 0),
        "abs_delta_le_5": delta <= 5.0,
        "abs_delta_le_10": delta <= 10.0,
        "abs_delta_le_20": delta <= 20.0,
        "abs_delta_le_50": delta <= 50.0,
        "abs_delta_le_100": delta <= 100.0,
        "rel_le_25pct": rel <= 0.25,
        "rel_le_50pct": rel <= 0.50,
        "rel_le_100pct": rel <= 1.00,
        "ci_overlap": overlap,
        "delta_bps": delta,
    }


def _r2_calibration() -> dict[str, Any]:
    btc = _load_closes(RAW / "BTCUSDT-1h.csv")
    eth = _load_closes(RAW / "ETHUSDT-1h.csv")
    wb, we = _window_edges(btc), _window_edges(eth)
    out: dict[str, Any] = {
        "bars": {"btc": len(btc), "eth": len(eth)},
        "windows": {"btc": len(wb), "eth": len(we)},
        "window_size_bars": WINDOW,
        "per_window_event_counts_btc": [w["long"]["n"] + w["short"]["n"] for w in wb],
    }
    # temporal replication: window k (primary) vs window k+2 (held-out later window)
    temporal = []
    for k in range(len(wb) - 2):
        for tag in ("long", "short"):
            r = _accept(wb[k][tag], wb[k + 2][tag])
            if r.get("applicable"):
                temporal.append(r)
    # cross-market: same window, BTC vs ETH
    cross = []
    for k in range(min(len(wb), len(we))):
        for tag in ("long", "short"):
            r = _accept(wb[k][tag], we[k][tag])
            if r.get("applicable"):
                cross.append(r)

    def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
        if not rows:
            return {"pairs": 0}
        keys = [k for k in rows[0] if k not in ("applicable", "delta_bps")]
        return {
            "pairs": len(rows),
            "delta_bps_median": statistics.median(r["delta_bps"] for r in rows),
            "delta_bps_p90": sorted(r["delta_bps"] for r in rows)[
                max(0, int(0.9 * len(rows)) - 1)
            ],
            "acceptance_rate": {k: sum(1 for r in rows if r[k]) / len(rows) for k in keys},
        }

    out["temporal"] = summary(temporal)
    out["cross_market"] = summary(cross)
    out["min_sample_sensitivity_btc"] = {
        str(n): sum(1 for w in wb if w["long"]["n"] >= n) for n in (5, 10, 15, 20, 30, 50)
    }
    out["min_sample_sensitivity_eth"] = {
        str(n): sum(1 for w in we if w["long"]["n"] >= n) for n in (5, 10, 15, 20, 30, 50)
    }
    return out


# --------------------------------------------------------------------------


def main() -> int:
    h03 = _load_h03()
    bars = h03["bars"]
    results: dict[str, Any] = {
        "label": "CALIBRATION ONLY - NOT CANONICAL EVIDENCE - NOT QUALIFICATION INPUT",
        "h03_run": str(H03_RUN.relative_to(REPO)),
        "cost_bps": COST_BPS,
        "horizon_bars": HORIZON,
        "lookback": LOOKBACK,
        "directions": {},
    }
    for tag, d in h03["dirs"].items():
        labels = _pit_labels(bars, d["timestamps"])
        results["directions"][tag] = {
            "sample_n": d["sample_n"],
            "measured_edge_bps": d["edge_bps"],
            "claim_status": d["claim_status"],
            "regime_labels": labels,
            "r1": _r1_for_direction(d["returns_bps"], labels),
            "r1_null": _r1_null(d["returns_bps"], labels, reps=1000),
        }
    results["r2"] = _r2_calibration()
    OUT_JSON.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "wrote": str(OUT_JSON.relative_to(REPO)),
        "long_labels": results["directions"]["long"]["regime_labels"],
        "long_sizes": results["directions"]["long"]["r1"]["partition_sizes"],
        "short_sizes": results["directions"]["short"]["r1"]["partition_sizes"],
        "r2_temporal_pairs": results["r2"]["temporal"].get("pairs"),
        "r2_cross_pairs": results["r2"]["cross_market"].get("pairs"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

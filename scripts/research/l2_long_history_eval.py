"""L2 direction model: walk-forward evaluation on a long 1h history (research only).

Reproducible evidence for "does ml-direction beat simple baselines?" with enough
OOS points to say so. Nothing here trains or replaces a production artifact.

- Data: Binance spot 1h klines from data-api.binance.vision (the first OHLCV
  source in layer1_data.sources.registry), paged by startTime; only closed bars.
- Model: DirectionTrainer.train_walkforward (purge >= horizon), feature_set
  "ohlcv". "extended" is not evaluated: Binance keeps only ~30 days of open
  interest history, so its OI features cannot be rebuilt for a long window.
- No calibration: the trainer fits isotonic calibration on the same OOS points it
  then scores, so calibrated metrics would be in-sample.
- Prequential calibration (OI-11 step 2): each OOS probability is also
  re-mapped by an isotonic fit on the *earlier* OOS points only (the base rate
  until PREQ_MIN_POINTS exist), giving ``brier_prequential_calibrated`` - a
  calibration that could have been run live.
- Baselines on the same OOS points: always-up, majority class (the training
  base rate before each point decides up / not up; labels need > +0.1%, so "not
  up" is usually the majority), momentum (sign of the trailing horizon return)
  and climatology Brier (training base rate before each point).
- Statistics: Wilson 95% interval for accuracy; exact two-sided binomial test on
  the discordant pairs (McNemar) against the best accuracy baseline.

Usage:
    python scripts/research/l2_long_history_eval.py --days 365 --out data/research/l2_long_history_eval.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import httpx

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.dataset import build_training_rows
from sigforge.layer2_forecast.training.purged_cv import walkforward_oos_indices
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

KLINES_URL = "https://data-api.binance.vision/api/v3/klines"
HOUR_MS = 3_600_000


def fetch_closed_1h(symbol: str, days: int, *, now_ms: int) -> list[OHLCVBar]:
    start = now_ms - days * 24 * HOUR_MS
    bars: list[OHLCVBar] = []
    with httpx.Client(timeout=30.0) as client:
        while start < now_ms:
            resp = client.get(
                KLINES_URL,
                params={"symbol": symbol.replace("/", ""), "interval": "1h", "startTime": start, "limit": 1000},
            )
            resp.raise_for_status()
            rows = resp.json()
            if not rows:
                break
            for r in rows:
                if int(r[6]) >= now_ms:  # closeTime: bar still forming
                    continue
                bars.append(OHLCVBar(timestamp=int(r[0]), open=float(r[1]), high=float(r[2]),
                                     low=float(r[3]), close=float(r[4]), volume=float(r[5])))
            start = int(rows[-1][0]) + HOUR_MS
            time.sleep(0.2)
    dedup = {b.timestamp: b for b in bars}
    return [dedup[k] for k in sorted(dedup)]


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (centre - half, centre + half)


def exact_binomial_two_sided(k: int, n: int) -> float:
    """P-value of k successes in n fair trials (two-sided)."""
    if n == 0:
        return 1.0
    probs = [math.comb(n, i) / 2**n for i in range(n + 1)]
    observed = probs[k]
    return min(1.0, sum(p for p in probs if p <= observed + 1e-15))


PREQ_MIN_POINTS = 60


def prequential_calibrated(probs: list[float], labels: list[int], base_rates: list[float]) -> list[float]:
    """Calibrate each probability with an isotonic fit on strictly earlier (prob, label) pairs."""
    from sklearn.isotonic import IsotonicRegression

    out: list[float] = []
    for t, p in enumerate(probs):
        if t < PREQ_MIN_POINTS or len(set(labels[:t])) < 2:
            out.append(base_rates[t])
            continue
        iso = IsotonicRegression(y_min=0.01, y_max=0.99, out_of_bounds="clip")
        iso.fit(probs[:t], labels[:t])
        out.append(float(iso.predict([p])[0]))
    return out


def evaluate(symbol: str, bars: list[OHLCVBar], horizon: int, *, step: int, min_train: int) -> dict:
    config = TrainConfig(horizon=horizon, backend="lightgbm", feature_set="ohlcv",
                         calibrate=False, min_train_samples=min_train, step=step)
    with tempfile.TemporaryDirectory() as tmp:
        result = DirectionTrainer().train_walkforward(symbol, bars, config, artifact_dir=tmp)

    rows = build_training_rows(bars, horizon=horizon, min_bars=config.min_bars, feature_set="ohlcv")
    index_of = {r.bar_index: i for i, r in enumerate(rows)}
    pairs = dict((test, end) for end, test in walkforward_oos_indices(
        len(rows), min_train_samples=min_train, step=step, purge_gap=horizon))

    n = len(result.oos_predictions)
    model_hits = up_hits = maj_hits = mom_hits = 0
    brier_model = brier_clim = 0.0
    per_point = []
    seq_probs: list[float] = []
    seq_labels: list[int] = []
    seq_base: list[float] = []
    for p in result.oos_predictions:
        i = index_of[p["bar_index"]]
        y = p["label"]
        prob = p["prob_up"]
        train_labels = [r.label for r in rows[: pairs[i]]]
        base_rate = sum(train_labels) / len(train_labels)
        bar = p["bar_index"]
        trailing = bars[bar].close / bars[bar - horizon].close - 1.0
        model_ok = (prob > 0.5) == (y == 1)
        up_ok = y == 1
        mom_ok = (trailing > 0) == (y == 1)
        maj_ok = (base_rate > 0.5) == (y == 1)
        model_hits += model_ok
        up_hits += up_ok
        maj_hits += maj_ok
        mom_hits += mom_ok
        brier_model += (prob - y) ** 2
        brier_clim += (base_rate - y) ** 2
        per_point.append((model_ok, up_ok, mom_ok, maj_ok))
        seq_probs.append(float(prob))
        seq_labels.append(int(y))
        seq_base.append(float(base_rate))

    best_name, best_hits, best_idx = max(
        (("always_up", up_hits, 1), ("momentum", mom_hits, 2), ("majority", maj_hits, 3)),
        key=lambda t: t[1])
    model_only = sum(1 for pt in per_point if pt[0] and not pt[best_idx])
    best_only = sum(1 for pt in per_point if pt[best_idx] and not pt[0])
    lo, hi = wilson(model_hits, n)
    return {
        "symbol": symbol,
        "horizon": horizon,
        "oos_points": n,
        "first_oos_ms": bars[result.oos_predictions[0]["bar_index"]].timestamp if n else None,
        "last_oos_ms": bars[result.oos_predictions[-1]["bar_index"]].timestamp if n else None,
        "model_accuracy": model_hits / n if n else None,
        "model_accuracy_wilson95": [lo, hi],
        "always_up_accuracy": up_hits / n if n else None,
        "momentum_accuracy": mom_hits / n if n else None,
        "majority_accuracy": maj_hits / n if n else None,
        "brier_model_raw": brier_model / n if n else None,
        "brier_climatology": brier_clim / n if n else None,
        "brier_prequential_calibrated": (
            sum((c - y) ** 2 for c, y in zip(prequential_calibrated(seq_probs, seq_labels, seq_base), seq_labels)) / n
            if n else None),
        "best_baseline": best_name,
        "mcnemar_model_only": model_only,
        "mcnemar_baseline_only": best_only,
        "mcnemar_p_two_sided": exact_binomial_two_sided(model_only, model_only + best_only),
        "trainer_reported_accuracy": result.direction_accuracy,
        "trainer_reported_brier": result.brier_score,
    }


def main() -> int:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTC/USDT", "ETH/USDT"])
    ap.add_argument("--horizons", nargs="+", type=int, default=[6, 12, 24])
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--step", type=int, default=24)
    ap.add_argument("--min-train", type=int, default=720)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--threads", type=int, default=None, help="OpenMP threads per process (LightGBM)")
    args = ap.parse_args()
    if args.threads:
        import os

        os.environ["OMP_NUM_THREADS"] = str(args.threads)

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "params": {"days": args.days, "step": args.step, "min_train_samples": args.min_train,
                   "feature_set": "ohlcv", "backend": "lightgbm", "calibrate": False,
                   "data_source": KLINES_URL, "interval": "1h"},
        "datasets": {},
        "results": [],
    }
    for symbol in args.symbols:
        bars = fetch_closed_1h(symbol, args.days, now_ms=now_ms)
        report["datasets"][symbol] = {"bars": len(bars), "first_ms": bars[0].timestamp,
                                      "last_ms": bars[-1].timestamp}
        for horizon in args.horizons:
            res = evaluate(symbol, bars, horizon, step=args.step, min_train=args.min_train)
            report["results"].append(res)
            print(json.dumps({k: res[k] for k in ("symbol", "horizon", "oos_points", "model_accuracy",
                                                    "always_up_accuracy", "majority_accuracy",
                                                    "momentum_accuracy",
                                                    "brier_model_raw", "brier_climatology", "brier_prequential_calibrated",
                                                    "mcnemar_p_two_sided")}), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Qualify the HAR volatility model through the canonical promotion gate (OI-11 step 1).

    fit  - fit the per-symbol coefficients on all universe v2 1h bars (cutoff =
           the newest common bar), write the artifact + run manifest under
           data/models/volatility/har_rv/, and the research / backtest evidence
           (manifest; backtest_disclosure = walk-forward report) under
           data/promotion/evidence/<model_id>/<stage>/.
    oos  - read-only: score the frozen coefficients on days after the cutoff
           (EVIDENCE MISSING below MIN_PROSPECTIVE_DAYS); writes nothing.
    advance - the single prospective evaluation (application.volatility_promotion):
           waits while days are missing; the first run with enough days records
           the final verdict and, on PASS, writes the paper evidence and
           promotes through the canonical gate. Later runs are no-ops.

research / backtest were promoted with ``sf admin model-promote --evidence-dir``.
Nothing here touches sizing.

Usage:
    python scripts/research/vol_model_qualify.py fit|oos|advance [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.layer2_factor.v2_panels import OHLCV_DB, PANEL_DIR
from sigforge.layer2_forecast import volatility as har
from sigforge.layer2_forecast import volatility_qualification as q
from sigforge.layer2_forecast.training.manifest import load_run_manifests

MODEL_DIR = Path("models") / "volatility" / "har_rv"
EVIDENCE_ROOT = Path("promotion") / "evidence"


def _load(data_dir: Path) -> tuple[dict[str, list[float]], dict[str, list[str]]]:
    closes: dict[str, list[float]] = {}
    stamps: dict[str, list[str]] = {}
    db = data_dir / PANEL_DIR / OHLCV_DB
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for symbol, ts, close in conn.execute(
                "SELECT symbol, ts, close FROM ohlcv_history WHERE timeframe='1h' ORDER BY symbol, ts"):
            closes.setdefault(symbol, []).append(float(close))
            stamps.setdefault(symbol, []).append(ts)
    return closes, stamps


def _walk_forward_report(closes: dict[str, list[float]]) -> dict:
    per_symbol = {s: har.evaluate(har.walk_forward(c)) for s, c in sorted(closes.items())}
    scored = [v for v in per_symbol.values() if v.get("n")]
    med = lambda k: float(np.median([v[k] for v in scored])) if scored else None  # noqa: E731
    summary = {
        "symbols": len(scored),
        "har_beats_naive_mse": sum(1 for v in scored if v["mse_log_har"] < v["mse_log_naive"]),
        "har_beats_monthly_mse": sum(1 for v in scored if v["mse_log_har"] < v["mse_log_monthly"]),
        "dm_mse_significant_vs_naive": sum(1 for v in scored if v["dm_mse_har_vs_naive"] < -1.96),
        "dm_mse_significant_vs_monthly": sum(1 for v in scored if v["dm_mse_har_vs_monthly"] < -1.96),
        "median_mse_log": {"har": med("mse_log_har"), "naive": med("mse_log_naive"), "monthly": med("mse_log_monthly")},
        "median_qlike": {"har": med("qlike_har"), "naive": med("qlike_naive"), "monthly": med("qlike_monthly")},
        "n_per_symbol": sorted({v["n"] for v in scored}),
    }
    return {"summary": summary, "per_symbol": per_symbol}


def _current_manifest(data_dir: Path):
    manifests = load_run_manifests(data_dir / MODEL_DIR)
    if len(manifests) != 1:
        raise SystemExit(f"expected exactly one HAR manifest in {data_dir / MODEL_DIR}, found {len(manifests)}")
    return manifests[0]


def cmd_fit(data_dir: Path) -> int:
    closes, stamps = _load(data_dir)
    cutoff = min(s[-1] for s in stamps.values())
    trimmed = {s: [c for c, t in zip(closes[s], stamps[s]) if t <= cutoff] for s in closes}
    last = {s: max(t for t in stamps[s] if t <= cutoff) for s in stamps}
    artifact = q.fit_artifact(trimmed, cutoff_ts=cutoff)
    report = _walk_forward_report(trimmed)
    manifest, _ = q.write_model(data_dir / MODEL_DIR, artifact, data={
        "universe_version": "binance_spot_v2", "cutoff_ts": cutoff, "symbols": len(artifact["models"]),
        "bars_per_symbol": {s: len(c) for s, c in sorted(trimmed.items())},
        "data_fingerprint": q.data_fingerprint(trimmed, last)})
    root = data_dir / EVIDENCE_ROOT
    q.write_stage_evidence(root, manifest, "research", {})
    q.write_stage_evidence(root, manifest, "backtest", {"backtest_disclosure": q.backtest_disclosure(report)})
    print(json.dumps({"model_id": manifest.model_id, "manifest_fingerprint": manifest.manifest_fingerprint,
                      "cutoff_ts": cutoff, "symbols": len(artifact["models"]),
                      "evidence_dirs": {st: str(q.stage_dir(root, manifest.model_id, st)) for st in ("research", "backtest")},
                      "walk_forward": report["summary"]}, indent=2))
    return 0


def cmd_oos(data_dir: Path) -> int:
    manifest = _current_manifest(data_dir)
    artifact = json.loads((data_dir / MODEL_DIR / q.ARTIFACT_NAME).read_text(encoding="utf-8"))
    closes, stamps = _load(data_dir)
    result = q.prospective_oos(artifact, closes, stamps)
    print(json.dumps({"model_id": manifest.model_id,
                      **{k: v for k, v in result.items() if k != "per_symbol"}}, indent=2))
    return 0


def cmd_advance(data_dir: Path) -> int:
    from sigforge.application.volatility_promotion import advance

    closes, stamps = _load(data_dir)
    result = advance(data_dir, closes, stamps)
    with (data_dir / MODEL_DIR / "advance_runs.ndjson").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "action": result["action"],
                             "verdict": result.get("verdict"), "promotion": result.get("promotion")},
                            sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "oos"}, indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["fit", "oos", "advance"])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    commands = {"fit": cmd_fit, "oos": cmd_oos, "advance": cmd_advance}
    return commands[args.command](Path(args.data_dir))


if __name__ == "__main__":
    sys.exit(main())

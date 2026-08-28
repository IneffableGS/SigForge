"""Order-flow data capability: acquire + validate a minimal real window.

Downloads Binance official futures aggTrades daily archives for a small
validation window (default 2023-06-01..2023-06-03, 19 symbols), verifies
checksums, validates schema/monotonicity/duplicates, builds a manifest +
deterministic fingerprint, checks rebuild determinism, computes causal
order-flow features, and writes machine-readable evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.layer7_evolution.research.orderflow import (  # noqa: E402
    build_manifest,
    download_daily,
    fingerprint_of,
    orderflow_feature_series,
    read_aggtrades,
    validate_aggtrades,
)

PANEL = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]
BAR_MS = 14_400_000


def days_between(start: str, end: str) -> list[str]:
    d0 = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    d1 = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    out = []
    d = d0
    while d <= d1:
        out.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="data/orderflow/aggtrades_v1")
    parser.add_argument("--start", default="2023-06-01")
    parser.add_argument("--end", default="2023-06-03")
    args = parser.parse_args()
    root = Path(args.root)
    days = days_between(args.start, args.end)

    downloaded: list[dict] = []
    missing: list[str] = []
    corrupt: list[str] = []
    for symbol in PANEL:
        for day in days:
            try:
                zip_path = download_daily(symbol, day, root)
            except Exception as exc:  # noqa: BLE001 - record gap fail-closed
                missing.append(f"{symbol}-{day}: {type(exc).__name__}")
                continue
            try:
                df = read_aggtrades(zip_path)
                stats = validate_aggtrades(df, f"{symbol}-{day}")
            except Exception as exc:  # noqa: BLE001 - corrupt -> fail-closed
                corrupt.append(f"{symbol}-{day}: {type(exc).__name__}: {exc}")
                continue
            downloaded.append(
                {
                    "symbol": symbol,
                    "day": day,
                    "rows": stats["rows"],
                    "first_event_ms": stats["first_event_ms"],
                    "last_event_ms": stats["last_event_ms"],
                }
            )
            print(f"OK {symbol} {day} rows={stats['rows']}", flush=True)

    manifest = build_manifest(PANEL, days, root)
    fp1 = fingerprint_of(manifest)
    fp2 = fingerprint_of(build_manifest(PANEL, days, root))
    expected_files = len(PANEL) * len(days)
    coverage = {
        "expected_files": expected_files,
        "downloaded_valid": len(downloaded),
        "missing": missing,
        "corrupt": corrupt,
        "total_rows": manifest.get("total_rows", 0),
    }
    verdict = "PASS" if (len(downloaded) == expected_files and not corrupt) else "DATA_INSUFFICIENT"

    # Causal order-flow features per symbol on the merged window (proof only).
    feature_stats: dict[str, dict] = {}
    for symbol in PANEL:
        frames = []
        for day in days:
            z = root / "zips" / symbol / f"{symbol}-aggTrades-{day}.zip"
            if z.exists():
                frames.append(read_aggtrades(z))
        if not frames:
            feature_stats[symbol] = {"bars": 0}
            continue
        df = frames[0] if len(frames) == 1 else __import__("pandas").concat(frames, ignore_index=True)
        df = df.sort_values("event_time").reset_index(drop=True)
        start_ms = int(datetime.strptime(days[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
        end_ms = int((datetime.strptime(days[-1], "%Y-%m-%d") + timedelta(days=1)).replace(tzinfo=timezone.utc).timestamp() * 1000) - 1
        bars = []
        t = start_ms
        while t <= end_ms:
            bars.append(t)
            t += BAR_MS
        feats = orderflow_feature_series(df, bars, k=12)
        non_null = sum(1 for v in feats["signed_volume"] if v is not None)
        feature_stats[symbol] = {
            "bars": len(bars),
            "bars_with_trades": non_null,
            "last_cvd": feats["cvd"][-1] if feats["cvd"][-1] is not None else None,
        }

    evidence = {
        "module": "orderflow_data_capability",
        "source": "https://data.binance.vision/data/futures/um/daily/aggTrades",
        "window": {"start": args.start, "end": args.end, "days": len(days)},
        "symbols": len(PANEL),
        "coverage": coverage,
        "manifest_fingerprint": fp1,
        "rebuild_fingerprint": fp2,
        "fingerprint_deterministic": fp1 == fp2,
        "feature_capability": feature_stats,
        "verdict": verdict,
        "note": "validation window proves source->archive->raw->manifest->fingerprint->rebuild; research OOS window requires expanded acquisition",
    }
    out_dir = ROOT / "docs" / "audits" / "2026-08-28-orderflow-data-capability"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evidence.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

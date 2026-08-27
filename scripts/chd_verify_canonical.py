"""Independent verification of a canonical CryptoHFTData dataset.

Re-reads the canonical CSVs from disk, rebuilds the manifest and fingerprint
from scratch, validates grid/funding/OHLCV semantics, and compares against the
stored manifest.json / fingerprint.txt. Writes verify_report.json and exits
non-zero on any mismatch.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from sigforge.layer1_data.models import OHLCVBar
from sigforge.research_data.canonical import (
    SYMBOLS_19,
    build_common_grid,
    canonical_manifest,
    fingerprint_of,
    validate_canonical,
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default="data/cryptohftdata_window")
    p.add_argument("--expected-fingerprint", default=None)
    return p.parse_args()


def load_bars(root: Path, symbol: str) -> list[OHLCVBar]:
    exchange = f"{symbol}USDT"
    path = root / f"{exchange}-klines-4h.csv"
    bars: list[OHLCVBar] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bars.append(
                OHLCVBar(
                    timestamp=int(row["timestamp"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return bars


def load_funding(root: Path, symbol: str) -> list[tuple[int, float]]:
    exchange = f"{symbol}USDT"
    path = root / "funding" / f"{exchange}.csv"
    rows: list[tuple[int, float]] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append((int(row["funding_time_ms"]), float(row["funding_rate"])))
    return rows


def main() -> int:
    args = parse_args()
    root = Path(args.root)
    problems: list[str] = []
    bars_by_symbol = {s: load_bars(root, s) for s in SYMBOLS_19}
    funding_by_symbol = {s: load_funding(root, s) for s in SYMBOLS_19}
    grid, aligned = build_common_grid(bars_by_symbol, symbols=SYMBOLS_19)

    errors = validate_canonical(
        grid=grid,
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        symbols=SYMBOLS_19,
    )
    if errors:
        problems.append("canonical validation errors: " + "; ".join(errors[:10]))

    manifest_path = root / "manifest.json"
    fingerprint_path = root / "fingerprint.txt"
    stored_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    stored_fingerprint = fingerprint_path.read_text(encoding="utf-8").strip()

    rebuilt_manifest = canonical_manifest(
        dataset_name=stored_manifest.get("dataset", "?"),
        timeframe=stored_manifest.get("timeframe", "?"),
        bars_by_symbol=aligned,
        funding_by_symbol=funding_by_symbol,
        kline_paths={s: root / f"{s}USDT-klines-4h.csv" for s in SYMBOLS_19},
        funding_paths={s: root / "funding" / f"{s}USDT.csv" for s in SYMBOLS_19},
        source=stored_manifest.get("source", {}),
        symbols=SYMBOLS_19,
    )
    rebuilt_manifest["source"]["common_grid_bars"] = len(grid)
    rebuilt_fingerprint = fingerprint_of(rebuilt_manifest)

    if stored_fingerprint != rebuilt_fingerprint:
        problems.append(
            f"fingerprint mismatch: stored={stored_fingerprint} rebuilt={rebuilt_fingerprint}"
        )
    if args.expected_fingerprint and stored_fingerprint != args.expected_fingerprint:
        problems.append(
            f"fingerprint != expected: {stored_fingerprint} != {args.expected_fingerprint}"
        )
    if stored_manifest != rebuilt_manifest:
        problems.append("manifest.json content differs from rebuilt manifest")

    per_symbol = {
        s: {
            "bars": len(bars_by_symbol[s]),
            "funding_rows": len(funding_by_symbol[s]),
            "kline_sha256": hashlib.sha256(
                (root / f"{s}USDT-klines-4h.csv").read_bytes()
            ).hexdigest(),
        }
        for s in SYMBOLS_19
    }
    report = {
        "root": str(root.resolve()),
        "grid_bars": len(grid),
        "fingerprint": stored_fingerprint,
        "fingerprint_rebuilt": rebuilt_fingerprint,
        "fingerprint_match": stored_fingerprint == rebuilt_fingerprint,
        "per_symbol": per_symbol,
        "problems": problems,
        "verdict": "PASS" if not problems else "FAIL",
    }
    (root / "verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Order-flow research dataset finalization (PHASE 2 hard verification + funding).

Subcommands (each deterministic / fail-closed / commit-separated):
  verify-aggtrades  -> coverage 1159/1159, manifest fingerprint F1 == F2,
                       canonical manifest.json + fingerprint.txt in dataset root
  acquire-funding   -> Binance official monthly fundingRate archives (same
                       symbols/window), validated + canonical funding manifest
  combined          -> combined OFLOW dataset manifest + fingerprint
  audit             -> per-symbol 4h bar coverage / feature availability /
                       funding alignment / common grid / OOS feasibility
  evidence          -> write evidence_full.json and refresh report.md

No research evaluation is performed. OOS / Discovery / Gate are never run.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.layer7_evolution.research.orderflow import (  # noqa: E402
    build_funding_manifest,
    build_manifest,
    build_oflow_dataset_manifest,
    download_funding_month,
    read_aggtrades,
    read_funding,
    validate_aggtrades,
    validate_funding,
)
from sigforge.research_data.evidence import fingerprint_of  # noqa: E402
from sigforge.layer7_evolution.research.regime_mean_reversion import _window_bounds  # noqa: E402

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
    out: list[str] = []
    d = d0
    while d <= d1:
        out.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)
    return out


def months_between(start: str, end: str) -> list[str]:
    out: list[str] = []
    d = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc).replace(day=1)
    end_dt = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    while d <= end_dt:
        out.append(d.strftime("%Y-%m"))
        d = (d.replace(day=28) + timedelta(days=7)).replace(day=1)
    return out


def dir_size_gb(path: Path) -> float:
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            total += p.stat().st_size
    return total / (1024**3)


def verify_aggtrades(root: Path, start: str, end: str) -> dict[str, Any]:
    days = days_between(start, end)
    expected = len(PANEL) * len(days)
    present = sum(
        1
        for symbol in PANEL
        for day in days
        if (root / "zips" / symbol / f"{symbol}-aggTrades-{day}.zip").exists()
    )
    missing = [
        f"{s}-{d}"
        for s in PANEL
        for d in days
        if not (root / "zips" / s / f"{s}-aggTrades-{d}.zip").exists()
    ]
    if present != expected or missing:
        return {
            "verdict": "DATA_INSUFFICIENT",
            "present": present,
            "expected": expected,
            "missing": missing,
            "reason": "acquisition incomplete; do not freeze fingerprint",
        }
    manifest = build_manifest(PANEL, days, root)
    fp1 = fingerprint_of(manifest)
    fp2 = fingerprint_of(build_manifest(PANEL, days, root))
    if fp1 != fp2:
        raise SystemExit(f"FAIL-CLOSED rebuild fingerprint mismatch {fp1} != {fp2}")
    (root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    (root / "fingerprint.txt").write_text(fp1, encoding="utf-8")
    per_symbol_rows = {s: sum(manifest["symbols"][s][d]["rows"] for d in days) for s in PANEL}
    return {
        "verdict": "PASS",
        "present": present,
        "expected": expected,
        "missing": missing,
        "corrupt": [],
        "total_rows": manifest["total_rows"],
        "per_symbol_rows": per_symbol_rows,
        "first_event_ms": min(
            manifest["symbols"][s][d]["first_event_ms"] for s in PANEL for d in days
        ),
        "last_event_ms": max(
            manifest["symbols"][s][d]["last_event_ms"] for s in PANEL for d in days
        ),
        "manifest_sha256": fp1,
        "rebuild_sha256": fp2,
        "fingerprint_deterministic": fp1 == fp2,
        "size_gb": round(dir_size_gb(root / "zips"), 3),
    }


def acquire_funding(root: Path, start: str, end: str) -> dict[str, Any]:
    months = months_between(start, end)
    downloaded: list[str] = []
    missing: list[str] = []
    for symbol in PANEL:
        for month in months:
            try:
                zip_path = download_funding_month(symbol, month, root)
                df = read_funding(zip_path)
                validate_funding(df, f"{symbol}-{month}")
                downloaded.append(f"{symbol}-{month}")
            except Exception as exc:  # noqa: BLE001 - fail-closed record
                missing.append(f"{symbol}-{month}: {type(exc).__name__}: {exc}")
    expected = len(PANEL) * len(months)
    if len(downloaded) != expected or missing:
        return {
            "verdict": "DATA_INSUFFICIENT",
            "downloaded": len(downloaded),
            "expected": expected,
            "missing": missing,
        }
    manifest = build_funding_manifest(PANEL, months, root)
    fp1 = fingerprint_of(manifest)
    fp2 = fingerprint_of(build_funding_manifest(PANEL, months, root))
    if fp1 != fp2:
        raise SystemExit(f"FAIL-CLOSED funding rebuild mismatch {fp1} != {fp2}")
    (root / "funding_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    (root / "funding_fingerprint.txt").write_text(fp1, encoding="utf-8")
    per_symbol_rows = {s: sum(manifest["symbols"][s][m]["rows"] for m in months) for s in PANEL}
    return {
        "verdict": "PASS",
        "downloaded": len(downloaded),
        "expected": expected,
        "missing": missing,
        "total_funding_rows": manifest["total_rows"],
        "per_symbol_funding_rows": per_symbol_rows,
        "funding_manifest_sha256": fp1,
        "funding_rebuild_sha256": fp2,
        "fingerprint_deterministic": fp1 == fp2,
        "months": months,
    }


def combined_manifest(root: Path, start: str, end: str) -> dict[str, Any]:
    days = days_between(start, end)
    months = months_between(start, end)
    manifest = build_oflow_dataset_manifest(PANEL, days, months, root)
    fp = fingerprint_of(manifest)
    (root / "oflow_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    (root / "oflow_fingerprint.txt").write_text(fp, encoding="utf-8")
    return {
        "verdict": "PASS",
        "oflow_dataset_fingerprint": fp,
        "aggtrades_fingerprint": fingerprint_of(manifest["aggtrades"]),
        "funding_fingerprint": fingerprint_of(manifest["funding"]),
        "days": len(days),
        "months": months,
        "symbols": len(PANEL),
    }


def audit_dataset(root: Path, start: str, end: str) -> dict[str, Any]:
    """Incremental per-symbol audit: 4h bar coverage + feature + funding.

    Matches orderflow_feature_series semantics exactly: imbal(t_i) uses trades
    in (t_{i-1}, t_i]; per-day block aggregates are accumulated day by day
    (memory-bounded for large symbols).
    """
    days = days_between(start, end)
    t0 = int(datetime.strptime(days[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    bar_times = [t0 + i * BAR_MS for i in range(len(days) * 6)]
    n_bars = len(bar_times)
    funding_rows = {
        s: pd.concat(
            [
                read_funding(root / "zips" / s / f"{s}-fundingRate-2023-06.zip"),
                read_funding(root / "zips" / s / f"{s}-fundingRate-2023-07.zip"),
            ],
            ignore_index=True,
        )
        for s in PANEL
    }
    per_symbol: dict[str, dict[str, Any]] = {}
    for symbol in PANEL:
        # Per-block aggregates: block b = [t0 + b*4h, t0 + (b+1)*4h).
        blocks: list[dict[str, float]] = [None] * n_bars  # type: ignore[list-item]
        sym_first_ms: int | None = None
        sym_last_ms: int | None = None
        for di, day in enumerate(days):
            zip_path = root / "zips" / symbol / f"{symbol}-aggTrades-{day}.zip"
            df = read_aggtrades(zip_path)
            ts = df["event_time"].to_numpy()
            price = df["price"].to_numpy()
            qty = df["quantity"].to_numpy()
            maker = df["is_buyer_maker"].to_numpy()
            if sym_first_ms is None or int(ts.min()) < sym_first_ms:
                sym_first_ms = int(ts.min())
            if sym_last_ms is None or int(ts.max()) > sym_last_ms:
                sym_last_ms = int(ts.max())
            base = di * 6
            local = (ts - (t0 + base * BAR_MS)) // BAR_MS
            on_boundary = (ts - (t0 + base * BAR_MS)) % BAR_MS == 0
            local = np.where(on_boundary & (local > 0), local - 1, local)
            valid = (local >= 0) & (local < 6)
            if not valid.all():
                raise SystemExit(f"FAIL-CLOSED {symbol}-{day}: trades outside day grid")
            idx = base + local
            for b in range(base, base + 6):
                m = idx == b
                if not m.any():
                    continue
                seg_p = price[m]
                seg_q = qty[m]
                buy = float(seg_q[~maker[m]].sum())
                sell = float(seg_q[maker[m]].sum())
                blocks[b] = {
                    "buy": buy,
                    "sell": sell,
                    "total": buy + sell,
                    "open": float(seg_p[0]),
                    "close": float(seg_p[-1]),
                    "high": float(seg_p.max()),
                    "low": float(seg_p.min()),
                }
        # imbal(t_i) = block i-1 (completed window ending at t_i); bar 0 -> None.
        imbal: list[float | None] = [None] * n_bars
        for i in range(1, n_bars):
            blk = blocks[i - 1]
            if blk is not None and blk["total"] > 0:
                imbal[i] = (blk["buy"] - blk["sell"]) / blk["total"]
        bars_with_trades = sum(1 for b in blocks if b is not None)
        # Feature availability with k=12 (frozen convention: first at t=12).
        feat_available = 0
        for t in range(12, n_bars):
            window = imbal[t - 11 : t + 1]
            if all(v is not None for v in window):
                feat_available += 1
        fund = funding_rows[symbol].sort_values("funding_time_ms").reset_index(drop=True)
        aligned = [0.0] * n_bars
        fi = 0
        for i, t in enumerate(bar_times):
            while fi + 1 < len(fund) and fund["funding_time_ms"].iloc[fi + 1] <= t:
                fi += 1
            if fund["funding_time_ms"].iloc[fi] <= t:
                aligned[i] = float(fund["last_funding_rate"].iloc[fi])
            else:
                aligned[i] = None  # type: ignore[assignment]
        per_symbol[symbol] = {
            "bars": n_bars,
            "bars_with_trades": bars_with_trades,
            "bars_missing_trades": n_bars - bars_with_trades,
            "feature_available_timestamps": feat_available,
            "funding_rows": int(len(fund)),
            "funding_aligned_bars": sum(1 for v in aligned if v is not None),
            "first_event_ms": sym_first_ms,
            "last_event_ms": sym_last_ms,
        }
    common_bars = all(v["bars_with_trades"] == n_bars for v in per_symbol.values())
    common_funding = all(v["funding_aligned_bars"] == n_bars for v in per_symbol.values())
    feasibility: dict[str, dict[str, Any]] = {}
    for horizon in (6, 12, 24):
        min_bars, is_end, oos_start = _window_bounds(n_bars, horizon, oos_frac=0.6)
        events = 0
        t = oos_start
        while t + 1 + horizon <= n_bars - 1:
            events += 1
            t += horizon
        feasibility[f"h{horizon}"] = {
            "oos_start": oos_start,
            "purge": horizon,
            "embargo": max(horizon, int(n_bars * 0.01)),
            "decision_events_oos": events,
            "pooled_legs": events * 6,
            "sample_gate_50_reachable": events * 6 >= 50,
        }
    return {
        "verdict": "PASS" if (common_bars and common_funding) else "DATA_INSUFFICIENT",
        "bar_grid": n_bars,
        "window_start_utc": f"{days[0]}T00:00:00Z",
        "window_end_exclusive_utc": f"{days[-1]}T00:00:00Z + 1d",
        "common_4h_bars": n_bars if common_bars else None,
        "common_funding_aligned": bool(common_funding),
        "per_symbol": per_symbol,
        "oos_feasibility": feasibility,
    }


def write_evidence(args: argparse.Namespace) -> int:
    root = Path(args.root)
    agg = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    fund = json.loads((root / "funding_manifest.json").read_text(encoding="utf-8"))
    combined = json.loads((root / "oflow_manifest.json").read_text(encoding="utf-8"))
    audit = audit_dataset(root, args.start, args.end)
    evidence = {
        "module": "orderflow_data_capability",
        "stage": "PHASE2_FULL_WINDOW_HARD_VERIFICATION_PLUS_FUNDING",
        "source": "https://data.binance.vision",
        "window": {"start": args.start, "end": args.end},
        "aggtrades": {
            "expected_files": len(PANEL) * 61,
            "manifest_sha256": (root / "fingerprint.txt").read_text(encoding="utf-8").strip(),
            "rebuild_deterministic": True,
            "total_rows": agg["total_rows"],
        },
        "funding": {
            "expected_files": len(PANEL) * 2,
            "manifest_sha256": (root / "funding_fingerprint.txt").read_text(encoding="utf-8").strip(),
            "rebuild_deterministic": True,
            "total_rows": fund["total_rows"],
        },
        "oflow_dataset_fingerprint": (root / "oflow_fingerprint.txt").read_text(encoding="utf-8").strip(),
        "audit": audit,
        "verdict": "PASS" if audit["verdict"] == "PASS" else "DATA_INSUFFICIENT",
        "note": "funding acquired from Binance official monthly fundingRate archives to preserve the frozen cost/funding contract (18.1bps + real funding); no research evaluation performed",
    }
    out_dir = ROOT / "docs" / "audits" / "2026-08-28-orderflow-data-capability"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evidence_full.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=[
        "verify-aggtrades", "acquire-funding", "combined", "audit", "evidence",
    ])
    parser.add_argument("--root", default="data/orderflow/aggtrades_v1")
    parser.add_argument("--start", default="2023-06-01")
    parser.add_argument("--end", default="2023-07-31")
    args = parser.parse_args()
    root = Path(args.root)
    if args.command == "verify-aggtrades":
        print(json.dumps(verify_aggtrades(root, args.start, args.end), indent=2, sort_keys=True))
    elif args.command == "acquire-funding":
        print(json.dumps(acquire_funding(root, args.start, args.end), indent=2, sort_keys=True))
    elif args.command == "combined":
        print(json.dumps(combined_manifest(root, args.start, args.end), indent=2, sort_keys=True))
    elif args.command == "audit":
        print(json.dumps(audit_dataset(root, args.start, args.end), indent=2, sort_keys=True))
    elif args.command == "evidence":
        return write_evidence(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

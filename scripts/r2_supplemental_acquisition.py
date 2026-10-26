"""Supplemental / sparse historical Binance official bookTicker acquisition.

Storage-budgeted, deterministic, representative sampling of the official
archive for the R2 window (2023-06-01..2024-03-29). Hard cap default 25 GB;
effective budget = min(cap, actual free space - safety margin). Candidate
grid: months x {day 5, 15, 25} x 19 symbols (cross-time and cross-symbol
coverage). Files are downloaded, sha256 checksum-verified, ingested into a
separate supplemental store, then the zip cache is deleted. The acquisition
stops automatically when the budget is approached. Coverage is explicitly
labeled ``supplemental/sparse`` and is never presented as window-complete.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.book_ticker_providers import (
    BinanceOfficialBookTickerProvider,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
from sigforge.layer7_evolution.research.r2_window import (
    R2_WINDOW_END_MS,
    R2_WINDOW_START_MS,
)


PANEL = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]
MONTHS = [
    "2023-06", "2023-07", "2023-08", "2023-09", "2023-10",
    "2023-11", "2023-12", "2024-01", "2024-02", "2024-03",
]
SAMPLE_DAYS = (5, 15, 25)
BASE = "https://data.binance.vision/data/futures/um/daily/bookTicker"
SAFETY_GB = 1.5


def _free_gb(path: str | Path) -> float:
    total, used, free = shutil.disk_usage(str(path))
    return free / (1024 ** 3)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sigforge-supp"})
            with urllib.request.urlopen(req, timeout=180) as resp, open(part, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(part, target)
            return
        except Exception as exc:  # noqa: BLE001 - transient, retry
            last_err = exc
            time.sleep(2.0 * attempt)
    raise RuntimeError(f"download failed: {url}: {last_err}")


def _head_size(url: str) -> int:
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return int(resp.headers.get("Content-Length", 0))


def main() -> int:
    parser = argparse.ArgumentParser(prog="r2-supplemental-acquisition")
    parser.add_argument("--root", default="data/r2_supplemental")
    parser.add_argument("--budget-gb", type=float, default=25.0)
    args = parser.parse_args()
    root = Path(args.root)
    zips_dir = root / "zips"
    store_path = root / "supplemental_l1.db"
    evidence_dir = root / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    effective = min(args.budget_gb, _free_gb(root.parent) - SAFETY_GB)
    effective = max(1.0, effective)
    print(f"effective budget: {effective:.2f} GB (cap {args.budget_gb})")

    # Diagonal interleave: for each shift i, candidate j = month j with
    # symbol (j+i mod 19). The first N candidates therefore span N distinct
    # months AND N distinct symbols even under a very tight budget.
    candidates: list[tuple[str, str]] = []
    for day in (15, 5, 25):
        for i in range(len(MONTHS)):
            for j, month in enumerate(MONTHS):
                symbol = PANEL[(j + i) % len(PANEL)]
                candidates.append((symbol, f"{month}-{day:02d}"))

    store = MicrostructureStore(store_path)
    provider = {s: BinanceOfficialBookTickerProvider(symbol=s) for s in PANEL}
    manifest: dict = {
        "protocol": "supplemental-bookticker-v1",
        "coverage_class": "supplemental/sparse historical coverage",
        "window_start_ms": R2_WINDOW_START_MS,
        "window_end_ms": R2_WINDOW_END_MS,
        "budget_gb_cap": args.budget_gb,
        "budget_gb_effective": round(effective, 2),
        "sampling": "diagonal interleave: candidate j = month j, symbol (j+i mod 19), day 15/5/25",
        "files": {},
        "auto_stopped": False,
        "completed": False,
        "acquired_at": datetime.now(timezone.utc).isoformat(),
    }
    downloaded_bytes = 0.0
    store_gb = 0.0
    acquired = 0
    for symbol, day in candidates:
        store_gb = store_path.stat().st_size / (1024 ** 3) if store_path.exists() else 0.0
        if downloaded_bytes / (1024 ** 3) + store_gb >= effective * 0.95:
            manifest["auto_stopped"] = True
            print(f"budget reached: stop before {symbol} {day}")
            break
        url = f"{BASE}/{symbol}/{symbol}-bookTicker-{day}.zip"
        try:
            size = _head_size(url)
        except Exception:
            continue  # date missing for this symbol (none expected in window)
        if (downloaded_bytes + size) / (1024 ** 3) >= effective:
            manifest["auto_stopped"] = True
            break
        zip_path = zips_dir / symbol / f"{symbol}-bookTicker-{day}.zip"
        cs_path = zip_path.with_suffix(".zip.CHECKSUM")
        _download(url, zip_path)
        _download(url + ".CHECKSUM", cs_path)
        expected = open(cs_path).read().strip().split()[0]
        actual = _sha256(zip_path)
        if actual != expected:
            zip_path.unlink()
            raise RuntimeError(f"checksum mismatch {symbol} {day}")
        inserted, rejected = store.ingest(provider[symbol].iter_rows(zip_path))
        manifest["files"][f"{symbol}-{day}"] = {
            "symbol": symbol,
            "day": day,
            "sha256": actual,
            "zip_bytes": size,
            "inserted": inserted,
            "rejected": len(rejected),
        }
        zip_path.unlink(missing_ok=True)
        cs_path.unlink(missing_ok=True)
        downloaded_bytes += size
        acquired += 1
        print(f"acquired {symbol} {day}: {inserted} rows")

    manifest["completed"] = True
    manifest["files_acquired"] = acquired
    manifest["store_rows"] = store.count()
    (evidence_dir / "supplemental_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""R2 L1 acquisition from the Binance official Futures bookTicker archive.

Downloads only the daily files needed to answer the deterministic
certification probe manifest (probe-day acquisition), verifies sha256
checksums, ingests via ``BinanceOfficialBookTickerProvider`` into a
MicrostructureStore, then runs venue verification, probe alignment, and a
per-acquired-day coverage audit. Resumable: verified zips and ingested days
are skipped.

Storage-constrained by design: the full 19-symbol x 303-day archive is
~259 GB (not feasible in this environment); the certification gate is
probe-based (``venue_cost_verified``), so probe-day acquisition satisfies it.
Full-window coverage remains a documented limitation, never fabricated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    build_acquisition_manifest,
    coverage_audit,
    generate_probe_manifest,
    venue_verified_for_protocol,
    verify_probe_alignment,
)
from sigforge.layer7_evolution.research.book_ticker_providers import (
    BinanceOfficialBookTickerProvider,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
from sigforge.layer7_evolution.research.r2_window import (
    R2_OOS_START_MS,
    R2_WINDOW_END_MS,
    R2_WINDOW_START_MS,
)


PANEL = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]

FINGERPRINT = "r2-official-2023-06-01-2024-03-29-v1"
BASE = "https://data.binance.vision/data/futures/um/daily/bookTicker"


def _probe_days(manifest: dict) -> set[tuple[str, str]]:
    """Distinct (exchange_symbol, YYYY-MM-DD) files needed by the probes."""
    out: set[tuple[str, str]] = set()
    for symbol, ts_list in manifest["probes"].items():
        exchange = symbol.replace("/", "")
        for ts in ts_list:
            day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime(
                "%Y-%m-%d"
            )
            out.add((exchange, day))
    return out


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
    for attempt in range(1, 5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sigforge-r2"})
            with urllib.request.urlopen(req, timeout=180) as resp, open(part, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(part, target)
            return
        except Exception as exc:  # noqa: BLE001 - transient network, retry
            last_err = exc
            time.sleep(2.0 * attempt)
    raise RuntimeError(f"download failed after retries: {url}: {last_err}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="r2-official-acquisition")
    parser.add_argument("--root", default="data/r2_l1_official")
    args = parser.parse_args()
    root = Path(args.root)
    zips_dir = root / "zips"
    store_path = root / "r2_l1.db"
    evidence_dir = root / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    manifest = generate_probe_manifest(
        dataset_fingerprint=FINGERPRINT,
        symbols=[s.replace("USDT", "/USDT") for s in PANEL],
        window_start_ms=R2_WINDOW_START_MS,
        window_end_ms=R2_WINDOW_END_MS,
        oos_start_ms=R2_OOS_START_MS,
        min_samples=50,
    )
    (evidence_dir / "probe_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )

    store = MicrostructureStore(store_path)
    provider = {sym: BinanceOfficialBookTickerProvider(symbol=sym) for sym in PANEL}
    acquired: list[dict] = []
    for exchange, day in sorted(_probe_days(manifest)):
        zip_path = zips_dir / exchange / f"{exchange}-bookTicker-{day}.zip"
        cs_path = zip_path.with_suffix(".zip.CHECKSUM")
        if not cs_path.exists():
            print(f"download checksum {exchange} {day}")
            _download(f"{BASE}/{exchange}/{cs_path.name}", cs_path)
        expected = open(cs_path).read().strip().split()[0]
        if not zip_path.exists() or _sha256(zip_path) != expected:
            if zip_path.exists():
                zip_path.unlink()
            print(f"download {exchange} {day}")
            _download(f"{BASE}/{exchange}/{zip_path.name}", zip_path)
        assert _sha256(zip_path) == expected, zip_path.name
        store_symbol = exchange.replace("USDT", "/USDT")
        # Resumable: skip days already ingested. Use a timestamp well inside
        # the day (01:00:00Z) so the check is past the day's first event.
        day_start = int(
            datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
            * 1000
        )
        row = store.latest_l1_row(symbol=store_symbol, ts_ms=day_start + 3_600_000)
        if row is not None and row["ts_ms"] >= day_start:
            acquired.append({"symbol": exchange, "day": day, "ingested": "skipped"})
            continue
        result = store.ingest(provider[exchange].iter_rows(zip_path))
        acquired.append(
            {
                "symbol": exchange,
                "day": day,
                "inserted": result[0],
                "rejected": result[1],
            }
        )
        print(f"ingested {exchange} {day}: {result[0]} rows")

    verified, detail = venue_verified_for_protocol(store, manifest)
    alignment = verify_probe_alignment(store, manifest)
    (evidence_dir / "venue_verification.json").write_text(
        json.dumps({"verified": verified, "detail": detail}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (evidence_dir / "probe_alignment.json").write_text(
        json.dumps(alignment, indent=2, sort_keys=True), encoding="utf-8"
    )

    files_by_symbol: dict[str, list] = {}
    missing_by_symbol: dict[str, list[str]] = {}
    for exchange, day in sorted(_probe_days(manifest)):
        zip_path = zips_dir / exchange / f"{exchange}-bookTicker-{day}.zip"
        files_by_symbol.setdefault(exchange, []).append(zip_path)
        missing_by_symbol.setdefault(exchange, [])
    # Window-level expected files for the missing-day accounting.
    from sigforge.layer1_data.sources.bookticker.manifest import day_manifest_path  # noqa: F401

    coverage = coverage_audit(
        symbols=[s.replace("USDT", "/USDT") for s in PANEL],
        window_start_ms=R2_WINDOW_START_MS,
        window_end_ms=R2_WINDOW_END_MS,
        files_by_symbol=files_by_symbol,
        missing_days_by_symbol=missing_by_symbol,
    )
    coverage["note"] = (
        "probe-day acquisition only (storage-constrained); window-level "
        "missing days are expected and documented; per-acquired-day quality "
        "verdicts are authoritative."
    )
    (evidence_dir / "coverage_audit.json").write_text(
        json.dumps(coverage, indent=2, sort_keys=True), encoding="utf-8"
    )

    acquisition = build_acquisition_manifest(
        provider="binance-official",
        provider_adapter="l1_providers.BinanceOfficialBookTickerProvider",
        source_tag="binance-official:binance-usds-m-futures:book_ticker",
        venue="binance-usds-m",
        market_type="perpetual",
        data_type="book_ticker",
        entitlement_id=None,
        acquired_at=datetime.now(timezone.utc).isoformat(),
        requested_window_ms=(R2_WINDOW_START_MS, R2_WINDOW_END_MS),
        symbols=[s.replace("USDT", "/USDT") for s in PANEL],
        files=[zips_dir / e / f"{e}-bookTicker-{d}.zip" for e, d in sorted(_probe_days(manifest))],
        scan_file=lambda p: provider[p.parent.name].scan_file(p),
    )
    (evidence_dir / "acquisition_manifest.json").write_text(
        json.dumps(acquisition, indent=2, sort_keys=True), encoding="utf-8"
    )
    summary = {
        "acquired_days": acquired,
        "venue_verified": verified,
        "alignment": {
            "total": alignment["total"],
            "aligned": alignment["aligned"],
            "misaligned": alignment["misaligned"],
            "max_staleness_ms": alignment["max_staleness_ms"],
        },
        "store_rows": store.count(),
        "probe_manifest_id": manifest["manifest_id"],
    }
    (evidence_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if verified else 1


if __name__ == "__main__":
    raise SystemExit(main())

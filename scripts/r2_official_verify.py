"""R2 venue verification + probe alignment + manifest for the completed store."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    build_acquisition_manifest,
    coverage_audit,
    venue_verified_for_protocol,
    verify_probe_alignment,
)
from sigforge.layer7_evolution.research.book_ticker_providers import (
    BinanceOfficialBookTickerProvider,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore


PANEL = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]


def main() -> int:
    parser = argparse.ArgumentParser(prog="r2-official-verify")
    parser.add_argument("--root", default="data/r2_l1_official")
    parser.add_argument("--store", default=None)
    args = parser.parse_args()
    root = Path(args.root)
    store = MicrostructureStore(args.store or (root / "r2_l1.db"))
    evidence_dir = root / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(
        (evidence_dir / "probe_manifest.json").read_text(encoding="utf-8")
    )

    verified, detail = venue_verified_for_protocol(store, manifest)
    alignment = verify_probe_alignment(store, manifest)
    (evidence_dir / "venue_verification.json").write_text(
        json.dumps({"verified": verified, "detail": detail}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (evidence_dir / "probe_alignment.json").write_text(
        json.dumps(alignment, indent=2, sort_keys=True), encoding="utf-8"
    )

    provider = {s: BinanceOfficialBookTickerProvider(symbol=s) for s in PANEL}
    files_by_symbol: dict[str, list] = {}
    for exchange, day in _probe_days(manifest):
        zip_path = root / "zips" / exchange / f"{exchange}-bookTicker-{day}.zip"
        files_by_symbol.setdefault(exchange, []).append(zip_path)
    coverage = coverage_audit(
        symbols=[s.replace("USDT", "/USDT") for s in PANEL],
        window_start_ms=manifest["window_start_ms"],
        window_end_ms=manifest["window_end_ms"],
        files_by_symbol=files_by_symbol,
        missing_days_by_symbol={e: [] for e in PANEL},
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
        requested_window_ms=(manifest["window_start_ms"], manifest["window_end_ms"]),
        symbols=[s.replace("USDT", "/USDT") for s in PANEL],
        files=sorted(
            root / "zips" / e / f"{e}-bookTicker-{d}.zip"
            for e, d in _probe_days(manifest)
        ),
        scan_file=lambda p: provider[p.parent.name].scan_file(p),
    )
    (evidence_dir / "acquisition_manifest.json").write_text(
        json.dumps(acquisition, indent=2, sort_keys=True), encoding="utf-8"
    )
    summary = {
        "acquired_days": len(_probe_days(manifest)),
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
    return 0 if verified and alignment["misaligned"] == 0 else 1


def _probe_days(manifest: dict) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for symbol, ts_list in manifest["probes"].items():
        exchange = symbol.replace("/", "")
        for ts in ts_list:
            day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime(
                "%Y-%m-%d"
            )
            out.add((exchange, day))
    return out


if __name__ == "__main__":
    raise SystemExit(main())

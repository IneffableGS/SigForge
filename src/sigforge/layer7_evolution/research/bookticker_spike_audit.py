"""Spike audit: reuse the ``book_ticker_acquisition`` chain on a collected window.

The 7-day spike report is **engineering evidence only**: it never touches
certification, promotion or live-trading paths. The report verdict fails
closed on any missing day manifest, tampered manifest, coverage failure,
venue-verification failure, or probe-alignment failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.layer1_data.panel_symbols import PANEL_SYMBOLS
from sigforge.layer1_data.sources.bookticker.manifest import load_day_manifest
from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    coverage_audit,
    expected_daily_files,
    generate_probe_manifest,
    ingest_book_ticker_file,
    venue_verified_for_protocol,
    verify_probe_alignment,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
from sigforge.layer7_evolution.research.snapshot import create_snapshot

SPIKE_SOURCE = "binance-ws:binance-usds-m-futures:book_ticker"
SNAPSHOT_LABEL = "spike-7d-engineering-only"
PROBE_MIN_SAMPLES = 50
ALIGNMENT_MAX_STALENESS_MS = 60_000
SPIKE_AUDIT_VERSION = "spike-audit-v1"


def spike_fingerprint(day_manifests: list[dict[str, Any]]) -> str:
    """Deterministic fingerprint over all sealed day manifests."""
    raw = json.dumps(day_manifests, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def _exchange(symbol: str) -> str:
    return symbol.replace("/", "")


def _window_ms(start_day: datetime, end_day: datetime) -> tuple[int, int, int]:
    start_ms = int(start_day.timestamp() * 1000)
    end_ms = int(end_day.timestamp() * 1000) + 86_400_000 - 1
    oos_start_ms = int(end_day.timestamp() * 1000)
    return start_ms, end_ms, oos_start_ms


def _iter_days(start_day: datetime, end_day: datetime):
    day = start_day
    while day <= end_day:
        yield day
        day += timedelta(days=1)


def run_spike_audit(
    *,
    root: str | Path,
    store_path: str | Path,
    symbols: list[str],
    start_day: datetime,
    end_day: datetime,
    snapshot_dir: str | Path,
    source: str = SPIKE_SOURCE,
) -> dict[str, Any]:
    """Run the full audit; returns a report dict, never raises on data problems."""
    root = Path(root)
    start_ms, end_ms, oos_start_ms = _window_ms(start_day, end_day)
    fail_reasons: list[str] = []

    day_manifests: list[dict[str, Any]] = []
    for day in _iter_days(start_day, end_day):
        try:
            day_manifests.append(load_day_manifest(root, day))
        except FileNotFoundError:
            fail_reasons.append(f"MISSING_DAY_MANIFEST:{day.strftime('%Y-%m-%d')}")
        except ValueError as exc:
            fail_reasons.append(
                f"TAMPERED_DAY_MANIFEST:{day.strftime('%Y-%m-%d')}:{exc}"
            )
    if fail_reasons:
        return {
            "protocol_version": SPIKE_AUDIT_VERSION,
            "verdict": "FAIL",
            "fail_reasons": fail_reasons,
            "window_start_ms": start_ms,
            "window_end_ms": end_ms,
            "engineering_evidence_only": True,
        }

    store = MicrostructureStore(store_path)
    files_by_symbol: dict[str, list[Path]] = {}
    missing_by_symbol: dict[str, list[str]] = {}
    try:
        for symbol in symbols:
            files, missing = expected_daily_files(
                _exchange(symbol),
                window_start_ms=start_ms,
                window_end_ms=end_ms,
                root=root,
            )
            files_by_symbol[symbol] = files
            missing_by_symbol[symbol] = missing
            for path in files:
                ingest_book_ticker_file(store, path, source=source)
    except FileNotFoundError as exc:
        fail_reasons.append(f"INGEST_FAILED:{exc}")
    if fail_reasons:
        return {
            "protocol_version": SPIKE_AUDIT_VERSION,
            "verdict": "FAIL",
            "fail_reasons": fail_reasons,
            "window_start_ms": start_ms,
            "window_end_ms": end_ms,
            "engineering_evidence_only": True,
        }

    fp = spike_fingerprint(day_manifests)
    probe = generate_probe_manifest(
        dataset_fingerprint=fp,
        symbols=symbols,
        window_start_ms=start_ms,
        window_end_ms=end_ms,
        oos_start_ms=oos_start_ms,
        min_samples=PROBE_MIN_SAMPLES,
    )
    cov = coverage_audit(
        symbols=symbols,
        window_start_ms=start_ms,
        window_end_ms=end_ms,
        files_by_symbol=files_by_symbol,
        missing_days_by_symbol=missing_by_symbol,
    )
    venue_verified, venue_detail = venue_verified_for_protocol(store, probe)
    alignment = verify_probe_alignment(
        store, probe, max_staleness_ms=ALIGNMENT_MAX_STALENESS_MS
    )

    if cov["overall"]["verdict"] != "PASS":
        fail_reasons.append("COVERAGE_FAIL")
    if not venue_verified:
        fail_reasons.append("VENUE_VERIFICATION_FAIL")
    if alignment["aligned"] != alignment["total"]:
        fail_reasons.append(
            f"ALIGNMENT_FAIL:{alignment['aligned']}/{alignment['total']}"
        )

    report: dict[str, Any] = {
        "protocol_version": SPIKE_AUDIT_VERSION,
        "verdict": "FAIL" if fail_reasons else "PASS",
        "fail_reasons": fail_reasons,
        "window_start_ms": start_ms,
        "window_end_ms": end_ms,
        "spike_fingerprint": fp,
        "probe_manifest_id": probe["manifest_id"],
        "coverage": cov,
        "venue_verified": venue_verified,
        "venue_detail": venue_detail,
        "alignment": alignment,
        "engineering_evidence_only": True,
    }
    if report["verdict"] == "PASS":
        acquisition_manifest = {
            "provider": "binance-official-ws",
            "venue": "binance-usds-m-futures",
            "market_type": "usds-m-perpetual-futures",
            "data_type": "book_ticker",
            "entitlement_id": None,
            "acquired_at": datetime.now(timezone.utc).isoformat(),
            "window_start_ms": start_ms,
            "window_end_ms": end_ms,
            "symbols": sorted(set(symbols)),
            "day_manifest_ids": [m["manifest_id"] for m in day_manifests],
            "spike_fingerprint": fp,
            "secret_material_present": False,
        }
        report["snapshot"] = create_snapshot(
            snapshot_dir=snapshot_dir,
            label=SNAPSHOT_LABEL,
            l1_db=store_path,
            probe_manifest=probe,
            coverage_audit=cov,
            acquisition_manifest=acquisition_manifest,
            include_research_datasets=False,
        )
    return report


def main(argv: list[str] | None = None) -> int:
    """``python -m sigforge.layer7_evolution.research.bookticker_spike_audit``
    (formerly ``python -m sigforge.layer1_data.sources.bookticker audit``)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--symbols", nargs="+", default=None)
    args = ap.parse_args(argv)
    start = datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end = datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    report = run_spike_audit(
        root=args.root,
        store_path=Path(args.root) / "spike.db",
        symbols=args.symbols or list(PANEL_SYMBOLS),
        start_day=start,
        end_day=end,
        snapshot_dir=Path(args.root) / "snapshot",
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(f"verdict={report['verdict']}")
    for reason in report["fail_reasons"]:
        print(f"FAIL_REASON: {reason}")
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

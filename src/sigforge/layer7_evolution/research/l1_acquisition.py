"""R2-L1: real historical L1 acquisition, provenance, coverage audit, probe protocol.

Data-independent engineering closure for the L1 acquisition mainline. This
module implements every step that can exist before real data is purchased:

- Tardis.dev ``binance-futures`` ``book_ticker`` download/parse/ingest adapter
  (real BBO from the exchange's native WebSocket best bid/offer channel);
- acquisition provenance manifest (SHA-256 per file, provider metadata; API
  secrets are never written and downloads fail closed without a key);
- per-symbol / per-day coverage audit (machine-readable, fail-closed);
- deterministic certification probe sampling protocol bound to the dataset
  fingerprint (no cherry-picked timestamps, no invented window);
- probe alignment evidence (matched quote timestamp + staleness, recorded as
  evidence, not as a new gate).

No L1 data is fabricated here. Without credentials or downloaded files every
path returns UNKNOWN (None) and ``venue_verified`` stays False.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import random
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from sigforge.layer7_evolution.research.microstructure import (
    MicrostructureStore,
    StoreSpreadProvider,
)
from sigforge.layer7_evolution.research.governance import (
    venue_cost_verified_from_provider,
)


TARDIS_DATASETS_BASE = "https://datasets.tardis.dev/v1"
TARDIS_EXCHANGE = "binance-futures"
TARDIS_BOOK_TICKER = "book_ticker"
PROBE_PROTOCOL_VERSION = "probe-v1"
COVERAGE_AUDIT_VERSION = "coverage-audit-v1"
DEFAULT_MAX_STALENESS_MS = 60_000
DEFAULT_MIN_SAMPLES = 50  # Certification contract sample gate (>= 50 OOS samples).

# Tardis CSV ``book_ticker`` column order/schema (docs.tardis.dev, CSV datasets).
# timestamps are microseconds since epoch (UTC).
BOOK_TICKER_FIELDS = (
    "symbol",
    "timestamp",
    "local_timestamp",
    "ask_amount",
    "ask_price",
    "bid_price",
    "bid_amount",
)


class L1AcquisitionError(RuntimeError):
    """Fail-closed error for any missing/invalid L1 acquisition input."""


def _utc_day_span_ms(ts_ms: int) -> tuple[int, int]:
    """Start/end (exclusive) of the UTC day containing ts_ms."""
    day = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start = int(day.timestamp() * 1000)
    return start, start + 86_400_000


def _open_text(path: str | Path):
    """Open a CSV file as text, transparently decompressing gzip members.

    Additive compatibility: plain-text files (including fixtures named
    ``*.csv.gz`` containing uncompressed text) are opened unchanged; real gzip
    files are decompressed on read.
    """
    with open(path, "rb") as f:
        magic = f.read(2)
    if magic == b"\x1f\x8b":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return open(path, newline="", encoding="utf-8")


def _iter_utc_days(start_ms: int, end_ms: int) -> Iterator[datetime]:
    day = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end_day = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    while day <= end_day:
        yield day
        day += timedelta(days=1)


def exchange_symbol_to_store(symbol: str) -> str:
    """Map a Tardis dataset symbol (e.g. ``BTCUSDT``) to store symbol (``BTC/USDT``)."""
    if symbol.endswith("USDT") and len(symbol) > 4:
        return f"{symbol[:-4]}/USDT"
    return symbol


def tardis_book_ticker_url(symbol: str, ts_ms: int, *, base: str = TARDIS_DATASETS_BASE) -> str:
    """Tardis CSV URL for one symbol/day, e.g. .../binance-futures/book_ticker/2025/1/2/BTCUSDT.csv.gz."""
    dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
    return (
        f"{base}/{TARDIS_EXCHANGE}/{TARDIS_BOOK_TICKER}/"
        f"{dt.year}/{dt.month}/{dt.day}/{symbol}.csv.gz"
    )


def download_tardis_book_ticker(
    *,
    symbol: str,
    ts_ms: int,
    out_path: str | Path,
    api_key: str | None,
    base: str = TARDIS_DATASETS_BASE,
) -> Path:
    """Download one day of Tardis book_ticker for a symbol.

    Fail-closed: without an API key no download is attempted. The key is sent
    only as the ``X-API-Key`` header and is never logged or persisted.
    """
    if not api_key:
        raise L1AcquisitionError(
            "TARDIS_API_KEY required for Tardis dataset downloads; "
            "download refused (fail-closed, no credential present)"
        )
    url = tardis_book_ticker_url(symbol, ts_ms, base=base)
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"X-API-Key": api_key})
    with urllib.request.urlopen(request) as resp, open(target, "wb") as out:  # noqa: SIM117
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    return target


def iter_book_ticker_rows(
    path: str | Path,
    *,
    source: str = f"tardis:{TARDIS_EXCHANGE}:{TARDIS_BOOK_TICKER}",
) -> Iterator[dict[str, Any]]:
    """Yield valid book_ticker rows from a Tardis CSV file (streaming).

    Only rows with both a best bid and best ask price are yielded (a one-sided
    quote cannot produce a spread). Rows with bid >= ask (crossed) are skipped.
    timestamps are truncated from microseconds to milliseconds for the store.
    """
    with _open_text(path) as f:
        reader = csv.DictReader(f)
        for raw in reader:
            try:
                ts_us = int(float(raw["timestamp"]))
                bid = raw.get("bid_price", "").strip()
                ask = raw.get("ask_price", "").strip()
            except (TypeError, ValueError, KeyError):
                continue  # counted by scan_book_ticker_file as malformed
            if not bid or not ask:
                continue  # one-sided quote, no spread
            try:
                bid_px = float(bid)
                ask_px = float(ask)
                bid_qty = float(raw.get("bid_amount", "") or 0)
                ask_qty = float(raw.get("ask_amount", "") or 0)
            except (TypeError, ValueError):
                continue
            if bid_px <= 0 or ask_px <= 0 or bid_px >= ask_px:
                continue  # crossed / invalid quote, never used as spread
            yield {
                "symbol": exchange_symbol_to_store(raw.get("symbol", "")),
                "ts_ms": ts_us // 1000,
                "best_bid": bid_px,
                "best_ask": ask_px,
                "bid_qty": bid_qty,
                "ask_qty": ask_qty,
                "source": source,
            }


def scan_book_ticker_file(path: str | Path) -> dict[str, Any]:
    """Streaming per-file quality stats (rows, monotonicity, duplicates, gaps).

    Raw event count (including one-sided/malformed rows) is reported separately
    from valid spread rows, so coverage evidence never overstates data.
    """
    raw_rows = 0
    valid_rows = 0
    no_quote = 0
    malformed = 0
    crossed = 0
    duplicate_ts = 0
    monotonic_violations = 0
    max_gap_ms = 0
    prev_ts: int | None = None
    seen: set[int] = set()
    first_ts_us: int | None = None
    last_ts_us: int | None = None
    with _open_text(path) as f:
        reader = csv.DictReader(f)
        for raw in reader:
            raw_rows += 1
            try:
                ts_us = int(float(raw["timestamp"]))
                bid = raw.get("bid_price", "").strip()
                ask = raw.get("ask_price", "").strip()
            except (TypeError, ValueError, KeyError):
                malformed += 1
                continue
            first_ts_us = ts_us if first_ts_us is None else first_ts_us
            last_ts_us = ts_us
            if ts_us in seen:
                duplicate_ts += 1
            seen.add(ts_us)
            if prev_ts is not None and ts_us < prev_ts:
                monotonic_violations += 1
            if prev_ts is not None:
                max_gap_ms = max(max_gap_ms, (ts_us - prev_ts) // 1000)
            prev_ts = ts_us
            if not bid or not ask:
                no_quote += 1
                continue
            try:
                bid_px = float(bid)
                ask_px = float(ask)
            except (TypeError, ValueError):
                malformed += 1
                continue
            if bid_px <= 0 or ask_px <= 0:
                malformed += 1
                continue
            if bid_px >= ask_px:
                crossed += 1
                continue
            valid_rows += 1
    return {
        "file": str(path),
        "raw_rows": raw_rows,
        "valid_spread_rows": valid_rows,
        "no_quote_rows": no_quote,
        "crossed_rows": crossed,
        "malformed_rows": malformed,
        "duplicate_ts_us": duplicate_ts,
        "monotonic_violations": monotonic_violations,
        "max_gap_ms": max_gap_ms,
        "first_ts_us": first_ts_us,
        "last_ts_us": last_ts_us,
    }


def ingest_book_ticker_file(
    store: MicrostructureStore,
    path: str | Path,
    *,
    batch_size: int = 5000,
    source: str | None = None,
) -> dict[str, Any]:
    """Ingest one Tardis book_ticker file into the L1 store (ms-resolution index).

    The raw file remains the authoritative event source; the store is a derived
    ms-resolution snapshot index (rows with the same (symbol, ts_ms) collapse to
    the last event, consistent with the store's PRIMARY KEY).
    """
    inserted = 0
    rejected: list[str] = []
    batch: list[dict[str, Any]] = []
    valid_rows = 0
    rows = (
        iter_book_ticker_rows(path, source=source)
        if source is not None
        else iter_book_ticker_rows(path)
    )
    for row in rows:
        valid_rows += 1
        batch.append(row)
        if len(batch) >= batch_size:
            n, rej = store.ingest(batch)
            inserted += n
            rejected.extend(rej)
            batch = []
    if batch:
        n, rej = store.ingest(batch)
        inserted += n
        rejected.extend(rej)
    return {
        "file": str(path),
        "valid_spread_rows": valid_rows,
        "inserted": inserted,
        "rejected": rejected,
        "rejected_count": len(rejected),
    }


def expected_daily_files(
    symbol: str,
    *,
    window_start_ms: int,
    window_end_ms: int,
    root: str | Path,
) -> tuple[list[Path], list[str]]:
    """Enumerate expected daily Tardis book_ticker files for the window.

    Returns (present_files, missing_day_stems). Missing days are explicit, never
    silently filled.
    """
    root_path = Path(root)
    symbol_dir = root_path / TARDIS_EXCHANGE / TARDIS_BOOK_TICKER / symbol
    present: list[Path] = []
    missing: list[str] = []
    for day in _iter_utc_days(window_start_ms, window_end_ms):
        fname = f"{symbol}-{day.strftime('%Y-%m-%d')}.csv.gz"
        path = symbol_dir / fname
        if path.exists():
            present.append(path)
        else:
            missing.append(fname)
    return present, missing


def build_acquisition_manifest(
    *,
    provider: str,
    venue: str,
    market_type: str,
    data_type: str,
    entitlement_id: str | None,
    acquired_at: str,
    requested_window_ms: tuple[int, int],
    symbols: Iterable[str],
    files: Iterable[str | Path],
    ingestion_version: str = "v1",
    code_fingerprint: str | None = None,
) -> dict[str, Any]:
    """Acquisition provenance manifest with per-file SHA-256 and quality stats.

    ``api_key``/secrets are intentionally NOT parameters of this function: no
    provenance record can ever contain a credential.
    """
    file_meta: dict[str, Any] = {}
    for path in files:
        p = Path(path)
        stats = scan_book_ticker_file(p)
        file_meta[str(p)] = {
            "sha256": _sha256(p),
            "raw_rows": stats["raw_rows"],
            "valid_spread_rows": stats["valid_spread_rows"],
            "first_ts_us": stats["first_ts_us"],
            "last_ts_us": stats["last_ts_us"],
        }
    manifest = {
        "provider": provider,
        "venue": venue,
        "market_type": market_type,
        "data_type": data_type,
        "entitlement_id": entitlement_id,
        "acquired_at": acquired_at,
        "requested_window_start_ms": requested_window_ms[0],
        "requested_window_end_ms": requested_window_ms[1],
        "symbols": sorted(set(symbols)),
        "files": file_meta,
        "ingestion_version": ingestion_version,
        "code_fingerprint": code_fingerprint,
        "secret_material_present": False,
    }
    return manifest


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def coverage_audit(
    *,
    symbols: Iterable[str],
    window_start_ms: int,
    window_end_ms: int,
    files_by_symbol: dict[str, list[Path]],
    missing_days_by_symbol: dict[str, list[str]],
    max_gap_ms: int = DEFAULT_MAX_STALENESS_MS,
) -> dict[str, Any]:
    """Machine-readable per-symbol/per-day coverage audit (fail-closed).

    A symbol is PASS only when every expected day exists, every file is
    timestamp-monotonic, has no duplicate timestamps, no crossed/invalid
    quotes, and no intraday gap above ``max_gap_ms``. The overall verdict is
    PASS only when every symbol passes.
    """
    per_symbol: dict[str, Any] = {}
    for symbol in sorted(set(symbols)):
        stats: dict[str, Any] = {
            "files": [],
            "missing_days": list(missing_days_by_symbol.get(symbol, [])),
            "raw_rows": 0,
            "valid_spread_rows": 0,
            "crossed_rows": 0,
            "malformed_rows": 0,
            "duplicate_ts_us": 0,
            "monotonic_violations": 0,
            "max_gap_ms": 0,
        }
        for path in files_by_symbol.get(symbol, []):
            s = scan_book_ticker_file(path)
            stats["files"].append(s)
            stats["raw_rows"] += s["raw_rows"]
            stats["valid_spread_rows"] += s["valid_spread_rows"]
            stats["crossed_rows"] += s["crossed_rows"]
            stats["malformed_rows"] += s["malformed_rows"]
            stats["duplicate_ts_us"] += s["duplicate_ts_us"]
            stats["monotonic_violations"] += s["monotonic_violations"]
            stats["max_gap_ms"] = max(stats["max_gap_ms"], s["max_gap_ms"])
        problems: list[str] = []
        if stats["missing_days"]:
            problems.append(f"MISSING_DAYS:{len(stats['missing_days'])}")
        if stats["monotonic_violations"]:
            problems.append(f"MONOTONICITY_VIOLATIONS:{stats['monotonic_violations']}")
        if stats["duplicate_ts_us"]:
            problems.append(f"DUPLICATE_TS:{stats['duplicate_ts_us']}")
        if stats["crossed_rows"]:
            problems.append(f"CROSSED_QUOTES:{stats['crossed_rows']}")
        if stats["malformed_rows"]:
            problems.append(f"MALFORMED_ROWS:{stats['malformed_rows']}")
        if stats["max_gap_ms"] > max_gap_ms:
            problems.append(f"GAP_ABOVE_THRESHOLD:{stats['max_gap_ms']}ms")
        per_symbol[symbol] = {
            **stats,
            "verdict": "FAIL" if problems else "PASS",
            "problems": problems,
        }
    overall_verdict = "PASS" if all(
        per_symbol[s]["verdict"] == "PASS" for s in per_symbol
    ) else "FAIL"
    return {
        "protocol_version": COVERAGE_AUDIT_VERSION,
        "window_start_ms": window_start_ms,
        "window_end_ms": window_end_ms,
        "max_gap_ms": max_gap_ms,
        "per_symbol": per_symbol,
        "overall": {
            "verdict": overall_verdict,
            "symbols_audited": len(per_symbol),
            "symbols_failed": sum(
                1 for s in per_symbol.values() if s["verdict"] == "FAIL"
            ),
            "total_raw_rows": sum(s["raw_rows"] for s in per_symbol.values()),
            "total_valid_spread_rows": sum(
                s["valid_spread_rows"] for s in per_symbol.values()
            ),
            "missing_days_total": sum(
                len(s["missing_days"]) for s in per_symbol.values()
            ),
        },
    }


def derive_probe_seed(
    dataset_fingerprint: str,
    *,
    protocol_version: str = PROBE_PROTOCOL_VERSION,
) -> int:
    """Deterministic protocol seed bound to the immutable dataset fingerprint."""
    return int.from_bytes(
        hashlib.sha256(
            f"{protocol_version}:{dataset_fingerprint}".encode("utf-8")
        ).digest()[:8],
        "big",
    )


def _symbol_seed(base_seed: int, symbol: str) -> int:
    h = hashlib.sha256(f"{base_seed}:{symbol}".encode("utf-8")).digest()[:8]
    return int.from_bytes(h, "big") ^ base_seed


def generate_probe_manifest(
    *,
    dataset_fingerprint: str,
    symbols: Iterable[str],
    window_start_ms: int,
    window_end_ms: int,
    oos_start_ms: int | None = None,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    probes_per_symbol: int | None = None,
    strata: int | None = None,
    protocol_version: str = PROBE_PROTOCOL_VERSION,
) -> dict[str, Any]:
    """Deterministic certification probe sampling protocol.

    Probe count is derived from the Certification sample gate: total probes >=
    ``min_samples`` (default 50), i.e. ``probes_per_symbol =
    max(1, ceil(min_samples / n_symbols))``, stratified across the evaluation
    window with at least one probe inside the OOS window when one is provided.
    Probes are reproducible, fingerprint-bound and never hand-picked.
    """
    symbol_list = sorted(set(symbols))
    if not symbol_list:
        raise L1AcquisitionError("probe protocol requires at least one symbol")
    if window_end_ms <= window_start_ms:
        raise L1AcquisitionError("probe protocol requires window_end > window_start")
    per_symbol = probes_per_symbol or max(1, math.ceil(min_samples / len(symbol_list)))
    n_strata = strata or max(3, per_symbol)
    base_seed = derive_probe_seed(dataset_fingerprint, protocol_version=protocol_version)
    probes: dict[str, list[int]] = {}
    span = window_end_ms - window_start_ms
    for symbol in symbol_list:
        rng = random.Random(_symbol_seed(base_seed, symbol))
        symbol_probes: list[int] = []
        for s in range(n_strata):
            lo = window_start_ms + span * s // n_strata
            hi = window_start_ms + span * (s + 1) // n_strata
            if s == n_strata - 1 and oos_start_ms is not None and oos_start_ms < hi:
                lo = max(lo, oos_start_ms)
            if hi <= lo:
                hi = lo + 1
            # align to whole seconds to avoid sub-second edge artefacts
            sec_lo = (lo + 999) // 1000
            sec_hi = hi // 1000
            if sec_hi <= sec_lo:
                ts_ms = min(hi, max(lo, window_start_ms))
            else:
                ts_ms = rng.randrange(sec_lo, sec_hi) * 1000
            symbol_probes.append(ts_ms)
        probes[symbol] = sorted(symbol_probes)
    manifest: dict[str, Any] = {
        "protocol_version": protocol_version,
        "dataset_fingerprint": dataset_fingerprint,
        "window_start_ms": window_start_ms,
        "window_end_ms": window_end_ms,
        "oos_start_ms": oos_start_ms,
        "min_samples": min_samples,
        "probes_per_symbol": per_symbol,
        "strata": n_strata,
        "total_probes": sum(len(v) for v in probes.values()),
        "missing_tolerance": "none",
        "fail_closed": True,
        "probes": probes,
    }
    manifest["manifest_id"] = hashlib.sha256(
        json.dumps(
            {k: v for k, v in manifest.items() if k != "manifest_id"},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:24]
    return manifest


def venue_verified_for_protocol(
    store: MicrostructureStore,
    probe_manifest: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    """Run the existing venue gate against every probe in the manifest.

    Returns (venue_verified, per_symbol_detail). Uses the unchanged
    ``venue_cost_verified_from_provider`` semantics: any missing/None spread
    makes the whole protocol fail closed.
    """
    provider = StoreSpreadProvider(store)
    detail: dict[str, Any] = {}
    overall = True
    for symbol, ts_list in probe_manifest["probes"].items():
        ok = venue_cost_verified_from_provider(
            provider, symbol=symbol, probe_ts_ms=ts_list
        )
        detail[symbol] = {
            "venue_verified": ok,
            "probe_count": len(ts_list),
            "missing_probe_count": 0 if ok else _missing_probe_count(
                provider, symbol, ts_list
            ),
        }
        overall = overall and ok
    return overall, detail


def _missing_probe_count(provider: Any, symbol: str, ts_list: list[int]) -> int:
    return sum(1 for ts in ts_list if provider.spread_bps(symbol=symbol, ts_ms=ts) is None)


def verify_probe_alignment(
    store: MicrostructureStore,
    probe_manifest: dict[str, Any],
    *,
    max_staleness_ms: int = DEFAULT_MAX_STALENESS_MS,
) -> dict[str, Any]:
    """Probe alignment evidence (matched quote ts + staleness per probe).

    Informational evidence for governance review; it does not change the venue
    gate (``venue_cost_verified_from_provider`` remains the gate).
    """
    per_probe: list[dict[str, Any]] = []
    for symbol, ts_list in probe_manifest["probes"].items():
        for ts in ts_list:
            row = store.latest_l1_row(symbol=symbol, ts_ms=ts)
            per_probe.append(
                {
                    "symbol": symbol,
                    "probe_ts_ms": ts,
                    "matched_ts_ms": row["ts_ms"] if row else None,
                    "staleness_ms": (ts - row["ts_ms"]) if row else None,
                    "spread_bps": float(row["spread_bps"]) if row else None,
                    "alignment_ok": bool(
                        row is not None and (ts - row["ts_ms"]) <= max_staleness_ms
                    ),
                }
            )
    return {
        "protocol_version": "probe-alignment-v1",
        "max_staleness_ms": max_staleness_ms,
        "probes": per_probe,
        "total": len(per_probe),
        "aligned": sum(1 for p in per_probe if p["alignment_ok"]),
        "misaligned": sum(1 for p in per_probe if not p["alignment_ok"]),
    }


def _cli() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="l1_acquisition",
        description="R2-L1 acquisition tooling (no real data in this environment).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    probes = sub.add_parser("probes")
    probes.add_argument("--fingerprint", required=True)
    probes.add_argument("--window-start", type=int, required=True)
    probes.add_argument("--window-end", type=int, required=True)
    probes.add_argument("--oos-start", type=int)
    probes.add_argument("--symbols", nargs="*", default=[])

    audit = sub.add_parser("audit")
    audit.add_argument("--root", required=True)
    audit.add_argument("--symbols", nargs="*", required=True)
    audit.add_argument("--window-start", type=int, required=True)
    audit.add_argument("--window-end", type=int, required=True)

    args = parser.parse_args()
    if args.command == "probes":
        manifest = generate_probe_manifest(
            dataset_fingerprint=args.fingerprint,
            symbols=args.symbols or ["BTC/USDT"],
            window_start_ms=args.window_start,
            window_end_ms=args.window_end,
            oos_start_ms=args.oos_start,
        )
        print(json.dumps(manifest, indent=2, sort_keys=True))
        return
    if args.command == "audit":
        files_by_symbol: dict[str, list[Path]] = {}
        missing_by_symbol: dict[str, list[str]] = {}
        for symbol in args.symbols:
            files_by_symbol[symbol], missing_by_symbol[symbol] = expected_daily_files(
                symbol,
                window_start_ms=args.window_start,
                window_end_ms=args.window_end,
                root=args.root,
            )
        report = coverage_audit(
            symbols=args.symbols,
            window_start_ms=args.window_start,
            window_end_ms=args.window_end,
            files_by_symbol=files_by_symbol,
            missing_days_by_symbol=missing_by_symbol,
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return


if __name__ == "__main__":
    _cli()

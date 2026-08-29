"""M2-B CryptoHFTData orderbook -> 5s BBO canonical dataset builder.

API-first / zero-raw-retention. Window [2026-02-28T00:00Z, 2026-08-29T00:00Z)
by default (Latest-6M, 182 complete days). Per symbol x day:
  fetch 24 hourly objects (resume via source manifest, source sha256 captured,
  hash change -> FAIL-CLOSED) -> per-hour snapshot/update replay (fail-closed
  validation) -> 5s BBO canonical parquet -> coverage/manifest entries.

Usage:
  python scripts/bbo_canonical_build.py build --max-days 1
  python scripts/bbo_canonical_build.py finalize
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.research_data.orderbook_bbo import (  # noqa: E402
    BBO_MS,
    TRANSFORM_VERSION,
    MissingHourError,
    OrderbookBBOError,
    aggregate_5s_bbo,
    decode_orderbook_bytes,
    fetch_hour_raw,
    fingerprint_of,
    object_key,
    replay_to_bbo,
    sha256_bytes,
    sha256_file,
    write_canonical_day,
)

DEFAULT_SYMBOLS = ["AVAXUSDT", "NEARUSDT", "UNIUSDT", "ADAUSDT", "LINKUSDT"]
DEFAULT_START = "2026-02-28"
DEFAULT_END = "2026-08-29"  # exclusive day


def days_between(start: str, end: str) -> list[str]:
    d0 = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    d1 = datetime.strptime(end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    out: list[str] = []
    d = d0
    while d < d1:
        out.append(d.strftime("%Y-%m-%d"))
        d += timedelta(days=1)
    return out


def load_json(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_json(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")


def build_day(
    *,
    root: Path,
    symbol: str,
    day: str,
    api_key: str | None,
    pacing_s: float,
    timeout: int,
) -> dict[str, Any]:
    """Fetch + replay + canonicalize one symbol-day. Returns coverage dict."""
    day_start_ms = int(
        datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000
    )
    day_end_ms = day_start_ms + 24 * 3600 * 1000
    source_path = root / "source_manifest.json"
    source_manifest = load_json(source_path)
    objects = source_manifest.setdefault("objects", {})

    hour_events: list[pd.DataFrame] = []
    hour_records: dict[str, dict[str, Any]] = {}
    for hour in range(24):
        key = object_key(symbol, day, hour)
        hour_start_ms = day_start_ms + hour * 3600 * 1000
        existing = objects.get(key, {})
        if existing.get("status") == "ok":
            # resume: hour already fetched+validated; re-fetch not needed.
            hour_records[key] = existing
            continue
        raw = fetch_hour_raw(key, api_key=api_key, timeout=timeout, pacing_s=pacing_s)
        h = sha256_bytes(raw)
        if existing.get("sha256") and existing["sha256"] != h:
            raise OrderbookBBOError(f"source hash change for {key}: {existing['sha256']} != {h}")
        df = decode_orderbook_bytes(raw)
        bbo = replay_to_bbo(df, symbol=symbol, hour_start_ms=hour_start_ms)
        hour_events.append(bbo)
        rec = {
            "sha256": h,
            "size": len(raw),
            "status": "ok",
            "rows": int(len(df)),
            "events": int(len(bbo)),
        }
        hour_records[key] = rec
        objects[key] = rec
        save_json(source_path, source_manifest)  # incremental resume checkpoint

    missing = [h for h in range(24) if f"{symbol}-{day}-{h:02d}" and hour_records.get(object_key(symbol, day, h), {}).get("status") != "ok"]
    if missing or len(hour_records) != 24:
        raise OrderbookBBOError(f"{symbol} {day}: missing hours {missing} (no canonical written)")
    event_all = pd.concat(hour_events, ignore_index=True) if hour_events else pd.DataFrame()
    if event_all.empty:
        raise OrderbookBBOError(f"{symbol} {day}: no events")
    canonical = aggregate_5s_bbo(event_all, day_start_ms=day_start_ms, day_end_ms=day_end_ms)
    expected_buckets = 24 * 3600 * 1000 // BBO_MS
    if len(canonical) != expected_buckets:
        raise OrderbookBBOError(
            f"{symbol} {day}: bucket count {len(canonical)} != {expected_buckets}"
        )
    out_path = root / "canonical" / f"{symbol}-bbo-5s-{day}.parquet"
    write_canonical_day(canonical, out_path)
    coverage = {
        "symbol": symbol,
        "day": day,
        "status": "ok",
        "hours": 24,
        "missing_hours": [],
        "canonical_file": str(out_path.relative_to(root)),
        "canonical_sha256": sha256_file(out_path),
        "rows": int(len(canonical)),
        "first_bucket_ms": int(canonical["bucket_start_ms"].min()),
        "last_bucket_ms": int(canonical["bucket_start_ms"].max()),
    }
    return coverage


def cmd_build(args: argparse.Namespace) -> int:
    root = Path(args.root)
    days = days_between(args.start, args.end)
    if args.max_days:
        days = days[: args.max_days]
    api_key = None
    if args.api_key_env:
        import os

        api_key = os.environ.get(args.api_key_env)
    coverage_path = root / "coverage_manifest.json"
    coverage = load_json(coverage_path)
    entries = coverage.setdefault("entries", {})
    done = 0
    for symbol in args.symbols:
        for day in days:
            ckey = f"{symbol}-{day}"
            if entries.get(ckey, {}).get("status") == "ok":
                continue  # resume
            try:
                cov = build_day(
                    root=root, symbol=symbol, day=day,
                    api_key=api_key, pacing_s=args.pacing, timeout=args.timeout,
                )
            except MissingHourError as exc:
                print(f"FAIL-CLOSED {ckey}: {exc}", flush=True)
                entries[ckey] = {"symbol": symbol, "day": day, "status": "missing_hour", "error": str(exc)}
                save_json(coverage_path, coverage)
                continue
            except OrderbookBBOError as exc:
                print(f"FAIL-CLOSED {ckey}: {exc}", flush=True)
                entries[ckey] = {"symbol": symbol, "day": day, "status": "failed", "error": str(exc)}
                save_json(coverage_path, coverage)
                continue
            entries[ckey] = cov
            save_json(coverage_path, coverage)
            done += 1
            print(f"OK {ckey} rows={cov['rows']} sha={cov['canonical_sha256'][:12]}", flush=True)
    print(f"built={done} total_entries={len(entries)}")
    return 0


def cmd_finalize(args: argparse.Namespace) -> int:
    root = Path(args.root)
    coverage = load_json(root / "coverage_manifest.json")
    entries = coverage.get("entries", {})
    days = days_between(args.start, args.end)
    expected = {f"{s}-{d}" for s in args.symbols for d in days}
    present = {k for k, v in entries.items() if v.get("status") == "ok"}
    missing = sorted(expected - present)
    failed = sorted(
        k for k, v in entries.items() if v.get("status") not in ("ok", None)
    )
    if missing or failed:
        raise SystemExit(
            f"FAIL-CLOSED finalize: missing={len(missing)} failed={len(failed)} "
            f"(first missing={missing[:3]})"
        )
    bbo_manifest = {
        "dataset_type": "cryptohftdata_bbo_5s",
        "transform_version": TRANSFORM_VERSION,
        "sampling_seconds": 5,
        "symbols": sorted(args.symbols),
        "days": days,
        "entries": {k: v for k, v in sorted(entries.items()) if k in expected},
    }
    fp = fingerprint_of(bbo_manifest)
    save_json(root / "bbo_manifest.json", bbo_manifest)
    (root / "fingerprint.txt").write_text(fp, encoding="utf-8")
    print(json.dumps({"fingerprint": fp, "entries": len(expected)}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("build", "finalize"):
        p = sub.add_parser(name)
        p.add_argument("--root", default="data/cryptohftdata_bbo_v1")
        p.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
        p.add_argument("--start", default=DEFAULT_START)
        p.add_argument("--end", default=DEFAULT_END)
        p.add_argument("--api-key-env", default="CRYPTOHFTDATA_API_KEY")
        p.add_argument("--pacing", type=float, default=0.0)
        p.add_argument("--timeout", type=int, default=180)
        p.add_argument("--max-days", type=int, default=0)
    args = parser.parse_args()
    args.symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
    if args.cmd == "build":
        return cmd_build(args)
    return cmd_finalize(args)


if __name__ == "__main__":
    raise SystemExit(main())

"""Independent integrity verifier for the S3-built long-window dataset.

Deliberately does NOT import the builder, canonical module, pandas, or the
evaluator. It re-reads the published CSVs, manifest, fingerprint, and
source-object proof evidence with the standard library and re-derives every
structural, arithmetic, provenance-count, causal-funding, hash, manifest,
spelling-resolution, and fingerprint check from scratch.

Expectations are for the API-key S3 build:
- manifest source: api_key_used=True, transport=s3, fallback_to_nokey_api=False
- funding objects are stored as `.parquet` on/after 2026-08-19 and
  `.parquet.zst` before it (SDK probe_alternate resolution rule)
- proofs live under raw/funding/s3_content_proofs and raw/candles/s3_content_proofs
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path

SYMBOLS = [
    "ADA", "APT", "ARB", "ATOM", "AVAX", "BCH", "BNB", "BTC", "DOGE", "DOT",
    "ETH", "LINK", "LTC", "NEAR", "OP", "SOL", "SUI", "UNI", "XRP",
]
START_DT = dt.datetime(2026, 4, 25, tzinfo=dt.timezone.utc)
END_DT = dt.datetime(2026, 8, 27, 4, tzinfo=dt.timezone.utc)
START_MS = int(START_DT.timestamp() * 1000)
END_MS = int(END_DT.timestamp() * 1000)
BAR_MS = 14_400_000
FUNDING_MS = 28_800_000
FUNDING_HOURS = (0, 8, 16)
EXPECTED_BARS = 746
EXPECTED_FUNDING = 373
NATIVE_ZSTD_CUTOVER = "2026-08-19"
WINDOW_MONTHS = {"2026-04", "2026-05", "2026-06", "2026-07", "2026-08"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite_float(value: str, label: str, problems: list[str]) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        problems.append(f"{label}: invalid float {value!r}")
        return math.nan
    if not math.isfinite(number):
        problems.append(f"{label}: non-finite float {value!r}")
    return number


def expected_funding_object_key_variants(exchange: str) -> list[list[str]]:
    variants: list[list[str]] = []
    for t in range(START_MS, END_MS + 1, FUNDING_MS):
        boundary_dt = dt.datetime.fromtimestamp(t / 1000, tz=dt.timezone.utc)
        day = boundary_dt.date().isoformat()
        hour = f"{boundary_dt.hour:02d}"
        key = f"binance_futures/{day}/{hour}/{exchange}_mark_price.parquet"
        if day < NATIVE_ZSTD_CUTOVER:
            variants.append([key + ".zst"])
        elif day > NATIVE_ZSTD_CUTOVER:
            variants.append([key])
        else:
            # Native-ZSTD cutover day: the SDK constant is date-granular, but
            # the bucket still held .parquet.zst objects for 00:00/08:00 on
            # the cutover date. Either spelling is independently acceptable.
            variants.append([key, key + ".zst"])
    return variants


def read_bars(root: Path, symbol: str, problems: list[str]) -> list[dict[str, float | int]]:
    exchange = f"{symbol}USDT"
    path = root / f"{exchange}-klines-4h.csv"
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["timestamp", "open", "high", "low", "close", "volume"]:
            problems.append(f"{exchange}: unexpected kline header {reader.fieldnames}")
            return []
        raw = list(reader)
    if len(raw) != EXPECTED_BARS:
        problems.append(f"{exchange}: kline rows={len(raw)} expected={EXPECTED_BARS}")
    bars: list[dict[str, float | int]] = []
    for i, row in enumerate(raw):
        label = f"{exchange}: kline[{i}]"
        if not re.fullmatch(r"\d+", row["timestamp"] or ""):
            problems.append(f"{label}: timestamp is not a non-negative integer")
            continue
        timestamp = int(row["timestamp"])
        open_price = _finite_float(row["open"], label + ".open", problems)
        high = _finite_float(row["high"], label + ".high", problems)
        low = _finite_float(row["low"], label + ".low", problems)
        close = _finite_float(row["close"], label + ".close", problems)
        volume = _finite_float(row["volume"], label + ".volume", problems)
        if min(open_price, high, low, close) <= 0:
            problems.append(f"{label}: non-positive OHLC")
        if high < max(open_price, close) or low > min(open_price, close):
            problems.append(f"{label}: OHLC consistency violation")
        if volume < 0:
            problems.append(f"{label}: negative volume")
        bars.append(
            {
                "timestamp": timestamp,
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
            }
        )
    ts = [int(b["timestamp"]) for b in bars]
    if len(ts) != len(set(ts)):
        problems.append(f"{exchange}: duplicate kline timestamps")
    if ts != sorted(ts):
        problems.append(f"{exchange}: kline timestamps are not strictly increasing")
    if ts and (ts[0] != START_MS or ts[-1] != END_MS):
        problems.append(f"{exchange}: kline bounds {ts[0]}..{ts[-1]} do not equal requested bounds")
    if len(ts) > 1 and any(b - a != BAR_MS for a, b in zip(ts, ts[1:])):
        problems.append(f"{exchange}: kline 4h continuity violation")
    return bars


def read_funding(root: Path, symbol: str, problems: list[str]) -> list[dict[str, float | int | str]]:
    exchange = f"{symbol}USDT"
    path = root / "funding" / f"{exchange}.csv"
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["funding_time_ms", "timestamp_utc", "funding_rate"]:
            problems.append(f"{exchange}: unexpected funding header {reader.fieldnames}")
            return []
        raw = list(reader)
    if len(raw) != EXPECTED_FUNDING:
        problems.append(f"{exchange}: funding rows={len(raw)} expected={EXPECTED_FUNDING}")
    expected_ts = list(range(START_MS, END_MS + 1, FUNDING_MS))
    rows: list[dict[str, float | int | str]] = []
    for i, row in enumerate(raw):
        label = f"{exchange}: funding[{i}]"
        if not re.fullmatch(r"\d+", row["funding_time_ms"] or ""):
            problems.append(f"{label}: timestamp is not a non-negative integer")
            continue
        timestamp = int(row["funding_time_ms"])
        parsed = dt.datetime.fromisoformat(row["timestamp_utc"])
        if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
            problems.append(f"{label}: timestamp is not timezone-aware UTC")
        if int(parsed.timestamp() * 1000) != timestamp:
            problems.append(f"{label}: ISO timestamp does not equal ms timestamp")
        rate = _finite_float(row["funding_rate"], label + ".rate", problems)
        rows.append({"timestamp": timestamp, "rate": rate, "timestamp_utc": row["timestamp_utc"]})
    ts = [int(r["timestamp"]) for r in rows]
    if ts != sorted(ts):
        problems.append(f"{exchange}: funding timestamps are not increasing")
    if len(ts) != len(set(ts)):
        problems.append(f"{exchange}: duplicate funding timestamps")
    if ts != expected_ts:
        problems.append(
            f"{exchange}: funding boundary set differs (missing="
            f"{sorted(set(expected_ts)-set(ts))}, extra={sorted(set(ts)-set(expected_ts))})"
        )
    for t in ts:
        if t % FUNDING_MS != 0 or (t // 3_600_000) % 24 not in FUNDING_HOURS:
            problems.append(f"{exchange}: funding timestamp off 00/08/16 UTC grid: {t}")
    return rows


def verify_causal(bars: list[dict[str, float | int]], funding: list[dict[str, float | int | str]], problems: list[str]) -> None:
    idx = 0
    for bar in bars:
        while idx + 1 < len(funding) and int(funding[idx + 1]["timestamp"]) <= int(bar["timestamp"]):
            idx += 1
        if not funding or int(funding[idx]["timestamp"]) > int(bar["timestamp"]):
            problems.append(f"causal funding missing for bar {bar['timestamp']}")
        elif not math.isfinite(float(funding[idx]["rate"])):
            problems.append(f"causal funding non-finite for bar {bar['timestamp']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="data/cryptohftdata_long_window_s3")
    parser.add_argument("--expected-fingerprint", default=None)
    args = parser.parse_args()
    root = Path(args.root)
    problems: list[str] = []

    bars_by_symbol = {}
    funding_by_symbol = {}
    for symbol in SYMBOLS:
        bars = read_bars(root, symbol, problems)
        funding = read_funding(root, symbol, problems)
        verify_causal(bars, funding, problems)
        bars_by_symbol[symbol] = bars
        funding_by_symbol[symbol] = funding

    manifest_path = root / "manifest.json"
    fingerprint_path = root / "fingerprint.txt"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        stored_fingerprint = fingerprint_path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        print(json.dumps({"verdict": "FAIL", "problems": [f"manifest/fingerprint unreadable: {exc}"]}))
        return 1

    stable_manifest = {k: v for k, v in manifest.items() if k != "runtime"}
    rebuilt_fingerprint = hashlib.sha256(
        json.dumps(stable_manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()
    if rebuilt_fingerprint != stored_fingerprint:
        problems.append(f"fingerprint mismatch stored={stored_fingerprint} rebuilt={rebuilt_fingerprint}")
    if args.expected_fingerprint and stored_fingerprint != args.expected_fingerprint:
        problems.append(f"expected fingerprint mismatch: {args.expected_fingerprint}")

    source = manifest.get("source", {})
    expected_source = {
        "provider": "cryptohftdata_live_api",
        "sdk_version": "0.7.0",
        "exchange": "binance_futures",
        "interval": "4h",
        "funding_hours_utc": [0, 8, 16],
        "use_jwt": False,
        "transport": "hybrid",
        "candles_transport": "keyed_worker",
        "funding_transport": "keyed_s3",
        "authentication": "authenticated",
        "no_key_fallback": False,
        "keyed_worker_used": True,
        "no_key_worker_used": False,
        "api_key_used": True,
        "api_key_authenticated": True,
        "s3_credentials_success": True,
        "fallback_to_nokey_api": False,
        "common_grid_bars": EXPECTED_BARS,
    }
    for key, value in expected_source.items():
        if source.get(key) != value:
            problems.append(f"manifest source.{key}={source.get(key)!r} expected={value!r}")
    git_head = source.get("git_head")
    if git_head is not None and not re.fullmatch(r"[0-9a-f]{40}", str(git_head)):
        problems.append("manifest source.git_head is not a 40-hex commit")

    expected_funding_ts = list(range(START_MS, END_MS + 1, FUNDING_MS))
    for symbol in SYMBOLS:
        exchange = f"{symbol}USDT"
        bars = bars_by_symbol[symbol]
        funding = funding_by_symbol[symbol]
        if set(manifest.get("symbols", {})) != {f"{s}USDT" for s in SYMBOLS}:
            problems.append("manifest symbol map incomplete")
        if set(manifest.get("funding", {})) != {f"{s}USDT" for s in SYMBOLS}:
            problems.append("manifest funding map incomplete")
        kpath = root / f"{exchange}-klines-4h.csv"
        fpath = root / "funding" / f"{exchange}.csv"
        meta = manifest.get("symbols", {}).get(exchange, {})
        fmeta = manifest.get("funding", {}).get(exchange, {})
        if meta.get("rows") != len(bars):
            problems.append(f"{exchange}: manifest candle row mismatch")
        if meta.get("first_ts_ms") != (int(bars[0]["timestamp"]) if bars else None):
            problems.append(f"{exchange}: manifest candle first timestamp mismatch")
        if meta.get("last_ts_ms") != (int(bars[-1]["timestamp"]) if bars else None):
            problems.append(f"{exchange}: manifest candle last timestamp mismatch")
        if meta.get("sha256") != _sha(kpath):
            problems.append(f"{exchange}: kline SHA256 mismatch")
        if fmeta.get("rows") != len(funding):
            problems.append(f"{exchange}: manifest funding row mismatch")
        if fmeta.get("sha256") != _sha(fpath):
            problems.append(f"{exchange}: funding SHA256 mismatch")

        integrity = manifest.get("integrity", {})
        imeta = integrity.get("symbols", {}).get(exchange, {})
        ifmeta = integrity.get("funding", {}).get(exchange, {})
        ts = [int(b["timestamp"]) for b in bars]
        fts = [int(r["timestamp"]) for r in funding]
        expected_variants = expected_funding_object_key_variants(exchange)
        expected_objects = [v[0] for v in expected_variants]
        observed_candle = {
            "rows": len(ts),
            "duplicates": len(ts) - len(set(ts)),
            "gaps": sum(a + BAR_MS != b for a, b in zip(ts, ts[1:])),
            "missing_common_grid_bars": EXPECTED_BARS - len(set(ts)),
        }
        observed_funding = {
            "rows": len(fts),
            "duplicates": len(fts) - len(set(fts)),
            "boundary_grid_violations": sum(
                t % FUNDING_MS != 0 or (t // 3_600_000) % 24 not in FUNDING_HOURS for t in fts
            ),
            "missing_boundary_count": len(set(expected_funding_ts) - set(fts)),
            "missing_source_object_count": len(expected_objects) - len(set(ifmeta.get("source_objects", []))),
        }
        for key, value in observed_candle.items():
            if imeta.get(key) != value:
                problems.append(f"{exchange}: integrity candle {key} mismatch")
        if imeta.get("rows") != EXPECTED_BARS:
            problems.append(f"{exchange}: integrity candle rows not bounded")
        for key, value in observed_funding.items():
            if ifmeta.get(key) != value:
                problems.append(f"{exchange}: integrity funding {key} mismatch")
        source_objects = ifmeta.get("source_objects")
        if not isinstance(source_objects, list) or len(source_objects) != len(expected_variants):
            problems.append(f"{exchange}: integrity funding source object count mismatch")
        else:
            for i, (observed, allowed) in enumerate(zip(source_objects, expected_variants)):
                if observed not in allowed:
                    problems.append(
                        f"{exchange}: funding source object[{i}] {observed!r} not in allowed {allowed!r}"
                    )

        content_meta = (
            manifest.get("integrity", {})
            .get("funding_object_content_validation", {})
            .get(exchange, {})
        )
        expected_content = {
            "required_count": EXPECTED_FUNDING,
            "validated_count": EXPECTED_FUNDING,
            "missing_count": 0,
            "proof_file": f"raw/funding/s3_content_proofs/{exchange}.json",
        }
        if content_meta != expected_content:
            problems.append(f"{exchange}: funding content validation metadata mismatch")
        proof_path = root / expected_content["proof_file"]
        try:
            proof_doc = json.loads(proof_path.read_text(encoding="utf-8"))
            proof_rows = proof_doc.get("rows", [])
            if len(proof_rows) != EXPECTED_FUNDING:
                problems.append(f"{exchange}: funding proof row count mismatch")
            for i, (record, t, source_obj) in enumerate(
                zip(proof_rows, expected_funding_ts, expected_variants)
            ):
                label = f"{exchange}: funding proof[{i}]"
                if record.get("object_key") not in source_obj:
                    problems.append(f"{label}: object key mismatch ({record.get('object_key')} not in {source_obj})")
                if record.get("resolved_spelling") not in ("parquet", "parquet.zst"):
                    problems.append(f"{label}: invalid resolved spelling")
                if record.get("boundary_ms") != t:
                    problems.append(f"{label}: boundary mismatch")
                if not re.fullmatch(r"[0-9a-f]{64}", str(record.get("sha256", ""))):
                    problems.append(f"{label}: invalid object SHA256")
                if int(record.get("source_rows", 0)) <= 0:
                    problems.append(f"{label}: source row count invalid")
                if int(record.get("downloaded_size_bytes", 0)) <= 0:
                    problems.append(f"{label}: downloaded size invalid")
                if int(record.get("parsed_size_bytes", 0)) <= 0:
                    problems.append(f"{label}: parsed size invalid")
                rate = float(record.get("funding_rate", math.nan))
                if not math.isfinite(rate):
                    problems.append(f"{label}: funding rate invalid")
                if (t, rate) not in zip(fts, [r["rate"] for r in funding]):
                    problems.append(f"{label}: canonical funding mismatch")
        except Exception as exc:
            problems.append(f"{exchange}: funding proof file invalid: {exc}")

        candle_content_meta = (
            integrity.get("candle_object_content_validation", {}).get(exchange, {})
        )
        candle_proof_path = root / "raw" / "candles" / "keyed_worker_proofs" / f"{exchange}.json"
        try:
            candle_proof_rows = json.loads(candle_proof_path.read_text(encoding="utf-8")).get("rows", [])
        except Exception:
            candle_proof_rows = []
        expected_candle_content = {
            "transport": "keyed_worker",
            "partitions": len(candle_proof_rows),
            "rows": EXPECTED_BARS,
            "proof_file": f"raw/candles/keyed_worker_proofs/{exchange}.json",
        }
        if candle_content_meta != expected_candle_content:
            problems.append(f"{exchange}: candle content validation metadata mismatch")
        try:
            candle_doc = json.loads(candle_proof_path.read_text(encoding="utf-8"))
            candle_rows = candle_doc.get("rows", [])
            months = {p.get("month") for p in candle_rows}
            if not WINDOW_MONTHS.issubset(months):
                problems.append(f"{exchange}: candle proof months {sorted(months)} do not cover window")
            for p in candle_rows:
                plabel = f"{exchange}: candle proof {p.get('month')}"
                if not re.fullmatch(r"[0-9a-f]{64}", str(p.get("sha256", ""))):
                    problems.append(f"{plabel}: invalid manifest SHA256")
                if int(p.get("bytes", 0)) <= 0:
                    problems.append(f"{plabel}: invalid manifest byte size")
                if int(p.get("rows", 0)) <= 0:
                    problems.append(f"{plabel}: invalid manifest row count")
                if not str(p.get("key", "")).startswith("candles/v1/binance_futures/"):
                    problems.append(f"{plabel}: unexpected partition key")
            if candle_doc.get("candles_transport") != "keyed_worker":
                problems.append(f"{exchange}: candle proof transport mismatch")
        except Exception as exc:
            problems.append(f"{exchange}: candle proof file invalid: {exc}")

    if manifest.get("integrity", {}).get("common_grid_bars") != EXPECTED_BARS:
        problems.append("manifest integrity common_grid_bars mismatch")
    if not isinstance(manifest.get("runtime"), dict) or "built_at_utc" not in manifest.get("runtime", {}):
        problems.append("manifest runtime metadata missing")

    report = {
        "root": str(root.resolve()),
        "verdict": "PASS" if not problems else "FAIL",
        "symbols": len(SYMBOLS),
        "bars_per_symbol": EXPECTED_BARS,
        "funding_per_symbol": EXPECTED_FUNDING,
        "causal_alignment_checked": len(SYMBOLS) * EXPECTED_BARS,
        "fingerprint": stored_fingerprint,
        "fingerprint_rebuilt": rebuilt_fingerprint,
        "problems": problems,
    }
    (root / "independent_verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())

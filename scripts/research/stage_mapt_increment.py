"""Stage the two requested Binance USDM contracts outside the approved-run data root."""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
import pyarrow.parquet as pq

from scripts.research import normalize_mapt_data as norm
from scripts.research import recover_mapt_sources as source
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer1_data.sources.binance_vision import kline_file_url, verified_zip

WINDOWS_SHA = "5576a1375882c1210d7557aac8f4e56abfc936a578d7e67579ce0c0246078063"
SYMBOLS = ("AVAXUSDT", "FETUSDT")
KINDS = ("klines", "markPriceKlines")
EPOCH = date(1970, 1, 1)


def periods(start: date, end: date):
    day = start
    while day < end:
        next_month = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
        if day.day == 1 and next_month <= end:
            yield day.strftime("%Y-%m"), day, next_month
            day = next_month
        else:
            yield day.isoformat(), day, day + timedelta(days=1)
            day += timedelta(days=1)


def plan(eligibility: Path):
    raw = eligibility.read_bytes()
    if source.sha(raw) != WINDOWS_SHA:
        raise ValueError("eligibility receipt fingerprint mismatch")
    for row in json.loads(raw)["windows"]:
        symbol = row["symbol"]
        if symbol in SYMBOLS:
            start = date.fromisoformat(row["hypothetical_hourly_inputs_utc"][0][:10])
            end = date.fromisoformat(row["roster_utc"][1])
            for period, first, last in periods(start, end):
                for kind in KINDS:
                    url = kline_file_url("um", symbol, "1m", period).replace("/klines/", f"/{kind}/")
                    yield symbol, kind, first, last, url


def download(client, url: str, allowed: set[str]):
    if url not in allowed:
        raise ValueError("unexpected archive URL")
    max_size = 2048 if url.endswith(".CHECKSUM") else 8_000_000
    with client.stream("GET", url, follow_redirects=False) as response:
        if response.status_code != 200:
            return response.status_code, b""
        body = bytearray()
        for chunk in response.iter_bytes(65536):
            body.extend(chunk)
            if len(body) > max_size:
                raise ValueError("oversized archive response")
        return response.status_code, bytes(body)


def stage(eligibility: Path, output: Path):
    output = output.resolve()
    if any((p / ".git").exists() for p in (output, *output.parents)):
        raise ValueError("staging requires an external directory")
    output.mkdir(parents=True, exist_ok=True)
    requests = list(plan(eligibility))
    allowed = {u + suffix for *_, u in requests for suffix in ("", ".CHECKSUM")}
    entries, gaps = [], []
    with httpx.Client(timeout=40.0) as client:
        for symbol, kind, first, last, url in requests:
            name = url.rsplit("/", 1)[1]
            folder = output / kind
            folder.mkdir(exist_ok=True)
            try:
                archive, receipt = folder / name, folder / (name + ".json")
                if receipt.exists():
                    record = json.loads(receipt.read_bytes())
                    if (record["url"] != url or source.sha(archive.read_bytes()) != record["source_sha256"]
                            or source.sha((folder / record["partition"]).read_bytes()) != record["sha256"]):
                        raise ValueError("staged fingerprint changed")
                else:
                    body = verified_zip(lambda u: download(client, u, allowed), url)
                    table = norm._read_bar_csv(body, name.removesuffix(".zip") + ".csv")
                    ts = table["ts"].to_numpy()
                    lo, hi = (first-EPOCH).days * DAY_MS, (last-EPOCH).days * DAY_MS
                    if not np.array_equal(ts, np.arange(lo, hi, MINUTE_MS, dtype=np.int64)):
                        raise ValueError("archive minute clock mismatch")
                    a = {col: table[col].to_numpy() for col in table.column_names}
                    if (not all(np.isfinite(values).all() for values in a.values())
                            or not np.all(a["exchange_close_ms"] == ts + MINUTE_MS - 1)
                            or np.any(a["low"] <= 0)
                            or np.any(a["high"] < np.maximum(a["open"], a["close"]))
                            or np.any(a["low"] > np.minimum(a["open"], a["close"]))
                            or np.any(a["volume"] < a["taker_buy_volume"])
                            or np.any(a["taker_buy_volume"] < 0)):
                        raise ValueError("archive minute quality mismatch")
                    file = name.removesuffix(".zip") + ".parquet"
                    raw_sha = source.sha(body)
                    record = dict(symbol=symbol, kind=kind, url=url, retrieved_utc=source.utc_now(),
                                  start_ms=lo, end_exclusive_ms=hi, rows=len(table), partition=file,
                                  eligibility_sha256=WINDOWS_SHA, source_sha256=raw_sha,
                                  zero_volume_minutes=int(np.count_nonzero(a["volume"] == 0)),
                                  available_at="UNOBSERVED", pit_qualification="UNPROVEN")
                    source.save_new(archive, body)
                    table = table.replace_schema_metadata({k: str(v) for k, v in record.items()})
                    with (folder / file).open("xb") as fh:
                        pq.write_table(table, fh, row_group_size=1440, compression="zstd")
                    record["sha256"] = source.sha((folder / file).read_bytes())
                    source.save_new(receipt, source.json_bytes(record))
                entries.append(record)
            except (OSError, ValueError, httpx.HTTPError) as exc:
                gaps.append({"symbol": symbol, "kind": kind, "url": url, "error": str(exc)})
    result = dict(schema="cs_mapt_staged_minutes/1", entries=entries, gaps=gaps,
                  eligibility_sha256=WINDOWS_SHA, research_trial=False, qualification="STAGED_ONLY")
    path = output / "manifest.json"
    if path.exists():
        if json.loads(path.read_bytes()) != result:
            raise ValueError("sealed manifest differs, stage into a fresh version")
    else:
        source.save_new(path, source.json_bytes(result))
    print(len(entries), "partitions", sum(x["rows"] for x in entries), "rows", len(gaps), "gaps",
          source.sha(path.read_bytes()))
    return result


def stage_funding(eligibility: Path, output: Path) -> dict:
    """Observe official exact-month events. A separate calendar is still required."""
    from datetime import datetime, timezone

    output = output.resolve()
    if any((p / ".git").exists() for p in (output, *output.parents)):
        raise ValueError("funding staging requires an external directory")
    entries, gaps = [], []
    bounds = {}
    output.mkdir(exist_ok=False)
    for symbol, kind, start, end, _ in plan(eligibility):
        if kind == "klines":
            lo, hi = (start-EPOCH).days * DAY_MS, (end-EPOCH).days * DAY_MS
            a, b = bounds.get(symbol, (lo, hi))
            bounds[symbol] = (min(a, lo), max(b, hi))
    requests = [(s, a, min(a + 30*DAY_MS, hi)) for s, (lo, hi) in bounds.items()
                for a in range(lo, hi, 30*DAY_MS)]
    with httpx.Client(timeout=30) as client:
        for symbol, lo, hi in requests:
            url = ("https://fapi.binance.com/fapi/v1/fundingRate"
                   f"?symbol={symbol}&startTime={lo}&endTime={hi-1}&limit=1000")
            try:
                code, body = download(client, url, {url})
                if code != 200:
                    gaps.append({"url": url, "http": code})
                    if code in (418, 429):
                        break
                    continue
                rows = json.loads(body)
                source.validate_funding(rows, symbol, lo, hi)
                if not rows:
                    gaps.append({"url": url, "reason": "NO_OBSERVATION"})
                name = f"{symbol}-{lo}-{hi}.json"
                source.save_new(output / name, body)
                entries.append(dict(symbol=symbol, url=url, file=name, sha256=source.sha(body), rows=len(rows),
                                    start_ms=lo, end_exclusive_ms=hi,
                                    retrieved_at=datetime.now(timezone.utc).isoformat()))
            except (OSError, ValueError, httpx.HTTPError) as exc:
                gaps.append({"url": url, "reason": str(exc)})
    result = dict(schema="cs_mapt_staged_funding/1", entries=entries, gaps=gaps,
                  eligibility_sha256=WINDOWS_SHA, calendar_status="UNPROVEN",
                  publication_status="UNOBSERVED", trial_count=0)
    body = source.json_bytes(result)
    source.save_new(output / "manifest.json", body)
    print(source.sha(body), len(entries), sum(x["rows"] for x in entries), len(gaps))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("eligibility", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.eligibility, args.output)

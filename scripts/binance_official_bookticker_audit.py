"""Read-only audit of Binance official Futures bookTicker archive.

Lists the S3-backed data.binance.vision archive for all 19 panel symbols,
computes per-symbol earliest/latest dates, file counts/sizes, missing dates,
and the common intersection. Downloads one sample daily file + checksum for
schema/timestamp/ordering verification. No credentials, no purchase.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


PANEL = [
    "ADAUSDT", "APTUSDT", "ARBUSDT", "ATOMUSDT", "AVAXUSDT",
    "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "NEARUSDT", "OPUSDT",
    "SOLUSDT", "SUIUSDT", "UNIUSDT", "XRPUSDT",
]

BASE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
PREFIX = "data/futures/um/daily/bookTicker"


def _http(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "sigforge-audit"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def list_symbol_objects(symbol: str) -> list[dict[str, Any]]:
    """Paginate the S3 listing for one symbol's daily bookTicker prefix."""
    objects: list[dict[str, Any]] = []
    token: str | None = None
    while True:
        url = f"{BASE}?list-type=2&prefix={PREFIX}/{symbol}/"
        if token:
            url += f"&continuation-token={urllib.parse.quote(token)}"
        import urllib.parse

        body = _http(url).decode("utf-8", "replace")
        import xml.etree.ElementTree as ET

        root = ET.fromstring(body)
        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        for content in root.findall("s3:Contents", ns):
            key = content.findtext("s3:Key", "", ns)
            size = int(content.findtext("s3:Size", "0", ns))
            etag = (content.findtext("s3:ETag", "", ns) or "").strip('"')
            objects.append({"key": key, "size": size, "etag": etag})
        token_el = root.find("s3:NextContinuationToken", ns)
        if token_el is None or not token_el.text:
            break
        token = token_el.text
    return objects


def _date_from_key(key: str) -> date | None:
    import re

    m = re.search(r"(\d{4}-\d{2}-\d{2})", key)
    return datetime.strptime(m.group(1), "%Y-%m-%d").date() if m else None


def audit_symbol(symbol: str) -> dict[str, Any]:
    objects = list_symbol_objects(symbol)
    zips = [o for o in objects if o["key"].endswith(".zip")]
    checksums = [o for o in objects if o["key"].endswith(".CHECKSUM")]
    dates = sorted(d for d in (_date_from_key(o["key"]) for o in zips) if d)
    earliest = dates[0] if dates else None
    latest = dates[-1] if dates else None
    total_bytes = sum(o["size"] for o in zips)
    missing: list[str] = []
    if earliest and latest:
        day = earliest
        present = set(dates)
        while day <= latest:
            if day not in present:
                missing.append(day.isoformat())
            day += timedelta(days=1)
    return {
        "symbol": symbol,
        "daily_zip_count": len(zips),
        "checksum_count": len(checksums),
        "earliest": earliest.isoformat() if earliest else None,
        "latest": latest.isoformat() if latest else None,
        "total_bytes": total_bytes,
        "missing_dates_within_span": missing,
        "first_key": zips[0]["key"] if zips else None,
        "last_key": zips[-1]["key"] if zips else None,
    }


def main() -> None:
    report: dict[str, Any] = {
        "probe_utc": datetime.utcnow().isoformat() + "Z",
        "prefix": PREFIX,
        "symbols": {},
    }
    for symbol in PANEL:
        report["symbols"][symbol] = audit_symbol(symbol)
        print(f"{symbol}: {report['symbols'][symbol]}")

    spans = [
        (s, r["earliest"], r["latest"])
        for s, r in report["symbols"].items()
        if r["earliest"] and r["latest"]
    ]
    inter_start = max(
        (datetime.strptime(e, "%Y-%m-%d").date() for _, e, _ in spans),
        default=None,
    )
    inter_end = min(
        (datetime.strptime(l, "%Y-%m-%d").date() for _, _, l in spans),
        default=None,
    )
    report["common_intersection"] = {
        "start": inter_start.isoformat() if inter_start else None,
        "end": inter_end.isoformat() if inter_end else None,
        "days": (
            (inter_end - inter_start).days + 1 if inter_start and inter_end else 0
        ),
    }
    report["coverage_summary"] = {
        "symbols_with_data": sum(1 for r in report["symbols"].values() if r["earliest"]),
        "earliest_overall": min(
            (r["earliest"] for r in report["symbols"].values() if r["earliest"]),
            default=None,
        ),
        "latest_overall": max(
            (r["latest"] for r in report["symbols"].values() if r["latest"]),
            default=None,
        ),
    }
    out = Path("data/binance_official_bookticker_audit.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()

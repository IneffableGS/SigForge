"""Isolated evidence recovery for the audited development interval. No return experiment."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from sigforge.layer1_data.sources.binance_vision import kline_file_url, monthly_file_url, verified_zip
from sigforge.layer1_data.sources.vision_minute_klines import months

START, END = 1761523200000, 1793491200000
REVIEW = Path(__file__).resolve().parents[2] / "docs/audits/2026-12-20-cs-mapt-candidate-review.json"
REVIEW_SHA = "3084c1d1e7233169d53286de5286eae27b99a83591637549068cb65f3e85b8bb"


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@lru_cache(maxsize=1)
def symbols() -> tuple[str, ...]:
    source = REVIEW.read_bytes().replace(b"\r\n", b"\n")
    if sha(source) != REVIEW_SHA:
        raise ValueError("review fingerprint changed")
    check = json.loads(source)["schema_checks"]
    if (check["start_inclusive_ms"], check["end_exclusive_ms"]) != (START, END):
        raise ValueError("not the audited range")
    return tuple(sorted(check["minutes"]))


@lru_cache(maxsize=1)
def periods() -> tuple[str, ...]:
    # Never request the October 2025 monthly file. Five daily files cover the partial month.
    return tuple(f"2025-10-{d}" for d in range(27, 32)) + tuple(months("2025-11-01", "2026-10-31"))


def minute_url(symbol: str, period: str) -> str:
    if symbol not in symbols() or period not in periods():
        raise ValueError("outside development scope")
    return kline_file_url("um", symbol, "1m", period)


def funding_url(symbol: str, lo: int, hi: int) -> str:
    if (symbol not in symbols() or type(lo) is not int or type(hi) is not int
            or not START <= lo < hi <= END):
        raise ValueError("outside development scope")
    # The exchange's endTime is inclusive.
    return (f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={symbol}"
            f"&startTime={lo}&endTime={hi - 1}&limit=1000")


def validate_funding(items: list[dict], symbol: str, lo: int, hi: int) -> None:
    if not isinstance(items, list) or len(items) >= 1000:
        raise ValueError("unexpected or truncated funding response")
    previous = lo - 1
    for item in items:
        if (not isinstance(item, dict) or item.get("symbol") != symbol
                or item.get("rateType", "Regular") != "Regular"):
            raise ValueError("wrong instrument or rate type")
        t = item.get("fundingTime")
        if type(t) is not int or not lo <= t < hi or t <= previous:
            raise ValueError("invalid time or order in funding response")
        previous = t
        for field in ("fundingRate", "markPrice"):
            v = item.get(field)
            if not isinstance(v, str):
                raise ValueError(f"missing decimal {field}")
            try:
                x = Decimal(v)
            except ArithmeticError as exc:
                raise ValueError(f"invalid {field}") from exc
            if not x.is_finite() or (field == "markPrice" and x <= 0):
                raise ValueError(f"invalid {field}")


def save_new(path: Path, body: bytes) -> None:
    with path.open("xb") as fh:
        fh.write(body)


def json_bytes(data) -> bytes:
    return (json.dumps(data, allow_nan=False, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def cached(root: Path, name: str, url: str, fetch) -> dict:
    raw, receipt = root / name, root / (name + ".receipt.json")
    if raw.is_symlink() or receipt.is_symlink():
        raise ValueError("unsafe cache path")
    if receipt.exists() or raw.exists():
        if not receipt.is_file() or not raw.is_file():
            raise ValueError("incomplete cache, retain and use a fresh directory")
        rec = json.loads(receipt.read_bytes())
        if (rec["url"] != url or rec["file"] != name or rec["source_scope"] != REVIEW_SHA
                or rec["sha256"] != sha(raw.read_bytes())):
            raise ValueError("cache fingerprint mismatch")
        return rec
    body, meta = fetch()
    record = dict(file=name, url=url, bytes=len(body), sha256=sha(body), source_scope=REVIEW_SHA,
                  retrieved_at=utc_now(), **meta)
    save_new(raw, body)
    save_new(receipt, json_bytes(record))
    return record


def funding_page(root: Path, symbol: str, lo: int, hi: int, get) -> dict:
    url = funding_url(symbol, lo, hi)

    def fetch():
        status, body = get(url)
        if status != 200:
            raise OSError(f"funding HTTP {status}")
        items = json.loads(body)
        validate_funding(items, symbol, lo, hi)
        return body, dict(rows=len(items), start_ms=lo, end_exclusive_ms=hi, symbol=symbol)

    return cached(root, f"{symbol}-funding-{lo}-{hi}.json", url, fetch)


def minute_zip(root: Path, symbol: str, period: str, get) -> dict:
    return _verified_archive(root, symbol, period, minute_url(symbol, period), get)


VALUATIONS = ("markPriceKlines", "indexPriceKlines")
VALUATION_DAY = "2026-06-29"


def valuation_url(kind: str, symbol: str, period: str) -> str:
    if kind not in VALUATIONS:
        raise ValueError("unknown valuation series")
    if period == VALUATION_DAY and symbol in symbols():
        return kline_file_url("um", symbol, "1m", period).replace("/klines/", f"/{kind}/")
    return minute_url(symbol, period).replace("/klines/", f"/{kind}/")


def valuation_zip(root: Path, kind: str, symbol: str, period: str, get) -> dict:
    return _verified_archive(root, symbol, period, valuation_url(kind, symbol, period), get)


def interval_url(symbol: str, period: str) -> str:
    if symbol not in symbols() or period not in periods() or len(period) != 7:
        raise ValueError("only complete audited funding months")
    return monthly_file_url("fundingRate", symbol, period)


def _verified_archive(root: Path, symbol: str, period: str, url: str, get) -> dict:
    import io
    import zipfile

    name = url.rsplit("/", 1)[1]

    def fetch():
        checksum = []

        def capture(key):
            status, body = get(key)
            if key.endswith(".CHECKSUM"):
                checksum.append(body)
            return status, body

        body = verified_zip(capture, url)
        member = name.removesuffix(".zip") + ".csv"
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            if z.namelist() != [member] or not 0 < z.getinfo(member).file_size <= 32_000_000:
                raise ValueError("unsafe or unexpected member")
        parts = checksum[0].decode("ascii").split()
        if len(parts) > 1 and parts[1].lstrip("*") != name:
            raise ValueError("wrong checksum name")
        return body, dict(symbol=symbol, period=period, checksum_sha256=sha(checksum[0]),
                          verified_sha256=parts[0].lower(), member=member)

    return cached(root, name, url, fetch)


def funding_chunks() -> tuple[tuple[int, int], ...]:
    step = 74 * 86_400_000
    return tuple((t, min(t + step, END)) for t in range(START, END, step))


@lru_cache(maxsize=1)
def _allowed_urls() -> frozenset[str]:
    urls = {funding_url(s, lo, hi) for s in symbols() for lo, hi in funding_chunks()}
    for s in symbols():
        for kind in VALUATIONS:
            daily = valuation_url(kind, s, VALUATION_DAY)
            urls.update((daily, daily + ".CHECKSUM"))
        for p in periods():
            url = minute_url(s, p)
            urls.update((url, url + ".CHECKSUM"))
            for kind in VALUATIONS:
                url = valuation_url(kind, s, p)
                urls.update((url, url + ".CHECKSUM"))
            if len(p) == 7:
                url = interval_url(s, p)
                urls.update((url, url + ".CHECKSUM"))
    return frozenset(urls)


def bounded_get(client, url: str) -> tuple[int, bytes]:
    """No account endpoints, redirects, unbounded downloads or retries on client/rate errors."""
    import httpx

    if url not in _allowed_urls():
        raise ValueError("destination outside audited source list")
    limit = 2048 if url.endswith(".CHECKSUM") else (8_000_000 if url.endswith(".zip") else 600_000)
    for attempt in range(4):
        try:
            with client.stream("GET", url, follow_redirects=False) as resp:
                code = resp.status_code
                if 300 <= code < 400:
                    raise ValueError("redirect refused")
                if code == 200:
                    data = bytearray()
                    for chunk in resp.iter_bytes(65536):
                        if len(data) + len(chunk) > limit:
                            raise ValueError("oversized response")
                        data.extend(chunk)
                    return code, bytes(data)
                if code < 500 or attempt == 3:
                    return code, b""
        except httpx.TransportError:
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def new_destination(root: Path) -> Path:
    path = root.resolve()
    if path != root.absolute() or any((p / ".git").exists() for p in (path, *path.parents)):
        raise ValueError("recovery requires an external path without symlinks")
    if path.exists():
        allowed = {url.rsplit("/", 1)[1] for url in _allowed_urls() if url.endswith(".zip")}
        allowed.update(f"{s}-funding-{a}-{b}.json" for s in symbols() for a, b in funding_chunks())
        allowed.update({f + ".receipt.json" for f in allowed})
        if any(p.name not in allowed or p.is_symlink() or not p.is_file() for p in path.iterdir()):
            raise ValueError("unrelated destination")
    else:
        path.mkdir()
    return path


def _offline(url: str):
    raise FileNotFoundError(f"missing offline source {url}")


def source_index(root: Path, *, get=_offline) -> dict:
    """Hash the input bytes, independent of the retrieval date. Network use is explicit."""
    receipts = []
    for s in symbols():
        for lo, hi in funding_chunks():
            rec = funding_page(root, s, lo, hi, get)
            if (rec["symbol"], rec["start_ms"], rec["end_exclusive_ms"]) != (s, lo, hi):
                raise ValueError("funding metadata mismatch")
            receipts.append(rec)
        for p in periods():
            rec = minute_zip(root, s, p, get)
            if (rec["symbol"], rec["period"], rec["verified_sha256"]) != (s, p, rec["sha256"]):
                raise ValueError("archive metadata mismatch")
            receipts.append(rec)
    return _index("cs_mapt_public_sources/1", receipts)


def interval_index(root: Path, *, get=_offline) -> dict:
    """Keep published settlement intervals independent of the REST mark-price receipts."""
    receipts = []
    for s in symbols():
        for p in periods():
            if len(p) != 7:
                continue
            rec = _verified_archive(root, s, p, interval_url(s, p), get)
            if (rec["symbol"], rec["period"], rec["verified_sha256"]) != (s, p, rec["sha256"]):
                raise ValueError("funding archive metadata mismatch")
            receipts.append(rec)
    return _index("cs_mapt_intervals/1", receipts)


def valuation_index(root: Path, kind: str, *, get=_offline, supplement: bool = False) -> dict:
    records = []
    for s in symbols():
        for p in ((VALUATION_DAY,) if supplement else periods()):
            rec = valuation_zip(root, kind, s, p, get)
            if (rec["symbol"], rec["period"], rec["verified_sha256"]) != (s, p, rec["sha256"]):
                raise ValueError("valuation archive metadata mismatch")
            records.append(rec)
    label = kind + ("_supplement" if supplement else "")
    return _index(f"cs_mapt_{label}/1", records)


def _index(schema: str, receipts: list[dict]) -> dict:
    by_key = {r["file"]: r["sha256"] for r in receipts}
    return dict(schema=schema, scope=REVIEW_SHA, files=receipts,
                content_sha256=sha(json_bytes(by_key)), receipts_sha256=sha(json_bytes(receipts)))


def acquire(root: Path, *, intervals: bool = False, valuation: str | None = None,
            supplement: bool = False) -> dict:
    """Explicit public recovery. Existing receipt pairs are verified and skipped."""
    import httpx
    from functools import partial
    from sigforge.core.config.proxy import apply_data_proxy
    from sigforge.core.config.settings import load_sigforge_settings

    if (supplement and not valuation) or (valuation is not None and (intervals or valuation not in VALUATIONS)):
        raise ValueError("choose exactly one source family")
    output = new_destination(root)
    apply_data_proxy(load_sigforge_settings("config"))
    with httpx.Client(timeout=32, follow_redirects=False) as client:
        if valuation is not None:
            return valuation_index(output, valuation, get=partial(bounded_get, client), supplement=supplement)
        load = interval_index if intervals else source_index
        return load(output, get=partial(bounded_get, client))

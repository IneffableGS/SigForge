"""Versioned mark and index OHLC only. Never replace settlement or execution prices."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pyarrow as pa

from scripts.research import normalize_mapt_data as norm
from scripts.research import recover_mapt_sources as src
from sigforge.indicators.series import MINUTE_MS

FUNDING_SHA = "4c725e309779a4b62023f0aad69512e02160a7484109e729f171e5bece1e3b15"
FIELDS = ("ts", "open", "high", "low", "close", "exchange_close_ms", "symbol")


def _verify(body: bytes, symbol: str, period: str, kind: str, receipt: dict) -> None:
    url = src.valuation_url(kind, symbol, period)
    digest = src.sha(body)
    expected = dict(file=url.rsplit("/", 1)[1], symbol=symbol, period=period, url=url,
                    source_scope=src.REVIEW_SHA, sha256=digest, verified_sha256=digest, bytes=len(body))
    if any(receipt.get(k) != val for k, val in expected.items()):
        raise ValueError("valuation receipt mismatch")


def read_valuation_zip(body: bytes, symbol: str, period: str, kind: str, receipt: dict, *,
                       supplement: tuple[bytes, dict] | None = None) -> pa.Table:
    _verify(body, symbol, period, kind, receipt)
    # Same ZIP names and header as trades. A count of valuation samples is not a trade count.
    extra = {}
    if supplement is None:
        table = norm._bar_columns(body, symbol, period)
    else:
        if period != src.VALUATION_DAY[:7]:
            raise ValueError("unexpected supplemental period")
        data, day = supplement
        _verify(data, symbol, src.VALUATION_DAY, kind, day)
        main = norm._read_bar_csv(body, receipt["file"][:-4] + ".csv")
        fragment = norm._read_bar_csv(data, day["file"][:-4] + ".csv")
        if len(fragment) != 1440:
            raise ValueError("incomplete supplemental day")
        split = (int(src.VALUATION_DAY[-2:]) - 1) * 1440
        # No sorting, dropping duplicates, interpolating, or overwriting a single observed tick.
        merged = pa.concat_tables([main.slice(0, split), fragment, main.slice(split)])
        table = norm._validated_bars(merged, symbol, period, receipt["sha256"])
        extra[b"supplement_sha256"] = day["sha256"].encode()
    return table.select(FIELDS).replace_schema_metadata({**table.schema.metadata, **extra,
        b"price_kind": kind.encode(), b"use": b"VALUATION_ONLY"})


def mark_diagnostics(table: pa.Table, events: list[tuple[int, str]]) -> dict:
    """Compare the exact observed marks with their containing minute, outside any feature path."""
    if (table.schema.metadata or {}).get(b"price_kind") != b"markPriceKlines":
        raise ValueError("only mark bars can be compared")
    lo = table["ts"][0].as_py()
    outside = []
    previous, at_open, at_close = lo - 1, 0, 0
    for t, value in events:
        price = float(value)
        if (type(t) is not int or not previous < t < lo + len(table) * MINUTE_MS
                or not np.isfinite(price) or price <= 0):
            raise ValueError("incorrect mark or settlement key")
        previous = t
        i = (t - lo) // MINUTE_MS
        if not table["low"][i].as_py() <= price <= table["high"][i].as_py():
            outside.append(t)
        at_open += price == table["open"][i].as_py()
        at_close += price == table["close"][i].as_py()
    return dict(observed=len(events), equal_open=at_open, equal_close=at_close, outside_ohlc_ms=outside)


def _funding_inputs(funding: Path, directory: Path) -> dict:
    import json

    m = funding / "funding.json"
    if (m.resolve() != m.absolute() or directory.resolve().is_relative_to(funding.resolve())
            or not m.is_file()):
        raise ValueError("unsafe or missing funding manifest")
    body = m.read_bytes()
    if src.sha(body) != FUNDING_SHA:
        raise ValueError("settlement fingerprint changed")
    return {p["symbol"]: p for p in json.loads(body)["parts"]}


def build_valuation(raw: Path, directory: Path, kind: str, index: dict, expected: str, *,
                    funding: Path | None = None, supplement: dict | None = None,
                    supplement_sha: str | None = None) -> dict:
    if (kind not in src.VALUATIONS or index.get("content_sha256") != expected
            or index.get("schema") != f"cs_mapt_{kind}/1" or index.get("scope") != src.REVIEW_SHA
            or raw.resolve() != raw.absolute() or src.valuation_index(raw, kind) != index):
        raise ValueError("unverified valuation inputs")
    if (kind == "markPriceKlines") != (funding is not None):
        raise ValueError("settlement comparison applies only to marks")
    receipts = {p["file"]: p for p in index["files"]}
    days = {}
    if supplement is not None or supplement_sha is not None:
        if (not supplement or supplement.get("content_sha256") != supplement_sha
                or src.valuation_index(raw, kind, supplement=True) != supplement):
            raise ValueError("unverified daily supplement")
        days = {p["symbol"]: p for p in supplement["files"]}
    matches = _funding_inputs(funding, directory) if funding else {}
    if directory.exists():
        allowed = {p[:-4] + ".parquet" for p in receipts} | {"valuation.json"}
        if any(f.name not in allowed or f.is_symlink() or not f.is_file() for f in directory.iterdir()):
            raise ValueError("unrelated valuation destination")
    norm._destination(raw, directory)
    parts = []
    for symbol in src.symbols():
        events = []
        if funding:
            m = matches[symbol]
            ledger = norm.load_checked(funding / m["file"], m)
            if ledger["symbol"].unique().to_pylist() != [symbol]:
                raise ValueError("wrong settlement symbol")
            events = list(zip(ledger["funding_time"].to_pylist(), ledger["mark_price"].to_pylist(), strict=True))
        compared = 0
        for period in src.periods():
            key = f"{symbol}-1m-{period}"
            receipt = receipts[key + ".zip"]
            body = (raw / receipt["file"]).read_bytes()
            addon = None
            if days and period == src.VALUATION_DAY[:7]:
                day = days[symbol]
                addon = ((raw / day["file"]).read_bytes(), day)
            table = read_valuation_zip(body, symbol, period, kind, receipt, supplement=addon)
            checks = {}
            if funding:
                lo, hi = norm._bounds(period)
                checks = mark_diagnostics(table, [(t, v) for t, v in events if lo <= t < hi])
                compared += checks["observed"]
            rec = norm._part(directory / (key + ".parquet"), table)
            parts.append(dict(**rec, source_sha256=receipt["sha256"], symbol=symbol,
                              supplement_sha256=addon[1]["sha256"] if addon else None,
                              period=period, settlement_diagnostics=checks))
        if compared != len(events):
            raise ValueError("unmatched settlement timestamps")
        print(kind, symbol, len(parts), flush=True)
    stats = {}
    if funding:
        stats = {k: sum(p["settlement_diagnostics"][k] for p in parts)
                 for k in ("observed", "equal_open", "equal_close")}
        stats["outside_ohlc"] = sum(len(p["settlement_diagnostics"]["outside_ohlc_ms"]) for p in parts)
    result = dict(
        schema="cs_mapt_valuation/1", scope=src.REVIEW_SHA, kind=kind,
        execution="BLOCKED", returns_computed=False, funding_substitutions=0,
        start_ms=src.START, end_exclusive_ms=src.END, available_at="NOT_OBSERVED",
        source_sha256=expected, supplement_sha256=supplement_sha,
        funding_manifest_sha256=FUNDING_SHA if funding else None,
        clock="UTC_OPEN_MS", interval="1m", ids="BINANCE_USDM symbol + ts",
        arrow=pa.__version__, columns=str(table.schema.remove_metadata()),
        rows=sum(p["rows"] for p in parts), missing=0, duplicates=0, malformed=0,
        settlement_diagnostics=stats, parts=parts)
    return norm._seal(directory, "valuation.json", result)

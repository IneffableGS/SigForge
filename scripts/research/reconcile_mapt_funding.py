"""Exact keyed settlement reconciliation. No account history or return experiment."""

from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pyarrow as pa

from scripts.research import normalize_mapt_data as norm
from scripts.research import recover_mapt_sources as src
from sigforge.application.settlement_coverage import _snapshot
from sigforge.layer7_evolution.research.net_expectancy import _funding_cashflow

HOUR = 3_600_000
NOV = 1761955200000


def read_intervals(body: bytes, symbol: str, period: str) -> dict[int, tuple[int, Decimal]]:
    name = src.interval_url(symbol, period).rsplit("/", 1)[1].removesuffix(".zip") + ".csv"
    lo, hi = norm._bounds(period)
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if z.namelist() != [name] or not 0 < z.getinfo(name).file_size <= 200_000:
            raise ValueError("wrong interval archive")
        rows = csv.reader(io.StringIO(z.read(name).decode("utf8")))
        if next(rows, []) != ["calc_time", "funding_interval_hours", "last_funding_rate"]:
            raise ValueError("interval schema")
        result = {}
        prior = lo - 1
        for stamp, freq, amount in rows:
            if not stamp.isdecimal() or not freq.isdecimal():
                raise ValueError("invalid interval key")
            t, hours = int(stamp), int(freq)
            try:
                rate = Decimal(amount)
            except ArithmeticError as e:
                raise ValueError("invalid rate") from e
            if not (prior < t < hi and hours in (1, 2, 4, 8) and rate.is_finite()):
                raise ValueError("invalid interval rows")
            result[t] = hours, rate
            prior = t
    if not result:
        raise ValueError("empty interval archive")
    return result


def unit_check(item: dict, signed_unit: int) -> Decimal:
    """Two isolated arithmetic probes. Never aggregate a position or accrue an account return."""
    if type(signed_unit) is not int or signed_unit not in (-1, 1):
        raise ValueError("only unit arithmetic allowed")
    price, rate = Decimal(item["markPrice"]), Decimal(item["fundingRate"])
    expected = -signed_unit * price * rate
    t = item["fundingTime"]
    row = dict(signed_qty=signed_unit, point_value=1., mark=float(price),
               funding_rate=float(rate), cashflow_usdt=float(expected))
    # The same-time closing fill must still be charged at the old signed quantity.
    value = _funding_cashflow([row], (t,), [t - 1, t], [signed_unit, 0.], 1.)
    if not math.isclose(value, float(expected), rel_tol=1e-15):
        raise ValueError("cash flow disagreement")
    return expected


def reconcile(symbol: str, items: list[dict], rates: dict, marks: dict, intervals: dict):
    if symbol not in src.symbols() or not items:
        raise ValueError("invalid funding scope")
    for i in range(0, len(items), 500):
        src.validate_funding(items[i:i+500], symbol, src.START, src.END)
    times = [v["fundingTime"] for v in items]
    if times != sorted(set(times)) or (rates.keys() | marks.keys()) - set(times):
        raise ValueError("duplicate, unordered or omitted REST settlements")
    if set(intervals) != {t for t in times if t >= NOV}:
        raise ValueError("calendar keys disagree across sources")
    prev = None
    anomalies, gaps, rows = [], [], []
    distribution = Counter()
    for v in items:
        t = v["fundingTime"]
        price, rate = Decimal(v["markPrice"]), Decimal(v["fundingRate"])
        published = intervals.get(t)
        hours = published[0] if published else None
        if published and published[1] != rate:
            raise ValueError("archive rate conflict")
        if t in rates and Decimal(str(rates[t])) != rate:
            raise ValueError("local rate conflict")
        if t in marks:
            m = marks[t]
            src.validate_funding([m], symbol, t, t + 1)
            if Decimal(m["markPrice"]) != price or Decimal(m["fundingRate"]) != rate:
                raise ValueError("mark or rate conflict")
        if t not in rates or t not in marks:
            gap = "MISSING_RATE_AND_MARK" if t not in rates and t not in marks else (
                "MISSING_RATE" if t not in rates else "MISSING_MARK")
            gaps.append(dict(symbol=symbol, funding_time=t, gap=gap, status="RECOVERED_FROM_REST",
                             archive_confirmed=published is not None))
        # Calendar diagnostics only. Keep the exact integer key for every comparison and cash flow.
        delta = None if prev is None else t - prev
        if delta is not None and hours is not None and abs(delta - hours * HOUR) > 1000:
            anomalies.append(dict(after_ms=prev, next_ms=t, actual_gap_ms=delta, archive_hours=hours))
        if unit_check(v, 1) + unit_check(v, -1) != 0:
            raise ValueError("cash flow symmetry")
        rows.append(dict(symbol=symbol, funding_time=t, funding_rate=v["fundingRate"],
                         mark_price=v["markPrice"], archive_hours=hours, elapsed_ms=delta,
                         local_rate=t in rates, local_mark=t in marks, available_at_ms=None))
        distribution[str(hours) if published else "UNKNOWN"] += 1
        prev = t
    details = dict(rows=len(items), subminute=sum(t % 60000 != 0 for t in times),
                   original_marks=len(marks), original_rates=len(rates), duplicates=0, conflicts=0,
                   first_ms=times[0], last_ms=times[-1], signed_unit_checks=2*len(times),
                   gap_counts=dict(Counter(g["gap"] for g in gaps)), archive_hours=dict(distribution),
                   unexplained_cadence=anomalies, without_archive=distribution["UNKNOWN"],
                   independent_calendar="BLOCKED", available_at="NOT_OBSERVED")
    return rows, gaps, details


INTERVAL_SHA = "91e68e2973c5750bba409c0c1b421afc0509b6a8350cf7be2db7e2cc94d6cafd"


def checked_interval_file(db, body, symbol, period, expected_sha):
    if src.sha(body) != expected_sha:
        raise ValueError("modified interval archive")
    data = read_intervals(body, symbol, period)
    receipt = db.execute("SELECT sha256, rows FROM files WHERE kind='fundingRate' AND symbol=? AND period=?",
                         (symbol, period)).fetchall()
    if receipt != [(expected_sha, len(data))]:
        raise ValueError("local interval receipt mismatch")
    return data


def _original(conn, symbol, *, payload=False):
    field = "payload" if payload else "rate"
    rows = conn.execute(
        f"SELECT funding_time,{field} FROM funding_rates WHERE symbol=? AND funding_time>=? AND funding_time<? "
        "ORDER BY funding_time", (symbol, src.START, src.END)).fetchall()
    if len(dict(rows)) != len(rows):
        raise ValueError("duplicate local keys")
    return dict(rows), src.sha(src.json_bytes(rows))


def build_funding(data: Path, raw: Path, interval_raw: Path, directory: Path, index: dict, archives: dict) -> dict:
    if (archives.get("content_sha256") != INTERVAL_SHA or archives != src.interval_index(interval_raw)
            or directory.resolve().is_relative_to(interval_raw.resolve())):
        raise ValueError("wrong interval fingerprint or destination")
    receipts = norm._inputs(raw, directory, index)
    interval_receipts = {r["file"]: r for r in archives["files"]}
    records, gaps = [], []
    schema = pa.schema([
        ("symbol", pa.string()), ("funding_time", pa.int64()), ("funding_rate", pa.string()),
        ("mark_price", pa.string()), ("archive_hours", pa.int32()), ("elapsed_ms", pa.int64()),
        ("local_rate", pa.bool_()), ("local_mark", pa.bool_()), ("available_at_ms", pa.int64()),
    ], metadata={"scope": src.REVIEW_SHA, "market": "BINANCE_USDM", "event_time": "UTC_MS",
                 "rate_and_mark": "EXACT_DECIMAL_STRINGS", "source_sha256": norm.CONTENT,
                 "interval_sha256": INTERVAL_SHA, "use": "OBSERVED_EVENTS_ONLY"})
    with (_snapshot(data / "research/universe100/derivatives.db") as rates,
          _snapshot(data / "derivatives_history.db") as history):
        for s in src.symbols():
            events, intervals = [], {}
            for lo, hi in src.funding_chunks():
                name = f"{s}-funding-{lo}-{hi}.json"
                body = (raw / name).read_bytes()
                if src.sha(body) != receipts[name]["sha256"]:
                    raise ValueError("modified event body")
                page = json.loads(body)
                src.validate_funding(page, s, lo, hi)
                if len(page) != receipts[name]["rows"]:
                    raise ValueError("event count mismatch")
                events.extend(page)
            for period in src.periods():
                if len(period) != 7:
                    continue
                name = f"{s}-fundingRate-{period}.zip"
                intervals.update(checked_interval_file(rates, (interval_raw / name).read_bytes(), s, period,
                                                       interval_receipts[name]["sha256"]))
            ref, rate_hash = _original(rates, s)
            old, mark_hash = _original(history, s, payload=True)
            marks = {t: json.loads(payload) for t, payload in old.items()}
            rows, missing, stats = reconcile(s, events, ref, marks, intervals)
            table = pa.Table.from_pylist(rows, schema=schema)
            rec = norm._part(directory / f"{s}-funding.parquet", table)
            records.append(dict(symbol=s, **rec, audit=stats, previous_rates_sha256=rate_hash,
                                previous_marks_sha256=mark_hash))
            gaps.extend(missing)
    gap_sha = src.sha(src.json_bytes(gaps))
    totals = {k: sum(p["audit"][k] for p in records) for k in (
        "rows", "subminute", "original_marks", "original_rates", "duplicates", "conflicts", "signed_unit_checks",
        "without_archive")}
    anomalies = [dict(symbol=p["symbol"], **issue) for p in records for issue in p["audit"]["unexplained_cadence"]]
    checkpoint = dict(
        schema="cs_mapt_settlements/1", scope=src.REVIEW_SHA, rest_source_set=norm.CONTENT,
        archive_source_set=INTERVAL_SHA, columns=str(schema.remove_metadata()), arrow=pa.__version__,
        execution="BLOCKED", independent_calendar="BLOCKED", availability="NOT_OBSERVED",
        authorized_trials=0, returns_computed=False, unit="SEPARATE_SIGNED_UNIT_PROBES_NO_PORTFOLIO",
        missing_after_on_observed_keys=0, start_ms=src.START, end_exclusive_ms=src.END,
        gap_counts=dict(Counter(g["gap"] for g in gaps)), gaps_sha256=gap_sha, gaps=gaps,
        unexplained_cadence=anomalies, totals=totals, parts=records,
    )
    return norm._seal(directory, "funding.json", checkpoint)

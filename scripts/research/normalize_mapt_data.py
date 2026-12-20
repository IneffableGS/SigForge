"""Read-only reconciliation and partitioned development snapshots. No trading simulation."""

from __future__ import annotations

import calendar
import io
import math
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.csv as pcsv
import pyarrow.parquet as pq

from scripts.research import recover_mapt_sources as sources
from sigforge.application.settlement_coverage import _snapshot
from sigforge.indicators.bar_integrity import check_open_times, strict_resample_ohlcv
from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries

COLUMNS = ("open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume",
           "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore")
FIELDS = ("ts", "open", "high", "low", "close", "volume", "exchange_close_ms", "quote_volume",
          "trades", "taker_buy_volume", "taker_buy_quote_volume")
SHARED = ("ts", "open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume")


def _bounds(period: str) -> tuple[int, int]:
    if period not in sources.periods():
        raise ValueError("unapproved period")
    day = date.fromisoformat(period + "-01" if len(period) == 7 else period)
    length = calendar.monthrange(day.year, day.month)[1] if len(period) == 7 else 1
    lo = (day - date(1970, 1, 1)).days * DAY_MS
    return lo, lo + length * DAY_MS


def _bar_columns(body: bytes, symbol: str, period: str) -> pa.Table:
    member = sources.minute_url(symbol, period).rsplit("/", 1)[1].removesuffix(".zip") + ".csv"
    return _validated_bars(_read_bar_csv(body, member), symbol, period, sources.sha(body))


def _read_bar_csv(body: bytes, member: str) -> pa.Table:
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if z.namelist() != [member] or not 0 < z.getinfo(member).file_size <= 32_000_000:
            raise ValueError("member mismatch")
        data = z.read(member)
    types = {name: (pa.int64() if name in ("open_time", "close_time", "count") else pa.float64())
             for name in COLUMNS}
    table = pcsv.read_csv(pa.BufferReader(data), read_options=pcsv.ReadOptions(use_threads=False),
                         parse_options=pcsv.ParseOptions(ignore_empty_lines=False),
                         convert_options=pcsv.ConvertOptions(column_types=types))
    if tuple(table.column_names) != COLUMNS:
        raise ValueError("minute schema or count mismatch")
    if any(col.null_count for col in table.columns):
        raise ValueError("missing source field")
    return table.drop(["ignore"]).rename_columns(FIELDS)


def _validated_bars(table: pa.Table, symbol: str, period: str, source_sha: str) -> pa.Table:
    lo, hi = _bounds(period)
    if len(table) != (hi - lo) // MINUTE_MS:
        raise ValueError("minute count mismatch")
    a = {k: table[k].to_numpy() for k in FIELDS}
    t = a["ts"]
    check_open_times(t, MINUTE_MS)
    if t[0] != lo or t[-1] != hi - MINUTE_MS or np.any(a["exchange_close_ms"] != t + MINUTE_MS - 1):
        raise ValueError("wrong UTC coverage or close convention")
    if not all(np.isfinite(x).all() for x in a.values()):
        raise ValueError("nonfinite minute field")
    p0, p1 = a["open"], a["close"]
    valid = ((a["low"] > 0) & (a["low"] <= np.minimum(p0, p1)) & (a["high"] >= np.maximum(p0, p1)))
    if not valid.all():
        raise ValueError(f"invalid OHLC at {symbol} {int(t[~valid][0])}")
    return table.append_column("symbol", pa.array([symbol] * len(table))).replace_schema_metadata({
        "venue": "BINANCE_USDM", "interval": "1m", "source_sha256": source_sha,
        "clock": "UTC_OPEN_MS", "available_at": "NOT_OBSERVED", "scope": sources.REVIEW_SHA,
    })


def read_minute_zip(body: bytes, symbol: str, period: str) -> pa.Table:
    table = _bar_columns(body, symbol, period)
    a = {k: table[k].to_numpy() for k in FIELDS}
    t = a["ts"]
    base, quote, counts = a["volume"], a["quote_volume"], a["trades"]
    buy, cost = a["taker_buy_volume"], a["taker_buy_quote_volume"]
    valid = ((base >= 0) & (quote >= 0) & (counts >= 0) & ((counts == 0) == (base == 0))
             & ((base == 0) == (quote == 0)) & (buy >= 0) & (buy <= base) & (cost >= 0) & (cost <= quote)
             & ((buy == 0) == (cost == 0)))
    if not valid.all():
        raise ValueError(f"invalid market fields at {symbol} {int(t[~valid][0])}")
    return table


def as_series(table: pa.Table, minutes: int, *, require_trade: bool = True) -> OHLCVSeries:
    """Filter before bucketing. A zero-trade minute stays in raw audit data only."""
    if not len(table) or len(table["symbol"].unique()) != 1 or minutes not in (1, 15, 60, 240, 1440):
        raise ValueError("expected one symbol and a supported clock")
    keep = table["trades"].to_numpy() > 0 if require_trade else slice(None)
    values = {key: table[key].to_numpy()[keep] for key in SHARED}
    if any(not np.isfinite(v).all() for v in values.values()):
        raise ValueError("missing value at resampling")
    series = OHLCVSeries(**values)
    return series if minutes == 1 else strict_resample_ohlcv(series, minutes).series


def checked_days(table: pa.Table) -> list[tuple]:
    """Cross-check exchange daily figures with all minutes, even those with zero trades."""
    series = as_series(table, 1440, require_trade=False)
    if len(series) * 1440 != len(table):
        raise ValueError("incomplete source day")
    counts = table["trades"].to_numpy().reshape(-1, 1440).sum(axis=1)
    quotes = table["taker_buy_quote_volume"].to_numpy().reshape(-1, 1440).sum(axis=1)
    return [(datetime.fromtimestamp(int(t) / 1000, timezone.utc).date().isoformat(),
             float(series.open[i]), float(series.high[i]), float(series.low[i]), float(series.close[i]),
             float(series.volume[i]), float(series.quote_volume[i]), int(counts[i]),
             float(series.taker_buy_volume[i]), float(quotes[i])) for i, t in enumerate(series.ts)]


def persist(path: Path, table: pa.Table) -> dict:
    with path.open("xb") as output:
        pq.write_table(table, output, row_group_size=1440, compression="zstd", compression_level=3)
    record = {"file": path.name, "rows": len(table), "sha256": sources.sha(path.read_bytes()),
              "bytes": path.stat().st_size}
    if not table.equals(load_checked(path, record), check_metadata=True):
        raise ValueError("Parquet round-trip changed data")
    return record


def load_checked(path: Path, record: dict) -> pa.Table:
    if path.is_symlink() or path.name != record["file"]:
        raise ValueError("snapshot partition identity")
    data = path.read_bytes()
    if sources.sha(data) != record["sha256"]:
        raise ValueError("snapshot fingerprint mismatch")
    table = pq.ParquetFile(pa.BufferReader(data)).read(use_threads=False)
    if len(table) != record["rows"] or table.schema.metadata.get(b"scope") != sources.REVIEW_SHA.encode():
        raise ValueError("wrong scope or count")
    return table


# The bytes pinned at recovery, independent of path, retrieval time and transport.
CONTENT = "73e285d9e0f443492ea5409cc94d751cef203dd996fe7ad75b9706477610cf9a"
CLOCKS = {"15m": 15, "1h": 60, "4h": 240, "1d": 1440}
DAILY = ("day", "open", "high", "low", "close", "volume", "quote_volume", "trades",
         "taker_buy_volume", "taker_buy_quote_volume")


def check_sources(table: pa.Table, old_minutes, daily: list[tuple]) -> dict:
    dtype = np.dtype([(name, "<i8" if name == "ts" else "<f8") for name in SHARED])
    ref = np.fromiter(old_minutes, dtype=dtype)
    if len(ref) != len(table):
        raise ValueError("minute count mismatch")
    for k in SHARED:
        used = ~np.isnan(ref[k]) if k == "taker_buy_volume" else slice(None)
        if not np.array_equal(ref[k][used], table[k].to_numpy()[used]):
            raise ValueError(f"source mismatch {k}")
    rows = checked_days(table)
    if len(rows) != len(daily):
        raise ValueError("daily count mismatch")
    max_rel = 0.
    for actual, expected in zip(rows, daily, strict=True):
        if actual[:5] != expected[:5] or actual[7] != expected[7]:
            raise ValueError(f"daily OHLC or trade count mismatch {actual[0]}")
        for j in (5, 6, 8, 9):
            a, b = actual[j], expected[j]
            # Float64 daily sums only. Keys, prices, per-minute fields and counts match exactly.
            if b is None or not math.isfinite(b) or not math.isclose(a, b, rel_tol=1e-13, abs_tol=0):
                raise ValueError(f"daily volume mismatch {DAILY[j]} {actual[0]}")
            if b:
                max_rel = max(max_rel, abs(a-b)/abs(b))
    excluded = table["ts"].to_numpy()[table["trades"].to_numpy() == 0]
    complete = {}
    for key, minutes in CLOCKS.items():
        bars = as_series(table, minutes)
        if len(bars) and (not np.isfinite(bars.taker_buy_volume).all() or
                          np.any(bars.taker_buy_volume > bars.volume)):
            raise ValueError(f"invalid resampled flow {key}")
        complete[key] = len(bars)
    return dict(recovered_taker=int(np.isnan(ref["taker_buy_volume"]).sum()),
                reference_sha256=sources.sha(ref.tobytes()), daily_sha256=sources.sha(sources.json_bytes(daily)),
                daily_ok=len(rows), max_relative_daily_sum_error=max_rel, excluded_open_ms=excluded.tolist(),
                fields_verified={k: len(table) for k in ("trades", "taker_buy_volume", "taker_buy_quote_volume")},
                complete_buckets=complete)


def _inputs(raw: Path, directory: Path, index: dict) -> dict:
    if (index.get("scope") != sources.REVIEW_SHA or index.get("content_sha256") != CONTENT
            or sources.source_index(raw) != index):
        raise ValueError("wrong raw source scope or fingerprint")
    _destination(raw, directory)
    return {r["file"]: r for r in index["files"]}


def _destination(raw: Path, directory: Path) -> None:
    dest = directory.resolve()
    if (directory.absolute() != dest or dest == raw.resolve() or raw.resolve() in dest.parents
            or any((p / ".git").exists() for p in (dest, *dest.parents))):
        raise ValueError("use an isolated external artifact location")
    dest.mkdir(exist_ok=True)


def _part(path: Path, table: pa.Table) -> dict:
    # Interrupted builds always repeat source checks. A different or partial file is never replaced.
    if not path.exists():
        return persist(path, table)
    if path.is_symlink():
        raise ValueError("unsafe partition")
    record = dict(file=path.name, rows=len(table), bytes=path.stat().st_size,
                  sha256=sources.sha(path.read_bytes()))
    if not table.equals(load_checked(path, record), check_metadata=True):
        raise ValueError("existing partition does not match source")
    return record


def _seal(directory: Path, name: str, result: dict) -> dict:
    path = directory / name
    data = sources.json_bytes(result)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError("immutable manifest differs")
    else:
        sources.save_new(path, data)
    return result


def build_minutes(data: Path, raw: Path, directory: Path, index: dict) -> dict:
    files = _inputs(raw, directory, index)
    parts = []
    with (_snapshot(data / "research/studies/minute_klines.db") as minutes,
          _snapshot(data / "research/universe100/perp_daily_ohlc.db") as days):
        for s in sources.symbols():
            for period in sources.periods():
                lo, hi = _bounds(period)
                name = f"{s}-1m-{period}.zip"
                body = (raw / name).read_bytes()
                if sources.sha(body) != files[name]["sha256"]:
                    raise ValueError("archive changed")
                table = read_minute_zip(body, s, period)
                if len(period) == 7:
                    receipt = minutes.execute(
                        "SELECT sha256,rows,stored,malformed FROM files WHERE symbol=? AND period=?",
                        (s, period)).fetchall()
                    if receipt != [(files[name]["sha256"], len(table), len(table), 0)]:
                        raise ValueError("local monthly receipt mismatch")
                old = minutes.execute(
                    "SELECT ts,open,high,low,close,volume,quote_volume,taker_buy_volume FROM klines_1m "
                    "WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts", (s, lo, hi))
                daily = days.execute(
                    "SELECT day,open,high,low,close,volume,quote_volume,trades,taker_buy_volume,"
                    "taker_buy_quote_volume FROM daily_ohlc WHERE symbol=? AND day>=? AND day<? ORDER BY day",
                    (s, *(datetime.fromtimestamp(t/1000, timezone.utc).date().isoformat() for t in (lo, hi))),
                ).fetchall()
                stats = check_sources(table, old, daily)
                rec = _part(directory / f"{s}-1m-{period}.parquet", table)
                parts.append(dict(**rec, source_sha256=files[name]["sha256"], symbol=s,
                                  period=period, monthly_receipt_checked=len(period) == 7, **stats))
            print("minute checks", s, len(parts), flush=True)
    rows = sum(p["rows"] for p in parts)
    if rows != len(sources.symbols()) * (sources.END - sources.START) // MINUTE_MS:
        raise ValueError("minute scope incomplete")
    result = dict(
        schema="cs_mapt_minutes/1", source_sha256=CONTENT, scope=sources.REVIEW_SHA,
        start_ms=sources.START, end_exclusive_ms=sources.END, columns=str(table.schema.remove_metadata()),
        arrow=pa.__version__, ids="BINANCE_USDM symbol + ts (UTC open ms)", available_at="NOT_OBSERVED",
        observation="FINAL_HISTORICAL_VINTAGE", execution="BLOCKED", returns_computed=False,
        rows=rows, duplicates=0, malformed=0, missing=0, mismatched_minutes=0,
        recovered_taker=sum(p["recovered_taker"] for p in parts),
        daily_ok=sum(p["daily_ok"] for p in parts), max_relative_daily_sum_error=max(
            p["max_relative_daily_sum_error"] for p in parts),
        complete_buckets={k: sum(p["complete_buckets"][k] for p in parts) for k in CLOCKS},
        zero_trade_minutes={p["symbol"] + "/" + p["period"]: p["excluded_open_ms"]
                            for p in parts if p["excluded_open_ms"]},
        parts=parts,
    )
    return _seal(directory, "minutes.json", result)

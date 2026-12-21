"""Repair only verified missing June mark minutes in the AVAX/FET staging version."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from scripts.research import normalize_mapt_data as norm
from scripts.research import recover_mapt_sources as source
from scripts.research import stage_mapt_increment as stage
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer1_data.sources.binance_vision import kline_file_url, verified_zip

START = int(datetime(2026, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)
END = START + 30 * DAY_MS
KIND = "markPriceKlines"


def url_for(symbol: str, period: str) -> str:
    if symbol not in stage.SYMBOLS or (period != "2026-06" and not period.startswith("2026-06-")):
        raise ValueError("mark repair scope")
    return kline_file_url("um", symbol, "1m", period).replace("/klines/", f"/{KIND}/")


def repair(parent: Path, out: Path) -> dict:
    parent, out = parent.resolve(strict=True), out.resolve()
    if parent == out or any((p / ".git").exists() for p in (out, *out.parents)):
        raise ValueError("repair requires a fresh external directory")
    manifest = (parent / "manifest.json").read_bytes()
    if json.loads(manifest)["eligibility_sha256"] != stage.WINDOWS_SHA:
        raise ValueError("wrong parent version")
    out.mkdir(exist_ok=False)
    records = []
    with httpx.Client(timeout=40) as client:
        for symbol in stage.SYMBOLS:
            sources = []

            def read(url: str):
                body = verified_zip(lambda u: stage.download(client, u, {url, url+".CHECKSUM"}), url)
                name = url.rsplit("/", 1)[1]
                table = norm._read_bar_csv(body, name.removesuffix(".zip") + ".csv")
                source.save_new(out / name, body)
                sources.append({"url": url, "sha256": source.sha(body)})
                ts = table["ts"].to_numpy()
                if len(np.unique(ts)) != len(ts) or np.any(ts % MINUTE_MS):
                    raise ValueError("duplicate or invalid exchange minutes")
                return table

            table = read(url_for(symbol, "2026-06"))
            expected = np.arange(START, END, MINUTE_MS)
            observed = table["ts"].to_numpy()
            if np.any((observed < START) | (observed >= END)):
                raise ValueError("archive outside June")
            missing = np.setdiff1d(expected, observed, assume_unique=True)
            parts = [table]
            days = sorted({datetime.fromtimestamp(int(t) / 1000, timezone.utc).date().isoformat() for t in missing})
            for day in days:
                daily = read(url_for(symbol, day))
                parts.append(daily.filter(pc.is_in(daily["ts"], value_set=pa.array(missing))))
            merged = pa.concat_tables(parts).sort_by("ts")
            if (not np.array_equal(merged["ts"].to_numpy(), expected)
                    or not np.array_equal(merged["exchange_close_ms"].to_numpy(), expected + MINUTE_MS - 1)):
                raise ValueError("incomplete June repair")
            for field in ("open", "high", "low", "close"):
                values = merged[field].to_numpy()
                if not np.all(np.isfinite(values) & (values > 0)):
                    raise ValueError("invalid June price")
            filename = f"{symbol}-{KIND}-2026-06.parquet"
            file = out / filename
            record = dict(symbol=symbol, kind=KIND, partition=filename, rows=len(merged),
                          sources=sources, missing_minutes=len(missing), repair_days=days,
                          start_ms=START, end_exclusive_ms=END, available_at="UNOBSERVED", pit_qualification="UNPROVEN")
            with file.open("xb") as handle:
                pq.write_table(merged.replace_schema_metadata({k: str(v) for k, v in record.items()}),
                               handle, row_group_size=1440, compression="zstd")
            record["sha256"] = source.sha(file.read_bytes())
            records.append(record)
    manifest = dict(schema="cs_mapt_staged_mark_repair/1", parent_sha256=source.sha(manifest),
                    entries=records, research_trial=False)
    body = source.json_bytes(manifest)
    source.save_new(out / "manifest.json", body)
    print(source.sha(body), [(x["symbol"], x["missing_minutes"], x["repair_days"]) for x in records])
    return manifest

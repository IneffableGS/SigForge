"""Read-only coverage audit for historical membership, precision and price-only warm-up."""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

from scripts.research import recover_mapt_sources as src
from sigforge.application.settlement_coverage import _snapshot
from sigforge.layer0_universe.crypto_index import IndexContract, load_index_contract
from sigforge.layer7_evolution.research.historical_precision import (
    HistoricalPrecisionRecord, HistoricalPrecisionRegistry, audit_universe_historical_precision,
)

MONTHS = tuple(dict.fromkeys(p[:7] for p in src.periods()))
WARMUP = ("2025-07-19", "2025-10-27")


def warmup(rows: list[tuple]) -> dict:
    first = date.fromisoformat(WARMUP[0])
    if len(rows) != (date.fromisoformat(WARMUP[1]) - first).days:
        raise ValueError("incomplete warm-up")
    for i, (day, op, hi, lo, close) in enumerate(rows):
        if (day != (first + timedelta(days=i)).isoformat()
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in (op, hi, lo, close))
                or not 0 < lo <= min(op, close) <= max(op, close) <= hi):
            raise ValueError("invalid daily price or date")
    return dict(rows=len(rows), sha256=src.sha(src.json_bytes(rows)))


def overlap(index: IndexContract) -> dict:
    cohort = set(src.symbols())
    report = {}
    for m in MONTHS:
        if m not in index.months:
            report[m] = dict(status="MISSING_MONTH")
            continue
        members = index.months[m].members
        perps = {index.perp_symbol(s) for s in members}
        if len(perps) != len(members):
            raise ValueError("duplicate after contract mapping")
        report[m] = dict(status="RETROSPECTIVE_ONLY", members=len(members), covered=len(perps & cohort),
                         uncovered=sorted(perps - cohort), outside=sorted(cohort - perps))
    return report


def precision(snapshot: dict) -> dict:
    """A negative resolution exercise only. No future rule or default multiplier is exported."""
    captured = snapshot["captured_at_ms"]
    time = datetime.fromisoformat(snapshot["captured_at_utc"])
    if (snapshot["kind"] != "binance_usdm_exchange_info_forward_snapshot"
            or snapshot["historical_backfill_prohibited"] is not True
            or type(captured) is not int or captured < src.END or time.utcoffset() != timedelta(0)
            or int(time.timestamp()*1000) != captured or set(snapshot["symbols"]) != set(src.symbols())):
        raise ValueError("wrong forward snapshot or clock")
    records = []
    for symbol in src.symbols():
        row = snapshot["symbols"][symbol]
        params = {k: row[k] for k in ("tick_size", "qty_step", "min_qty", "min_notional")}
        if (row["symbol"] != symbol or any(type(v) not in (int, float) or not math.isfinite(v)
                                           or v <= 0 for v in params.values())):
            raise ValueError("invalid forward precision")
        records.append(HistoricalPrecisionRecord(
            symbol=symbol, effective_from_ms=captured, effective_until_ms=None, **params,
            source=snapshot["source_url"], source_sha256=snapshot["raw_sha256"],
            verified_at_utc=snapshot["captured_at_utc"]))
    audit = audit_universe_historical_precision(
        src.symbols(), window_start_ms=src.START, window_end_ms=src.END,
        registry=HistoricalPrecisionRegistry(records))
    if audit["admitted_count"]:
        raise ValueError("forward precision leaked into development period")
    return dict(admitted_count=0, captured_at_ms=captured, source_url=snapshot["source_url"],
                raw_sha256=snapshot["raw_sha256"], backfill_prohibited=True,
                statuses={s: v["status"] for s, v in audit["resolutions"].items()})


def history(data: Path, registry: Path, forward: Path) -> dict:
    inputs = {"forward": forward, "registry": registry,
              "index20": data / "universe/binance_index20_v1.json",
              "index100": data / "universe/binance_perp_index100_v1.json"}

    def digests():
        if any(p.resolve() != p.absolute() or not p.is_file() for p in inputs.values()):
            raise ValueError("unsafe metadata path")
        return {k: src.sha(p.read_bytes()) for k, p in inputs.items()}

    fingerprints = digests()
    snap = json.loads(forward.read_bytes())
    audit = precision(snap)
    db = json.loads(registry.read_bytes())
    if (db["schemaVersion"] != "sigforge.pit_registry.v1" or db["prospectiveHoldoutExcluded"] is not True
            or len(db["contracts"]) != db["totalContractsWithData"]):
        raise ValueError("wrong registry")
    listed = {}
    for symbol in src.symbols():
        archived = db["contracts"].get(symbol)
        ts = snap["symbols"][symbol]["onboardDate"]
        if type(ts) is not int or not 0 < ts < src.START:
            raise ValueError("unexpected listing timestamp")
        listed[symbol] = dict(
            later_snapshot_onboard_ms=ts, archived_onboard_ms=archived["onboardDateMs"] if archived else None,
            registry_comparison=("MISSING" if not archived else
                                 "MATCH" if archived["onboardDateMs"] == ts else "CONFLICT"),
            continuous_tradability="UNVERIFIED")
    contracts = {}
    for name in ("index20", "index100"):
        index = load_index_contract(inputs[name])
        contracts[name] = dict(fingerprint=index.fingerprint, generated_at=index.generated_at,
                               limitations=index.limitations, months=overlap(index))
    local = data / "research/universe100/perp_daily_ohlc.db"
    if local.absolute() != local.resolve():
        raise ValueError("unexpected warm-up source")
    with _snapshot(local) as conn:
        days = {symbol: warmup(conn.execute(
            "SELECT day,open,high,low,close FROM daily_ohlc WHERE symbol=? AND day>=? AND day<? ORDER BY day",
            (symbol, *WARMUP)).fetchall()) for symbol in src.symbols()}
    if fingerprints != digests():
        raise ValueError("changed metadata")
    return dict(schema="cs_mapt_history/1", scope=src.REVIEW_SHA, start_ms=src.START,
                end_exclusive_ms=src.END, sha256=fingerprints, forward_resolution=audit, membership=contracts,
                registry={k: db[k] for k in ("generatedAtUtc", "cutoffUtc", "totalContractsWithData",
                    "activeContractsWithData", "delistedContractsWithData", "pitHonestyStatus")},
                listings=listed, continuous_pit="BLOCKED", execution="BLOCKED", returns_computed=False,
                warmup_price_only=dict(window=WARMUP, fields="day,open,high,low,close",
                                      availability="NOT_OBSERVED", symbols=days))

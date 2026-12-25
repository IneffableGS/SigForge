"""Build an immutable, pre-Holdout (< 2026-12-01) multi-year 1h + funding + mark research snapshot for CS-MAPT.

Produces under ``--out-dir`` (e.g. ``/data/sigforge/research/cs_mapt_multiyear``):
  1. ``klines_1h_fixed20_2020_202611.db`` — frozen 1h OHLCV for FIXED_20 (< 2026-12-01 UTC),
     extracted strictly read-only from ``active_klines/klines_1h.db`` so daily incremental syncs
     never drift the historical fingerprint.
  2. ``funding_mark_fixed20_2021_202611.db`` — frozen per-event funding rates & mark prices
     (< 2026-12-01 UTC) combining:
       - Observed real settlement ``mark_price`` from ``cs_mapt_recovery/funding_v1/*.parquet``
         (``mark_price_source = "OBSERVED_SETTLEMENT_MARK"``, 2025-10-27 -> 2026-11-01),
       - Official Binance funding rates from local ``derivatives.db`` seed + missing monthly
         ``data.binance.vision`` fundingRate archives (e.g. ZECUSDT 2023-10..2024-07 / 2024-12..2025-10
         and early listing months of newer coins),
       - Causal 1h ``markPriceKlines`` downloaded from ``data.binance.vision`` (2021-01 -> 2026-11),
         explicitly labeled ``mark_price_source = "MARK_KLINE_1H_CAUSAL_PROXY"`` (prior closed bar
         ``close(T - 1h)``) and empirically benchmarked against the 25,527 real settlements.
  3. ``snapshot_manifest.json`` — full provenance, empirical mark-basis error distribution,
     per-symbol coverage/gap audit, and SHA-256 digests of both frozen SQLite files.

Strictly enforces ``ts < 2026-12-01T00:00:00Z`` (Holdout never touched or included).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sqlite3
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

FIXED_20_UNIVERSE = (
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
    "DOGEUSDT", "ADAUSDT", "LINKUSDT", "LTCUSDT", "TRXUSDT",
    "UNIUSDT", "NEARUSDT", "AAVEUSDT", "SUIUSDT", "TAOUSDT",
    "ENAUSDT", "WLDUSDT", "ZECUSDT", "1000PEPEUSDT", "PUMPUSDT",
)

HOLDOUT_CUTOFF_MS = 1796083200000  # 2026-12-01T00:00:00Z
MULTIYEAR_START_MS = 1609459200000  # 2021-01-01T00:00:00Z
VISION_BASE = "https://data.binance.vision/data/futures/um/monthly"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _iso_day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")


def _ym_range(start_ms: int, end_exclusive_ms: int) -> list[str]:
    cur = datetime.fromtimestamp(start_ms / 1000.0, tz=timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end_dt = datetime.fromtimestamp((end_exclusive_ms - 1) / 1000.0, tz=timezone.utc)
    out: list[str] = []
    while (cur.year, cur.month) <= (end_dt.year, end_dt.month):
        out.append(f"{cur.year:04d}-{cur.month:02d}")
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1)
        else:
            cur = cur.replace(month=cur.month + 1)
    return out


def _download_zip_bytes(url: str, *, timeout: float = 30.0, retries: int = 3) -> bytes | None:
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": "SigForge-Research-Snapshot/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt + 1 == retries:
                raise
            time.sleep(1.5 * (attempt + 1))
        except Exception:
            if attempt + 1 == retries:
                raise
            time.sleep(1.5 * (attempt + 1))
    return None


def _parse_csv_from_zip(raw_zip: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        names = [n for n in zf.namelist() if n.endswith(".csv")]
        if not names:
            return []
        text = zf.read(names[0]).decode("utf-8", errors="replace")
        return list(csv.reader(io.StringIO(text)))


def build_frozen_klines_1h(src_db: Path, dst_db: Path) -> dict[str, Any]:
    """Extract immutable FIXED_20 1h OHLCV (< 2026-12-01) from cloud klines_1h.db (mode=ro)."""
    if dst_db.exists():
        dst_db.unlink()
    src = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True)
    dst = sqlite3.connect(dst_db)
    dst.execute("PRAGMA journal_mode=DELETE")
    dst.execute("PRAGMA synchronous=NORMAL")
    dst.execute(
        """
        CREATE TABLE klines_1h (
            symbol TEXT NOT NULL,
            ts INTEGER NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume REAL NOT NULL,
            quote_volume REAL,
            PRIMARY KEY (symbol, ts)
        ) WITHOUT ROWID
        """
    )

    sym_ids = dict(src.execute("SELECT symbol, id FROM symbols").fetchall())
    summary: dict[str, Any] = {}
    total_rows = 0
    for sym in FIXED_20_UNIVERSE:
        sid = sym_ids.get(sym)
        if sid is None:
            summary[sym] = {"present": False, "rows": 0}
            continue
        rows = src.execute(
            """
            SELECT ?, ts, open, high, low, close, volume, quote_volume
            FROM klines
            WHERE symbol_id = ? AND ts < ?
            ORDER BY ts
            """,
            (sym, sid, HOLDOUT_CUTOFF_MS),
        ).fetchall()
        dst.executemany(
            "INSERT OR REPLACE INTO klines_1h(symbol, ts, open, high, low, close, volume, quote_volume) VALUES (?,?,?,?,?,?,?,?)",
            rows,
        )
        total_rows += len(rows)
        if rows:
            mn, mx = int(rows[0][1]), int(rows[-1][1])
            exp_h = int((mx - mn) / 3_600_000) + 1
            summary[sym] = {
                "present": True,
                "rows": len(rows),
                "start_ms": mn,
                "end_ms": mx,
                "start_utc": _iso_day(mn),
                "end_utc": _iso_day(mx),
                "coverage_pct": round(len(rows) / max(1, exp_h) * 100.0, 2),
            }
        else:
            summary[sym] = {"present": False, "rows": 0}
    dst.commit()
    dst.execute("VACUUM")
    dst.close()
    src.close()
    return {"total_rows": total_rows, "symbols": summary}


def build_funding_and_mark_db(
    *,
    klines_summary: dict[str, Any],
    seed_funding_db: Path | None,
    recovery_dir: Path | None,
    dst_db: Path,
    download_mark_1h: bool = True,
    backfill_funding_gaps: bool = True,
) -> dict[str, Any]:
    """Build immutable funding + 1h mark price SQLite (< 2026-12-01) with strict provenance tiers."""
    if dst_db.exists():
        dst_db.unlink()
    dst = sqlite3.connect(dst_db)
    dst.execute("PRAGMA journal_mode=DELETE")
    dst.execute("PRAGMA synchronous=NORMAL")
    dst.execute(
        """
        CREATE TABLE mark_klines_1h (
            symbol TEXT NOT NULL,
            ts INTEGER NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            PRIMARY KEY (symbol, ts)
        ) WITHOUT ROWID
        """
    )
    dst.execute(
        """
        CREATE TABLE funding_events (
            symbol TEXT NOT NULL,
            funding_time_ms INTEGER NOT NULL,
            funding_rate REAL NOT NULL,
            mark_price REAL,
            mark_price_source TEXT NOT NULL,
            rate_source TEXT NOT NULL,
            PRIMARY KEY (symbol, funding_time_ms)
        ) WITHOUT ROWID
        """
    )

    # In-memory map: symbol -> {funding_time_ms: (rate, mark_or_none, mark_src, rate_src)}
    fund_map: dict[str, dict[int, tuple[float, float | None, str, str]]] = {s: {} for s in FIXED_20_UNIVERSE}

    # 1. Load local derivatives.db seed (funding rates 2021-01-01 -> 2026-11-30, no mark_price)
    seed_count = 0
    if seed_funding_db and seed_funding_db.is_file():
        scon = sqlite3.connect(f"file:{seed_funding_db}?mode=ro", uri=True)
        for sym in FIXED_20_UNIVERSE:
            for ft, rate in scon.execute(
                "SELECT funding_time, rate FROM funding_rates WHERE symbol=? AND funding_time >= ? AND funding_time < ? ORDER BY funding_time",
                (sym, MULTIYEAR_START_MS, HOLDOUT_CUTOFF_MS),
            ).fetchall():
                t_ms = int(ft)
                if t_ms < 10**11:
                    t_ms *= 1000
                fund_map[sym][t_ms] = (float(rate), None, "UNRESOLVED", "LOCAL_DERIVATIVES_DB")
                seed_count += 1
        scon.close()

    # 2. Overlay exact real observed settlement mark_price from cs_mapt_recovery/funding_v1/*.parquet
    import pyarrow.parquet as pq

    recovery_obs_count = 0
    if recovery_dir and (recovery_dir / "funding_v1").is_dir():
        for sym in FIXED_20_UNIVERSE:
            cands = [
                recovery_dir / "funding_v1" / f"{sym}.parquet",
                recovery_dir / "funding_v1" / f"{sym}-funding.parquet",
                *sorted((recovery_dir / "funding_v1").glob(f"{sym}*.parquet")),
            ]
            fp = next((p for p in cands if p.is_file()), None)
            if fp is None:
                continue
            tab = pq.read_table(fp).to_pydict()
            ts_col = tab.get("funding_time_ms") or tab.get("funding_time") or tab.get("calc_time") or []
            rt_col = tab.get("funding_rate") or tab.get("rate") or []
            mk_col = tab.get("mark_price") or [None] * len(ts_col)
            for t_raw, r_raw, m_raw in zip(ts_col, rt_col, mk_col):
                if t_raw is None or r_raw is None:
                    continue
                t_ms = int(t_raw)
                if t_ms >= HOLDOUT_CUTOFF_MS or t_ms < MULTIYEAR_START_MS:
                    continue
                mk_val = float(m_raw) if (m_raw is not None and np.isfinite(float(m_raw)) and float(m_raw) > 0) else None
                mk_src = "OBSERVED_SETTLEMENT_MARK" if mk_val is not None else "UNRESOLVED"
                # Snap near-hour settlement timestamps (e.g. .005s) verbatim; keep exact ms key
                # Also remove any rounded duplicate within +-10s from seed
                t_hr = (t_ms // 3_600_000) * 3_600_000
                if t_hr != t_ms and t_hr in fund_map[sym]:
                    del fund_map[sym][t_hr]
                fund_map[sym][t_ms] = (float(r_raw), mk_val, mk_src, "CS_MAPT_RECOVERY_PARQUET")
                recovery_obs_count += 1

    # 3. Backfill missing monthly fundingRate archives from data.binance.vision (e.g. ZECUSDT & listing months)
    backfill_files = 0
    backfill_rows = 0
    if backfill_funding_gaps:
        for sym in FIXED_20_UNIVERSE:
            kinfo = (klines_summary.get("symbols") or {}).get(sym) or {}
            if not kinfo.get("present"):
                continue
            sym_start = max(MULTIYEAR_START_MS, int(kinfo["start_ms"]))
            months = _ym_range(sym_start, HOLDOUT_CUTOFF_MS)
            existing_months = {
                datetime.fromtimestamp(t / 1000.0, tz=timezone.utc).strftime("%Y-%m")
                for t in fund_map[sym]
            }
            # Also check months with suspiciously low counts (< 60 events for 30d @ 8h = 90)
            month_counts: dict[str, int] = {}
            for t in fund_map[sym]:
                ym = datetime.fromtimestamp(t / 1000.0, tz=timezone.utc).strftime("%Y-%m")
                month_counts[ym] = month_counts.get(ym, 0) + 1
            need_months = [ym for ym in months if ym not in existing_months or month_counts.get(ym, 0) < 25]
            for ym in need_months:
                url = f"{VISION_BASE}/fundingRate/{sym}/{sym}-fundingRate-{ym}.zip"
                raw = _download_zip_bytes(url)
                if raw is None:
                    continue
                backfill_files += 1
                for row in _parse_csv_from_zip(raw):
                    if not row or not row[0].strip().isdigit():
                        continue
                    t_ms = int(row[0].strip())
                    if t_ms < MULTIYEAR_START_MS or t_ms >= HOLDOUT_CUTOFF_MS:
                        continue
                    rate = float(row[2].strip()) if len(row) >= 3 else float(row[1].strip())
                    # Do NOT overwrite exact OBSERVED_SETTLEMENT_MARK entries
                    t_hr = (t_ms // 3_600_000) * 3_600_000
                    already_obs = any(
                        abs(k - t_ms) <= 10_000 and fund_map[sym][k][2] == "OBSERVED_SETTLEMENT_MARK"
                        for k in (t_ms, t_hr) if k in fund_map[sym]
                    )
                    if already_obs:
                        continue
                    if t_ms not in fund_map[sym]:
                        fund_map[sym][t_ms] = (rate, None, "UNRESOLVED", f"BINANCE_VISION_FUNDING_{ym}")
                        backfill_rows += 1

    # 4. Download 1h markPriceKlines from data.binance.vision (2021-01 -> 2026-11) for causal mark proxy & benchmark
    mark_files_dl = 0
    mark_404 = 0
    mark_rows_total = 0
    mark_by_sym: dict[str, dict[int, tuple[float, float]]] = {s: {} for s in FIXED_20_UNIVERSE}  # ts -> (open, close)
    if download_mark_1h:
        for sym in FIXED_20_UNIVERSE:
            kinfo = (klines_summary.get("symbols") or {}).get(sym) or {}
            if not kinfo.get("present"):
                continue
            sym_start = max(MULTIYEAR_START_MS, int(kinfo["start_ms"]))
            months = _ym_range(sym_start, HOLDOUT_CUTOFF_MS)
            batch: list[tuple[str, int, float, float, float, float]] = []
            for ym in months:
                url = f"{VISION_BASE}/markPriceKlines/{sym}/1h/{sym}-1h-{ym}.zip"
                raw = _download_zip_bytes(url)
                if raw is None:
                    mark_404 += 1
                    continue
                mark_files_dl += 1
                for row in _parse_csv_from_zip(raw):
                    if not row or not row[0].strip().isdigit():
                        continue
                    ts = int(row[0].strip())
                    if ts < MULTIYEAR_START_MS or ts >= HOLDOUT_CUTOFF_MS:
                        continue
                    op, hi, lo, cl = float(row[1]), float(row[2]), float(row[3]), float(row[4])
                    batch.append((sym, ts, op, hi, lo, cl))
                    mark_by_sym[sym][ts] = (op, cl)
            if batch:
                dst.executemany(
                    "INSERT OR REPLACE INTO mark_klines_1h(symbol, ts, open, high, low, close) VALUES (?,?,?,?,?,?)",
                    batch,
                )
                mark_rows_total += len(batch)
            dst.commit()

    # 5. Benchmark MARK_KLINE_1H_CAUSAL_PROXY close(T-1h) AND open(T) against OBSERVED_SETTLEMENT_MARK
    diff_close_prev_bps: list[float] = []
    diff_open_curr_bps: list[float] = []
    tier_counts = {"OBSERVED_SETTLEMENT_MARK": 0, "MARK_KLINE_1H_CAUSAL_PROXY": 0, "UNRESOLVED": 0}
    per_sym_audit: dict[str, Any] = {}

    for sym in FIXED_20_UNIVERSE:
        m_map = mark_by_sym[sym]
        f_batch: list[tuple[str, int, float, float | None, str, str]] = []
        sym_tiers = {"OBSERVED_SETTLEMENT_MARK": 0, "MARK_KLINE_1H_CAUSAL_PROXY": 0, "UNRESOLVED": 0}
        sorted_ts = sorted(fund_map[sym])
        for t_ms in sorted_ts:
            rate, mk, mk_src, r_src = fund_map[sym][t_ms]
            t_hr = (t_ms // 3_600_000) * 3_600_000
            prev_bar = m_map.get(t_hr - 3_600_000)
            curr_bar = m_map.get(t_hr)
            if mk_src == "OBSERVED_SETTLEMENT_MARK" and mk is not None and mk > 0:
                if prev_bar and prev_bar[1] > 0:
                    diff_close_prev_bps.append((prev_bar[1] - mk) / mk * 10000.0)
                if curr_bar and curr_bar[0] > 0:
                    diff_open_curr_bps.append((curr_bar[0] - mk) / mk * 10000.0)
            else:
                # Causal strictly-prior closed 1h mark kline close(T - 1h)
                if prev_bar and prev_bar[1] > 0:
                    mk = prev_bar[1]
                    mk_src = "MARK_KLINE_1H_CAUSAL_PROXY"
                else:
                    mk = None
                    mk_src = "UNRESOLVED"
            tier_counts[mk_src] += 1
            sym_tiers[mk_src] += 1
            f_batch.append((sym, t_ms, rate, mk, mk_src, r_src))
        dst.executemany(
            "INSERT OR REPLACE INTO funding_events(symbol, funding_time_ms, funding_rate, mark_price, mark_price_source, rate_source) VALUES (?,?,?,?,?,?)",
            f_batch,
        )
        gaps_gt16 = [
            [_iso_day(a), _iso_day(b), round((b - a) / 3_600_000, 1)]
            for a, b in zip(sorted_ts, sorted_ts[1:])
            if (b - a) > 16 * 3_600_000
        ]
        per_sym_audit[sym] = {
            "rows": len(sorted_ts),
            "start_utc": _iso_day(sorted_ts[0]) if sorted_ts else None,
            "end_utc": _iso_day(sorted_ts[-1]) if sorted_ts else None,
            "gaps_gt_16h_count": len(gaps_gt16),
            "gaps_gt_16h": gaps_gt16[:10],
            "mark_tiers": sym_tiers,
        }

    dst.commit()
    dst.execute("VACUUM")
    dst.close()

    def _bps_stats(vals: list[float]) -> dict[str, Any]:
        if not vals:
            return {"n": 0}
        a = np.asarray(vals, dtype=np.float64)
        ab = np.abs(a)
        return {
            "n": len(vals),
            "median_abs_bps": round(float(np.median(ab)), 3),
            "p90_abs_bps": round(float(np.percentile(ab, 90)), 3),
            "p99_abs_bps": round(float(np.percentile(ab, 99)), 3),
            "max_abs_bps": round(float(np.max(ab)), 3),
            "mean_signed_bps": round(float(np.mean(a)), 3),
        }

    return {
        "seed_funding_rows": seed_count,
        "recovery_observed_mark_rows": recovery_obs_count,
        "backfill_funding_files": backfill_files,
        "backfill_funding_rows": backfill_rows,
        "mark_1h_files_downloaded": mark_files_dl,
        "mark_1h_404_count": mark_404,
        "mark_1h_rows_total": mark_rows_total,
        "mark_price_source_totals": tier_counts,
        "empirical_mark_proxy_benchmark_vs_observed": {
            "causal_1h_close_T_minus_1h": _bps_stats(diff_close_prev_bps),
            "boundary_1h_open_T": _bps_stats(diff_open_curr_bps),
            "methodology_note": "Pre-2025-10-27 settlements use strictly causal markPriceKlines_1h.close(T-1h) explicitly labeled MARK_KLINE_1H_CAUSAL_PROXY; never conflated with exact tick-level OBSERVED_SETTLEMENT_MARK.",
        },
        "symbols": per_sym_audit,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build immutable pre-Holdout CS-MAPT multi-year snapshot")
    ap.add_argument("--klines-1h-src", required=True, help="Path to source active_klines/klines_1h.db")
    ap.add_argument("--seed-funding-db", default=None, help="Path to local derivatives.db funding seed")
    ap.add_argument("--recovery-dir", default=None, help="Path to cs_mapt_recovery directory")
    ap.add_argument("--out-dir", required=True, help="Output directory for frozen multi-year snapshot")
    ap.add_argument("--skip-mark-download", action="store_true", help="Skip Binance Vision 1h mark download (offline test)")
    ap.add_argument("--skip-funding-backfill", action="store_true", help="Skip Binance Vision funding backfill (offline test)")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    k_dst = out_dir / "klines_1h_fixed20_2020_202611.db"
    f_dst = out_dir / "funding_mark_fixed20_2021_202611.db"

    print("[1/3] Extracting immutable FIXED_20 1h OHLCV (< 2026-12-01)...", flush=True)
    k_summary = build_frozen_klines_1h(Path(args.klines_1h_src), k_dst)
    print(f"      klines_1h rows={k_summary['total_rows']} size={round(k_dst.stat().st_size/1024/1024,2)} MB", flush=True)

    print("[2/3] Building funding + 1h mark proxy DB (< 2026-12-01)...", flush=True)
    f_summary = build_funding_and_mark_db(
        klines_summary=k_summary,
        seed_funding_db=Path(args.seed_funding_db) if args.seed_funding_db else None,
        recovery_dir=Path(args.recovery_dir) if args.recovery_dir else None,
        dst_db=f_dst,
        download_mark_1h=not args.skip_mark_download,
        backfill_funding_gaps=not args.skip_funding_backfill,
    )
    print(f"      funding_mark size={round(f_dst.stat().st_size/1024/1024,2)} MB tiers={f_summary['mark_price_source_totals']}", flush=True)

    print("[3/3] Computing SHA-256 digests and writing snapshot_manifest.json...", flush=True)
    manifest = {
        "schema": "cs_mapt_multiyear_snapshot/1",
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "holdout_cutoff_utc": "2026-12-01T00:00:00Z",
        "holdout_cutoff_ms": HOLDOUT_CUTOFF_MS,
        "universe_id": "fixed_20_expanding_by_listing",
        "survivorship_disclosure": "FIXED_20 active-only universe expanding by real listing date (14 symbols on 2021-01-01 -> 20 by 2025-07-01); carries multi-year survivorship bias; L2 cross-regime exploration & falsification only; NEVER L3 unbiased proof.",
        "files": {
            k_dst.name: {
                "sha256": _sha256_file(k_dst),
                "size_bytes": k_dst.stat().st_size,
            },
            f_dst.name: {
                "sha256": _sha256_file(f_dst),
                "size_bytes": f_dst.stat().st_size,
            },
        },
        "klines_1h": k_summary,
        "funding_and_mark": f_summary,
    }
    m_path = out_dir / "snapshot_manifest.json"
    m_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"DONE manifest={m_path} sha256={_sha256_file(m_path)}", flush=True)
    print("BENCHMARK:", json.dumps(f_summary["empirical_mark_proxy_benchmark_vs_observed"], indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

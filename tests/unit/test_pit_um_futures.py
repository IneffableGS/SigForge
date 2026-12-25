"""Unit and causality tests for the Binance UM perpetual PIT universe engine."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.layer0_universe.pit_um_futures import (
    DAY_MS,
    EvidenceConfidence,
    LifecycleStatus,
    PitUmUniverseEngine,
    compute_pool_turnover_and_overlap,
    is_eligible_um_usdt_perpetual,
)


def _ts(day_str: str) -> int:
    return int(datetime.fromisoformat(day_str + "T00:00:00+00:00").timestamp() * 1000)


def _create_synthetic_pit_db(db_path: Path) -> Path:
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE contracts (
            symbol TEXT PRIMARY KEY,
            base_asset TEXT,
            quote_asset TEXT,
            contract_type TEXT,
            lifecycle_status TEXT NOT NULL,
            evidence_confidence TEXT NOT NULL,
            in_s3_monthly_klines INTEGER NOT NULL,
            in_s3_daily_klines INTEGER NOT NULL,
            in_exchangeinfo_now INTEGER NOT NULL,
            exchangeinfo_status_now TEXT,
            exchangeinfo_onboard_ms INTEGER,
            exchangeinfo_delivery_ms INTEGER,
            first_archive_month TEXT,
            last_archive_month TEXT,
            archive_kline_months INTEGER NOT NULL DEFAULT 0,
            first_archive_ts_ms INTEGER,
            last_archive_ts_ms INTEGER,
            active_days INTEGER NOT NULL DEFAULT 0,
            expected_span_days INTEGER NOT NULL DEFAULT 0,
            gap_days INTEGER NOT NULL DEFAULT 0,
            total_quote_volume_usdt REAL NOT NULL DEFAULT 0.0,
            funding_first_month TEXT,
            funding_last_month TEXT,
            funding_archive_months INTEGER NOT NULL DEFAULT 0,
            mark_archive_months INTEGER NOT NULL DEFAULT 0,
            migration_target TEXT,
            migration_type TEXT,
            conflict_flags TEXT,
            observed_at_utc TEXT NOT NULL
        );
        CREATE TABLE daily_klines (
            symbol TEXT NOT NULL,
            day_ts_ms INTEGER NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume REAL NOT NULL,
            quote_volume REAL NOT NULL,
            trades INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (symbol, day_ts_ms)
        ) WITHOUT ROWID;
        """
    )

    def add_contract(sym: str, lifecycle: str, start_day: str, n_days: int, qv_per_day: float, mig: str | None = None):
        t0 = _ts(start_day)
        t1 = t0 + (n_days - 1) * DAY_MS
        conn.execute(
            """
            INSERT INTO contracts VALUES (
                ?, ?, 'USDT', 'PERPETUAL', ?, ?, 1, 1, 1, 'TRADING', ?, NULL,
                '2022-01', '2022-06', 6, ?, ?, ?, ?, 0, ?, '2022-01', '2022-06', 6, 6, ?, NULL, NULL, '2026-12-26T00:00:00Z'
            )
            """,
            (
                sym, sym[:-4], lifecycle, EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
                t0, t0, t1, n_days, n_days, qv_per_day * n_days, mig,
            ),
        )
        rows = [
            (sym, t0 + i * DAY_MS, 10.0, 11.0, 9.0, 10.5, 1000.0, qv_per_day, 500)
            for i in range(n_days)
        ]
        conn.executemany("INSERT INTO daily_klines VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)

    # BTC: alive all 180 days from 2022-01-01
    add_contract("BTCUSDT", LifecycleStatus.ACTIVE_TRADING.value, "2022-01-01", 180, 5_000_000_000.0)
    # LUNA: huge liquidity from 2022-01-01 to 2022-05-12 (132 days), then delisted!
    add_contract("LUNAUSDT", LifecycleStatus.DELISTED_GONE_FROM_EXCHANGEINFO.value, "2022-01-01", 132, 3_000_000_000.0)
    # ETH: alive all 180 days
    add_contract("ETHUSDT", LifecycleStatus.ACTIVE_TRADING.value, "2022-01-01", 180, 2_000_000_000.0)
    # MATIC -> POL overlapping migration window in May 2022 (synthetic test for dedup)
    add_contract("MATICUSDT", LifecycleStatus.MIGRATED_OR_REBRANDED.value, "2022-01-01", 160, 800_000_000.0, mig="POLUSDT")
    add_contract("POLUSDT", LifecycleStatus.ACTIVE_TRADING.value, "2022-04-01", 90, 900_000_000.0)
    # Stablecoin and delivery contract must be excluded
    add_contract("USDCUSDT", LifecycleStatus.ACTIVE_TRADING.value, "2022-01-01", 180, 9_000_000_000.0)
    add_contract("BTCUSDT_220624", LifecycleStatus.DELIVERY_CONTRACT.value, "2022-01-01", 170, 9_000_000_000.0)
    # Future giant coin listed on 2022-06-01 (must NEVER leak into 2022-05-01 pool!)
    add_contract("FUTUREGIANTUSDT", LifecycleStatus.ACTIVE_TRADING.value, "2022-06-01", 30, 50_000_000_000.0)

    conn.commit()
    conn.close()
    manifest = db_path.with_name("pit_manifest.json")
    manifest.write_text(json.dumps({"schema_version": "sigforge_pit_um_futures/1"}), encoding="utf-8")
    return db_path


def test_pit_um_engine_causality_delisted_inclusion_and_migration_dedup(tmp_path):
    db = _create_synthetic_pit_db(tmp_path / "pit.db")
    engine = PitUmUniverseEngine(db)

    assert is_eligible_um_usdt_perpetual("LUNAUSDT") is True
    assert is_eligible_um_usdt_perpetual("USDCUSDT") is False
    assert is_eligible_um_usdt_perpetual("BTCUSDT_220624") is False

    # 1. On 2022-05-01 (BEFORE LUNA collapse & BEFORE FUTUREGIANT listing):
    #    - LUNAUSDT MUST be ranked #2 (no survivorship bias!)
    #    - FUTUREGIANTUSDT MUST NOT appear (zero lookahead!)
    #    - USDCUSDT & BTCUSDT_220624 MUST be excluded
    #    - MATICUSDT & POLUSDT overlap: only higher trailing QV (POLUSDT) kept when dedup enabled
    snap_may = engine.dynamic_pool("2022-05-01", top_n=5, lookback_days=30, min_active_days=14)
    assert snap_may.symbols == ["BTCUSDT", "LUNAUSDT", "ETHUSDT", "POLUSDT"]
    assert snap_may.delisted_member_count == 1
    assert snap_may.excluded_summary["migration_overlap_deduped"] == 1
    assert "FUTUREGIANTUSDT" not in snap_may.symbols
    assert snap_may.dataset_manifest_sha256 is not None

    # 2. On 2022-05-20 (8 days AFTER LUNA delisted on 2022-05-12):
    #    - LUNAUSDT MUST drop out automatically because no bar closed in last 3 days
    snap_post_luna = engine.dynamic_pool("2022-05-20", top_n=5, lookback_days=30, min_active_days=14)
    assert "LUNAUSDT" not in snap_post_luna.symbols
    assert snap_post_luna.symbols == ["BTCUSDT", "ETHUSDT", "POLUSDT"]

    # 3. Strict Holdout cutoff enforcement (>= 2026-12-01 rejected)
    with pytest.raises(ValueError, match="PIT_HOLDOUT_VIOLATION"):
        engine.dynamic_pool("2026-12-01", top_n=5)

    # 4. Strict no-lookahead bar-boundary test: adding a massive bar ON rebalance date 2022-05-01
    #    (whose bar does not close until 2022-05-02 00:00Z) must NOT alter 2022-05-01 snapshot!
    snap_before = engine.dynamic_pool("2022-05-01", top_n=5, lookback_days=30, min_active_days=14)
    conn = sqlite3.connect(db)
    conn.execute("UPDATE daily_klines SET quote_volume = 999999999999.0 WHERE symbol = 'ETHUSDT' AND day_ts_ms = ?", (_ts("2022-05-01"),))
    conn.commit()
    conn.close()
    snap_after = engine.dynamic_pool("2022-05-01", top_n=5, lookback_days=30, min_active_days=14)
    assert snap_before.to_dict() == snap_after.to_dict()

    # 5. Schedule & overlap metrics
    stats = compute_pool_turnover_and_overlap([snap_may, snap_post_luna], static_pool=["BTCUSDT", "ETHUSDT"])
    assert stats["delisted_symbols_ever_selected"] == ["LUNAUSDT"]
    assert stats["n_snapshots"] == 2

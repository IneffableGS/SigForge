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


def test_p1_tradfi_exclusion_and_ticker_reuse_split(tmp_path):
    """Verify TradFi perpetuals are excluded from pure-Crypto PIT while pre-split ANTUSDT Crypto history is preserved."""
    from sigforge.layer0_universe.pit_um_futures import AssetClass, classify_um_asset_class

    assert classify_um_asset_class("BTCUSDT", contract_type="PERPETUAL", underlying_type="COIN") == AssetClass.CRYPTO_PERPETUAL
    assert classify_um_asset_class("XAUUSDT", contract_type="TRADIFI_PERPETUAL", underlying_type="COMMODITY") == AssetClass.TRADFI_COMMODITY_PERP
    assert classify_um_asset_class("TSLAUSDT", contract_type="TRADIFI_PERPETUAL", underlying_type="EQUITY") == AssetClass.TRADFI_EQUITY_PERP
    assert classify_um_asset_class("BTCDOMUSDT", contract_type="PERPETUAL", underlying_type="INDEX") == AssetClass.CRYPTO_INDEX_PERP

    db_path = tmp_path / "pit_tradfi.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE contracts (
            symbol TEXT PRIMARY KEY, contract_type TEXT, asset_class TEXT, ticker_reuse_split_ts_ms INTEGER,
            lifecycle_status TEXT, evidence_confidence TEXT, first_archive_ts_ms INTEGER, last_archive_ts_ms INTEGER,
            funding_archive_months INTEGER, mark_archive_months INTEGER, migration_target TEXT
        );
        CREATE TABLE daily_klines (symbol TEXT, day_ts_ms INTEGER, quote_volume REAL, PRIMARY KEY (symbol, day_ts_ms));
        """
    )
    split_ms = _ts("2024-06-01")
    for sym, ct, ac, sp, lc in [
        ("BTCUSDT", "PERPETUAL", AssetClass.CRYPTO_PERPETUAL.value, None, LifecycleStatus.ACTIVE_TRADING.value),
        ("XAUUSDT", "TRADIFI_PERPETUAL", AssetClass.TRADFI_COMMODITY_PERP.value, None, LifecycleStatus.ACTIVE_TRADING.value),
        ("BTCDOMUSDT", "PERPETUAL", AssetClass.CRYPTO_INDEX_PERP.value, None, LifecycleStatus.ACTIVE_TRADING.value),
        ("ANTUSDT", "TRADIFI_PERPETUAL", AssetClass.TRADFI_EQUITY_PERP.value, split_ms, LifecycleStatus.ACTIVE_TRADING.value),
    ]:
        conn.execute(
            "INSERT INTO contracts VALUES (?, ?, ?, ?, ?, ?, ?, ?, 12, 12, NULL)",
            (sym, ct, ac, sp, lc, EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value, _ts("2024-01-01"), _ts("2026-09-01")),
        )
    # 2024-01..02 bars (pre-split: ANTUSDT was Aragon Crypto!) + 2026-08 bars (post-split: ANTUSDT & XAUUSDT are TradFi!)
    for start_s in ("2024-01-01", "2026-08-01"):
        t0 = _ts(start_s)
        for i in range(35):
            for sym, qv in (("BTCUSDT", 5e9), ("XAUUSDT", 4e9), ("BTCDOMUSDT", 3e9), ("ANTUSDT", 2e9)):
                conn.execute("INSERT OR IGNORE INTO daily_klines VALUES (?, ?, ?)", (sym, t0 + i * DAY_MS, qv))
    conn.commit()
    conn.close()

    eng = PitUmUniverseEngine(db_path)
    # Pre-split 2024-02-01: ANTUSDT IS eligible as historical Crypto; XAUUSDT & BTCDOMUSDT excluded!
    s_2024 = eng.dynamic_pool("2024-02-01", top_n=10, lookback_days=25, min_active_days=14)
    assert s_2024.symbols == ["BTCUSDT", "ANTUSDT"]
    assert s_2024.excluded_summary["non_matching_asset_class"] == 2
    # Post-split 2026-09-01: ANTUSDT (now TradFi equity), XAUUSDT, and BTCDOMUSDT ALL excluded!
    s_2026 = eng.dynamic_pool("2026-09-01", top_n=10, lookback_days=25, min_active_days=14)
    assert s_2026.symbols == ["BTCUSDT"]
    assert s_2026.excluded_summary["non_matching_asset_class"] == 3


def test_p3_p4_pit_cs_runner_delisting_settlement_cash_conservation_and_risk_hypotheses():
    """Synthetic boundary validation for P3 PIT membership, causal mid-period delisting, and P4 risk hypotheses."""
    import numpy as np

    from sigforge.indicators.series import OHLCVSeries
    from sigforge.layer7_evolution.research.cs_mapt_cs_runner import run_cs_l2_backtest
    from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import default_params_for

    # Build 12 synthetic hourly symbols over 90 days; DELISTUSDT collapses -60% and stops trading mid-week!
    syms = [
        "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT",
        "ADAUSDT", "LINKUSDT", "LTCUSDT", "TRXUSDT", "UNIUSDT", "DELISTUSDT",
    ]
    t0 = _ts("2022-01-01")
    n_h = 24 * 90
    delist_cut_h = 24 * 64  # stops trading 4 days into a rebalance week!
    hourly: dict[str, OHLCVSeries] = {}
    funding: dict[str, dict[int, float]] = {}

    for idx, sym in enumerate(syms):
        end_h = delist_cut_h if sym == "DELISTUSDT" else n_h
        ts = np.arange(t0, t0 + end_h * 3_600_000, 3_600_000, dtype=np.int64)
        # BTC declines > 25% to create an exogenous TREND_BEAR regime for P4 bear-scaling test
        if sym == "BTCUSDT":
            px = 100.0 * np.exp(np.linspace(0.0, -0.35, end_h))
        elif sym == "DELISTUSDT":
            # Strongest uptrend in the universe so it is guaranteed #1 long at rebalance 1380h, then crashes -70% before delisting at 1536h
            p_pre = 100.0 * np.exp(np.linspace(0.0, 2.2, end_h - 48))
            p_crash = p_pre[-1] * np.exp(np.linspace(0.0, -1.2, 48))
            px = np.concatenate([p_pre, p_crash])
        else:
            drift = 0.0002 * (idx - 5.5)
            px = 100.0 * np.exp(drift * np.arange(end_h) + 0.02 * np.sin(np.arange(end_h) / 17.0 + idx))
        vol = np.full(end_h, 1000.0, dtype=np.float64)
        hourly[sym] = OHLCVSeries(
            ts=ts, open=px, high=px * 1.005, low=px * 0.995, close=px,
            volume=vol, timeframe_minutes=60, quote_volume=vol * px,
        )
        funding[sym] = {int(ts[h]): 0.0001 for h in range(8, end_h, 8)}

    # Build causal PIT membership map: DELISTUSDT is in pool until after delist_cut_h (zero future peeking!)
    pit_map = {
        t0: syms,
        t0 + (delist_cut_h + 72) * 3_600_000: [s for s in syms if s != "DELISTUSDT"],
    }
    base_params = {
        **default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline"),
        "window.start_utc": "2022-01-01",
        "window.end_utc": "2022-04-01",
        "cs.factors.enabled": ["F3"],
        "cs.factors.weights": {**default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")["cs.factors.weights"], "F1": 0.0, "F3": 1.0, "F6": 0.0},
        "cs.selection.entry_quantile": 0.25,
        "cs.selection.retain_quantile": 0.40,
        "cost.funding_mode": "L2_CONTRACT_PROXY",
    }

    # 1. PIT mode with mid-period delisting & candidate 50bps stress penalty
    r_pit = run_cs_l2_backtest(
        hourly,
        base_params,
        funding_by_symbol=funding,
        approved_funding_proxy_rate=0.0001,
        pit_membership_by_ts=pit_map,
        delist_exit_penalty_bps=50.0,
        disable_hwm_drawdown_controls=True,
    )
    assert r_pit["status"] == "DONE"
    assert r_pit["runner_version"] == "cs_mapt_cs_runner/v1.3_pit_ready"
    assert r_pit["pit_audit"]["pit_mode_enabled"] is True
    assert r_pit["pit_audit"]["delist_penalty_label"] == "CANDIDATE_STRESS_ASSUMPTION_NOT_OBSERVED_EXECUTION"
    assert r_pit["pit_audit"]["delisting_events_count"] >= 1
    assert r_pit["pit_audit"]["delist_execution_semantics"] == "EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL"
    ev0 = r_pit["pit_audit"]["delisting_events"][0]
    assert ev0["symbol"] == "DELISTUSDT"
    assert ev0["exit_reason"] == "DELIST_OR_HALT_LAST_OBSERVED_BAR"
    assert ev0["execution_semantics"] == "EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL"
    assert ev0["settlement_evidence_tier"] == "L2_ARCHIVE_PROXY"
    assert ev0["realized_price_pnl_usdt"] < 0.0  # Crash loss MUST be realized, never silently skipped!

    # 1b. Short 48h archive bar gap on a STILL-ALIVE symbol (like 2022-04-01 SOLUSDT) MUST NOT trigger false delisting!
    hourly_gap = dict(hourly)
    uni_s = hourly["UNIUSDT"]
    # Remove 24 bars around rebalance index 1380 + 168 = 1548 (UNIUSDT stays in pit_map at t_next!)
    keep_mask = ~((uni_s.ts >= t0 + (1548 - 12) * 3_600_000) & (uni_s.ts <= t0 + (1548 + 12) * 3_600_000))
    hourly_gap["UNIUSDT"] = OHLCVSeries(
        ts=uni_s.ts[keep_mask], open=uni_s.open[keep_mask], high=uni_s.high[keep_mask],
        low=uni_s.low[keep_mask], close=uni_s.close[keep_mask], volume=uni_s.volume[keep_mask],
        timeframe_minutes=60, quote_volume=uni_s.quote_volume[keep_mask],
    )
    r_gap = run_cs_l2_backtest(
        hourly_gap,
        base_params,
        funding_by_symbol=funding,
        approved_funding_proxy_rate=0.0001,
        pit_membership_by_ts=pit_map,
        delist_exit_penalty_bps=50.0,
        disable_hwm_drawdown_controls=True,
    )
    assert all(ev["symbol"] != "UNIUSDT" for ev in r_gap["pit_audit"]["delisting_events"])
    assert r_gap["pit_audit"]["archive_gap_mtm_events_count"] >= 1
    assert r_gap["pit_audit"]["archive_gap_mtm_events"][0]["handling"] == "ARCHIVE_GAP_MTM_LAST_OBSERVED_BAR_NO_DELIST_PENALTY"
    assert all(float(t["price"]) > 0.0 for t in r_gap["trades"])
    cb_gap = r_gap["attribution"]["cost_breakdown"]
    gross_gap = sum(r_gap["attribution"]["by_symbol"].values())
    net_gap = r_gap["summary"]["final_equity"] - 100000.0
    assert abs((gross_gap + cb_gap["funding_usdt"] - cb_gap["fees_usdt"] - cb_gap["slippage_usdt"]) - net_gap) < 0.1
    # Exact cash conservation (gross + funding - fees - slippage == net equity change)
    cb = r_pit["attribution"]["cost_breakdown"]
    gross = sum(r_pit["attribution"]["by_symbol"].values())
    net = r_pit["summary"]["final_equity"] - 100000.0
    assert abs((gross + cb["funding_usdt"] - cb["fees_usdt"] - cb["slippage_usdt"]) - net) < 0.1

    # 2. P4 Constant 0.5x low-leverage hypothesis vs 1.0x baseline (both without HWM stops)
    p_half = {**base_params, "risk.max_gross_leverage": 0.50}
    r_half = run_cs_l2_backtest(
        hourly, p_half, funding_by_symbol=funding, approved_funding_proxy_rate=0.0001,
        pit_membership_by_ts=pit_map, disable_hwm_drawdown_controls=True,
    )
    max_gross_half = max(p["gross_exposure"] for p in r_half["equity_curve"])
    assert max_gross_half <= 0.5001

    # 3. P4 Exogenous BTC TREND_BEAR 0.5x scaling hypothesis
    r_bear = run_cs_l2_backtest(
        hourly, base_params, funding_by_symbol=funding, approved_funding_proxy_rate=0.0001,
        pit_membership_by_ts=pit_map, disable_hwm_drawdown_controls=True, exogenous_bear_leverage_mult=0.5,
    )
    assert any(p["dd_state"] == "BEAR_SCALED" for p in r_bear["equity_curve"])


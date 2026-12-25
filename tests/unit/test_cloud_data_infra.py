"""Unit tests for cloud data infrastructure (D1 data_dir resolution, D2 holdout/missing logic, D6 backup/restore)."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from sigforge.api.binance_market_contracts import load_universe_tiers
from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, IndexMonth, IndexRule, write_index_contract

ROOT = Path(__file__).resolve().parents[2]


def _load_script_module(rel_path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_load_universe_tiers_prefers_explicit_data_dir(tmp_path: Path) -> None:
    """D1: load_universe_tiers resolves <data_dir>/universe/binance_index20_v1.json directly."""
    data_dir = tmp_path / "formal_research"
    month = IndexMonth(
        month="2026-12",
        members=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        core=("BTCUSDT", "ETHUSDT"),
        watch=(),
        collection=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        ranks={"BTCUSDT": 1, "ETHUSDT": 2, "SOLUSDT": 3},
        flags=(),
    )
    write_index_contract(
        data_dir / CONTRACT_RELPATH,
        [month],
        IndexRule(),
        generated_at="2026-12-25T00:00:00+00:00",
        sources={"test": True},
    )
    cfg = load_universe_tiers(data_dir=data_dir, now=datetime(2026, 12, 25, tzinfo=timezone.utc))
    assert cfg.default_ticker_symbols == ("BTCUSDT", "ETHUSDT")
    assert cfg.tier6_symbols == frozenset({"BTCUSDT", "ETHUSDT"})
    assert cfg.tier5_symbols == frozenset({"BTCUSDT", "ETHUSDT", "SOLUSDT"})
    assert "index:binance_index20_v1:2026-12" in cfg.source


def test_sync_active_klines_holdout_and_missing_ledger_logic() -> None:
    """D2: holdout cutoff routing and late-archive retry vs confirmed old-404 skipping."""
    mod = _load_script_module("scripts/research/sync_active_klines.py", "sync_active_klines_test")
    cutoff = date(2026, 12, 1)
    assert mod._period_is_holdout("2026-11", cutoff) is False
    assert mod._period_is_holdout("2026-11-30", cutoff) is False
    assert mod._period_is_holdout("2026-12", cutoff) is True
    assert mod._period_is_holdout("2026-12-01", cutoff) is True
    assert mod._period_is_holdout("2026-12-24", cutoff) is True

    yesterday = date(2026, 12, 24)
    # Old confirmed 404 (2019-09) with >=2 attempts is skipped
    assert mod._should_skip_missing("2019-09", ("2026-12-25T00:00:00+00:00", 2), yesterday=yesterday, recheck_missing_days=7) is True
    # First attempt of old 404 still gets 1 confirmation check
    assert mod._should_skip_missing("2019-09", ("2026-12-25T00:00:00+00:00", 1), yesterday=yesterday, recheck_missing_days=7) is False
    # Recent missing archive (<7d) is always retried for late publication
    assert mod._should_skip_missing("2026-12-23", ("2026-12-25T00:00:00+00:00", 5), yesterday=yesterday, recheck_missing_days=7) is False


def test_cloud_backup_wal_consistent_and_isolated_restore(tmp_path: Path) -> None:
    """D6: SQLite Online Backup API captures WAL-committed rows and passes isolated restore verification."""
    mod = _load_script_module("scripts/ops/backup_sigforge_cloud.py", "backup_sigforge_cloud_test")
    repo_dir = tmp_path / "repo"
    data_dir = tmp_path / "data"
    backup_dir = tmp_path / "backups"
    (repo_dir / "docs" / "governance").mkdir(parents=True)
    (repo_dir / "config" / "research").mkdir(parents=True)
    (data_dir / "research" / "cs_mapt_workbench" / "drafts").mkdir(parents=True)
    (data_dir / "active_klines").mkdir(parents=True)

    # Create WAL-mode SQLite DB with uncommitted-to-main-file WAL data
    db_path = data_dir / "sigforge.db"
    conn = sqlite3.connect(db_path.as_posix())
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, val TEXT)")
    conn.execute("INSERT INTO items VALUES (1, 'wal_row')")
    conn.commit()
    try:
        (data_dir / "active_klines" / "sync_report.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        (data_dir / "research" / "cs_mapt_workbench" / "drafts" / "d1.json").write_text(json.dumps({"draft": 1}), encoding="utf-8")

        bk = mod.create_backup(
            repo_dir=repo_dir,
            data_dir=data_dir,
            backup_dir=backup_dir,
            include_env=False,
            retain=3,
            min_free_gb=0.01,
        )
        assert bk["status"] == "OK"
        assert bk["sqlite_count"] == 1
        assert bk["sqlite_all_integrity_ok"] is True

        rest = mod.verify_isolated_restore(Path(bk["archive_path"]))
        assert rest["status"] == "RESTORE_VERIFIED_OK"
        assert rest["archive_sha256_match"] is True
        assert rest["sqlite_all_ok"] is True
        assert rest["live_services_touched"] is False
        assert rest["live_data_overwritten"] is False
    finally:
        conn.close()


def test_isolate_active_klines_holdout_lossless(tmp_path: Path) -> None:
    """Task 1: pre-existing >= 2026-12-01 bars move cleanly to holdout DB with 0 remaining in main DB."""
    mod = _load_script_module("scripts/research/isolate_active_klines_holdout.py", "isolate_holdout_test")
    active_dir = tmp_path / "active_klines"
    holdout_dir = tmp_path / "active_klines_holdout"
    active_dir.mkdir()
    main_db = active_dir / "klines_1d.db"
    conn = sqlite3.connect(main_db.as_posix())
    conn.executescript(mod.HOLDOUT_SCHEMA)
    conn.execute("INSERT INTO symbols (id, symbol) VALUES (1, 'BTCUSDT')")
    ts_pre = int(datetime(2026, 11, 30, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    ts_ho = int(datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    conn.executemany(
        "INSERT INTO klines VALUES (?, ?, 100, 105, 95, 102, 10, 1000)",
        [(1, ts_pre), (1, ts_ho)],
    )
    conn.executemany(
        "INSERT INTO files VALUES (?, ?, ?, 1, 1, 0)",
        [("BTCUSDT", "2026-11", "sha_nov"), ("BTCUSDT", "2026-12-01", "sha_dec1")],
    )
    conn.commit()
    conn.close()

    res = mod.migrate_interval(active_dir, holdout_dir, "1d", cutoff_date=date(2026, 12, 1))
    assert res["status"] == "ISOLATED_OK"
    assert res["files_moved"] == 1
    assert res["klines_moved"] == 1
    assert res["main_remaining_files_ge_cutoff"] == 0
    assert res["main_remaining_klines_ge_cutoff"] == 0

    mconn = sqlite3.connect(f"file:{main_db.as_posix()}?mode=ro", uri=True)
    hconn = sqlite3.connect(f"file:{(holdout_dir / 'klines_1d.db').as_posix()}?mode=ro", uri=True)
    try:
        assert [r[0] for r in mconn.execute("SELECT ts FROM klines").fetchall()] == [ts_pre]
        assert [r[0] for r in hconn.execute("SELECT ts FROM klines").fetchall()] == [ts_ho]
        assert hconn.execute("SELECT sha256 FROM files WHERE period='2026-12-01'").fetchone()[0] == "sha_dec1"
    finally:
        mconn.close()
        hconn.close()


def test_exploratory_loaders_enforce_holdout_cutoff_and_auth_unsigned_reason(tmp_path: Path) -> None:
    """Task 1 & Task 5: SQLite fallback & JSON loader exclude >= 2026-12-01; unsigned template returns WORKBENCH_UNSIGNED_TEMPLATE."""
    from sigforge.application import cs_mapt_workbench_auth as wb_auth
    from sigforge.application import cs_mapt_workbench_service as wb_svc

    cutoff_ms = wb_svc._iso_day_to_ms("2026-12-01")
    db = tmp_path / "sigforge.db"
    conn = sqlite3.connect(db.as_posix())
    conn.execute("CREATE TABLE ohlcv (symbol TEXT, timeframe TEXT, ts_ms INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL)")
    rows = [("BTCUSDT", "1h", cutoff_ms - (50 - i) * 3_600_000, 100.0, 101.0, 99.0, 100.5, 10.0) for i in range(55)]
    conn.executemany("INSERT INTO ohlcv VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()

    loaded = wb_svc._load_sqlite_hourly_ro(db, ["BTCUSDT"])
    assert "BTCUSDT" in loaded
    assert int(loaded["BTCUSDT"].ts.max()) < cutoff_ms

    tpl = json.loads((ROOT / "config/research/cs_mapt_workbench_l2_grant_template_linux.json").read_text(encoding="utf-8"))
    ok, reason = wb_auth.verify_owner_attestation(tpl, signing_key="test-secret")
    assert not ok
    assert reason == "WORKBENCH_UNSIGNED_TEMPLATE"

    # Full sign roundtrip produces OK, and post-sign mutation triggers PAYLOAD_DRIFT
    signed = dict(tpl)
    signed["signature_status"] = "OWNER_SIGNED"
    p_sha = wb_auth.compute_grant_payload_sha256(signed)
    signed["owner_attestation"] = {
        "scheme": wb_auth.ATTESTATION_SCHEME,
        "payload_sha256": p_sha,
        "hmac_sha256": wb_auth.compute_owner_hmac(p_sha, "test-secret"),
    }
    assert wb_auth.verify_owner_attestation(signed, signing_key="test-secret") == (True, "OK")
    tampered = dict(signed)
    tampered["validity_days"] = 99
    assert wb_auth.verify_owner_attestation(tampered, signing_key="test-secret") == (False, "WORKBENCH_ATTESTATION_PAYLOAD_DRIFT")


def test_per_event_mark_price_funding_and_spec_sha_stability() -> None:
    """Verify exact per-settlement mark-price funding cashflow and unchanged canonical spec_sha256."""
    from sigforge.application import cs_mapt_workbench_auth as wb_auth
    from sigforge.layer7_evolution.research.cs_mapt_cs_runner import resolve_funding_cashflow_events
    from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
        default_params_for,
        validate_strategy_params,
    )

    t0 = 1_761_523_200_000  # 2025-10-27T00:00:00Z
    t1 = t0 + 8 * 3_600_000
    t2 = t0 + 16 * 3_600_000
    t3 = t0 + 20 * 3_600_000  # 4h gap slot
    rates = {"BTCUSDT": {t1: 0.0001, t2: 0.0002}}
    marks = {"BTCUSDT": {t1: 100.0, t2: 150.0}}
    gaps = {"BTCUSDT": [{"symbol": "BTCUSDT", "missing_ts_ms": t3, "interval_hours": 4}]}

    # Under OBSERVED_OR_BLOCK, gap slot inside window fails closed
    _, _, _, _, _, _, blocker = resolve_funding_cashflow_events(
        "BTCUSDT", t0, t3, signed_qty=10.0, fallback_px=90.0,
        funding_by_symbol=rates, funding_mark_by_symbol=marks, funding_gap_slots=gaps,
        funding_mode="OBSERVED_OR_BLOCK",
    )
    assert blocker is not None and blocker["status"] == "BLOCKED_MISSING_FUNDING_OBSERVATIONS"

    # Under L2_CONTRACT_PROXY, each observed event uses its own mark_price and gap uses fallback_px * 0.5x 8h proxy
    tot_cf, evs, obs_c, prx_c, mk_obs, mk_fb, blocker2 = resolve_funding_cashflow_events(
        "BTCUSDT", t0, t3, signed_qty=10.0, fallback_px=120.0,
        funding_by_symbol=rates, funding_mark_by_symbol=marks, funding_gap_slots=gaps,
        funding_mode="L2_CONTRACT_PROXY", approved_funding_proxy_rate=0.0001,
    )
    assert blocker2 is None
    assert (obs_c, prx_c, mk_obs, mk_fb) == (2, 1, 2, 1)
    assert len(evs) == 3
    expected_cf = (-10.0 * 100.0 * 0.0001) + (-10.0 * 150.0 * 0.0002) + (-10.0 * 120.0 * 0.00005)
    assert abs(tot_cf - expected_cf) < 1e-12
    # Must differ from naive fallback_px * sum(rates)
    naive_cf = -10.0 * 120.0 * (0.0001 + 0.0002 + 0.00005)
    assert abs(tot_cf - naive_cf) > 0.01

    # Verify INTRA derived warmup_hours == 30 and all 3 acceptance spec_sha256 unchanged
    acc = json.loads((ROOT / "config/research/cs_mapt_workbench_acceptance_specs.json").read_text(encoding="utf-8"))
    for entry in acc["specs"]:
        sid, preset, mode = entry["strategy_id"], entry["preset_id"], entry["mode"]
        raw = {
            **default_params_for(sid, preset),
            "window.start_utc": "2025-10-27",
            "window.end_utc": "2026-09-26",
            "cost.funding_mode": "L2_CONTRACT_PROXY",
        }
        val = validate_strategy_params(sid, mode, raw)
        assert val["spec_sha256"] == entry["canonical_spec_sha256"]
        if sid == "CS-MAPT-INTRA":
            assert val["derived_values"]["warmup_hours"] == 30

    # Verify Linux L2 grant template code_sha256 matches live repository LF SHA256s
    tpl = json.loads((ROOT / "config/research/cs_mapt_workbench_l2_grant_template_linux.json").read_text(encoding="utf-8"))
    assert tpl["code_sha256"] == wb_auth.compute_code_fingerprints(ROOT)


def test_unified_cs_mapt_metrics_v2_anchor_sortino_halt_and_legacy_factor() -> None:
    """Verify cs_mapt_metrics/2 fixes initial-anchor omission, Sortino, zero-var, halt time, and legacy by_factor detection."""
    from sigforge.layer7_evolution.research.cs_mapt_metrics import (
        METRICS_SCHEMA_VERSION,
        compute_equity_metrics,
        recompute_persisted_run_metrics,
    )

    day_ms = 86_400_000
    t0 = 1_766_707_200_000  # 2025-12-26T00:00:00Z
    # Simulate legacy CS curve omitting initial $100,000 anchor (first week dropped -5%)
    legacy_curve = [
        {"timestamp_ms": t0 + 7 * day_ms, "equity": 95000.0},
        {"timestamp_ms": t0 + 14 * day_ms, "equity": 97000.0},
        {"timestamp_ms": t0 + 21 * day_ms, "equity": 98000.0},
        {"timestamp_ms": t0 + 28 * day_ms, "equity": 99000.0},
        {"timestamp_ms": t0 + 35 * day_ms, "equity": 99500.0},
    ]
    m_anchored = compute_equity_metrics(
        legacy_curve,
        initial_equity=100000.0,
        anchor_timestamp_ms=t0,
        nominal_step_hours=168.0,
        drawdown_basis="WEEKLY_REBALANCE_SAMPLED",
        n_trades=20,
    )
    assert m_anchored["metrics_version"] == METRICS_SCHEMA_VERSION
    assert m_anchored["n_periods"] == 5
    assert m_anchored["max_drawdown"] == 0.05  # includes initial 100k -> 95k drawdown
    assert m_anchored["sortino"] is not None
    assert m_anchored["drawdown_basis"] == "WEEKLY_REBALANCE_SAMPLED"

    # Zero-variance / zero-trade edge case returns None for Sharpe/Sortino
    flat_curve = [
        {"timestamp_ms": t0, "equity": 100000.0},
        {"timestamp_ms": t0 + 40 * day_ms, "equity": 100000.0},
    ]
    m_flat = compute_equity_metrics(flat_curve, initial_equity=100000.0, n_trades=0)
    assert m_flat["sharpe"] is None and m_flat["sortino"] is None and m_flat["calmar"] is None
    assert m_flat["has_zero_variance"] is True

    # Halted trailing flat curve separates active_days vs halted_days and recomputes active_only_window
    halted_curve = [
        {"timestamp_ms": t0, "equity": 100000.0},
        {"timestamp_ms": t0 + 1 * day_ms, "equity": 102000.0},
        {"timestamp_ms": t0 + 2 * day_ms, "equity": 94000.0},
        {"timestamp_ms": t0 + 40 * day_ms, "equity": 94000.0},
    ]
    fake_res = {
        "strategy_id": "CS-MAPT-CS",
        "mode": "L2",
        "status": "DONE",
        "spec": {"params": {"window.start_utc": "2025-10-27", "capital.initial_usdt": 100000.0, "cs.rebalance_hours": 168}},
        "summary": {"n_trades": 10},
        "equity_curve": halted_curve,
        "attribution": {
            "by_symbol": {"BTCUSDT": -6000.0},
            "by_factor": {"F1": 120000.0, "F6": 70000.0},
        },
    }
    v2 = recompute_persisted_run_metrics(fake_res)
    assert v2 is not None
    assert v2["full_window"]["halted_days"] >= 35.0
    assert v2["active_only_window"] is not None
    assert v2["legacy_non_monetary_factor_attribution"] is True


def test_intra_v2_mtm_drawdown_gap_stop_halt_and_cash_conservation() -> None:
    """Verify INTRA v2_mtm_gap_fix: MTM drawdown (floating gain/loss), gap-open stop fill, latched halt & cash conservation."""
    import numpy as np

    from sigforge.indicators.series import OHLCVSeries
    from sigforge.layer7_evolution.research.cs_mapt_intra_runner import run_intra_backtest
    from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import default_params_for

    # Construct deterministic 15m panel: 260 bars (~65h)
    # With n=260, TSMOM warmup = min(120, 260//3) = 86 and step_stride=16 -> pos_i in [86, 102, 118, 134, 150, 166, ...].
    # At pos_i=134 (entry at t_next=135), positions open; bars 135..150 build floating profit (no false DD flatten);
    # at t_next=151 (pos_i=150), a sudden -30% / +30% gap open blows past stops -> conservative gap-open stop fill,
    # pushing MTM drawdown >= 6% and latching dd_halted=True so 0 trades ever open at pos_i >= 166!
    n = 260
    t0 = 1_761_523_200_000  # 2025-10-27T00:00:00Z
    ts = t0 + np.arange(n, dtype=np.int64) * 900_000
    syms = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
    bars_15m: dict[str, OHLCVSeries] = {}
    funding: dict[str, dict[int, float]] = {}
    funding_marks: dict[str, dict[int, float]] = {}

    for s_idx, sym in enumerate(syms):
        px = np.full(n, 100.0, dtype=np.float64)
        base_slope = 0.003 if s_idx < 2 else -0.003
        for i in range(1, 151):
            # Deterministic non-zero 4h return variance so _compute_trend_4h > 0.25
            jitter = 0.0015 if ((i // 16) % 2 == 0) else -0.0005
            px[i] = px[i - 1] * (1.0 + base_slope + (jitter if s_idx < 2 else -jitter))
        for i in range(151, n):
            if i == 151:
                px[i] = px[i - 1] * (0.68 if s_idx < 2 else 1.32)
            else:
                px[i] = px[i - 1] * (1.0 + base_slope * 0.2)

        op = np.roll(px, 1)
        op[0] = 100.0
        op[151] = px[151]
        hi = np.maximum(op, px) * 1.004
        lo = np.minimum(op, px) * 0.996
        vol = np.full(n, 5000.0, dtype=np.float64)
        qv = vol * px
        bars_15m[sym] = OHLCVSeries(
            ts=ts, open=op, high=hi, low=lo, close=px, volume=vol,
            timeframe_minutes=15, quote_volume=qv, taker_buy_volume=vol * 0.5,
        )
        funding[sym] = {int(t): 0.0001 for t in range(t0 + 8 * 3_600_000, int(ts[-1]) + 1, 8 * 3_600_000)}
        funding_marks[sym] = {int(t): float(px[min(n - 1, (t - t0) // 900_000)]) for t in funding[sym]}

    # Use TSMOM model with 2% risk/trade so gap shock easily crosses 6% MTM DD while testing gap-open stop fill
    params = {
        **default_params_for("CS-MAPT-INTRA", "intra_tsmom_baseline"),
        "window.start_utc": "2025-10-27",
        "window.end_utc": "2025-11-05",
        "cost.funding_mode": "OBSERVED_OR_BLOCK",
        "risk.per_trade_risk_pct": 0.02,
        "risk.intraday_drawdown_pct": 0.06,
        "intra.min_quote_24h": 1000.0,
    }
    res = run_intra_backtest(
        bars_15m,
        params,
        funding_by_symbol=funding,
        funding_mark_by_symbol=funding_marks,
    )
    assert res["status"] == "DONE"
    assert res["runner_version"] == "cs_mapt_intra_runner/v2_mtm_gap_fix"
    trades = res["trades"]
    assert len(trades) >= 2

    # 1) Verify gap-open stop fill occurred conservatively (worse than stop, never filled at stop)
    gapped = [t for t in trades if t.get("stop_gapped")]
    assert len(gapped) >= 1
    for t in gapped:
        assert t["exit_reason"] == "STOP_LOSS"
        if t["side"] == "LONG":
            assert t["exit_price"] < t["initial_stop"]
        else:
            assert t["exit_price"] > t["initial_stop"]

    # 2) Verify latched dd_halted prevents ANY re-entry after halt timestamp
    diag = res["diagnostics"]
    assert diag["dd_halted"] is True
    assert diag["dd_halt_utc"] is not None
    halt_utc = diag["dd_halt_utc"]
    for t in trades:
        assert t["entry_utc"] < halt_utc, f"Re-entry occurred after latched DD halt: {t}"

    # 3) Verify exact cash conservation (0 open positions after dd_halted flatten)
    sum_net = sum(float(t["net_pnl_usdt"]) for t in trades)
    sum_gross = sum(float(t["gross_pnl_usdt"]) for t in trades)
    sum_fee = sum(float(t["fee_usdt"]) for t in trades)
    sum_slip = sum(float(t["slippage_usdt"]) for t in trades)
    sum_fund = sum(float(t["funding_usdt"]) for t in trades)
    assert abs((sum_gross + sum_fund - sum_fee - sum_slip) - sum_net) < 1e-2
    assert abs((100000.0 + sum_net) - float(res["summary"]["final_equity"])) < 0.05
    # Verify per-trade initial_risk_usdt and r_multiple consistency
    for t in trades:
        assert t["initial_risk_usdt"] > 0
        assert abs(t["r_multiple"] - round(t["net_pnl_usdt"] / t["initial_risk_usdt"], 3)) <= 0.002


def test_amendment_grant_preserves_remaining_budget_and_anti_replay(tmp_path: Path, monkeypatch) -> None:
    """Verify non-resetting campaign budget, code-bundle anti-replay, rollback safety, and overwrite guard."""
    import importlib.util
    from datetime import datetime, timezone

    from sigforge.application import cs_mapt_workbench_auth as wb_auth
    from sigforge.application.research_records import RecordError, spec_sha256

    # 1) Verify all 12 research-affecting modules (incl. cs_mapt_metrics & cs_mapt_workbench_service) are bound
    fps = wb_auth.compute_code_fingerprints(ROOT)
    assert len(fps) == 12
    assert "src/sigforge/layer7_evolution/research/cs_mapt_metrics.py" in fps
    assert "src/sigforge/application/cs_mapt_workbench_service.py" in fps
    assert "src/sigforge/layer2_factor/cs_mapt_l1.py" in fps

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    old_grant_sha = "1" * 64
    new_grant_sha_1 = "2" * 64
    new_grant_sha_2 = "3" * 64
    code_bundle_sha = spec_sha256(fps)
    spec_sha = "ed1cf7eb90c030f0afa09f03c467fa47316de095d76f5dab137fc3c9bae48dda"

    # Seed 3 historical RESERVE rows in audit.jsonl + 1 legacy claim under old_grant_sha
    for idx in range(3):
        wb_auth.append_workbench_audit(
            data_dir,
            {"event": "RESERVE", "grant_sha256": old_grant_sha, "trials_reserved": 1, "record_id": f"M-OLD-{idx}"},
        )
    legacy_claim = data_dir / wb_auth.CLAIMS_RELPATH / spec_sha[:16]
    legacy_claim.mkdir(parents=True)
    (legacy_claim / "claim.json").write_text(json.dumps({"grant_sha256": old_grant_sha, "spec_sha256": spec_sha}), encoding="utf-8")

    # Under old grant, spec is STILL blocked; under new code_bundle_sha, spec is allowed once
    assert wb_auth.is_spec_claimed_for_grant(data_dir, spec_sha, old_grant_sha) is True
    assert wb_auth.is_spec_claimed_for_grant(data_dir, spec_sha, new_grant_sha_1, code_bundle_sha=code_bundle_sha) is False

    # Reserve once under new_grant_sha_1 + code_bundle_sha (total campaign audit trials now = 4)
    rec = {"record_id": "MI-AMEND-01", "spec_sha256": spec_sha, "spec": {"strategy_id": "CS-MAPT-INTRA", "mode": "L2"}}
    wb_auth.reserve_workbench_attempt(
        data_dir, kind="cs_mapt_intra", record=rec, grant_sha=new_grant_sha_1,
        code_bundle_sha=code_bundle_sha, required_trials=1, approved_by="IneffableGS", now=datetime.now(timezone.utc),
    )
    assert legacy_claim.is_dir()  # Legacy claim untouched!
    # Re-signing on IDENTICAL code (different grant_sha new_grant_sha_2, SAME code_bundle_sha) CANNOT bypass anti-replay!
    assert wb_auth.is_spec_claimed_for_grant(data_dir, spec_sha, new_grant_sha_2, code_bundle_sha=code_bundle_sha) is True
    try:
        wb_auth.reserve_workbench_attempt(
            data_dir, kind="cs_mapt_intra", record=rec, grant_sha=new_grant_sha_2,
            code_bundle_sha=code_bundle_sha, required_trials=1, approved_by="IneffableGS", now=datetime.now(timezone.utc),
        )
        raise AssertionError("Expected WORKBENCH_ATTEMPT_CONSUMED")
    except RecordError as exc:
        assert exc.code == "WORKBENCH_ATTEMPT_CONSUMED"

    # Re-signing amendment (max_trials=27, prior=3, new_grant_sha_2) CANNOT reset remaining above 30 - 4 = 26
    resigned_grant = {"budget": {"max_trials": 27}, "prior_trials_consumed": 3, "total_campaign_cap": 30}
    usage_resigned = wb_auth._compute_budget_usage(data_dir, resigned_grant, new_grant_sha_2)
    assert usage_resigned["campaign_audit_trials_used"] == 4
    assert usage_resigned["cumulative_used_trials"] == 4
    assert usage_resigned["remaining_trials"] == 26
    assert usage_resigned["total_campaign_cap"] == 30

    # Rolling back to original grant (max_trials=30, prior=0, old_grant_sha) CANNOT reset remaining above 30 - 4 = 26
    rollback_grant = {"budget": {"max_trials": 30}, "prior_trials_consumed": 0}
    usage_rollback = wb_auth._compute_budget_usage(data_dir, rollback_grant, old_grant_sha)
    assert usage_rollback["cumulative_used_trials"] == 4
    assert usage_rollback["remaining_trials"] == 26
    assert usage_rollback["total_campaign_cap"] == 30

    # Verify amendment template invariants (27 remaining + 3 prior = 30, fixed expiry, live 12-file code_sha256 match)
    amend_path = ROOT / "config/research/cs_mapt_workbench_l2_grant_template_linux_amendment_01.json"
    amend = json.loads(amend_path.read_text(encoding="utf-8"))
    assert amend["prior_trials_consumed"] == 3
    assert amend["budget"]["max_trials"] == 27
    assert amend["total_campaign_cap"] == 30
    assert amend["expires"] == "2027-01-24T16:03:10.736291+00:00"
    assert amend["code_sha256"] == fps
    assert spec_sha256(amend)

    # Verify sign_cs_mapt_workbench_grant.py refuses unconditional overwrite of an already-active amendment
    spec_mod = importlib.util.spec_from_file_location("sign_wb_guard", ROOT / "scripts/governance/sign_cs_mapt_workbench_grant.py")
    assert spec_mod and spec_mod.loader
    sign_mod = importlib.util.module_from_spec(spec_mod)
    spec_mod.loader.exec_module(sign_mod)
    key_file = tmp_path / "owner.key"
    key_file.write_text("unit-test-owner-signing-key-2026", encoding="utf-8")
    out_grant = tmp_path / "active_amendment.json"
    monkeypatch.delenv(wb_auth.OWNER_KEY_ENV, raising=False)
    monkeypatch.setenv(wb_auth.OWNER_KEY_FILE_ENV, str(key_file))
    rc1 = sign_mod.main([
        "--owner", "IneffableGS",
        "--max-trials", "27",
        "--expires-at", "2027-01-24T16:03:10.736291+00:00",
        "--template", str(amend_path),
        "--key-file", str(key_file),
        "--output", str(out_grant),
    ])
    assert rc1 == 0
    # Re-running even with --supersede-active MUST refuse (rc == 3) when grant_id & code_sha256 already match!
    rc2 = sign_mod.main([
        "--owner", "IneffableGS",
        "--max-trials", "27",
        "--expires-at", "2027-01-24T16:03:10.736291+00:00",
        "--template", str(amend_path),
        "--key-file", str(key_file),
        "--output", str(out_grant),
        "--supersede-active",
    ])
    assert rc2 == 3


def test_multiyear_sqlite_loader_mark_tiers_no_dup_anchor_and_exogenous_regimes(tmp_path: Path) -> None:
    """Verify Stage-B multi-year SQLite loader (Holdout isolation, mark-source tiers, HAC T_eff, no duplicate anchor)."""
    import sqlite3

    import numpy as np

    from sigforge.application import cs_mapt_workbench_service as wb_svc
    from sigforge.layer7_evolution.research.cs_mapt_cs_runner import run_cs_l2_backtest
    from sigforge.layer7_evolution.research.cs_mapt_metrics import recompute_persisted_run_metrics
    from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import default_params_for

    snap = tmp_path / "cs_mapt_multiyear"
    snap.mkdir()
    k_db = snap / "klines_1h_fixed20_2020_202611.db"
    f_db = snap / "funding_mark_fixed20_2021_202611.db"

    # Build compact 12-symbol x 90-day hourly fixture + 1 post-Holdout bar that MUST be filtered out!
    syms = [
        "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT",
        "ADAUSDT", "LINKUSDT", "LTCUSDT", "TRXUSDT", "UNIUSDT", "NEARUSDT",
    ]
    t0 = 1_609_718_400_000  # 2021-01-04T00:00:00Z (Monday)
    n_h = 24 * 120  # 120 days -> 60d warmup + ~8 weekly rebalances
    holdout_ts = 1_796_083_200_000  # 2026-12-01T00:00:00Z

    kcon = sqlite3.connect(k_db)
    kcon.execute(
        "CREATE TABLE klines_1h (symbol TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL, quote_volume REAL, PRIMARY KEY (symbol, ts))"
    )
    fcon = sqlite3.connect(f_db)
    fcon.execute(
        "CREATE TABLE funding_events (symbol TEXT, funding_time_ms INTEGER, funding_rate REAL, mark_price REAL, mark_price_source TEXT, rate_source TEXT, PRIMARY KEY (symbol, funding_time_ms))"
    )

    for idx, sym in enumerate(syms):
        # Dynamic listing test: NEARUSDT starts 30 days later
        start_off = 24 * 30 if sym == "NEARUSDT" else 0
        drift = 0.00025 * (idx - 5.5)
        px = 100.0
        k_rows = []
        f_rows = []
        for h in range(start_off, n_h):
            ts = t0 + h * 3_600_000
            px = max(1.0, px * (1.0 + drift + 0.004 * np.sin((h + idx) / 11.0)))
            k_rows.append((sym, ts, px * 0.999, px * 1.003, px * 0.997, px, 1000.0, px * 1000.0))
            if h > start_off and h % 8 == 0:
                msrc = "OBSERVED_SETTLEMENT_MARK" if h >= n_h - 24 * 20 else "MARK_KLINE_1H_CAUSAL_PROXY"
                f_rows.append((sym, ts, 0.0001, px * 1.0001, msrc, "TEST"))
        # Inject forbidden Holdout row (2026-12-01) — MUST be excluded by loader!
        k_rows.append((sym, holdout_ts, 99999.0, 99999.0, 99999.0, 99999.0, 1.0, 99999.0))
        f_rows.append((sym, holdout_ts, 0.5, 99999.0, "OBSERVED_SETTLEMENT_MARK", "HOLDOUT"))
        kcon.executemany("INSERT INTO klines_1h VALUES (?,?,?,?,?,?,?,?)", k_rows)
        fcon.executemany("INSERT INTO funding_events VALUES (?,?,?,?,?,?)", f_rows)
    kcon.commit()
    kcon.close()
    fcon.commit()
    fcon.close()
    (snap / "snapshot_manifest.json").write_text(json.dumps({"schema": "cs_mapt_multiyear_snapshot/1"}), encoding="utf-8")

    f_marks: dict[str, dict[int, float]] = {}
    f_msrcs: dict[str, dict[int, str]] = {}
    hourly, funding, gaps, prov = wb_svc._load_multiyear_sqlite_dataset(
        snap, syms, t0, holdout_ts + 86_400_000,
        out_funding_marks=f_marks, out_funding_mark_sources=f_msrcs,
    )
    assert prov["source"] == "MULTIYEAR_SQLITE_SNAPSHOT"
    assert wb_svc.classify_data_origin({"data_provenance": prov}) == "REAL_HISTORICAL"
    assert len(hourly) == 12
    assert max(int(s.ts[-1]) for s in hourly.values()) < holdout_ts
    assert all(tf < holdout_ts for m in funding.values() for tf in m)

    params = {
        **default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline"),
        "window.start_utc": "2021-01-04",
        "window.end_utc": "2021-05-04",
        "cs.factors.enabled": ["F3"],
        "cs.factors.weights": {**default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")["cs.factors.weights"], "F1": 0.0, "F3": 1.0, "F6": 0.0},
        "cs.selection.entry_quantile": 0.20,
        "cs.selection.retain_quantile": 0.35,
        "cost.funding_mode": "L2_CONTRACT_PROXY",
    }
    res = run_cs_l2_backtest(
        hourly,
        params,
        funding_by_symbol=funding,
        funding_mark_by_symbol=f_marks,
        funding_mark_source_by_symbol=f_msrcs,
        funding_gap_slots=gaps,
        approved_funding_proxy_rate=0.0001,
    )
    assert res["status"] == "DONE"
    assert res["runner_version"] == "cs_mapt_cs_runner/v1.2_multiyear"
    fa = res["funding_audit"]
    assert fa["observed_settlement_mark_events"] > 0
    assert fa["mark_kline_1h_causal_proxy_events"] > 0
    assert fa["fallback_price_events"] == 0
    # Verify exogenous regime & calendar year attribution populated
    assert res["attribution"]["by_exogenous_trend_regime"]
    assert res["attribution"]["by_exogenous_vol_regime"]
    assert "2021" in res["attribution"]["by_calendar_year"]
    # Verify NO duplicate anchor when recomputing persisted metrics_v2 on already-anchored curve
    res_with_spec = {**res, "spec": {"params": params}}
    v2 = recompute_persisted_run_metrics(res_with_spec)
    assert v2 is not None
    assert v2["full_window"]["n_periods"] == res["summary"]["n_periods"]
    assert v2["full_window"]["n_points"] == len(res["equity_curve"])
    assert v2["full_window"]["autocorr_lag1"] is not None
    assert v2["full_window"]["se_sharpe_hac"] is not None
    # Verify exact cash conservation
    cb = res["attribution"]["cost_breakdown"]
    gross = sum(res["attribution"]["by_symbol"].values())
    net = res["summary"]["final_equity"] - 100000.0
    assert abs((gross + cb["funding_usdt"] - cb["fees_usdt"] - cb["slippage_usdt"]) - net) < 0.05


def test_sync_forward_aux_full_pit_roster_immutability_and_diffs(tmp_path: Path, monkeypatch) -> None:
    """Verify Stage-C forward PIT roster freezes full-market snapshots immutably and logs add/delist/rule diffs."""
    import gzip
    import importlib.util
    import sqlite3
    from datetime import date

    spec = importlib.util.spec_from_file_location("sync_fwd_aux_pit", ROOT / "scripts/research/sync_forward_aux.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    out_dir = tmp_path / "forward_aux"
    out_dir.mkdir()
    conn = sqlite3.connect(out_dir / "forward_aux.db")
    conn.executescript(mod.AUX_SCHEMA)

    monkeypatch.setattr(
        mod,
        "_get_json",
        lambda url: [
            {"symbol": "BTCUSDT", "quoteVolume": "1000000000", "volume": "10000", "count": 50000, "lastPrice": "95000"},
            {"symbol": "OLDUSDT", "quoteVolume": "5000000", "volume": "500", "count": 1200, "lastPrice": "1.2"},
        ]
        if "ticker/24hr" in url
        else {},
    )

    ex_day1 = {
        "symbols": [
            {
                "symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL",
                "baseAsset": "BTC", "quoteAsset": "USDT", "marginAsset": "USDT", "onboardDate": 1569398400000,
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.1"}, {"filterType": "LOT_SIZE", "stepSize": "0.001"}],
            },
            {
                "symbol": "OLDUSDT", "status": "TRADING", "contractType": "PERPETUAL",
                "baseAsset": "OLD", "quoteAsset": "USDT", "marginAsset": "USDT", "onboardDate": 1700000000000,
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.01"}],
            },
        ]
    }
    d1 = date(2026, 12, 26)
    rep1 = mod._sync_full_pit_roster(conn, out_dir, ex_day1, {"BTCUSDT": 8}, d1)
    assert rep1["immutable_reused"] is False
    assert rep1["total_symbols"] == 2
    assert rep1["trading_usdt_perpetuals"] == 2
    assert rep1["events_detected"] == 0
    sha_day1 = rep1["sha256"]

    # Idempotent re-run on same day MUST NOT overwrite existing file or change SHA256
    ex_day1_mutated = {"symbols": []}
    rep1_again = mod._sync_full_pit_roster(conn, out_dir, ex_day1_mutated, {}, d1)
    assert rep1_again["immutable_reused"] is True
    assert rep1_again["sha256"] == sha_day1
    assert rep1_again["total_symbols"] == 2

    # Next day: OLDUSDT status changes to SETTLING, BTCUSDT tickSize changes, NEWUSDT added
    ex_day2 = {
        "symbols": [
            {
                "symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL",
                "baseAsset": "BTC", "quoteAsset": "USDT", "marginAsset": "USDT", "onboardDate": 1569398400000,
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.01"}, {"filterType": "LOT_SIZE", "stepSize": "0.001"}],
            },
            {
                "symbol": "OLDUSDT", "status": "SETTLING", "contractType": "PERPETUAL",
                "baseAsset": "OLD", "quoteAsset": "USDT", "marginAsset": "USDT", "onboardDate": 1700000000000,
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.01"}],
            },
            {
                "symbol": "NEWUSDT", "status": "TRADING", "contractType": "PERPETUAL",
                "baseAsset": "NEW", "quoteAsset": "USDT", "marginAsset": "USDT", "onboardDate": 1798329600000,
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.001"}],
            },
        ]
    }
    d2 = date(2026, 12, 27)
    rep2 = mod._sync_full_pit_roster(conn, out_dir, ex_day2, {"BTCUSDT": 8, "NEWUSDT": 4}, d2)
    assert rep2["immutable_reused"] is False
    assert rep2["total_symbols"] == 3
    assert rep2["trading_usdt_perpetuals"] == 2
    assert rep2["events_detected"] == 3

    ev_lines = [
        json.loads(l)
        for l in (out_dir / "pit_roster/universe_events.ndjson").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    ev_map = {e["symbol"]: e for e in ev_lines}
    assert ev_map["BTCUSDT"]["event_type"] == "RULE_CHANGE"
    assert ev_map["OLDUSDT"]["event_type"] == "STATUS_CHANGE"
    assert ev_map["NEWUSDT"]["event_type"] == "CONTRACT_ADDED"
    # Verify gzipped roster is readable and tagged Holdout-isolated
    doc2 = json.loads(gzip.decompress((out_dir / rep2["file"]).read_bytes()).decode("utf-8"))
    assert doc2["holdout_isolated"] is True
    assert doc2["evidence_confidence"] == "AUTHORITATIVE_OBSERVED"
    conn.close()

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

"""Unit & API contract tests for PIT Data Observatory, Research Evidence Lineage, and Portfolio Risk endpoints.

Uses temporary isolated workspaces and synthetic SQLite PIT fixtures only.
Zero modification to real research databases, zero trial consumption, zero Holdout access.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api import bridge_pit_observatory as pit_bridge
from sigforge.application import cs_mapt_workbench_auth as wb_auth
from sigforge.application import pit_observatory_service as pit_svc
from sigforge.layer0_universe.pit_um_futures import DAY_MS, HOLDOUT_CUTOFF_UTC


def _build_synthetic_pit_db(db_path: Path) -> Path:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE contracts (
                symbol TEXT PRIMARY KEY,
                contract_type TEXT,
                asset_class TEXT,
                lifecycle_status TEXT,
                evidence_confidence TEXT,
                first_archive_ts_ms INTEGER,
                last_archive_ts_ms INTEGER,
                funding_archive_months INTEGER,
                mark_archive_months INTEGER,
                migration_target TEXT,
                ticker_reuse_split_ts_ms INTEGER
            );
            CREATE TABLE daily_klines (
                symbol TEXT,
                day_ts_ms INTEGER,
                open REAL, high REAL, low REAL, close REAL, volume REAL, quote_volume REAL,
                PRIMARY KEY (symbol, day_ts_ms)
            );
            """
        )
        t0 = int(datetime(2022, 4, 1, tzinfo=timezone.utc).timestamp() * 1000)
        syms = [
            ("BTCUSDT", "PERPETUAL", "CRYPTO_PERPETUAL", "ACTIVE_TRADING", 1e9, None, None),
            ("ETHUSDT", "PERPETUAL", "CRYPTO_PERPETUAL", "ACTIVE_TRADING", 8e8, None, None),
            ("SOLUSDT", "PERPETUAL", "CRYPTO_PERPETUAL", "ACTIVE_TRADING", 5e8, None, None),
            ("LUNAUSDT", "PERPETUAL", "CRYPTO_PERPETUAL", "DELISTED_GONE_FROM_EXCHANGEINFO", 6e8, None, None),
            ("MATICUSDT", "PERPETUAL", "CRYPTO_PERPETUAL", "MIGRATED_OR_REBRANDED", 4e8, "POLUSDT", None),
            ("ANTUSDT", "TRADIFI_PERPETUAL", "TRADFI_EQUITY_PERP", "ACTIVE_TRADING", 2e8, None,
             int(datetime(2024, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)),
        ]
        for sym, ct, ac, life, qv, mig, split_ms in syms:
            conn.execute(
                "INSERT INTO contracts VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (sym, ct, ac, life, "ARCHIVE_EVIDENCE_RECONSTRUCTED", t0, t0 + 60 * DAY_MS, 12, 12, mig, split_ms),
            )
            # LUNA stops trading after day 41 (2022-05-12)
            max_days = 41 if sym == "LUNAUSDT" else 65
            for d in range(max_days):
                ts = t0 + d * DAY_MS
                conn.execute(
                    "INSERT INTO daily_klines VALUES (?,?,?,?,?,?,?,?)",
                    (sym, ts, 100.0, 105.0, 95.0, 102.0, 1000.0, qv),
                )
        conn.commit()
    finally:
        conn.close()
    return db_path


def test_pit_observatory_routes_with_synthetic_pit_db_and_frozen_budget(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "data"
    root = tmp_path / "repo"
    data_dir.mkdir(parents=True)
    root.mkdir(parents=True)

    pit_db = _build_synthetic_pit_db(data_dir / "research" / "pit_um_futures" / "pit_um_futures_2020_202611.db")
    monkeypatch.setenv("SIGFORGE_PIT_UM_DB", str(pit_db))

    # Place a read-only freeze sentinel in isolated data_dir (15/30 frozen)
    sentinel = data_dir / wb_auth.BUDGET_FROZEN_RELPATH
    sentinel.parent.mkdir(parents=True, exist_ok=True)
    sentinel.write_text(
        json.dumps({"reason_code": "DSR_STOP_GATE_15_TRIALS", "cumulative_trials_at_freeze": 15}),
        encoding="utf-8",
    )

    app = FastAPI()
    monkeypatch.setattr(pit_bridge, "_data", lambda _req: data_dir)
    monkeypatch.setattr(pit_bridge, "_root", lambda: root)
    app.include_router(pit_bridge.router)
    client = TestClient(app)

    # 1. PIT Summary + 5-layer readiness detects workbench wiring gap honestly
    r_sum = client.get("/api/research/pit/summary")
    assert r_sum.status_code == 200
    body_sum = r_sum.json()
    assert body_sum["active_mode"] == "LIVE_PIT_UM_SQLITE"
    assert body_sum["holdout_cutoff_utc"] == HOLDOUT_CUTOFF_UTC
    assert body_sum["authorizes_orders"] is False
    assert body_sum["live_eligible"] is False
    layers = {x["id"]: x for x in body_sum["readiness"]["layers"]}
    assert layers["pit_engine_primitives"]["status"] == "READY"
    assert layers["workbench_execution_wiring"]["status"] == "WIRING_GAP_BLOCKED"
    assert layers["research_authorization"]["status"] == "BUDGET_FROZEN"
    assert len(body_sum["readiness"]["wiring_gaps"]) >= 1

    # 2. PIT Evolution uses PitUmUniverseEngine (mode=ro), shows LUNA causal exit & defined edges only
    r_evo = client.get("/api/research/pit/evolution?top_n=10")
    assert r_evo.status_code == 200
    body_evo = r_evo.json()
    assert body_evo["status"] == "LIVE_PIT_UM_SQLITE"
    assert len(body_evo["snapshots"]) >= 4
    assert all(s["date"] < HOLDOUT_CUTOFF_UTC for s in body_evo["snapshots"])
    # ANTUSDT before 2024-06 split is preserved as historical CRYPTO_PERPETUAL
    assert any(
        any(m["symbol"] == "ANTUSDT" for m in snap["members"])
        for snap in body_evo["snapshots"]
    )

    # 3. PIT Lifecycle exposes 5-level confidence taxonomy, ticker reuse, and archive gaps vs delistings
    r_life = client.get("/api/research/pit/lifecycle")
    assert r_life.status_code == 200
    body_life = r_life.json()
    assert body_life["source_kind"] == "PIT_UM_SQLITE"
    assert "ARCHIVE_EVIDENCE_RECONSTRUCTED" in body_life["confidence_taxonomy"]
    assert len(body_life["ticker_reuse_splits"]) >= 3
    assert any(g["category"] == "SHORT_ARCHIVE_GAP" for g in body_life["archive_gaps_vs_delistings"])

    # 4. PIT Quality Matrix enforces L2 != L3 guard & exposes 253 vs 267 version index
    r_qual = client.get("/api/research/pit/quality-matrix")
    assert r_qual.status_code == 200
    body_qual = r_qual.json()
    assert body_qual["governance_guards"]["l2_data_ready_equals_l3_replay_eligible"] is False
    assert body_qual["governance_guards"]["market_coverage_equals_economic_completeness"] is False
    assert any(v["version_id"] == "PIT-CRYPTO-267-SNAPSHOT-V1" for v in body_qual["version_index"])

    # 5. Research Evidence Observatory
    r_ev = client.get("/api/research/observatory/evidence")
    assert r_ev.status_code == 200
    body_ev = r_ev.json()
    assert body_ev["authorization"]["budget_frozen"] is True
    assert body_ev["authorization"]["effective_remaining_trials"] == 0
    assert len(body_ev["archived_campaign_lineage"]) >= 8
    assert len(body_ev["hypothesis_evidence_map"]) >= 8

    # 6. Portfolio Risk Observatory (zero trials, S1/S2/S4 isolated)
    r_risk = client.get("/api/research/observatory/risk")
    assert r_risk.status_code == 200
    body_risk = r_risk.json()
    assert body_risk["authorizes_orders"] is False
    assert any(p["risk_cluster"] == "MOMENTUM_REVERSAL_CLUSTER" for p in body_risk["strategy_correlation_pairs"])
    assert any("0.5×" in h["title_zh"] for h in body_risk["pending_hypotheses"])

    # 7. Lightweight Home Summary
    r_home = client.get("/api/research/observatory/home-summary")
    assert r_home.status_code == 200
    body_home = r_home.json()
    assert body_home["research_authorization"]["budget_frozen"] is True
    assert body_home["research_authorization"]["effective_remaining_trials"] == 0
    assert body_home["p5_continuity_state"] == "P5_FAIL_CLOSED"


def test_pit_observatory_degrades_honestly_when_no_local_snapshots(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("SIGFORGE_PIT_UM_DB", raising=False)
    monkeypatch.delenv("SIGFORGE_PIT_SNAPSHOT_DIR", raising=False)
    data_dir = tmp_path / "empty_data"
    root = tmp_path / "empty_repo"
    data_dir.mkdir()
    root.mkdir()

    evo = pit_svc.get_pit_evolution(data_dir, root)
    assert evo["status"] == "UNAVAILABLE"
    assert evo["snapshots"] == []

    summary = pit_svc.get_pit_summary(data_dir, root)
    assert summary["active_mode"] == "ARCHIVE_METADATA_ONLY"
    assert summary["full_snapshot_verification_status"] == "FULL_SNAPSHOT_NOT_VERIFIED"
    assert summary["authorizes_orders"] is False


def test_pit_observatory_security_redaction_traversal_and_corrupt_db(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "data"
    root = tmp_path / "repo"
    data_dir.mkdir(parents=True)
    root.mkdir(parents=True)

    app = FastAPI()
    monkeypatch.setattr(pit_bridge, "_data", lambda _req: data_dir)
    monkeypatch.setattr(pit_bridge, "_root", lambda: root)
    app.include_router(pit_bridge.router)
    client = TestClient(app)

    # 1. Path traversal in env var is rejected fail-closed
    monkeypatch.setenv("SIGFORGE_PIT_UM_DB", str(data_dir / ".." / ".." / "etc" / "passwd.db"))
    r_sum = client.get("/api/research/pit/summary")
    assert r_sum.status_code == 200
    body = r_sum.json()
    assert body["resolved_sources"]["pit_um_db"]["available"] is False
    assert body["resolved_sources"]["env_override_rejected"]["SIGFORGE_PIT_UM_DB"] is True
    # Must never leak absolute host temp path into public read response
    assert str(tmp_path) not in json.dumps(body)

    # 2. Corrupted SQLite file degrades cleanly (no 500, no traceback/path leak)
    corrupt_db = data_dir / "research" / "pit_um_futures" / "pit_um_futures_2020_202611.db"
    corrupt_db.parent.mkdir(parents=True, exist_ok=True)
    corrupt_db.write_bytes(b"NOT_A_VALID_SQLITE_HEADER_1234567890")
    monkeypatch.setenv("SIGFORGE_PIT_UM_DB", str(corrupt_db))
    r_evo = client.get("/api/research/pit/evolution")
    assert r_evo.status_code == 200
    assert r_evo.json()["status"] == "CORRUPTED_OR_UNSUPPORTED_SCHEMA"
    assert str(tmp_path) not in r_evo.text

    r_life = client.get("/api/research/pit/lifecycle")
    assert r_life.status_code == 200
    assert r_life.json()["source_kind"] == "CORRUPTED_OR_UNSUPPORTED_SCHEMA"

    # 3. Malformed query parameters return 422 instead of 500
    r_bad_date = client.get("/api/research/pit/evolution?start_utc=bad-date")
    assert r_bad_date.status_code == 422
    r_bad_range = client.get("/api/research/pit/evolution?start_utc=2024-01-01&end_utc=2023-01-01")
    assert r_bad_range.status_code == 422


def test_pit_evolution_as_of_blocks_future_leakage_vs_retrospective(tmp_path: Path, monkeypatch):
    data_dir = tmp_path / "data"
    root = tmp_path / "repo"
    data_dir.mkdir(parents=True)
    root.mkdir(parents=True)

    pit_db = _build_synthetic_pit_db(data_dir / "research" / "pit_um_futures" / "pit_um_futures_2020_202611.db")
    monkeypatch.setenv("SIGFORGE_PIT_UM_DB", str(pit_db))

    app = FastAPI()
    monkeypatch.setattr(pit_bridge, "_data", lambda _req: data_dir)
    monkeypatch.setattr(pit_bridge, "_root", lambda: root)
    app.include_router(pit_bridge.router)
    client = TestClient(app)

    # Default view_mode is strictly causal AS_OF
    r_asof = client.get("/api/research/pit/evolution?top_n=10&view_mode=AS_OF")
    assert r_asof.status_code == 200
    asof = r_asof.json()
    assert asof["view_mode"] == "AS_OF"
    assert asof["full_snapshot_verification_status"] == "FULL_SNAPSHOT_NOT_VERIFIED"
    first_snap = next(s for s in asof["snapshots"] if s["members"])
    assert first_snap["delisted_member_count"] is None
    assert first_snap["overlap_with_fixed20"] is None
    assert len(first_snap["members"]) >= 5
    for m in first_snap["members"]:
        # Zero future leakage: LUNA not yet delisted, MATIC not yet migrated, ANT not yet TradFi, fixed_20 hidden
        assert m["lifecycle_status"] == "ACTIVE_AS_OF"
        assert m["migration_target"] is None
        assert m["in_fixed_20"] is None
        assert m["ticker_reuse_observed"] is False
    assert asof["defined_edges"] == []

    # Explicit RETROSPECTIVE mode reveals subsequent delisting, migration & fixed_20 overlay
    r_retro = client.get("/api/research/pit/evolution?top_n=10&view_mode=RETROSPECTIVE")
    assert r_retro.status_code == 200
    retro = r_retro.json()
    assert retro["view_mode"] == "RETROSPECTIVE"
    retro_first = next(s for s in retro["snapshots"] if s["members"])
    assert retro_first["overlap_with_fixed20"] is not None
    by_sym = {m["symbol"]: m for m in retro_first["members"]}
    assert by_sym["LUNAUSDT"]["lifecycle_status"] == "DELISTED_GONE_FROM_EXCHANGEINFO"
    assert by_sym["MATICUSDT"]["migration_target"] == "POLUSDT"
    assert by_sym["ANTUSDT"]["ticker_reuse_observed"] is True
    assert any(e["relation_type"].startswith("MIGRATION") for e in retro["defined_edges"])

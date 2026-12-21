"""Targeted tests for CS-MAPT L1 loop, time-varying paired adapter, L2 candidate, and suite integration.

Synthetic fixtures only: zero real-return executions, zero unauthorized trials.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api import bridge_research_authoring as bridge
from sigforge.api.auth import install_api_auth
from sigforge.application import cs_mapt_l1_job as l1_job
from sigforge.application import cs_mapt_pair_job as pair_job
from sigforge.application import research_authoring as ra
from sigforge.application.cs_mapt_preflight import check_registered_pair, inspect_cs_mapt_readiness
from sigforge.application.research_records import RecordError, spec_sha256
from sigforge.contracts.funding_semantics import FundingIndex
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer2_factor.cs_mapt_l1 import (
    FoldSpec,
    build_causal_frames,
    build_forward_labels,
    evaluate_l1_study,
    resample_minutes_to_hourly,
)
from sigforge.layer7_evolution.research import paired_replay
from sigforge.layer7_evolution.research.cs_mapt_suite import (
    CausalBOCPD,
    DualAlphaCoordinator,
    SuiteFeatureFlags,
    evaluate_cs_sleeve,
    evaluate_probability_overlay,
    evaluate_tail_risk_overlay,
)
from sigforge.layer7_evolution.research.historical_precision import audit_universe_historical_precision
from sigforge.layer7_evolution.research.paired_execution_adapter import (
    compute_pair_primary_statistics,
    parse_fee_schedule,
    parse_margin_schedule,
    parse_rule_schedule,
)
from sigforge.layer7_evolution.research.paired_momentum import CASES, PairedDecision
from sigforge.layer7_evolution.research.planned_risk import Exposure, RiskBudget
from sigforge.layer7_evolution.research.shared_events import OrderTerms
from sigforge.layer7_evolution.research.target_instructions import TargetInstruction
from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH
from tests import test_shared_events as fixture


def _synthetic_hourly_and_minutes(n_symbols: int = 12, n_days: int = 40):
    """Build deterministic synthetic minute & hourly panels for L1 testing."""
    rng = np.random.default_rng(12345)
    start_ms = 20_000 * DAY_MS
    n_hours = n_days * 24
    # Build 1m bars only at hour boundaries + minute offsets needed for entry/exit
    # For full resampling test, build 60-minute chunks for 2 days on one symbol separately;
    # here build exact OHLCVSeries hourly + sparse 1m opens at T+120s for fast test execution.
    from sigforge.indicators.series import OHLCVSeries

    hour_ts = np.arange(start_ms, start_ms + n_hours * 3_600_000, 3_600_000, dtype=np.int64)
    hourly = {}
    min_ts = {}
    min_open = {}
    symbols = ["BTCUSDT"] + [f"SYM{i:02d}USDT" for i in range(1, n_symbols)]
    for idx, sym in enumerate(symbols):
        drift = 0.0001 * (idx - n_symbols / 2)
        rets = rng.normal(drift, 0.008, size=n_hours)
        close = 100.0 * np.exp(np.cumsum(rets))
        open_ = np.concatenate(([100.0], close[:-1]))
        high = np.maximum(open_, close) * 1.002
        low = np.minimum(open_, close) * 0.998
        vol = rng.uniform(500.0, 2000.0, size=n_hours)
        qv = vol * close
        tbv = vol * rng.uniform(0.35, 0.65, size=n_hours)
        hourly[sym] = OHLCVSeries(
            ts=hour_ts, open=open_, high=high, low=low, close=close,
            volume=vol, timeframe_minutes=60, quote_volume=qv, taker_buy_volume=tbv,
        )
        # Executable minute opens at every hour + 2m (decision T+60s + 1m delay = T+120s)
        min_ts[sym] = hour_ts + 2 * MINUTE_MS
        min_open[sym] = open_ * 1.0001
    return start_ms, n_days, symbols, hourly, min_ts, min_open


def test_resample_minutes_to_hourly_drops_incomplete_hour():
    base = 20_000 * DAY_MS
    # 60 complete minutes + 30 incomplete minutes
    ts = np.arange(base, base + 90 * MINUTE_MS, MINUTE_MS, dtype=np.int64)
    p = np.linspace(100.0, 105.0, len(ts))
    v = np.full(len(ts), 10.0)
    qv = v * p
    tbv = np.full(len(ts), 6.0)
    hourly = resample_minutes_to_hourly(ts, p, p + 0.5, p - 0.5, p, v, qv, tbv)
    assert len(hourly.ts) == 1
    assert int(hourly.ts[0]) == base
    assert hourly.volume[0] == pytest.approx(600.0)
    assert hourly.taker_buy_volume[0] == pytest.approx(360.0)


def test_l1_factor_statistics_study_end_to_end():
    start_ms, n_days, _symbols, hourly, min_ts, min_open = _synthetic_hourly_and_minutes(n_symbols=12, n_days=40)
    # First decision after 6 days (144h > 120h)
    decision_days = [start_ms + d * DAY_MS for d in range(6, n_days - 8)]
    eval_end = start_ms + n_days * DAY_MS
    frames = build_causal_frames(hourly, decision_days)
    labels = build_forward_labels(frames, min_ts, min_open, horizons_h=(24, 72, 168), evaluated_at_ms=eval_end)
    folds = [
        FoldSpec("train", start_ms + 6 * DAY_MS, start_ms + 24 * DAY_MS),
        FoldSpec("eval", start_ms + 24 * DAY_MS, start_ms + 32 * DAY_MS),
    ]
    report = evaluate_l1_study(
        frames, labels,
        factors=("csmom_5d", "F1", "F2", "F7", "F8"),
        horizons_h=(24, 72, 168),
        folds=folds,
        evaluated_at_ms=eval_end,
        block_days=4,
        draws=2000,
    )
    assert report["mode"] == "L1"
    assert report["result_status"] == "FACTOR_STATISTICS_ONLY"
    assert report["authorizes_orders"] is False
    assert report["economic_claims_permitted"] is False
    csmom = report["overall"]["factors"]["csmom_5d"]
    assert len(csmom["decay"]) == 3
    h168 = csmom["horizons"]["168h"]
    assert h168["rank_ic"]["valid_days"] >= 15
    assert h168["rank_ic"]["ci95"] is not None
    assert len(h168["quartile_mean_returns"]) == 4
    assert csmom["rank_ic_by_fdr_p"] is not None
    assert report["overall"]["correlation_matrix_spearman"]["csmom_5d"]["F1"] is not None
    assert report["folds"]["train"]["purged_cross_boundary_labels"] > 0


def test_l1_governance_contract_preflight_reservation_and_http(tmp_path, monkeypatch):
    # First-batch contract verifies cleanly without modifying anything
    readiness = inspect_cs_mapt_readiness()
    assert readiness["formal_bindings_signed"] == 0
    assert readiness["formal_bindings_total"] == 17
    assert len(readiness["engineering_ready_bindings"]) == 5
    expected_l1_status = (
        "OWNER_GRANT_PRESENT" if readiness["modes"]["L1"]["owner_manifest_present"] else "READY_FOR_OWNER_APPROVAL"
    )
    assert readiness["modes"]["L1"]["status"] == expected_l1_status
    assert readiness["modes"]["L1"]["proposal"]["experiment_id"] == "CS-MAPT-L1-20261221-01"
    # Original 23 SHA-locked files in cs_mapt_first_pair.json must remain 100% MATCH
    pair_check = check_registered_pair()
    assert set(pair_check["repo_files"].values()) == {"MATCH"}

    # Isolated root WITHOUT owner manifest must fail-closed with L1_OWNER_MANIFEST_REQUIRED
    isolated_root = tmp_path / "isolated_root"
    (isolated_root / "config" / "research").mkdir(parents=True)
    (isolated_root / l1_job.PROPOSAL_RELPATH).write_bytes(
        (Path(__file__).resolve().parents[1] / l1_job.PROPOSAL_RELPATH).read_bytes()
    )
    with pytest.raises(RecordError) as exc:
        ra.check(l1_job.KIND, tmp_path, {"name": "l1-test", "mode": "L1"}, root=isolated_root)
    assert exc.value.code == "L1_OWNER_MANIFEST_REQUIRED"

    # When repo owner manifest IS present, an unbound workspace (tmp_path) must still fail-closed
    if readiness["modes"]["L1"]["owner_manifest_present"]:
        with pytest.raises(RecordError) as exc_bound:
            ra.check(l1_job.KIND, tmp_path, {"name": "l1-test", "mode": "L1"})
        assert exc_bound.value.code == "L1_BINDINGS_INVALID"

    # Atomic reservation and no-retry enforcement
    rec = {"record_id": "L1-20261221-01", "spec_sha256": "f" * 64, "spec": {"budget": {"trial_units": 8}}}
    l1_job.reserve(tmp_path, rec, datetime.now(timezone.utc))
    lines = (tmp_path / DEFAULT_LEDGER_RELPATH).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["tests_conducted"] == 8
    with pytest.raises(RecordError, match="claimed"):
        l1_job.reserve(tmp_path, rec, datetime.now(timezone.utc))
    with pytest.raises(RecordError, match="cannot be retried"):
        ra.retry(l1_job.KIND, tmp_path, rec["record_id"], confirm=rec["record_id"], approved_by="owner")

    # HTTP routes smoke test (against isolated root without owner manifest)
    app = FastAPI()
    monkeypatch.setattr(bridge, "_data", lambda _req: tmp_path)
    monkeypatch.setattr(ra, "REPO_ROOT", isolated_root)
    install_api_auth(app, api_key="test-key")
    app.include_router(bridge.router)
    client = TestClient(app)
    r_ready = client.get("/api/research/cs-mapt/readiness")
    assert r_ready.status_code == 200
    assert r_ready.json()["formal_bindings_signed"] == 0
    r_l1 = client.get("/api/research/cs-mapt/l1")
    assert r_l1.status_code == 200
    assert r_l1.json()["form"]["reason"] == "L1_OWNER_MANIFEST_REQUIRED"
    r_post = client.post(
        "/api/research/cs-mapt/l1",
        json={"name": "l1", "submitted_by": "owner", "dry_run": True},
        headers={"X-API-Key": "test-key"},
    )
    assert r_post.status_code == 409
    assert r_post.json()["detail"]["code"] == "L1_OWNER_MANIFEST_REQUIRED"


def test_time_varying_rules_fees_tiered_margin_and_primary_stats(monkeypatch):
    sha = "a" * 64
    m = MINUTE_MS
    start = 20_000 * DAY_MS
    end = start + 2 * DAY_MS
    mid = start + DAY_MS
    lo = start - 3 * m
    first, last = start + m, start + DAY_MS + m
    monkeypatch.setattr(fixture, "T", lo)
    data = fixture.sample(n=2883, step=m, slots=(31, 1443, 2883))
    ts = data["timestamps_ms"]
    syms = data["spec"].symbols
    precision = audit_universe_historical_precision(
        syms, window_start_ms=int(ts[0]), window_end_ms=end, registry=data["precision_registry"]
    )
    execution = replace(data["execution"], terms={})
    spec = replace(data["spec"], liquidate_at_end=False)

    # Time-varying fee schedule (day 1: 4 bps, day 2: 6 bps) & tiered margin schedule
    rules = {
        s: parse_rule_schedule([
            {"from_ms": lo, "until_ms": mid, "available_ms": lo, "source_sha256": sha,
             "tick_size": 0.01, "qty_step": 0.001, "min_qty": 0.001, "min_notional": 5.0, "point_value": 1.0},
            {"from_ms": mid, "until_ms": end, "available_ms": mid, "source_sha256": sha,
             "tick_size": 0.01, "qty_step": 0.001, "min_qty": 0.001, "min_notional": 5.0, "point_value": 1.0},
        ], lo, end)
        for s in syms
    }
    fees = {
        s: parse_fee_schedule([
            {"from_ms": lo, "until_ms": mid, "available_ms": lo, "source_sha256": sha, "taker_bps": 4.0},
            {"from_ms": mid, "until_ms": end, "available_ms": mid, "source_sha256": sha, "taker_bps": 6.0},
        ], lo, end)
        for s in syms
    }
    margins = {
        s: parse_margin_schedule([
            {"from_ms": lo, "until_ms": end, "available_ms": lo, "source_sha256": sha,
             "margin_mode": "ISOLATED", "leverage": 1,
             "tiers": [
                 {"notional_cap": 50_000.0, "initial_margin_rate": 1.0,
                  "maintenance_margin_rate": 0.05, "maintenance_amount": 0.0, "liquidation_bps": 40.0},
                 {"notional_cap": None, "initial_margin_rate": 1.0,
                  "maintenance_margin_rate": 0.10, "maintenance_amount": 2500.0, "liquidation_bps": 60.0},
             ]},
        ], lo, end)
        for s in syms
    }
    assert margins[syms[0]][0].tier_for_notional(10_000.0).maintenance_margin_rate == 0.05
    assert margins[syms[0]][0].tier_for_notional(80_000.0).maintenance_margin_rate == 0.10

    def decision(*_args, decision_ms, **_kwargs):
        instructions = {}
        for case in CASES:
            weight = (0.02 if case.startswith("A00") else -0.02) if decision_ms == first else 0.0
            instructions[case] = (
                TargetInstruction(decision_ms, fixture.A, weight, OrderTerms(decision_ms, 1.0, signal_id=case, book="CS")),
            )
        return PairedDecision(decision_ms, "b" * 64, (fixture.A,), instructions)

    monkeypatch.setattr(paired_replay, "prepare_pair_decision", decision)
    result = paired_replay.replay_segment(
        ts, data["panels"], {}, [], {first: [fixture.A], last: [fixture.A]}, spec, execution, precision,
        {s: FundingIndex(rows) for s, rows in data["funding_rates"].items()},
        data["settlement_calendar"], start=start, end=end, final_open=first,
        rule_schedules=rules, fee_schedules=fees, margin_schedules=margins,
        include_primary_statistics=True,
    )
    # Verify day 1 fill used 4 bps and day 2 exit fill used 6 bps!
    fills = result["arms"]["A02-LS-D1"]["fills"]
    assert len(fills) == 2
    assert fills[0]["fee_usdt"] == pytest.approx(fills[0]["notional_usdt"] * 0.0004)
    assert fills[1]["fee_usdt"] == pytest.approx(fills[1]["notional_usdt"] * 0.0006)
    stats = result["primary_statistics"]
    assert stats["schema"] == "cs_mapt_pair_primary_stats/1"
    assert stats["by_delay"]["1"]["primary"]["theta1"] is not None
    assert stats["by_delay"]["1"]["primary"]["theta2"] is not None
    assert stats["by_delay"]["1"]["primary"]["theta3"] is not None


def test_l2_hypothetical_cost_candidate_requires_signed_manifest(tmp_path):
    # Without signed L2 grant -> PAIR_MODE_NOT_ADMITTED
    with pytest.raises(RecordError) as exc:
        pair_job.check(tmp_path, {"mode": "L2"}, Path("."), datetime.now(timezone.utc).date())
    assert exc.value.code == "PAIR_MODE_NOT_ADMITTED"

    # With synthetic signed L2 grant in isolated root -> preflight returns HYPOTHETICAL_COST_EXPLORATION
    fake_root = tmp_path / "repo"
    data_dir = tmp_path / "data"
    fake_root.mkdir()
    data_dir.mkdir()
    code_hashes = {}
    for rel in pair_job.CODE:
        p = fake_root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"# stub\n")
        code_hashes[rel] = hashlib.sha256(b"# stub\n").hexdigest()
    snap = {"holdout": False, "window_utc": ["2026-06-28", "2026-06-30"],
            "final_open_utc": "2026-06-29T00:01:00+00:00", "panels": {}}
    cost = {"schema": "cs_mapt_l2_cost_assumptions/1", "taker_bps": 5.0,
            "slippage_bps": 3.5, "sensitivity_grid_bps": [4.0, 5.0, 8.0]}
    settle = {}
    inputs = {}
    for key, obj in (("admissible_snapshot", snap), ("cost_assumptions", cost), ("settlement_observations", settle)):
        raw = json.dumps(obj).encode("utf-8")
        f = data_dir / f"{key}.json"
        f.write_bytes(raw)
        inputs[key] = {"file": f.name, "sha256": hashlib.sha256(raw).hexdigest()}
    now = datetime.now(timezone.utc)
    grant = {
        "schema": "cs_mapt_l2_owner/1",
        "scope": "L2_HYPOTHETICAL_COST_EXPLORATION",
        "promotion_to_l3_forbidden": True,
        "holdout": False,
        "authorizes_orders": False,
        "workspace": str(data_dir.resolve()),
        "owner": "owner",
        "not_before": (now - timedelta(hours=1)).isoformat(),
        "expires": (now + timedelta(hours=1)).isoformat(),
        "budget": pair_job.BUDGET,
        "code_sha256": code_hashes,
        "inputs": inputs,
    }
    gp = fake_root / pair_job.L2_GRANT
    gp.parent.mkdir(parents=True, exist_ok=True)
    gp.write_text(json.dumps(grant), encoding="utf-8")
    spec, report = pair_job.check(data_dir, {"mode": "L2"}, fake_root, now.date())
    assert spec["mode"] == "L2"
    assert spec["result_label"] == "HYPOTHETICAL_COST_EXPLORATION"
    assert report["result_label"] == "HYPOTHETICAL_COST_EXPLORATION"


def test_suite_defaults_bocpd_and_dual_alpha_reconciliation():
    flags = SuiteFeatureFlags()
    assert not flags.enable_eight_factors
    assert not flags.enable_regime_switch
    assert not flags.enable_probability_gate
    assert not flags.enable_evt_sizing
    assert not flags.enable_kelly
    assert not flags.enable_serial_loss_filter
    assert not flags.enable_dual_alpha_fusion

    # BOCPD causality: prefix invariance and reset on NaN
    b1, b2 = CausalBOCPD(), CausalBOCPD()
    seq = [0.001, -0.001, 0.0015, 0.0005, -0.001] * 3 + [0.08, 0.09]
    s_prefix = [b1.update(x) for x in seq[:15]]
    s_full = [b2.update(x) for x in seq]
    assert s_prefix[-1] == s_full[14]
    assert s_full[-1].p_changepoint > s_full[14].p_changepoint
    assert s_full[-1].expected_run_length < s_full[14].expected_run_length
    assert b2.update(float("nan")).status == "RESET_ON_INVALID"

    # Fail-closed when probability or EVT enabled without valid model/data
    prob = evaluate_probability_overlay(None, None, flags=SuiteFeatureFlags(enable_probability_gate=True))
    assert not prob.admitted and prob.status == "BLOCKED_NO_CALIBRATED_MODEL"
    evt = evaluate_tail_risk_overlay(
        engine=None, returns_by_symbol={"BTCUSDT": np.array([0.01, -0.01])},
        sides_by_symbol={"BTCUSDT": 1}, weights_by_symbol={"BTCUSDT": 0.1},
        equity=100_000.0, as_of_ms=10_000_000, horizon_ms=3_600_000,
        data_version="v1", cost_version="v1", flags=SuiteFeatureFlags(enable_evt_sizing=True),
    )
    assert evt.status == "FAIL_CLOSED_INCOMPLETE_EVT"

    # Eight-factor disabled by default in evaluate_cs_sleeve
    cs_res = evaluate_cs_sleeve(series_by_symbol={}, as_of_ms=20_000 * DAY_MS, model="A05")
    assert cs_res["status"] == "DISABLED_EIGHT_FACTORS_DEFAULT"

    # DualAlphaCoordinator: joint budget, internal crossing, partial fill & funding conservation
    coord = DualAlphaCoordinator(
        RiskBudget(0.10, 0.02, split_sleeves=True),
        step_size_by_symbol={"BTCUSDT": Decimal("0.01")},
    )
    # CS wants +10 steps, INTRA wants -4 steps -> 4 steps cross internally at mark, +6 external CS
    plan = coord.submit_targets("BTCUSDT", targets={"CS": 10, "INTRA": -4}, mark_price=Decimal("50000"), event_ms=1000)
    assert plan.internal_to_cs == 4 and plan.external_cs == 6 and plan.external_intra == 0
    # Partial fill of +4 steps, then remaining +2 steps
    f1 = coord.record_partial_fill("BTCUSDT", filled_steps=4, fee=Decimal("0.80"), slippage=Decimal("0.40"), event_ms=2000)
    assert f1["allocation"] == {"CS": 4, "INTRA": 0}
    f2 = coord.record_partial_fill("BTCUSDT", filled_steps=2, fee=Decimal("0.40"), slippage=Decimal("0.20"), event_ms=3000)
    assert f2["allocation"] == {"CS": 2, "INTRA": 0}
    # External net position is +6 steps (CS=+10, INTRA=-4); external funding belongs entirely to CS
    fund = coord.record_funding_settlement("BTCUSDT", cashflow=Decimal("-1.50"), event_ms=4000)
    assert fund == {"CS": Decimal("-1.50"), "INTRA": Decimal("0")}
    # Joint virtual budget check sees reconciled external qty 0.06 BTC;
    # at 100k equity, 0.10 BTC * 50k * 12% = $600 > $500 (0.5% trade cap) -> BATCH_TRADE;
    # at 200k equity, $600 <= $1,000 -> passes cleanly.
    exposures = [
        Exposure("CS", "BTCUSDT", 0.10, 50000.0, 1.0, 0.001, None),
        Exposure("INTRA", "BTCUSDT", -0.04, 50000.0, 1.0, 0.001, None),
    ]
    assert coord.check_joint_risk(
        current_exposures=exposures, pending_exposures=[], equity=100_000.0, free_cash=100_000.0,
    ) == "BATCH_TRADE"
    assert coord.check_joint_risk(
        current_exposures=exposures, pending_exposures=[], equity=200_000.0, free_cash=200_000.0,
    ) is None
    report = coord.reconciliation_report()
    assert report["reconciled"] is True
    assert report["symbols"]["BTCUSDT"]["internal_transfers_net_zero"] is True

"""Comprehensive Phase B verification tests for CS-MAPT three-strategy research workbenches.

Uses deterministic synthetic datasets and temporary isolated roots/data directories only.
Zero real-return experiments, zero modification to real governance files or real research ledger.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api import bridge_research_cs_mapt_workbench as wb_bridge
from sigforge.api.auth import install_api_auth
from sigforge.application import cs_mapt_workbench_auth as wb_auth
from sigforge.application import cs_mapt_workbench_service as wb_svc
from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.cs_mapt_preflight import check_registered_pair
from sigforge.application.research_records import RecordError
from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer7_evolution.research.cs_mapt_cs_runner import run_cs_spec
from sigforge.layer7_evolution.research.cs_mapt_evt_runner import run_evt_spec
from sigforge.layer7_evolution.research.cs_mapt_intra_runner import run_intra_spec
from sigforge.layer7_evolution.research.cs_mapt_suite import (
    CausalBOCPD,
    DualAlphaCoordinator,
    SuiteFeatureFlags,
    evaluate_dual_alpha_step,
    evaluate_intra_sleeve,
    evaluate_probability_overlay,
    evaluate_tail_risk_overlay,
)
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
    STRATEGY_IDS,
    default_params_for,
    get_strategy_schema,
    validate_strategy_params,
)
from sigforge.layer7_evolution.research.intraday_structure_timing import TimingSignal
from sigforge.layer7_evolution.research.net_expectancy import (
    ForecastKey,
    NetLabel,
    SignalFeatures,
    TrainingWindow,
    fit_forecaster,
)
from sigforge.layer7_evolution.research.planned_risk import RiskBudget
from sigforge.layer7_evolution.research.virtual_signals import VirtualTracker


def _synthetic_panels(n_symbols: int = 12, n_days: int = 30, seed: int = 2026):
    """Build synchronized deterministic 1h + 15m + observed funding synthetic panels."""
    rng = np.random.default_rng(seed)
    start_ms = int(datetime(2026, 2, 1, tzinfo=timezone.utc).timestamp() * 1000)
    n_15m = n_days * 96
    n_1h = n_days * 24
    ts_15m = np.arange(start_ms, start_ms + n_15m * 900_000, 900_000, dtype=np.int64)
    ts_1h = np.arange(start_ms, start_ms + n_1h * 3_600_000, 3_600_000, dtype=np.int64)

    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT",
               "ADAUSDT", "AVAXUSDT", "LINKUSDT", "DOTUSDT", "LTCUSDT", "TRXUSDT"][:n_symbols]
    hourly: dict[str, OHLCVSeries] = {}
    bars_15m: dict[str, OHLCVSeries] = {}
    funding: dict[str, dict[int, float]] = {}

    for idx, sym in enumerate(symbols):
        drift = 0.00018 * (idx - (n_symbols - 1) / 2.0)
        wave = 0.004 * np.sin(np.linspace(0, 8 * np.pi, n_15m) + idx * 0.5)
        rets_15 = rng.normal(drift / 4.0, 0.0045, size=n_15m) + wave / 16.0
        cl_15 = 100.0 * (1.0 + 0.1 * idx) * np.exp(np.cumsum(rets_15))
        op_15 = np.concatenate(([cl_15[0]], cl_15[:-1]))
        hi_15 = np.maximum(op_15, cl_15) * (1.0 + rng.uniform(0.001, 0.005, size=n_15m))
        lo_15 = np.minimum(op_15, cl_15) * (1.0 - rng.uniform(0.001, 0.005, size=n_15m))
        vol_15 = rng.uniform(2000.0, 10000.0, size=n_15m)
        qv_15 = vol_15 * cl_15
        bars_15m[sym] = OHLCVSeries(
            ts=ts_15m, open=op_15, high=hi_15, low=lo_15, close=cl_15,
            volume=vol_15, timeframe_minutes=15, quote_volume=qv_15,
        )
        # Aggregate exact 1h from 15m
        op_1h = op_15.reshape(n_1h, 4)[:, 0]
        hi_1h = hi_15.reshape(n_1h, 4).max(axis=1)
        lo_1h = lo_15.reshape(n_1h, 4).min(axis=1)
        cl_1h = cl_15.reshape(n_1h, 4)[:, -1]
        vol_1h = vol_15.reshape(n_1h, 4).sum(axis=1)
        qv_1h = qv_15.reshape(n_1h, 4).sum(axis=1)
        tbv_1h = vol_1h * rng.uniform(0.38, 0.62, size=n_1h)
        hourly[sym] = OHLCVSeries(
            ts=ts_1h, open=op_1h, high=hi_1h, low=lo_1h, close=cl_1h,
            volume=vol_1h, timeframe_minutes=60, quote_volume=qv_1h, taker_buy_volume=tbv_1h,
        )
        funding[sym] = {int(ts_1h[h]): 0.0001 * (1 if idx % 2 == 0 else -1) for h in range(0, n_1h, 8)}

    return hourly, bars_15m, funding


def _write_dataset_json(path: Path, hourly, bars_15m, funding) -> Path:
    payload = {
        "hourly": {
            s: {
                "ts": v.ts.tolist(), "open": v.open.tolist(), "high": v.high.tolist(),
                "low": v.low.tolist(), "close": v.close.tolist(), "volume": v.volume.tolist(),
                "quote_volume": v.quote_volume.tolist() if v.quote_volume is not None else [],
                "taker_buy_volume": v.taker_buy_volume.tolist() if v.taker_buy_volume is not None else [],
            }
            for s, v in hourly.items()
        },
        "bars_15m": {
            s: {
                "ts": v.ts.tolist(), "open": v.open.tolist(), "high": v.high.tolist(),
                "low": v.low.tolist(), "close": v.close.tolist(), "volume": v.volume.tolist(),
                "quote_volume": v.quote_volume.tolist() if v.quote_volume is not None else [],
            }
            for s, v in bars_15m.items()
        },
        "funding": {s: {str(k): val for k, val in fd.items()} for s, fd in funding.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _write_test_grant(
    root: Path,
    data_dir: Path,
    *,
    max_trials: int = 30,
    dataset_file: Path | None = None,
    owner: str = "IneffableGS",
    signing_key: str = "test-owner-hmac-key-2026",
    include_attestation: bool = True,
) -> Path:
    now = datetime.now(timezone.utc)
    grant = {
        "schema": wb_auth.GRANT_SCHEMA,
        "signature_status": "OWNER_SIGNED",
        "grant_id": "TEST-GRANT-01",
        "owner": owner,
        "signed_by": owner,
        "signed_at_utc": now.isoformat(),
        "workspace": str(data_dir.resolve()),
        "dataset_file": str(dataset_file.resolve()) if dataset_file else None,
        "not_before": (now - timedelta(hours=1)).isoformat(),
        "expires": (now + timedelta(days=30)).isoformat(),
        "allowed_strategies": list(STRATEGY_IDS),
        "allowed_modes": ["L2"],
        "allowed_window_utc": ["2025-10-27", "2026-11-30"],
        "budget": {"max_trials": max_trials, "max_sensitivity_points_per_batch": 9, "retries": 0, "single_process": True},
        "assumptions": {"allow_funding_proxy": True, "funding_proxy_rate_8h": 0.0001},
        "holdout": False,
        "promotion_to_l3_forbidden": True,
        "live_eligible": False,
        "authorizes_orders": False,
    }
    if include_attestation:
        payload_sha = wb_auth.compute_grant_payload_sha256(grant)
        grant["owner_attestation"] = {
            "scheme": wb_auth.ATTESTATION_SCHEME,
            "payload_sha256": payload_sha,
            "hmac_sha256": wb_auth.compute_owner_hmac(payload_sha, signing_key),
        }
    gp = root / wb_auth.GRANT_RELPATH
    gp.parent.mkdir(parents=True, exist_ok=True)
    gp.write_text(json.dumps(grant, indent=2), encoding="utf-8")
    return gp


# ---------------------------------------------------------------------------
# B1: GAP-01..GAP-06 & Schema Invariants
# ---------------------------------------------------------------------------


def test_b1_gap_01_to_06_fixes_and_locks_intact():
    # GAP-04: tightened hard risk ceilings aligned with tail_risk.evt_notional_cap
    with pytest.raises(ValueError, match="INVALID_ES_BUDGET"):
        SuiteFeatureFlags(single_symbol_es_budget=0.05)
    with pytest.raises(ValueError, match="INVALID_LEVERAGE_CAP"):
        SuiteFeatureFlags(max_leverage_cap=2.0)
    ok_flags = SuiteFeatureFlags(single_symbol_es_budget=0.01, max_leverage_cap=1.0)
    assert ok_flags.single_symbol_es_budget == 0.01

    # GAP-05: CausalBOCPD aligned defaults with market_context.py
    bocpd = CausalBOCPD()
    assert bocpd.hazard == pytest.approx(0.01)
    assert bocpd.alpha0 == pytest.approx(2.0)
    assert bocpd.max_run_length == 240
    assert bocpd.changepoint_k == 3

    # GAP-01: evaluate_intra_sleeve rejects invalid legacy 'INTRA_CSMOM' explicitly
    with pytest.raises(ValueError, match="INVALID_INTRADAY_MODEL"):
        evaluate_intra_sleeve(histories={}, states=(), decision_ms=900_000, min_quote_24h=1e6, model="INTRA_CSMOM")

    # GAP-02: FITTED + UNCALIBRATED must NEVER be treated as calibrated without evidence
    from dataclasses import replace as dc_replace
    from sigforge.layer7_evolution.research.net_expectancy import _receipt_digest

    key = ForecastKey("CS", 1, 168, "RANK_BUFFER", "c1", "v1", "A07")
    t0 = 20_000 * DAY_MS
    labels = []
    for i in range(18):
        dec = t0 + i * 10 * DAY_MS
        sf = SignalFeatures(key, f"S{i % 3}", dec, dec, ("x1",), (float(i % 4),), "C1", f"{i:064x}")
        lbl = NetLabel(
            sf, dec + 60_000, dec + 7 * DAY_MS, dec + 7 * DAY_MS, 1000.0,
            25.0 if i % 2 == 0 else -10.0, 1.0, 0.0, f"{i+100:064x}", dec + 7 * DAY_MS, "HORIZON",
        )
        labels.append(dc_replace(lbl, receipt_sha256=_receipt_digest(lbl)))
    win = TrainingWindow(t0, t0 + 200 * DAY_MS, t0 + 220 * DAY_MS, t0 + 250 * DAY_MS)
    fc = fit_forecaster(labels, key=key, window=win, model="empirical", condition="C1", n_boot=10, seed=1)
    assert fc.status == "FITTED"
    probe_sf = SignalFeatures(key, "S0", t0 + 225 * DAY_MS, t0 + 225 * DAY_MS, ("x1",), (1.0,), "C1", "a" * 64)
    ov_uncal = evaluate_probability_overlay(fc, probe_sf, flags=SuiteFeatureFlags(enable_probability_gate=True))
    assert ov_uncal.status == "BLOCKED_PROBABILITY_UNCALIBRATED"
    assert not ov_uncal.admitted
    ov_cal = evaluate_probability_overlay(
        fc, probe_sf,
        flags=SuiteFeatureFlags(enable_probability_gate=True),
        calibration_evidence={"status": "CALIBRATED", "oos_samples": 80, "ece": 0.02, "evidence_sha256": "b" * 64},
    )
    assert ov_cal.status == "OK"
    assert ov_cal.robust_net_expectancy is not None

    # GAP-03: evaluate_tail_risk_overlay never raises AttributeError on HistoricalScenarios
    ts_ev = [t0 + i * 3_600_000 for i in range(60)]
    avail = [t + 3_600_000 for t in ts_ev]
    tail_ov = evaluate_tail_risk_overlay(
        engine=None,
        returns_by_symbol={"BTCUSDT": np.linspace(-0.01, 0.01, 60)},
        sides_by_symbol={"BTCUSDT": 1},
        weights_by_symbol={"BTCUSDT": 0.2},
        equity=100_000.0,
        as_of_ms=avail[-1],
        horizon_ms=3_600_000,
        data_version="v1",
        cost_version="v1",
        event_time_ms=ts_ev,
        available_at_ms=avail,
        flags=SuiteFeatureFlags(enable_evt_sizing=True),
    )
    assert tail_ov.status in ("OK", "FAIL_CLOSED_INCOMPLETE_EVT")

    # GAP-06: evaluate_dual_alpha_step consumes enable_dual_alpha_fusion
    coord = DualAlphaCoordinator(RiskBudget(0.10, 0.02, split_sleeves=True), step_size_by_symbol={"BTCUSDT": Decimal("0.01")})
    off_res = evaluate_dual_alpha_step(
        coord, targets_by_symbol={"BTCUSDT": {"CS": 5, "INTRA": -2}},
        mark_price_by_symbol={"BTCUSDT": Decimal("50000")}, event_ms=1000,
        flags=SuiteFeatureFlags(enable_dual_alpha_fusion=False),
    )
    assert off_res["status"] == "DISABLED_DUAL_ALPHA_DEFAULT"
    on_res = evaluate_dual_alpha_step(
        coord, targets_by_symbol={"BTCUSDT": {"CS": 5, "INTRA": -2}},
        mark_price_by_symbol={"BTCUSDT": Decimal("50000")}, event_ms=1000,
        flags=SuiteFeatureFlags(enable_dual_alpha_fusion=True),
    )
    assert on_res["status"] == "OK"
    assert on_res["reconciliation"]["reconciled"] is True

    # Historical locks intact (23 pair files + 3 EVT owner files)
    pair = check_registered_pair()
    assert len(pair["repo_files"]) == 23
    assert set(pair["repo_files"].values()) == {"MATCH"}
    evt_grant = json.loads(Path("docs/governance/cs_mapt_evt_risk_owner.json").read_text(encoding="utf-8"))
    for rel, expected_sha in evt_grant["code_sha256"].items():
        actual = hashlib.sha256(Path(rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        assert actual == expected_sha, f"Locked EVT file modified: {rel}"


def test_b1_schema_consumer_coverage_and_validation_guards():
    for sid in STRATEGY_IDS:
        sc = get_strategy_schema(sid)
        stats = sc["parameter_stats"]
        assert stats["total"] >= 20
        assert stats["consumed_editable"] == stats["editable"], f"Unconsumed editable param in {sid}"

    # F4 blocked, TICK_CVD blocked, Holdout blocked, L3 blocked
    v_f4 = validate_strategy_params("CS-MAPT-CS", "L2", {"cs.factors.enabled": ["F1", "F4"]})
    assert not v_f4["executable"]
    assert any(b["code"] == "BLOCKED_MISSING_PIT_CLASSIFICATION" for b in v_f4["blockers"])

    v_tick = validate_strategy_params("CS-MAPT-CS", "L2", {"cs.factors.f7_cvd_source": "TICK_CVD"})
    assert not v_tick["executable"]
    assert any(b["code"] == "BLOCKED_MISSING_TICK_CVD" for b in v_tick["blockers"])

    v_ho = validate_strategy_params("CS-MAPT-CS", "L2", {"window.end_utc": "2026-12-05"})
    assert not v_ho["executable"]
    assert any(b["code"] == "BLOCKED_HOLDOUT_SEALED" for b in v_ho["blockers"])

    v_l3 = validate_strategy_params("CS-MAPT-CS", "L3", {})
    assert not v_l3["executable"]
    assert any(b["code"] == "BLOCKED_L3_EVIDENCE_INCOMPLETE" for b in v_l3["blockers"])

    # TRADE_VP blocked
    v_tvp = validate_strategy_params("CS-MAPT-INTRA", "L2", {"intra.vp.source_mode": "TRADE_VP"})
    assert not v_tvp["executable"]
    assert any(b["code"] == "BLOCKED_MISSING_TRADE_BUCKETS" for b in v_tvp["blockers"])

    # EVT >= 24h FHS blocked without ablation flag; probability gate blocked without calibration
    v_fhs = validate_strategy_params("CS-MAPT-EVT", "L1_RISK_CALIBRATION", {"evt.scenarios.horizons_h": [4, 24]})
    assert not v_fhs["valid"]
    v_prob = validate_strategy_params("CS-MAPT-EVT", "L2", {"evt.prob.enable_probability_gate": True})
    assert not v_prob["executable"]
    assert any(b["code"] == "BLOCKED_PROBABILITY_UNCALIBRATED" for b in v_prob["blockers"])

    # Sensitivity grid strictly capped at <= 9 points
    v_grid_ok = validate_strategy_params(
        "CS-MAPT-CS", "L2", {},
        sensitivity_grid={"axes": [{"param_id": "cs.rebalance_hours", "values": [72, 168, 240]},
                                   {"param_id": "cs.turnover_penalty", "values": [0.0, 0.005, 0.01]}]},
    )
    assert v_grid_ok["executable"] and v_grid_ok["estimated_trials"] == 9
    v_grid_bad = validate_strategy_params(
        "CS-MAPT-CS", "L2", {},
        sensitivity_grid={"axes": [{"param_id": "cs.rebalance_hours", "values": [24, 48, 72, 96]},
                                   {"param_id": "cs.turnover_penalty", "values": [0.0, 0.005, 0.01]}]},
    )
    assert not v_grid_bad["valid"]

    # Phase U3 hard validation guards + factor algorithm version isolation metadata
    cs_schema = get_strategy_schema("CS-MAPT-CS")
    assert cs_schema.get("algorithm_version") == "cs_mapt_cs_runner/v1"
    assert cs_schema.get("archived_l1_algorithm_version") == "multiscale_hourly/4"

    v_overlap = validate_strategy_params(
        "CS-MAPT-CS",
        "L2",
        {"cs.portfolio_variant": "LS", "universe.pool": "fixed_20", "cs.selection.entry_quantile": 0.3, "cs.selection.retain_quantile": 0.6},
    )
    assert not v_overlap["valid"] and not v_overlap["executable"]
    assert any(e["code"] == "CS_R01_HYSTERESIS_OVERLAP" for e in v_overlap["errors"])
    assert v_overlap["derived_values"]["hysteresis_overlap"] is True

    v_empty_f = validate_strategy_params("CS-MAPT-CS", "L2", {"cs.factors.enabled": []})
    assert not v_empty_f["valid"]
    assert any(e["code"] == "EMPTY_USABLE_FACTORS" for e in v_empty_f["errors"])

    v_bad_w = validate_strategy_params(
        "CS-MAPT-CS",
        "L2",
        {"cs.model_family": "CUSTOM_WEIGHTED", "cs.factors.enabled": ["F1", "F6"], "cs.factors.weights": {"F1": -0.5, "F6": 0.5}},
    )
    assert not v_bad_w["valid"]
    assert any(e["code"] == "INVALID_FACTOR_WEIGHT" for e in v_bad_w["errors"])


# ---------------------------------------------------------------------------
# B2 & B3: Parameter Perturbation & Full Synthetic Backtest Closures
# ---------------------------------------------------------------------------


def test_b2_cs_runner_l1_l2_perturbation_and_no_silent_funding_zero():
    hourly, _, funding = _synthetic_panels(n_symbols=12, n_days=35)
    base_p = default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")
    base_p.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-10", "cs.rebalance_hours": 48, "cs.factors.f1_window_days": 20})

    # Missing funding under OBSERVED_OR_BLOCK must block, NEVER silently fill zero
    blocked = run_cs_spec(hourly, {"mode": "L2", "params": base_p}, funding_by_symbol=None)
    assert blocked["status"] == "BLOCKED_MISSING_FUNDING_OBSERVATIONS"

    # L1 factor statistics
    l1_res = run_cs_spec(hourly, {"mode": "L1", "params": {**base_p, "cs.factors.enabled": ["F1", "F6", "F7"], "cs.l1_horizons_h": [24, 72]}})
    assert l1_res["status"] == "DONE"
    assert l1_res["result_label"] == "FACTOR_STATISTICS_ONLY"
    assert l1_res["summary"]["economic_claims_permitted"] is False

    # L2 run + parameter perturbation proof (cost scenario & portfolio variant & weights genuinely change result)
    r_base = run_cs_spec(hourly, {"mode": "L2", "params": base_p}, funding_by_symbol=funding)
    assert r_base["status"] == "DONE"
    assert len(r_base["equity_curve"]) >= 3
    assert len(r_base["trades"]) > 0

    r_high_cost = run_cs_spec(hourly, {"mode": "L2", "params": {**base_p, "cost.scenario": "HIGH"}}, funding_by_symbol=funding)
    assert r_high_cost["summary"]["total_fees_usdt"] > r_base["summary"]["total_fees_usdt"]

    r_lo = run_cs_spec(hourly, {"mode": "L2", "params": {**base_p, "cs.portfolio_variant": "LO"}}, funding_by_symbol=funding)
    assert r_lo["summary"]["final_equity"] != r_base["summary"]["final_equity"]

    # Sensitivity grid executes every point
    r_grid = run_cs_spec(
        hourly,
        {"mode": "L2", "params": base_p, "sensitivity_grid": [{"cs.rebalance_hours": 48}, {"cs.rebalance_hours": 96}]},
        funding_by_symbol=funding,
    )
    assert len(r_grid["sensitivity_results"]) == 2


def test_b3_intra_runner_all_arms_and_evt_synchronized_dual_alpha():
    hourly, bars_15m, funding = _synthetic_panels(n_symbols=12, n_days=22)

    # INTRA: TSMOM, CSMOM, STRUCTURE (FIXED_2R / STRUCTURE / ATR_TRAIL)
    for preset_id in ("intra_tsmom_baseline", "intra_csmom_baseline", "intra_structure_2r", "intra_structure_frozen_target"):
        p = default_params_for("CS-MAPT-INTRA", preset_id)
        p.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-01", "intra.min_quote_24h": 1_000_000.0})
        res = run_intra_spec(bars_15m, {"mode": "L2", "params": p}, funding_by_symbol=funding)
        assert res["status"] == "DONE", f"{preset_id} failed: {res}"
        assert res["vp_source_mode"] == "APPROX_VP"
        assert len(res["equity_curve"]) >= 5

    # EVT L1 Risk Calibration
    p_evt_l1 = default_params_for("CS-MAPT-EVT", "evt_1h_calibration_v2")
    p_evt_l1.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-01"})
    evt_l1 = run_evt_spec(hourly, bars_15m, {"mode": "L1_RISK_CALIBRATION", "params": p_evt_l1})
    assert evt_l1["status"] == "DONE"
    assert len(evt_l1["evt_matrix"]) > 0
    assert len(evt_l1["stress_scenarios"]) == 6

    # EVT L2 Synchronized Dual-Alpha Fusion with exact DualAlphaCoordinator conservation
    p_evt_l2 = default_params_for("CS-MAPT-EVT", "evt_dual_alpha_reconciliation")
    p_evt_l2.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-01"})
    evt_l2 = run_evt_spec(hourly, bars_15m, {"mode": "L2", "params": p_evt_l2}, funding_by_symbol=funding)
    assert evt_l2["status"] == "DONE"
    assert evt_l2["summary"]["reconciled"] is True
    assert evt_l2["dual_ledger"]["reconciliation"]["reconciled"] is True
    for sym_rep in evt_l2["dual_ledger"]["reconciliation"]["symbols"].values():
        assert sym_rep["reconciled"] is True
        assert sym_rep["internal_transfers_net_zero"] is True
    assert evt_l2["fusion_comparison"]["cs_only"]["summary"] is not None
    assert evt_l2["fusion_comparison"]["intra_only"]["summary"] is not None

    # Parameter perturbation on cs_risk_share genuinely alters synchronized fusion output
    p_evt_alt = {**p_evt_l2, "evt.fusion.cs_risk_share": 0.30, "evt.tail.enable_evt_sizing": True}
    evt_l2_alt = run_evt_spec(hourly, bars_15m, {"mode": "L2", "params": p_evt_alt}, funding_by_symbol=funding)
    assert evt_l2_alt["status"] == "DONE"
    assert evt_l2_alt["summary"]["reconciled"] is True
    assert evt_l2_alt["summary"]["final_equity"] != evt_l2["summary"]["final_equity"]


# ---------------------------------------------------------------------------
# Full HTTP Chain + Auth + Budget Exhaustion + Replay + Tamper Negative Tests
# ---------------------------------------------------------------------------


def test_b2_b3_http_full_lifecycle_and_governance_adversarial(tmp_path, monkeypatch):
    hourly, bars_15m, funding = _synthetic_panels(n_symbols=12, n_days=22)
    root = tmp_path / "repo"
    data_dir = tmp_path / "data"
    root.mkdir()
    data_dir.mkdir()
    # Mirror minimal files needed for preflight readiness check
    for rel in ("config/research/cs_mapt_first_pair.json", "config/research/cs_mapt_l1_first_batch.json"):
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(Path(rel).read_bytes())
    ds_file = _write_dataset_json(data_dir / "synthetic_dataset.json", hourly, bars_15m, funding)

    app = FastAPI()
    monkeypatch.setattr(wb_bridge, "_data", lambda _req: data_dir)
    monkeypatch.setattr(wb_bridge, "_root", lambda: root)
    monkeypatch.setattr(ra, "REPO_ROOT", root)
    install_api_auth(app, api_key="secret-test-key")
    app.include_router(wb_bridge.router)
    client = TestClient(app)
    hdr = {"X-API-Key": "secret-test-key"}

    # 1. Public read: catalog & schema work without owner grant, show UNSIGNED_MANIFEST_REQUIRED
    r_cat = client.get("/api/research/cs-mapt/workbench/catalog")
    assert r_cat.status_code == 200
    assert [s["strategy_id"] for s in r_cat.json()["strategies"]] == [
        "divergence_reversal", "CS-MAPT-CS", "CS-MAPT-INTRA", "CS-MAPT-EVT"
    ]
    assert r_cat.json()["authorization"]["status"] == "UNSIGNED_MANIFEST_REQUIRED"

    r_sc = client.get("/api/research/cs-mapt/workbench/schema/CS-MAPT-CS")
    assert r_sc.status_code == 200 and r_sc.json()["schema_version"] == "cs_mapt_param_schema/1"

    # 2. Draft edit, save v1/v2, diff, validate -> 0 trials consumed even without grant
    p1 = default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")
    p1.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-01", "cs.rebalance_hours": 48, "cs.factors.f1_window_days": 20})
    r_val = client.post("/api/research/cs-mapt/workbench/validate", json={"strategy_id": "CS-MAPT-CS", "mode": "L2", "params": p1}, headers=hdr)
    assert r_val.status_code == 200 and r_val.json()["executable"] is True

    r_d1 = client.post("/api/research/cs-mapt/workbench/drafts", json={"strategy_id": "CS-MAPT-CS", "name": "CS 草案A", "mode": "L2", "params": p1}, headers=hdr)
    assert r_d1.status_code == 200 and r_d1.json()["trials_consumed"] == 0
    draft_id = r_d1.json()["draft_id"]

    p2 = {**p1, "cs.rebalance_hours": 96}
    r_d2 = client.post("/api/research/cs-mapt/workbench/drafts", json={"strategy_id": "CS-MAPT-CS", "draft_id": draft_id, "name": "CS 草案A", "mode": "L2", "params": p2, "note": "调仓改96h"}, headers=hdr)
    assert r_d2.status_code == 200 and r_d2.json()["version_no"] == 2

    r_diff = client.get(f"/api/research/cs-mapt/workbench/drafts/{draft_id}/diff", params={"strategy_id": "CS-MAPT-CS", "base_ref": "v1", "target_ref": "v2"})
    assert r_diff.status_code == 200
    assert any(d["param_id"] == "cs.rebalance_hours" and d["before"] == 48 and d["after"] == 96 for d in r_diff.json()["diffs"])

    # 3. Negative: propose WITHOUT owner manifest -> 409 WORKBENCH_OWNER_MANIFEST_REQUIRED
    r_no_grant = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "r1", "mode": "L2", "params": p1}, headers=hdr)
    assert r_no_grant.status_code == 409
    assert r_no_grant.json()["detail"]["code"] == "WORKBENCH_OWNER_MANIFEST_REQUIRED"

    # 4. Negative anti-spoofing: editing signature_status="OWNER_SIGNED" without HMAC fails closed!
    monkeypatch.setenv(wb_auth.OWNER_KEY_ENV, "test-owner-hmac-key-2026")
    _write_test_grant(root, data_dir, max_trials=2, dataset_file=ds_file, include_attestation=False)
    r_spoof = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "spoof", "mode": "L2", "params": p1}, headers=hdr)
    assert r_spoof.status_code == 409
    assert r_spoof.json()["detail"]["code"] == "WORKBENCH_ATTESTATION_MISSING"

    # Negative: valid HMAC signed with wrong key fails closed
    _write_test_grant(root, data_dir, max_trials=2, dataset_file=ds_file, signing_key="wrong-key")
    r_wrong_key = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "badkey", "mode": "L2", "params": p1}, headers=hdr)
    assert r_wrong_key.status_code == 409
    assert r_wrong_key.json()["detail"]["code"] == "WORKBENCH_SIGNATURE_INVALID"

    # Install valid cryptographically attested L2 grant (max_trials=2)
    gp = _write_test_grant(root, data_dir, max_trials=2, dataset_file=ds_file, signing_key="test-owner-hmac-key-2026")

    # Negative: tampering max_trials after signing fails payload drift check
    tampered = json.loads(gp.read_text(encoding="utf-8"))
    tampered["budget"]["max_trials"] = 999
    gp.write_text(json.dumps(tampered), encoding="utf-8")
    r_tamper = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "tamper", "mode": "L2", "params": p1}, headers=hdr)
    assert r_tamper.status_code == 409
    assert r_tamper.json()["detail"]["code"] == "WORKBENCH_ATTESTATION_PAYLOAD_DRIFT"

    # Restore valid signed L2 grant; verify L1 & EVT modes CANNOT piggyback on L2 grant
    _write_test_grant(root, data_dir, max_trials=2, dataset_file=ds_file, signing_key="test-owner-hmac-key-2026")
    r_l1_ind = client.post(
        "/api/research/cs-mapt/runs/propose",
        json={"strategy_id": "CS-MAPT-CS", "name": "l1-piggy", "mode": "L1", "params": p1},
        headers=hdr,
    )
    assert r_l1_ind.status_code == 409
    assert r_l1_ind.json()["detail"]["code"] == "L1_INDEPENDENT_OWNER_GRANT_REQUIRED"

    p_evt_l1 = default_params_for("CS-MAPT-EVT", "evt_1h_calibration_v2")
    r_evt_ind = client.post(
        "/api/research/cs-mapt/runs/propose",
        json={"strategy_id": "CS-MAPT-EVT", "name": "evt-piggy", "mode": "L1_RISK_CALIBRATION", "params": p_evt_l1},
        headers=hdr,
    )
    assert r_evt_ind.status_code == 409
    assert r_evt_ind.json()["detail"]["code"] == "EVT_INDEPENDENT_OWNER_GRANT_REQUIRED"

    def _inline_start(d_dir: Path, kind: str, record_id: str, *, root: Path | str | None = None):
        store = ra.KINDS[kind].store
        rec = store.find(store.read(d_dir), record_id)
        out_dir = runs.run_dir(d_dir, record_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        res, _ = wb_svc.execute_workbench_record(kind, d_dir, rec, out_dir, Path(root))
        (out_dir / "result.json").write_text(json.dumps(res), encoding="utf-8")
        (out_dir / "log.txt").write_text(f"{record_id}: completed inline\n", encoding="utf-8")
        return runs.write_status(out_dir, state=runs.DONE, kind=kind, record_id=record_id)

    monkeypatch.setattr(runs, "start", _inline_start)

    # Propose run #1
    r_p1 = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "CS Run 1", "mode": "L2", "params": p1}, headers=hdr)
    assert r_p1.status_code == 200
    rec1 = r_p1.json()["record"]
    rid1, sha1 = rec1["record_id"], rec1["spec_sha256"]

    # Negative: wrong SHA256 (only 8 chars instead of full 64) -> 409 WORKBENCH_SPEC_SHA_MISMATCH
    r_bad_sha = client.post(
        f"/api/research/cs-mapt/runs/cs_mapt_cs/{rid1}/approve",
        json={"confirm": rid1, "approved_by": "IneffableGS", "confirm_spec_sha256": sha1[:8], "risk_disclosure_ack": True},
        headers=hdr,
    )
    assert r_bad_sha.status_code == 409
    assert r_bad_sha.json()["detail"]["code"] == "WORKBENCH_SPEC_SHA_MISMATCH"

    # Negative: wrong owner -> 409 WORKBENCH_OWNER_MISMATCH
    r_bad_owner = client.post(
        f"/api/research/cs-mapt/runs/cs_mapt_cs/{rid1}/approve",
        json={"confirm": rid1, "approved_by": "NotOwner", "confirm_spec_sha256": sha1, "risk_disclosure_ack": True},
        headers=hdr,
    )
    assert r_bad_owner.status_code == 409
    assert r_bad_owner.json()["detail"]["code"] == "WORKBENCH_OWNER_MISMATCH"

    # Approve run #1 validly (1 trial consumed -> remaining 1/2)
    r_ok1 = client.post(
        f"/api/research/cs-mapt/runs/cs_mapt_cs/{rid1}/approve",
        json={"confirm": rid1, "approved_by": "IneffableGS", "confirm_spec_sha256": sha1, "risk_disclosure_ack": True},
        headers=hdr,
    )
    assert r_ok1.status_code == 200 and r_ok1.json()["status"] == "APPROVED"

    # Negative: duplicate spec replay -> 409 DUPLICATE_SPEC
    r_dup = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "CS Run 1 Dup", "mode": "L2", "params": p1}, headers=hdr)
    assert r_dup.status_code == 409

    # Negative: retry forbidden (retries=0)
    with pytest.raises(RecordError) as exc_retry:
        ra.retry("cs_mapt_cs", data_dir, rid1, confirm=rid1, approved_by="IneffableGS")
    assert exc_retry.value.code == "WORKBENCH_NO_RETRY"

    # Propose & approve run #2 (p2, 1 trial consumed -> remaining 0/2)
    r_p2 = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "CS Run 2", "mode": "L2", "params": p2}, headers=hdr)
    assert r_p2.status_code == 200
    rec2 = r_p2.json()["record"]
    r_ok2 = client.post(
        f"/api/research/cs-mapt/runs/cs_mapt_cs/{rec2['record_id']}/approve",
        json={"confirm": rec2["record_id"], "approved_by": "IneffableGS", "confirm_spec_sha256": rec2["spec_sha256"], "risk_disclosure_ack": True},
        headers=hdr,
    )
    assert r_ok2.status_code == 200

    # Negative: budget exhausted (0/2 remaining) -> 409 WORKBENCH_BUDGET_EXHAUSTED
    p3 = {**p1, "cs.rebalance_hours": 144}
    r_exhaust = client.post("/api/research/cs-mapt/runs/propose", json={"strategy_id": "CS-MAPT-CS", "name": "CS Run 3", "mode": "L2", "params": p3}, headers=hdr)
    assert r_exhaust.status_code == 409
    assert r_exhaust.json()["detail"]["code"] == "WORKBENCH_BUDGET_EXHAUSTED"

    # Read detail, paginated trades, log, and multi-run compare
    r_det = client.get(f"/api/research/cs-mapt/runs/cs_mapt_cs/{rid1}")
    assert r_det.status_code == 200 and r_det.json()["result"]["status"] == "DONE"
    r_tr = client.get(f"/api/research/cs-mapt/runs/cs_mapt_cs/{rid1}/trades", params={"page": 1, "page_size": 10})
    assert r_tr.status_code == 200 and r_tr.json()["total"] > 0
    r_log = client.get(f"/api/research/cs-mapt/runs/cs_mapt_cs/{rid1}/log")
    assert r_log.status_code == 200 and any("completed inline" in line for line in r_log.json()["lines"])
    r_cmp = client.post(
        "/api/research/cs-mapt/runs/compare",
        json={"run_refs": [{"kind": "cs_mapt_cs", "record_id": rid1}, {"kind": "cs_mapt_cs", "record_id": rec2["record_id"]}]},
        headers=hdr,
    )
    assert r_cmp.status_code == 200 and len(r_cmp.json()["runs"]) == 2
    assert any(d["param_id"] == "cs.rebalance_hours" for d in r_cmp.json()["runs"][1]["diffs_vs_first"])


def test_all_101_editable_parameters_real_consumption_and_perturbation():
    """Verify every EDITABLE parameter across CS/INTRA/EVT is genuinely read in backend source
    AND perturb representative parameters in every subsystem to prove output sensitivity."""
    source_blob = "\n".join(
        Path(p).read_text(encoding="utf-8")
        for p in (
            "src/sigforge/layer7_evolution/research/cs_mapt_workbench_schema.py",
            "src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py",
            "src/sigforge/layer7_evolution/research/cs_mapt_intra_runner.py",
            "src/sigforge/layer7_evolution/research/cs_mapt_evt_runner.py",
        )
    )
    runner_blob = "\n".join(
        Path(p).read_text(encoding="utf-8")
        for p in (
            "src/sigforge/layer7_evolution/research/cs_mapt_cs_runner.py",
            "src/sigforge/layer7_evolution/research/cs_mapt_intra_runner.py",
            "src/sigforge/layer7_evolution/research/cs_mapt_evt_runner.py",
        )
    )
    total_params = 0
    total_editable = 0
    for sid in STRATEGY_IDS:
        sc = get_strategy_schema(sid)
        total_params += len(sc["parameters"])
        for p in sc["parameters"]:
            if p["state"] == "EDITABLE":
                total_editable += 1
                pid = p["id"]
                assert f'"{pid}"' in source_blob, f"{pid} missing from backend code"
                assert f'"{pid}"' in runner_blob, f"{pid} not directly read in runner execution"
    assert total_params == 109
    assert total_editable == 101

    # Perturbation verification across CS, INTRA, EVT
    hourly, bars_15m, funding = _synthetic_panels(n_symbols=12, n_days=30, seed=777)

    # CS perturbations: weighting, max_single_weight, turnover_penalty, initial_usdt, f1_window_days
    cs_base_p = default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")
    cs_base_p.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-05", "cs.rebalance_hours": 48, "cs.factors.f1_window_days": 20})
    cs0 = run_cs_spec(hourly, {"mode": "L2", "params": cs_base_p}, funding_by_symbol=funding)
    cs_eq = run_cs_spec(hourly, {"mode": "L2", "params": {**cs_base_p, "cs.weighting": "equal"}}, funding_by_symbol=funding)
    cs_cap = run_cs_spec(hourly, {"mode": "L2", "params": {**cs_base_p, "cs.max_single_weight": 0.10}}, funding_by_symbol=funding)
    cs_to = run_cs_spec(hourly, {"mode": "L2", "params": {**cs_base_p, "cs.turnover_penalty": 0.015}}, funding_by_symbol=funding)
    cs_cap2 = run_cs_spec(hourly, {"mode": "L2", "params": {**cs_base_p, "capital.initial_usdt": 200000.0}}, funding_by_symbol=funding)
    assert cs_eq["summary"]["final_equity"] != cs0["summary"]["final_equity"]
    assert cs_cap["summary"]["final_equity"] != cs0["summary"]["final_equity"]
    assert cs_to["summary"]["total_turnover"] != cs0["summary"]["total_turnover"]
    assert cs_cap2["summary"]["final_equity"] > cs0["summary"]["final_equity"] * 1.5

    # INTRA perturbations: model (TSMOM vs STRUCTURE), risk.per_trade_risk_pct, cost.scenario
    in_base_p = default_params_for("CS-MAPT-INTRA", "intra_tsmom_baseline")
    in_base_p.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-05", "intra.min_quote_24h": 1_000_000.0, "risk.per_trade_risk_pct": 0.002, "risk.intraday_drawdown_pct": 0.15})
    in0 = run_intra_spec(bars_15m, {"mode": "L2", "params": in_base_p}, funding_by_symbol=funding)
    in_lo_risk = run_intra_spec(bars_15m, {"mode": "L2", "params": {**in_base_p, "risk.per_trade_risk_pct": 0.001}}, funding_by_symbol=funding)
    in_hi_cost = run_intra_spec(bars_15m, {"mode": "L2", "params": {**in_base_p, "cost.scenario": "HIGH"}}, funding_by_symbol=funding)
    assert in_lo_risk["summary"]["total_fees_usdt"] < in0["summary"]["total_fees_usdt"]
    assert in_hi_cost["summary"]["total_fees_usdt"] > in0["summary"]["total_fees_usdt"]

    # EVT perturbations: alpha 0.99 vs 0.975, decay 0.94 vs 0.88
    ev_p = default_params_for("CS-MAPT-EVT", "evt_1h_calibration_v2")
    ev_p.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-05"})
    ev0 = run_evt_spec(hourly, bars_15m, {"mode": "L1_RISK_CALIBRATION", "params": ev_p})
    ev_a975 = run_evt_spec(hourly, bars_15m, {"mode": "L1_RISK_CALIBRATION", "params": {**ev_p, "evt.tail.alpha": 0.975}})
    ev_d88 = run_evt_spec(hourly, bars_15m, {"mode": "L1_RISK_CALIBRATION", "params": {**ev_p, "evt.tail.decay": 0.88}})
    assert ev_a975["summary"]["mean_fz0_r03"] != ev0["summary"]["mean_fz0_r03"]
    assert ev_d88["summary"]["mean_fz0_r03"] != ev0["summary"]["mean_fz0_r03"]


def test_fixed_20_universe_and_acceptance_specs_parity():
    """FIXED_20_UNIVERSE must match recovered 20 symbols and acceptance specs must hash cleanly."""
    from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import FIXED_20_UNIVERSE

    root = Path(__file__).resolve().parents[2]
    l1_prop = json.loads((root / "config/research/cs_mapt_l1_first_batch.json").read_text(encoding="utf-8"))
    assert set(FIXED_20_UNIVERSE) == set(l1_prop["canonical_spec"]["symbols"])
    assert len(FIXED_20_UNIVERSE) == 20

    acc = json.loads((root / "config/research/cs_mapt_workbench_acceptance_specs.json").read_text(encoding="utf-8"))
    assert acc["real_trials_consumed"] == 0
    assert acc["returns_read_during_preflight"] is False
    assert acc["data_preflight"]["funding_prior_gaps_recovered_from_rest"]["missing_after_on_observed_keys"] == 0
    for item in acc["specs"]:
        val = validate_strategy_params(item["strategy_id"], item["mode"], item["canonical_spec"]["params"])
        assert val["valid"] and val["executable"]
        assert val["spec_sha256"] == item["canonical_spec_sha256"]


def test_unexplained_cadence_funding_gap_contract_semantics():
    """OBSERVED_OR_BLOCK fails closed on unexplained_cadence gaps; L2_CONTRACT_PROXY applies scaled proxy only to gaps."""
    hourly, bars_15m, funding = _synthetic_panels(n_symbols=12, n_days=30, seed=515)
    # Place an unexplained_cadence 4h gap inside the active post-warmup holding range for every symbol
    mid_ts = int(hourly["BTCUSDT"].ts[(len(hourly["BTCUSDT"].ts) * 3) // 4]) + 1000
    gap_slots = {
        sym: [{"symbol": sym, "missing_ts_ms": mid_ts, "interval_hours": 4}]
        for sym in hourly
    }

    cs_p = default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")
    cs_p.update({"window.start_utc": "2026-02-01", "window.end_utc": "2026-03-05", "cs.rebalance_hours": 48, "cs.factors.f1_window_days": 20})

    # 1. OBSERVED_OR_BLOCK must halt on the unexplained_cadence slot (never silent zero-fill)
    blocked = run_cs_spec(
        hourly,
        {"mode": "L2", "params": {**cs_p, "cost.funding_mode": "OBSERVED_OR_BLOCK"}},
        funding_by_symbol=funding,
        funding_gap_slots=gap_slots,
    )
    assert blocked["status"] == "BLOCKED_MISSING_FUNDING_OBSERVATIONS"

    # 2. L2_CONTRACT_PROXY uses observed rates first and applies 1 bps/8h * (4/8) ONLY to gap slots
    ok = run_cs_spec(
        hourly,
        {"mode": "L2", "params": {**cs_p, "cost.funding_mode": "L2_CONTRACT_PROXY"}},
        funding_by_symbol=funding,
        funding_gap_slots=gap_slots,
        approved_funding_proxy_rate=0.0001,
    )
    assert ok["status"] == "DONE"
    assert ok["funding_audit"]["observed_events_applied"] > 0
    assert ok["funding_audit"]["proxy_events_applied"] > 0


def test_recovered_parquet_loader_and_key_file_signing(tmp_path, monkeypatch):
    """Verify synthetic parquet manifest loader (SHA-verified) and --key-file signing with UTF-8 BOM."""
    pyarrow = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")

    # Build a tiny 2-day synthetic parquet root mirroring D:\SigForge-cs-mapt-recovery-20261220 layout
    data_root = tmp_path / "rec"
    (data_root / "minutes_v1").mkdir(parents=True)
    (data_root / "funding_v1").mkdir(parents=True)
    start_ms = int(datetime(2026, 2, 1, tzinfo=timezone.utc).timestamp() * 1000)
    n_min = 2 * 1440
    ts = np.arange(start_ms, start_ms + n_min * 60_000, 60_000, dtype=np.int64)
    px = np.linspace(100.0, 102.0, n_min, dtype=np.float64)
    tbl = pyarrow.table({
        "ts": ts,
        "open": px,
        "high": px * 1.001,
        "low": px * 0.999,
        "close": px,
        "volume": np.full(n_min, 10.0),
        "quote_volume": px * 10.0,
        "taker_buy_volume": np.full(n_min, 5.5),
        "trades": np.full(n_min, 20, dtype=np.int64),
    })
    m_file = data_root / "minutes_v1" / "BTCUSDT-1m-2026-02.parquet"
    pq.write_table(tbl, m_file)
    m_sha = hashlib.sha256(m_file.read_bytes()).hexdigest()
    (data_root / "minutes_v1" / "minutes.json").write_text(
        json.dumps({"parts": [{"symbol": "BTCUSDT", "period": "2026-02", "file": m_file.name, "sha256": m_sha}]}),
        encoding="utf-8",
    )

    ftbl = pyarrow.table({
        "funding_time": [start_ms, start_ms + 8 * 3_600_000],
        "funding_rate": ["0.0001", "-0.00005"],
    })
    f_file = data_root / "funding_v1" / "BTCUSDT-funding.parquet"
    pq.write_table(ftbl, f_file)
    f_sha = hashlib.sha256(f_file.read_bytes()).hexdigest()
    (data_root / "funding_v1" / "funding.json").write_text(
        json.dumps({
            "parts": [{"symbol": "BTCUSDT", "file": f_file.name, "sha256": f_sha}],
            "unexplained_cadence": [
                {"symbol": "BTCUSDT", "after_ms": start_ms + 8 * 3_600_000, "archive_hours": 4, "next_ms": start_ms + 16 * 3_600_000}
            ],
        }),
        encoding="utf-8",
    )

    hourly, b15, fund, gaps, prov = wb_svc._load_recovered_mapt_dataset(
        data_root, ["BTCUSDT"], start_ms, start_ms + 2 * DAY_MS, need_hourly=True, need_15m=True,
    )
    assert len(hourly["BTCUSDT"].ts) == 48
    assert len(b15["BTCUSDT"].ts) == 192
    assert len(fund["BTCUSDT"]) == 2
    assert len(gaps["BTCUSDT"]) == 1
    assert gaps["BTCUSDT"][0]["missing_ts_ms"] == start_ms + 12 * 3_600_000
    assert prov["unexplained_cadence_gaps_in_window"] == 1

    # Verify sign_cs_mapt_workbench_grant.py --key-file with UTF-8 BOM key file
    import importlib.util

    root = Path(__file__).resolve().parents[2]
    spec_mod = importlib.util.spec_from_file_location(
        "sign_wb", root / "scripts/governance/sign_cs_mapt_workbench_grant.py"
    )
    assert spec_mod and spec_mod.loader
    sign_mod = importlib.util.module_from_spec(spec_mod)
    spec_mod.loader.exec_module(sign_mod)

    key_file = tmp_path / "owner_signing.key"
    key_file.write_text("bom-protected-owner-key-2026", encoding="utf-8-sig")
    out_grant = tmp_path / "signed_l2.json"
    rc = sign_mod.main(["--owner", "IneffableGS", "--days", "30", "--key-file", str(key_file), "--output", str(out_grant)])
    assert rc == 0
    signed_doc = json.loads(out_grant.read_text(encoding="utf-8"))
    monkeypatch.delenv(wb_auth.OWNER_KEY_ENV, raising=False)
    monkeypatch.setenv(wb_auth.OWNER_KEY_FILE_ENV, str(key_file))
    ok_att, reason_att = wb_auth.verify_owner_attestation(signed_doc)
    assert ok_att and reason_att == "OK"


def test_metric_na_boundaries_and_authoritative_data_provenance():
    """Verify zero-denominator/short-window metrics emit None (N/A) and data origin never guesses from record_id."""
    from sigforge.layer7_evolution.research.cs_mapt_cs_runner import _summarize_equity_curve
    from sigforge.layer7_evolution.research.cs_mapt_intra_runner import _summarize_intraday

    # Strictly rising equity with varying positive steps (max_dd == 0, sd > 0) over 14d (<30d):
    # calmar & annualized_return must be None (not 0.0 / 1365%), while sharpe is defined.
    t0 = 1_769_904_000_000
    eq_vals = [100_000.0, 101_000.0, 103_200.0, 104_500.0, 107_800.0, 109_100.0, 112_500.0, 114_200.0]
    pts_14d = [{"timestamp_ms": t0 + i * 48 * 3_600_000, "equity": eq} for i, eq in enumerate(eq_vals)]
    s_short = _summarize_equity_curve(pts_14d, 100_000.0, 48, 10.0, 5.0, 0.0, 1.0, 10)
    assert s_short["max_drawdown"] == 0.0
    assert s_short["calmar"] is None
    assert s_short["annualized_return"] is None
    assert s_short["sharpe"] is not None

    # Flat equity (sd == 0) -> sharpe is None (never 0.0)
    pts_flat = [{"timestamp_ms": t0 + i * 48 * 3_600_000, "equity": 100_000.0} for i in range(20)]
    s_flat = _summarize_equity_curve(pts_flat, 100_000.0, 48, 0.0, 0.0, 0.0, 0.0, 0)
    assert s_flat["sharpe"] is None
    assert s_flat["calmar"] is None

    # Intraday with 0 trades -> win_rate / profit_factor / avg_r_multiple are None
    s_intra = _summarize_intraday(pts_flat, [], 100_000.0, 0.0, 0.0, 0.0)
    assert s_intra["win_rate"] is None
    assert s_intra["profit_factor"] is None
    assert s_intra["avg_r_multiple"] is None
    assert s_intra["calmar"] is None

    # Authoritative data provenance classification: NEVER infer from record_id string 'SYNTH'
    assert wb_svc.classify_data_origin(None, {"record_id": "REAL-LOOKING-01"}) == "UNVERIFIED_PROVENANCE"
    assert wb_svc.classify_data_origin({"data_provenance": {"data_origin": "REAL_HISTORICAL"}}, {"record_id": "R1"}) == "UNVERIFIED_PROVENANCE"
    assert (
        wb_svc.classify_data_origin(
            {"data_provenance": {"source": "RECOVERED_PARQUET_ROOT", "minutes_manifest_sha256": "a" * 64}},
            {"record_id": "CS-SYNTH-FAKE-NAME"},
        )
        == "REAL_HISTORICAL"
    )
    assert (
        wb_svc.classify_data_origin(
            {"data_provenance": {"source": "GRANT_DATASET_FILE", "synthetic": True}},
            {"record_id": "CS-20261222-01"},
        )
        == "SYNTHETIC_ENGINEERING"
    )


def test_b8_budget_frozen_gate_distinguishes_active_contract_and_blocks_propose_approve(tmp_path, monkeypatch):
    """Verify code-level BUDGET_FROZEN sentinel distinguishes ACTIVE contract from frozen quota and fails closed."""
    root = tmp_path / "repo"
    data_dir = tmp_path / "data"
    root.mkdir()
    data_dir.mkdir()
    for rel in ("config/research/cs_mapt_first_pair.json", "config/research/cs_mapt_l1_first_batch.json"):
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(Path(rel).read_bytes())
    monkeypatch.setenv(wb_auth.OWNER_KEY_ENV, "test-owner-hmac-key-2026")

    hourly, bars_15m, funding = _synthetic_panels(n_symbols=12, n_days=14, seed=77)
    ds_file = _write_dataset_json(tmp_path / "ds_freeze.json", hourly, bars_15m, funding)
    gp = _write_test_grant(root, data_dir, max_trials=30, dataset_file=ds_file)
    grant_doc = json.loads(gp.read_text(encoding="utf-8"))
    grant_sha = wb_auth.spec_sha256(grant_doc)

    # Record 14 prior audit reservations first, propose one pre-freeze record, then consume trial #15!
    for idx in range(14):
        wb_auth.append_workbench_audit(
            data_dir,
            {
                "event": "RESERVE",
                "record_id": f"MC-SIM-{idx + 1:02d}",
                "grant_sha256": grant_sha,
                "trials_reserved": 1,
            },
        )

    # Prepare one pre-existing PROPOSED record BEFORE reaching 15 trials / freezing to test approve blocking as well
    app = FastAPI()
    monkeypatch.setattr(wb_bridge, "_data", lambda _req: data_dir)
    monkeypatch.setattr(wb_bridge, "_root", lambda: root)
    monkeypatch.setattr(ra, "REPO_ROOT", root)
    app.include_router(wb_bridge.router)
    client = TestClient(app)

    params = default_params_for("CS-MAPT-CS", "cs_f1_f6_l2_baseline")
    params["window.start_utc"] = "2026-02-01"
    params["window.end_utc"] = "2026-02-15"
    params["cs.factors.enabled"] = ["F3"]
    params["cs.factors.weights"] = {"F1": 0.0, "F2": 0.0, "F3": 1.0, "F5": 0.0, "F6": 0.0, "F7": 0.0, "F8": 0.0}
    r_prop_before = client.post(
        "/api/research/cs-mapt/runs/propose",
        json={"strategy_id": "CS-MAPT-CS", "name": "PRE-FREEZE-PROP", "mode": "L2", "params": params, "submitted_by": "IneffableGS"},
    )
    assert r_prop_before.status_code == 200
    pre_rec = r_prop_before.json()["record"]

    # Now record the 15th trial reservation (hits 15/30 freeze gate) and activate BUDGET_FROZEN.json sentinel
    wb_auth.append_workbench_audit(
        data_dir,
        {
            "event": "RESERVE",
            "record_id": "MC-SIM-15",
            "grant_sha256": grant_sha,
            "trials_reserved": 1,
        },
    )

    # Activate BUDGET_FROZEN.json sentinel (contract stays ACTIVE, quota formally frozen)
    sentinel = data_dir / wb_auth.BUDGET_FROZEN_RELPATH
    sentinel.parent.mkdir(parents=True, exist_ok=True)
    sentinel.write_text(
        json.dumps(
            {
                "schema": "cs_mapt_budget_freeze/1",
                "reason_code": "DSR_STOP_GATE_15_TRIALS",
                "frozen_at_utc": "2026-12-26T00:00:00+00:00",
                "cumulative_trials_at_freeze": 15,
                "dsr_threshold": 0.95,
                "best_observed_dsr": 0.0449,
                "grant_id": "TEST-GRANT-01",
                "unfreeze_requires": "EXPLICIT_OWNER_DECISION_AND_NEW_PROTOCOL",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # 1) inspect_workbench_grant distinguishes contract_status=ACTIVE from status=BUDGET_FROZEN
    info = wb_auth.inspect_workbench_grant(data_dir, root)
    assert info["contract_status"] == "ACTIVE"
    assert info["status"] == "BUDGET_FROZEN"
    assert info["budget_frozen"] is True
    assert info["revoked"] is False
    assert info["cumulative_used_trials"] == 15
    assert info["remaining_trials"] == 15
    assert info["effective_remaining_trials"] == 0

    # 2) Read-only catalog & draft saving remain accessible (0 trials consumed)
    assert client.get("/api/research/cs-mapt/workbench/catalog").status_code == 200
    r_draft = client.post(
        "/api/research/cs-mapt/workbench/drafts",
        json={"strategy_id": "CS-MAPT-CS", "name": "post-freeze-draft", "mode": "L2", "params": params},
    )
    assert r_draft.status_code == 200

    # 3) Propose (both real and dry_run) is fail-closed with 409 WORKBENCH_BUDGET_FROZEN
    for dry in (False, True):
        r_block = client.post(
            "/api/research/cs-mapt/runs/propose",
            json={"strategy_id": "CS-MAPT-CS", "name": "POST-FREEZE-ATTEMPT", "mode": "L2", "params": params, "submitted_by": "IneffableGS", "dry_run": dry},
        )
        assert r_block.status_code == 409
        assert r_block.json()["detail"]["code"] == "WORKBENCH_BUDGET_FROZEN"

    # 4) Approving an existing pre-freeze PROPOSED record is ALSO blocked with 409 WORKBENCH_BUDGET_FROZEN
    r_app = client.post(
        f"/api/research/cs-mapt/runs/cs_mapt_cs/{pre_rec['record_id']}/approve",
        json={
            "confirm": pre_rec["record_id"],
            "approved_by": "IneffableGS",
            "confirm_spec_sha256": pre_rec["spec_sha256"],
            "risk_disclosure_ack": True,
        },
    )
    assert r_app.status_code == 409
    assert r_app.json()["detail"]["code"] == "WORKBENCH_BUDGET_FROZEN"
    assert wb_auth.campaign_trials_used(data_dir) == 15

    # 5) Corrupt sentinel still fails closed
    sentinel.write_text("{corrupt json", encoding="utf-8")
    with pytest.raises(RecordError) as exc_info:
        wb_auth.verify_workbench_grant(
            data_dir, root, strategy_id="CS-MAPT-CS", mode="L2", spec=pre_rec["spec"], required_trials=1
        )
    assert exc_info.value.code == "WORKBENCH_BUDGET_FROZEN"

    # 6) Deleting sentinel CANNOT bypass freeze when cumulative_used >= 15 without owner HMAC override!
    sentinel.unlink()
    info_no_sentinel = wb_auth.inspect_workbench_grant(data_dir, root)
    assert info_no_sentinel["contract_status"] == "ACTIVE"
    assert info_no_sentinel["status"] == "BUDGET_FROZEN"
    assert info_no_sentinel["budget_frozen"] is True
    assert info_no_sentinel["budget_freeze"]["reason_code"] == "INTRINSIC_15_TRIAL_FREEZE_GATE_ACTIVE"
    assert info_no_sentinel["effective_remaining_trials"] == 0

    r_after_del = client.post(
        "/api/research/cs-mapt/runs/propose",
        json={"strategy_id": "CS-MAPT-CS", "name": "AFTER-SENTINEL-DEL", "mode": "L2", "params": params, "submitted_by": "IneffableGS"},
    )
    assert r_after_del.status_code == 409
    assert r_after_del.json()["detail"]["code"] == "WORKBENCH_BUDGET_FROZEN"

    # 7) Direct child-process execution entrypoint ALSO fails closed with WORKBENCH_BUDGET_FROZEN
    with pytest.raises(RecordError) as exec_exc:
        wb_svc.execute_workbench_record("cs_mapt_cs", data_dir, pre_rec, tmp_path / "run_out", root=root)
    assert exec_exc.value.code == "WORKBENCH_BUDGET_FROZEN"
    assert wb_auth.campaign_trials_used(data_dir) == 15

    # 8) Independent L1 and L1_RISK_CALIBRATION CANNOT bypass cumulative 15-trial freeze
    for mode_bypass in ("L1", "L1_RISK_CALIBRATION"):
        with pytest.raises(RecordError) as bypass_exc:
            wb_auth.verify_workbench_grant(
                data_dir, root, strategy_id="CS-MAPT-CS", mode=mode_bypass, spec=pre_rec["spec"], required_trials=1
            )
        assert bypass_exc.value.code == "WORKBENCH_BUDGET_FROZEN"

    # 9) Unsigned manifest & corrupt manifest branches consistently expose budget_frozen & cumulative_used_trials
    gp = root / wb_auth.GRANT_RELPATH
    gp.unlink()
    unsigned_info = wb_auth.inspect_workbench_grant(data_dir, root)
    assert unsigned_info["status"] == "UNSIGNED_MANIFEST_REQUIRED"
    assert unsigned_info["contract_status"] == "UNSIGNED_MANIFEST_REQUIRED"
    assert unsigned_info["budget_frozen"] is True
    assert unsigned_info["cumulative_used_trials"] == 15
    assert unsigned_info["effective_remaining_trials"] == 0

    gp.write_text("{malformed", encoding="utf-8")
    invalid_info = wb_auth.inspect_workbench_grant(data_dir, root)
    assert invalid_info["status"] == "INVALID_GRANT_FILE"
    assert invalid_info["contract_status"] == "INVALID_GRANT_FILE"
    assert invalid_info["budget_frozen"] is True
    assert invalid_info["cumulative_used_trials"] == 15
    assert invalid_info["effective_remaining_trials"] == 0


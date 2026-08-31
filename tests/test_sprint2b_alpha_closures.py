"""Sprint 2B: alpha capability closure — key-path + minimal tests.

Covers: orderbook factor profile closure, regime-conditioned strategy
selection, offline bandit selection evaluation + guardrails, Monte Carlo /
stress risk evidence, prediction uncertainty evidence, TCA summary, and
alpha-report field wiring.
"""

from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest


# ---------------------------------------------------------------------------
# 1. Orderbook Alpha: profile -> factor set -> engine merge (production path)
# ---------------------------------------------------------------------------


def test_factor_research_profile_enables_orderbook_set() -> None:
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer2_factor.profiles import resolve_profile

    settings = load_sigforge_settings("config")
    prof = resolve_profile(settings, "factor_research")
    assert "orderbook" in prof.factor_sets


def test_orderbook_factor_ids_registered_for_profile() -> None:
    from sigforge.layer2_factor.orderbook import ORDERBOOK_FACTOR_IDS
    from sigforge.layer2_factor.registry import FACTOR_SETS

    assert set(ORDERBOOK_FACTOR_IDS) <= set(FACTOR_SETS["orderbook"])


# ---------------------------------------------------------------------------
# 2. Prediction v2: uncertainty (quantiles/volatility) production evidence
# ---------------------------------------------------------------------------


def test_prediction_uncertainty_flows_into_extensions() -> None:
    from decimal import Decimal

    from sigforge.application.adapters.forecast_to_prediction import to_prediction
    from sigforge.layer2_forecast.schema import Forecast

    fc = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=0.02,
        confidence=0.6,
        volatility=0.035,
        risk_score=0.3,
        trend="up",
        horizon=12,
        model_ensemble={},
        direction_prob=0.65,
        quantiles={"p10": 96.0, "p50": 100.0, "p90": 104.0},
    )
    pred = to_prediction(fc, regime="trending")
    assert pred.expected_drawdown == pytest.approx(0.04)
    assert pred.regime_probability == {"trending": 1.0}
    assert pred.extensions.get("quantiles") == {"p10": 96.0, "p50": 100.0, "p90": 104.0}
    assert pred.extensions.get("volatility") == pytest.approx(0.035)


# ---------------------------------------------------------------------------
# 3. Regime Intelligence: regime conditioning enters strategy selection
# ---------------------------------------------------------------------------


def test_run_alpha_decision_passes_regime_routing_to_prior(monkeypatch) -> None:
    from sigforge.application import decision_pipeline as dp
    from sigforge.layer7_evolution.bandit import prior as prior_mod

    captured: dict = {}

    def _spy_from_alpha_scores(self, alpha_scores, regime_routing=None):
        captured["regime_routing"] = regime_routing
        return SimpleNamespace(family_weights={})

    monkeypatch.setattr(
        prior_mod.BanditPriorAdapter, "from_alpha_scores", _spy_from_alpha_scores
    )

    class _Ledger:
        def by_kind(self, kind):
            return []

    class _Svc:
        def build_decision(self, **kwargs):
            return SimpleNamespace(
                decision_id="d1",
                status=SimpleNamespace(value="validated"),
            )

    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(
                    integration_mode="audit_only", source_kinds=("shadow_alpha",)
                )
            )
        ),
        evaluation_ledger=_Ledger(),
        alpha_decision_service=_Svc(),
    )
    intent = SimpleNamespace(strategy_source=None)
    dp.run_alpha_decision(app, "BTC/USDT", None, {"regime": "trending"}, intent, "t1")
    assert captured["regime_routing"] is not None
    assert captured["regime_routing"].regime == "trending"


# ---------------------------------------------------------------------------
# 4. Bandit: offline selection evaluation + guardrails
# ---------------------------------------------------------------------------


def test_bandit_offline_selection_eval_deterministic_and_guarded() -> None:
    from sigforge.layer7_evolution.bandit.arms import ARM_IDS
    from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
    from sigforge.layer7_evolution.bandit.selection_eval import evaluate_offline_selection

    class _Ledger:
        def __init__(self):
            self._records = []

        def append(self, *, trace_id, symbol, kind, payload):
            self._records.append(
                {"trace_id": trace_id, "symbol": symbol, "kind": kind, "payload": payload}
            )

        def by_kind(self, kind):
            return [r for r in self._records if r["kind"] == kind]

    ledger = _Ledger()
    for i, arm in enumerate(ARM_IDS[:2]):
        ledger.append(
            trace_id=f"t{i}",
            symbol="BTC/USDT",
            kind="bandit_pending",
            payload={
                "decision_id": f"d{i}",
                "strategy_id": arm,
                "arm": arm,
                "context": [0.1] * CONTEXT_DIM,
            },
        )
        ledger.append(
            trace_id=f"t{i}",
            symbol="BTC/USDT",
            kind="bandit_settled",
            payload={"arm": arm, "reward": 0.1 if i == 0 else -0.05},
        )

    before = list(ledger._records)
    eval1 = evaluate_offline_selection(
        ledger, arms=ARM_IDS, dim=CONTEXT_DIM, seed=42
    )
    eval2 = evaluate_offline_selection(
        ledger, arms=ARM_IDS, dim=CONTEXT_DIM, seed=42
    )
    assert eval1 == eval2  # deterministic
    assert eval1.bandit_selected in ARM_IDS
    assert eval1.baseline_selected == ARM_IDS[0]
    assert eval1.guardrails["observation_only"] is True
    assert eval1.guardrails["never_auto_apply"] is True
    assert eval1.recommendation_only is True
    assert ledger._records == before  # read-only


# ---------------------------------------------------------------------------
# 5. Risk Intelligence: Monte Carlo / stress evidence
# ---------------------------------------------------------------------------


def test_risk_evidence_mc_and_stress_deterministic() -> None:
    from sigforge.layer7_evolution.risk_evidence import (
        build_risk_evidence,
        stress_scenarios,
    )

    pnls = [0.01, -0.005, 0.02, 0.0, 0.015, -0.01, 0.008, 0.012, -0.003, 0.005]
    r1 = build_risk_evidence(pnls, n_paths=500, seed=7)
    r2 = build_risk_evidence(pnls, n_paths=500, seed=7)
    assert r1 == r2
    assert r1["mc_max_drawdown_p95"] <= 0.0
    assert r1["n_samples"] == len(pnls)
    stress = stress_scenarios(pnls)
    assert set(stress) == {"-0.05", "-0.10", "-0.20", "-0.30"}
    assert all(v <= 0.0 for v in stress.values())


# ---------------------------------------------------------------------------
# 6. Execution Intelligence: TCA summary
# ---------------------------------------------------------------------------


def test_tca_summary_from_bridge_fills(tmp_path) -> None:
    from sigforge.layer5_execution.bridge.store import SignalBridge
    from sigforge.layer7_evolution.alpha.tca import tca_summary

    bridge = SignalBridge(tmp_path / "bridge.db")
    with sqlite3.connect(tmp_path / "bridge.db") as con:
        con.execute(
            "INSERT INTO fill_events"
            " (signal_intent_id, trace_id, engine, fill_price, amount, fee_usdt,"
            " slippage_bps, success, raw, filled_at)"
            " VALUES (1, 't1', 'paper', 100.0, 1.0, 0.0, 2.0, 1, '{}', '2026-08-09T00:00:00Z')"
        )
        con.execute(
            "INSERT INTO fill_events"
            " (signal_intent_id, trace_id, engine, fill_price, amount, fee_usdt,"
            " slippage_bps, success, raw, filled_at)"
            " VALUES (2, 't2', 'paper', 100.0, 1.0, 0.0, 8.0, 1, '{}', '2026-08-09T00:00:00Z')"
        )
        con.execute(
            "INSERT INTO fill_events"
            " (signal_intent_id, trace_id, engine, fill_price, amount, fee_usdt,"
            " slippage_bps, success, raw, filled_at)"
            " VALUES (3, 't3', 'paper', 100.0, 1.0, 0.0, 5.0, 1, '{}', '2026-08-09T00:00:00Z')"
        )
    summary = tca_summary(tmp_path / "bridge.db")
    assert summary["sample_count"] == 3
    assert summary["p50_slippage_bps"] == 5.0
    assert summary["p95_slippage_bps"] == 8.0


# ---------------------------------------------------------------------------
# 7. Alpha report wiring: risk evidence + TCA fields
# ---------------------------------------------------------------------------


def test_alpha_report_carries_risk_and_tca_fields() -> None:
    from sigforge.layer7_evolution.alpha.metrics import ALPHA_KINDS, LayerMetrics
    from sigforge.layer7_evolution.alpha.report import AlphaReport, report_to_dict

    report = AlphaReport(
        enabled=True,
        min_edge_bps=8.0,
        layers={kind: LayerMetrics(kind=kind) for kind in ALPHA_KINDS},
        signal_hit_rate=None,
        recent_rejections=[],
        risk_evidence={"mc_max_drawdown_p95": -0.05},
        tca={"sample_count": 2},
    )
    payload = report_to_dict(report)
    assert payload["risk_evidence"] == {"mc_max_drawdown_p95": -0.05}
    assert payload["tca"] == {"sample_count": 2}

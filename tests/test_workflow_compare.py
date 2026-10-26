from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from sigforge.layer7_evolution.alpha.gate import AlphaGateResult
from sigforge.workflow.compare import (
    CompareSnapshot,
    compare_analyze_workflow,
    diff_compare,
    snapshot_from_analyze_result,
    snapshot_from_workflow_context,
    snapshots_match,
)
from sigforge.workflow.context import WorkflowContext


def _snapshot(**overrides) -> CompareSnapshot:
    base = dict(
        symbol="BTC/USDT",
        timeframe="1h",
        forecast_trend="up",
        forecast_confidence=0.72,
        forecast_horizon=12,
        research_sentiment=0.15,
        research_confidence=0.68,
        decision_action="hold",
        decision_confidence=0.61,
        regime="bull",
        gate_allowed=True,
        gate_reason="",
    )
    base.update(overrides)
    return CompareSnapshot(**base)


def test_identical_snapshots_match():
    a = _snapshot()
    b = _snapshot()
    assert snapshots_match(a, b)
    assert diff_compare(a, b) == []


def test_confidence_delta_above_tol_fails():
    a = _snapshot(forecast_confidence=0.72)
    b = _snapshot(forecast_confidence=0.80)
    assert not snapshots_match(a, b, tol_confidence=0.05)
    diffs = diff_compare(a, b, tol_confidence=0.05)
    assert len(diffs) == 1
    assert diffs[0]["field"] == "forecast_confidence"
    assert diffs[0]["kind"] == "confidence"


def test_exact_field_mismatch_fails():
    a = _snapshot(decision_action="hold")
    b = _snapshot(decision_action="open_long")
    assert not snapshots_match(a, b)
    diffs = diff_compare(a, b)
    assert any(d["field"] == "decision_action" for d in diffs)


def test_research_sentiment_is_exact_not_tol():
    a = _snapshot(research_sentiment=0.15)
    b = _snapshot(research_sentiment=0.18)
    assert not snapshots_match(a, b, tol_confidence=0.05)
    diffs = diff_compare(a, b, tol_confidence=0.05)
    assert any(d["field"] == "research_sentiment" and d.get("kind") != "confidence" for d in diffs)


def test_confidence_within_tol_matches():
    a = _snapshot(forecast_confidence=0.72)
    b = _snapshot(forecast_confidence=0.75)
    assert snapshots_match(a, b, tol_confidence=0.05)
    assert diff_compare(a, b, tol_confidence=0.05) == []


def test_snapshot_from_analyze_result_uses_explicit_gate():
    result = SimpleNamespace(
        symbol="ETH/USDT",
        regime="range",
        snapshot=SimpleNamespace(timeframe="4h"),
        forecast=SimpleNamespace(trend="flat", confidence=0.5, horizon=8),
        research=SimpleNamespace(sentiment_score=-0.1, confidence=0.4),
        decision=SimpleNamespace(action="hold", confidence=0.55),
    )
    gate = AlphaGateResult(allowed=False, reason="low_edge", expected_edge_bps=1.0)
    snap = snapshot_from_analyze_result(result, gate=gate, timeframe="4h")
    assert snap.symbol == "ETH/USDT"
    assert snap.timeframe == "4h"
    assert snap.gate_allowed is False
    assert snap.gate_reason == "low_edge"


def test_snapshot_from_workflow_context():
    ctx = WorkflowContext(
        symbol="BTC/USDT",
        timeframe="1h",
        forecast=SimpleNamespace(trend="up", confidence=0.7, horizon=12),
        research=SimpleNamespace(sentiment_score=0.2, confidence=0.6),
        decision_state={
            "decision": SimpleNamespace(action="hold", confidence=0.65),
            "regime": "bull",
        },
        gate_result=AlphaGateResult(allowed=True, reason="", expected_edge_bps=3.0),
    )
    snap = snapshot_from_workflow_context(ctx)
    assert snap.forecast_trend == "up"
    assert snap.decision_action == "hold"
    assert snap.gate_allowed is True


@pytest.mark.asyncio
async def test_compare_analyze_workflow_cli_fixture_match():
    snapshot = SimpleNamespace(timeframe="1h", ohlcv=[1, 2, 3])
    runtime = SimpleNamespace(flags=None, lh_cfg=None, layer_checks=[])
    shared_snap = _snapshot()

    app = SimpleNamespace()

    async def fake_pipeline(*_args, **_kwargs):
        return shared_snap

    async def fake_workflow(*_args, **_kwargs):
        return shared_snap

    with (
        patch(
            "sigforge.workflow.compare.prepare_snapshot",
            new=AsyncMock(return_value=(snapshot, 12, runtime)),
        ),
        patch(
            "sigforge.workflow.compare.collect_pipeline_compare_snapshot",
            new=AsyncMock(side_effect=fake_pipeline),
        ),
        patch(
            "sigforge.workflow.compare.collect_workflow_compare_snapshot",
            new=AsyncMock(side_effect=fake_workflow),
        ),
    ):
        result = await compare_analyze_workflow(
            app,
            "BTC/USDT",
            timeframe="1h",
            tol_confidence=0.05,
        )

    assert result["matches"] is True
    assert result["diffs"] == []


def test_workflow_compare_analyze_cli_dry_fixture(tmp_path, monkeypatch):
    from sigforge.application import factory
    from sigforge.cli.main import main

    # The CLI builds the default paper app; keep it off the repo's data/ (OI-31).
    real_build_app = factory.build_app
    monkeypatch.setattr(factory, "build_app", lambda *a, **kw: real_build_app(
        *a, **{**kw, "data_dir": kw.get("data_dir") or str(tmp_path / "data")}))

    snapshot = CompareSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        forecast_trend="up",
        forecast_confidence=0.7,
        forecast_horizon=12,
        research_sentiment=0.1,
        research_confidence=0.6,
        decision_action="hold",
        decision_confidence=0.65,
        regime="bull",
        gate_allowed=True,
        gate_reason="",
    )
    payload = {
        "matches": True,
        "symbol": "BTC/USDT",
        "timeframe": "1h",
        "profile": None,
        "tol_confidence": 0.05,
        "analyze": snapshot.model_dump(),
        "workflow": snapshot.model_dump(),
        "diffs": [],
    }
    with patch(
        "sigforge.cli.workflow.compare_analyze_workflow",
        new=AsyncMock(return_value=payload),
    ):
        assert (
            main(
                [
                    "workflow",
                    "compare",
                    "analyze",
                    "--symbol",
                    "BTC/USDT",
                    "-t",
                    "1h",
                    "--json",
                ]
            )
            == 0
        )

    payload["matches"] = False
    payload["diffs"] = [
        {
            "field": "forecast_confidence",
            "analyze": 0.7,
            "workflow": 0.9,
            "kind": "confidence",
        }
    ]
    with patch(
        "sigforge.cli.workflow.compare_analyze_workflow",
        new=AsyncMock(return_value=payload),
    ):
        assert (
            main(
                [
                    "workflow",
                    "compare",
                    "analyze",
                    "--symbol",
                    "BTC/USDT",
                ]
            )
            == 1
        )

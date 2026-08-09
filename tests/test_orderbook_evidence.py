"""Sprint 3A Commit 4: orderbook IC/OOS research/replay evidence (SIMULATED)."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.orderbook_evidence import (
    DISCLAIMER,
    run_orderbook_evidence_replay,
)


def test_replay_is_deterministic() -> None:
    r1 = run_orderbook_evidence_replay(n_windows=120, seed=42)
    r2 = run_orderbook_evidence_replay(n_windows=120, seed=42)
    assert r1 == r2


def test_replay_report_shape_and_flags() -> None:
    report = run_orderbook_evidence_replay(n_windows=120, seed=42)
    assert report.simulated is True
    assert report.research_only is True
    assert "ob_ofi_1m" in report.factor_ids
    assert "ob_depth_slope_trend" in report.factor_ids
    assert "ob_cvd_slope_1m" in report.factor_ids
    assert report.sample_windows == 120
    assert len(report.ic_series["ob_ofi_1m"]) > 0
    assert len(report.ic_series["ob_cvd_slope_1m"]) > 0
    assert -1.0 <= report.oos_ic_mean["ob_ofi_1m"] <= 1.0
    payload = report.to_dict()
    assert payload["simulated"] is True
    assert payload["research_only"] is True
    assert DISCLAIMER in payload["disclaimer"]


def test_alpha_report_carries_orderbook_evidence_field() -> None:
    from sigforge.layer7_evolution.alpha.metrics import ALPHA_KINDS, LayerMetrics
    from sigforge.layer7_evolution.alpha.report import AlphaReport, report_to_dict

    report = AlphaReport(
        enabled=True,
        min_edge_bps=8.0,
        layers={kind: LayerMetrics(kind=kind) for kind in ALPHA_KINDS},
        signal_hit_rate=None,
        recent_rejections=[],
        orderbook_evidence=run_orderbook_evidence_replay(n_windows=60, seed=1).to_dict(),
    )
    payload = report_to_dict(report)
    assert payload["orderbook_evidence"]["research_only"] is True
    assert payload["orderbook_evidence"]["simulated"] is True

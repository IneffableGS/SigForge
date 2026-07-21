"""Task B3: Native live_alpha sample quality assessor (TDD-first)."""

from __future__ import annotations

import pytest
from sigforge.layer7_evolution.alpha.sample_quality import (
    SampleQualityReport,
    assess_live_alpha_row,
    summarize_sample_quality,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _valid_payload(**overrides) -> dict:
    base = {
        "fill_id": "ord-001",
        "outcome_id": "outcome-ord-001",
        "oms_fill": True,
        "fee_usdt": 0.0,
        "mode": "testnet",
        "success": True,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# assess_live_alpha_row - valid cases
# ---------------------------------------------------------------------------

def test_valid_row_is_ok():
    ok, reason = assess_live_alpha_row(_valid_payload(), mode="testnet")
    assert ok is True
    assert reason == ""


def test_valid_live_mode_is_ok():
    ok, reason = assess_live_alpha_row(_valid_payload(mode="live"), mode="live")
    assert ok is True
    assert reason == ""


def test_explicit_zero_fee_is_ok():
    ok, _ = assess_live_alpha_row(_valid_payload(fee_usdt=0.0), mode="testnet")
    assert ok is True


# ---------------------------------------------------------------------------
# assess_live_alpha_row - hard-invalid cases
# ---------------------------------------------------------------------------

def test_missing_fill_id_is_invalid():
    payload = _valid_payload()
    del payload["fill_id"]
    ok, reason = assess_live_alpha_row(payload, mode="testnet")
    assert ok is False
    assert "fill_id" in reason


def test_empty_fill_id_is_invalid():
    ok, reason = assess_live_alpha_row(_valid_payload(fill_id=""), mode="testnet")
    assert ok is False
    assert "fill_id" in reason


def test_missing_oms_fill_marker_is_invalid():
    payload = _valid_payload()
    del payload["oms_fill"]
    ok, reason = assess_live_alpha_row(payload, mode="testnet")
    assert ok is False
    assert "oms_fill" in reason


def test_false_oms_fill_marker_is_invalid():
    ok, reason = assess_live_alpha_row(_valid_payload(oms_fill=False), mode="testnet")
    assert ok is False
    assert "oms_fill" in reason


def test_missing_fee_is_invalid():
    payload = _valid_payload()
    del payload["fee_usdt"]
    ok, reason = assess_live_alpha_row(payload, mode="testnet")
    assert ok is False
    assert "fee" in reason


def test_wrong_mode_dry_run_is_invalid():
    ok, reason = assess_live_alpha_row(_valid_payload(mode="dry_run"), mode="dry_run")
    assert ok is False
    assert "mode" in reason


def test_wrong_mode_paper_is_invalid():
    ok, reason = assess_live_alpha_row(_valid_payload(mode="paper"), mode="paper")
    assert ok is False
    assert "mode" in reason


def test_mode_none_is_invalid():
    ok, reason = assess_live_alpha_row(_valid_payload(mode=None), mode=None)
    assert ok is False
    assert "mode" in reason


# ---------------------------------------------------------------------------
# summarize_sample_quality
# ---------------------------------------------------------------------------

def test_empty_rows_returns_zero_report():
    report = summarize_sample_quality([])
    assert isinstance(report, SampleQualityReport)
    assert report.total == 0
    assert report.valid == 0
    assert report.invalid == 0
    assert report.valid_ratio == 0.0
    assert report.warnings == []


def test_all_valid_rows():
    rows = [_valid_payload(fill_id=f"ord-{i}") for i in range(5)]
    report = summarize_sample_quality(rows)
    assert report.total == 5
    assert report.valid == 5
    assert report.invalid == 0
    assert report.valid_ratio == 1.0
    assert report.warnings == []


def test_all_invalid_rows():
    rows = [_valid_payload(fill_id="") for _ in range(3)]
    report = summarize_sample_quality(rows)
    assert report.total == 3
    assert report.valid == 0
    assert report.invalid == 3
    assert report.valid_ratio == 0.0


def test_mixed_rows_ratio():
    valid_rows = [_valid_payload(fill_id=f"ord-{i}") for i in range(9)]
    invalid_rows = [_valid_payload(fill_id="") for _ in range(1)]
    report = summarize_sample_quality(valid_rows + invalid_rows)
    assert report.total == 10
    assert report.valid == 9
    assert report.invalid == 1
    assert abs(report.valid_ratio - 0.9) < 1e-6


def test_ratio_below_095_produces_warning():
    valid_rows = [_valid_payload(fill_id=f"ord-{i}") for i in range(9)]
    invalid_rows = [_valid_payload(fill_id="") for _ in range(1)]
    report = summarize_sample_quality(valid_rows + invalid_rows)
    assert any("ratio" in w.lower() or "valid_ratio" in w.lower() for w in report.warnings)


def test_ratio_above_095_no_warning():
    rows = [_valid_payload(fill_id=f"ord-{i}") for i in range(10)]
    report = summarize_sample_quality(rows)
    assert report.warnings == []


def test_duplicate_fill_id_counted_once():
    rows = [
        _valid_payload(fill_id="same-id"),
        _valid_payload(fill_id="same-id"),
        _valid_payload(fill_id="other-id"),
    ]
    report = summarize_sample_quality(rows)
    # duplicate fill_id makes 2nd occurrence invalid
    assert report.valid == 2
    assert report.invalid == 1


def test_report_dataclass_fields_exist():
    report = summarize_sample_quality([])
    assert hasattr(report, "total")
    assert hasattr(report, "valid")
    assert hasattr(report, "invalid")
    assert hasattr(report, "valid_ratio")
    assert hasattr(report, "warnings")

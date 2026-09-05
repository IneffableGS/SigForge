"""Explicit UTC drift check - auditable record + fail-closed semantics."""

from __future__ import annotations

import asyncio

import pytest

import sigforge.layer1_data.sources.bookticker.collector as collector_mod
from sigforge.layer1_data.sources.bookticker.utc_drift import (
    evaluate_drift,
    run_clock_check,
)


def test_evaluate_drift_pass_within_threshold() -> None:
    rec = evaluate_drift(
        local_epoch_ms=1_700_000_000_500,
        reference_epoch_ms=1_700_000_000_000,
        threshold_s=1.0,
    )
    assert rec["clock_check"] == "UTC_DRIFT_CHECK"
    assert rec["observed_drift_s"] == 0.5
    assert rec["status"] == "PASS"
    assert "checked_at_utc" in rec and "local_utc" in rec


def test_evaluate_drift_fail_beyond_threshold() -> None:
    rec = evaluate_drift(
        local_epoch_ms=1_700_000_002_000,
        reference_epoch_ms=1_700_000_000_000,
        threshold_s=1.0,
    )
    assert rec["observed_drift_s"] == 2.0
    assert rec["status"] == "FAIL"
    assert rec["threshold_s"] == 1.0


def test_run_clock_check_with_injected_fetch() -> None:
    local = 1_700_000_000_000
    rec = run_clock_check(
        now_ms=local,
        fetch_ms=lambda: local + 500,
        threshold_s=1.0,
    )
    assert rec["status"] == "PASS"
    assert rec["source"] == "binance_fapi_server_time"
    rec_fail = run_clock_check(
        now_ms=local,
        fetch_ms=lambda: local + 5_000,
        threshold_s=1.0,
    )
    assert rec_fail["status"] == "FAIL"


def test_run_clock_check_fetch_error_fails_closed(monkeypatch) -> None:
    def bad_fetch() -> int:
        raise RuntimeError("network down")

    with pytest.raises(RuntimeError, match="UTC clock check"):
        run_clock_check(now_ms=1_700_000_000_000, fetch_ms=bad_fetch)


def test_collector_refuses_start_on_clock_fail(tmp_path, monkeypatch) -> None:
    from sigforge.layer1_data.sources.bookticker.collector import run_collector

    monkeypatch.setattr(
        collector_mod,
        "run_clock_check",
        lambda **_: {
            "clock_check": "UTC_DRIFT_CHECK",
            "status": "FAIL",
            "observed_drift_s": 3.0,
        },
    )
    with pytest.raises(RuntimeError, match="UTC clock check failed"):
        asyncio.run(
            run_collector(
                symbols=["BTCUSDT"],
                root=tmp_path,
                utc_clock_check=True,
                max_seconds=1.0,
            )
        )

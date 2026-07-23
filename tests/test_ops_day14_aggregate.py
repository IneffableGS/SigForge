"""Tests for Day14 ops aggregation (read-only)."""

from __future__ import annotations

import json
from pathlib import Path

from tools.ops.day14_aggregate import aggregate_day14_review


def test_aggregate_day14_review_from_folders(tmp_path: Path):
    daily = tmp_path / "daily"
    drills = tmp_path / "drills"
    daily.mkdir()
    drills.mkdir()

    (daily / "daily-report-2026-07-23.json").write_text(
        json.dumps(
            {
                "date": "2026-07-23",
                "soak_day": 1,
                "position_match": True,
                "verdict": "PASS",
                "metrics": {
                    "continuous_running_days": 1,
                    "recovery_pass_rate": 1.0,
                    "fill_success_rate": 1.0,
                    "incident_count": 2,
                },
            }
        ),
        encoding="utf-8",
    )
    (daily / "daily-report-2026-07-24.json").write_text(
        json.dumps(
            {
                "date": "2026-07-24",
                "soak_day": 2,
                "position_match": True,
                "verdict": "PASS",
                "metrics": {
                    "continuous_running_days": 2,
                    "recovery_pass_rate": 1.0,
                    "fill_success_rate": 1.0,
                    "incident_count": 2,
                },
            }
        ),
        encoding="utf-8",
    )
    (drills / "restart-drill-day3.json").write_text(
        json.dumps({"verdict": "PASS", "soak_day": 3}),
        encoding="utf-8",
    )

    agg = aggregate_day14_review(
        daily_dir=daily,
        drill_dir=drills,
        uptime_days=2,
        recovery_pass_rate=1.0,
        fill_success_rate=1.0,
        incident_count=2,
    )
    assert agg["uptime_days"] == 2
    assert agg["recovery_pass_rate"] == 1.0
    assert agg["position_match_rate"] == 1.0
    assert agg["fill_success_rate"] == 1.0
    assert agg["incident_count"] == 2
    assert len(agg["restart_drill_results"]) == 1
    assert agg["restart_drill_results"][0]["verdict"] == "PASS"
    assert "summary" in agg

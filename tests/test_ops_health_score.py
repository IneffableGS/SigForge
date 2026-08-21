"""Tests for Native Soak Health Score (deduction model)."""

from __future__ import annotations

from datetime import datetime

from tools.ops.health_score import compute_health_score, next_milestone, next_milestones
from tools.ops.soak_calendar import DRILL_DAYS


def _base(**overrides):
    data = {
        "recovery_verdict": "PASS",
        "opens_blocked": False,
        "position_match": True,
        "oms_orders": 3,
        "fills": 3,
        "live_alpha": 3,
        "database_ok": True,
        "eval_db_ok": True,
        "emergency_status": "CLEAR",
        "capital_status": "INFO",
        "incidents_new": 0,
        "overall_verdict": "PASS",
        "drill_results": [],
        "soak_day": 1,
    }
    data.update(overrides)
    return data


def test_health_score_perfect_is_100_green_no_action():
    result = compute_health_score(**_base())
    assert result["score"] == 100
    assert result["status"] == "GREEN"
    assert result["human_action"] == "NO"
    assert result["human_action_required"] is False


def test_recovery_fail_minus_40_action_required():
    result = compute_health_score(
        **_base(recovery_verdict="BLOCKED", opens_blocked=True, overall_verdict="BLOCKED")
    )
    assert result["deductions"]["recovery_fail"] == -40
    assert result["score"] <= 60
    assert result["status"] == "RED"
    assert result["human_action"] == "ACTION REQUIRED"


def test_position_mismatch_minus_30():
    result = compute_health_score(**_base(position_match=False, overall_verdict="BLOCKED"))
    assert result["deductions"]["position_mismatch"] == -30
    assert result["human_action"] == "ACTION REQUIRED"


def test_incident_minus_2_capped_at_10():
    one = compute_health_score(**_base(incidents_new=1, overall_verdict="PASS"))
    assert one["deductions"]["incident"] == -2
    assert one["score"] == 98
    # soft incident with PASS → CHECK (not perfect)
    assert one["human_action"] == "CHECK"

    many = compute_health_score(**_base(incidents_new=9, overall_verdict="PASS"))
    assert many["deductions"]["incident"] == -10
    assert many["score"] == 90
    assert many["status"] == "GREEN"
    assert many["human_action"] == "CHECK"


def test_drill_fail_minus_20():
    result = compute_health_score(
        **_base(drill_results=[{"verdict": "FAIL", "soak_day": 3}])
    )
    assert result["deductions"]["restart_drill_fail"] == -20
    assert result["score"] == 80
    assert result["status"] == "YELLOW"
    assert result["human_action"] == "ACTION REQUIRED"


def test_drill_latest_pass_overrides_historical_fail():
    result = compute_health_score(
        **_base(
            drill_results=[
                {"verdict": "FAIL", "soak_day": 3, "ts": "2026-07-25T04:11:02"},
                {"verdict": "PASS", "soak_day": 12, "ts": "2026-08-03T02:43:17"},
            ]
        )
    )
    assert result["deductions"]["restart_drill_fail"] == 0
    assert result["score"] == 100
    assert result["status"] == "GREEN"
    assert result["human_action"] == "NO"


def test_drill_latest_fail_still_deducts():
    result = compute_health_score(
        **_base(
            drill_results=[
                {"verdict": "PASS", "soak_day": 7, "ts": "2026-07-29T02:00:00"},
                {"verdict": "FAIL", "soak_day": 12, "ts": "2026-08-03T01:49:13"},
            ]
        )
    )
    assert result["deductions"]["restart_drill_fail"] == -20
    assert result["status"] == "YELLOW"


def test_emergency_minus_30():
    result = compute_health_score(**_base(emergency_status="TRIGGERED"))
    assert result["deductions"]["emergency"] == -30
    assert result["human_action"] == "ACTION REQUIRED"


def test_next_milestones_include_drill_time():
    items = next_milestones(now=datetime(2026, 7, 23, 12, 0, 0))
    assert items[0]["title"].startswith("Day3")
    assert "09:45" in items[0]["when"]
    assert any("Day14" in i["title"] for i in items)
    m = next_milestone(now=datetime(2026, 7, 23, 12, 0, 0))
    assert m == f"Day3 Restart Drill ({DRILL_DAYS[3].isoformat()})"
    assert "\n" not in m

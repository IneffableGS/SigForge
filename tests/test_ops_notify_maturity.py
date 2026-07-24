"""Feishu Daily Report Interactive Card (presentation layer only)."""

from __future__ import annotations

from tools.ops.report_render import (
    _card_color,
    _map_health_status_display,
    _map_human_action_display,
    render_feishu_card,
    render_notify_body,
)


def _sample_report(**overrides):
    base = {
        "soak_day": 1,
        "date": "2026-07-23",
        "verdict": "PASS",
        "position_match": True,
        "incidents": [],
        "recovery": {
            "verdict": "PASS",
            "opens_blocked": False,
            "recovery_state": "synced",
            "symbols": [
                {"symbol": "BTCUSDT", "oms_size": 0.0093, "venue_size": 0.0093, "matched": True},
            ],
        },
        "metrics": {
            "oms_orders": 3,
            "fills": 3,
            "live_alpha": 3,
            "restart_count": 0,
            "incident_count": 9,
        },
        "health": {
            "database_ok": True,
            "emergency_status": "CLEAR",
            "capital_status": "INFO",
            "exposure_usdt": 613.4196,
            "capital_max_usdt": 200.0,
        },
        "health_score": {
            "score": 100,
            "status": "PASS",
            "human_action": "NO",
            "human_action_required": False,
            "next_milestone": "Day3 Restart Drill (2026-07-25)",
        },
    }
    base.update(overrides)
    return base


def test_feishu_daily_report_card_sections():
    card = render_feishu_card(_sample_report())
    assert card["header"]["title"]["content"] == "Native Testnet Soak Daily Report"
    assert card["header"]["subtitle"]["content"] == "Soak Day 1 / 14"
    assert "Code Freeze" not in card["header"]["subtitle"]["content"]
    assert card["header"]["template"] == "green"
    blob = str(card)
    for section in (
        "一、总体状态",
        "二、Recovery 状态",
        "三、仓位与成交统计",
        "四、运行统计",
        "五、资金状态",
        "六、下一阶段计划",
        "七、建议动作",
        "八、报告路径",
    ):
        assert section in blob
    assert "<font color='green'>GREEN</font>" in blob
    assert "<font color='green'>PASS</font>" in blob
    assert "<font color='green'>NO</font>" in blob
    assert "<font color='blue'>INFO</font>" in blob
    assert "<font color='green'>CLEAR</font>" in blob
    assert "说明：当前 Native OMS、Recovery、RiskGuard" in blob
    assert "一致" in blob
    assert "opens_blocked" in blob
    assert "synced" in blob
    assert "613.4196 USDT" in blob
    assert "200 USDT" in blob
    assert "Day3 Restart Drill" in blob
    assert "2026-07-25" in blob
    assert "capital_thin_limits 不参与阻断" in blob
    assert "Promotion" in blob
    assert "daily-report-2026-07-23.json" in blob
    # Core field labels + section titles bold
    assert "**Status**" in blob
    assert "**Health Score**" in blob
    assert "**Human Action**" in blob
    assert "**Overall Verdict**" in blob
    assert "**Recovery Status**" in blob
    assert "**Position Match**" in blob
    assert "**Capital Status**" in blob
    assert "**Next Milestone**" in blob
    assert "**一、总体状态**" in blob
    assert "**二、Recovery 状态**" in blob
    assert "**八、报告路径**" in blob
    assert "中文：" not in blob
    assert "中文说明" not in blob
    for banned in ("🟢", "🔴", "🟡", "⚠️"):
        assert banned not in blob


def test_human_action_yes_is_red():
    card = render_feishu_card(
        _sample_report(
            verdict="BLOCKED",
            position_match=False,
            recovery={"verdict": "BLOCKED", "opens_blocked": True, "recovery_state": "mismatch"},
            health_score={
                "score": 30,
                "status": "BLOCKED",
                "human_action": "ACTION REQUIRED",
                "human_action_required": True,
                "next_milestone": "Day3 Restart Drill (2026-07-25)",
            },
        )
    )
    assert card["header"]["template"] == "red"
    blob = str(card)
    assert "<font color='red'>YES</font>" in blob
    assert "<font color='red'>ERROR</font>" in blob
    assert "说明：系统异常或安全阻断" in blob
    assert "ACTION REQUIRED" not in blob


def test_notify_body_mirrors_card_sections():
    body = render_notify_body(_sample_report())
    assert "Native Testnet Soak Daily Report" in body
    assert "Soak Day 1 / 14" in body
    assert "Code Freeze" not in body
    assert "Status：GREEN" in body
    assert "Human Action：NO" in body
    assert "说明：当前 Native OMS" in body
    assert "Capital Status：INFO" in body
    assert "Emergency Status：CLEAR" in body
    assert "daily-report-2026-07-23.json" in body


def test_feishu_display_color_mapping():
    assert _card_color("GREEN") == "green"
    assert _card_color("PASS") == "green"
    assert _card_color("WARNING") == "orange"
    assert _card_color("ERROR") == "red"
    assert _card_color("INFO") == "blue"
    assert _card_color("YES") == "red"
    assert _card_color("NO") == "green"
    assert _card_color("CLEAR") == "green"
    assert _card_color("ACTIVE") == "red"

    assert _map_health_status_display(100) == "GREEN"
    assert _map_health_status_display(80) == "WARNING"
    assert _map_health_status_display(30) == "ERROR"
    assert _map_human_action_display("NO") == "NO"
    assert _map_human_action_display("ACTION REQUIRED") == "YES"
    assert _map_human_action_display("CHECK") == "YES"

    warn = render_feishu_card(
        _sample_report(
            health_score={
                "score": 80,
                "status": "WARNING",
                "human_action": "CHECK",
                "human_action_required": False,
                "next_milestone": "Day3 Restart Drill (2026-07-25)",
            }
        )
    )
    assert warn["header"]["template"] == "orange"
    assert "<font color='orange'>WARNING</font>" in str(warn)
    assert "<font color='red'>YES</font>" in str(warn)

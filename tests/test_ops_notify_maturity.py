"""Feishu Daily Report Interactive Card (display layer only)."""

from __future__ import annotations

from tools.ops.report_render import render_feishu_card, render_notify_body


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
            "status": "GREEN",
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
    assert "Soak Day 1 / 14" in card["header"]["subtitle"]["content"]
    assert "Code Freeze：2026-07-22 ~ 2026-08-05" in card["header"]["subtitle"]["content"]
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
    assert "<font color='green'>PASS（系统运行正常）</font>" in blob or "PASS（系统运行正常）" in blob
    assert "NO（无需人工介入）" in blob
    assert "<font color='green'>NO（无需人工介入）</font>" in blob
    assert "opens_blocked" in blob
    assert "synced" in blob
    assert "一致" in blob
    assert "613.4196 USDT" in blob
    assert "200.0 USDT" in blob or "200 USDT" in blob
    assert "Day3 Restart Drill" in blob
    assert "2026-07-25" in blob
    assert "无需人工处理" in blob
    assert "capital_thin_limits 不参与阻断" in blob
    assert "Promotion" in blob
    assert "daily-report-2026-07-23.json" in blob
    assert "🟢" not in blob


def test_human_action_yes_is_red():
    card = render_feishu_card(
        _sample_report(
            verdict="BLOCKED",
            position_match=False,
            recovery={"verdict": "BLOCKED", "opens_blocked": True, "recovery_state": "blocked"},
            health_score={
                "score": 30,
                "status": "RED",
                "human_action": "ACTION REQUIRED",
                "human_action_required": True,
                "next_milestone": "Day3 Restart Drill (2026-07-25)",
            },
        )
    )
    assert card["header"]["template"] == "red"
    assert "YES（需人工介入）" in str(card)
    assert "<font color='red'>YES（需人工介入）</font>" in str(card)


def test_notify_body_contains_core_chinese():
    body = render_notify_body(_sample_report())
    assert "Native Testnet Soak Daily Report" in body
    assert "Code Freeze" in body
    assert "NO（无需人工介入）" in body
    assert "daily-report-2026-07-23.json" in body

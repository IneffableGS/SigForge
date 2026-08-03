"""Render daily / drill / day14 reports + Feishu interactive card."""

from __future__ import annotations

from typing import Any


def decide_verdict(
    *,
    recovery_verdict: str,
    opens_blocked: bool,
    matched: bool,
    health_ok: bool,
    capital_status: str,
    incidents_new: int,
) -> str:
    rv = recovery_verdict.upper()
    if rv in {"BLOCKED", "ERROR"} or opens_blocked or not matched:
        return "BLOCKED" if rv == "BLOCKED" or not matched else "INCIDENT"
    # capital_status INFO = soak/testnet vs live thin-limit (not a soak fail)
    if capital_status == "WARNING" or not health_ok or incidents_new:
        return "WARNING" if capital_status == "WARNING" or not health_ok else "INCIDENT"
    if rv == "PASS" and not opens_blocked and matched:
        return "PASS"
    return "WARNING"


def render_daily_markdown(report: dict[str, Any]) -> str:
    m = report.get("metrics") or {}
    h = report.get("health") or {}
    r = report.get("recovery") or {}
    hs = report.get("health_score") or {}
    day_progress = hs.get("day_progress") or f"Day {report.get('soak_day')}/14"
    lines = [
        f"# Native Soak Daily Report — Day {report.get('soak_day')}/14",
        "",
        f"- **Date:** {report.get('date')}",
        f"- **Overall Verdict:** **{report.get('verdict')}**",
        f"- **Continuous Running Days:** {m.get('continuous_running_days')}",
        f"- **Health Score:** {hs.get('score')}/100 ({hs.get('status')})",
        f"- **Human Action:** {hs.get('human_action') or ('ACTION REQUIRED' if hs.get('human_action_required') else 'NO')}",
        f"- **Next Milestone:** {hs.get('next_milestone') or report.get('next_milestone')}",
        f"- **Day Progress:** {day_progress}",
        "",
        "## Recovery",
        f"- verdict: `{r.get('verdict')}`",
        f"- opens_blocked: `{r.get('opens_blocked')}`",
        f"- recovery_state: `{r.get('recovery_state')}`",
        f"- report: `{r.get('report_path')}`",
        f"- position match: `{report.get('position_match')}`",
        "",
        "## Metrics",
        f"- oms_orders: {m.get('oms_orders')} (today {m.get('today_oms_orders')})",
        f"- fills: {m.get('fills')} (today {m.get('today_fills')})",
        f"- live_alpha: {m.get('live_alpha')} (today {m.get('today_live_alpha')})",
        f"- recovery_pass_rate: {m.get('recovery_pass_rate')}",
        f"- restart_count: {m.get('restart_count')}",
        f"- incident_count: {m.get('incident_count')}",
        f"- mismatch_reports: {m.get('mismatch_reports')}",
        "",
        "## Health Score Components",
    ]
    for k, val in (hs.get("components") or {}).items():
        lines.append(f"- {k}: {val}")
    if not hs.get("components"):
        lines.append("- (not computed)")
    lines.extend(
        [
            "",
            "## Runtime / Capital / Emergency",
            f"- database_ok: {h.get('database_ok')}",
            f"- emergency: {h.get('emergency_status')}",
            f"- capital: {h.get('capital_status')} (exposure={h.get('exposure_usdt')} / live_thin_max={h.get('capital_max_usdt')})",
            f"- capital_note: {h.get('capital_note') or '(none)'}",
            "",
            "## Incidents (this run)",
        ]
    )
    for inc in report.get("incidents") or []:
        lines.append(f"- {inc.get('id')}: {inc.get('symptom')}")
    if not report.get("incidents"):
        lines.append("- none")
    lines.extend(
        [
            "",
            "## Suggested Action",
            report.get("suggested_action") or "Continue observation; no code changes.",
            "",
        ]
    )
    return "\n".join(lines)


_VERDICT_ZH = {
    "PASS": "通过",
    "WARNING": "警告",
    "INCIDENT": "事件",
    "BLOCKED": "阻塞",
    "FAIL": "失败",
}


def verdict_zh(verdict: str) -> str:
    return _VERDICT_ZH.get(str(verdict).upper(), str(verdict))


def _human_action_label(report: dict[str, Any], hs: dict[str, Any]) -> str:
    action = hs.get("human_action")
    if action in {"NO", "CHECK", "ACTION REQUIRED"}:
        return str(action)
    if hs.get("human_action_required") or report.get("verdict") in {"BLOCKED", "INCIDENT"}:
        return "ACTION REQUIRED"
    if hs.get("status") == "YELLOW":
        return "CHECK"
    return "NO"


def _notify_view(report: dict[str, Any]) -> dict[str, Any]:
    """Fields for Feishu daily report card (display layer only)."""
    m = report.get("metrics") or {}
    r = report.get("recovery") or {}
    h = report.get("health") or {}
    hs = report.get("health_score") or {}
    v_raw = str(report.get("verdict") or "PASS").upper()
    match_ok = bool(report.get("position_match"))
    day = report.get("soak_day")
    score = hs.get("score")
    status = str(hs.get("status") or ("GREEN" if v_raw == "PASS" else "YELLOW")).upper()
    action = _human_action_label(report, hs)

    recovery_verdict = str(r.get("verdict") or "UNKNOWN").upper()
    opens_blocked = bool(r.get("opens_blocked"))
    recovery_ok = recovery_verdict == "PASS" and not opens_blocked
    recovery_state = str(r.get("recovery_state") or "—")

    next_m = hs.get("next_milestone")
    # Prefer report-provided milestone; only compute live when the report does
    # not carry one (daily_check stamps health_score.next_milestone itself).
    report_provided = bool(next_m) and "\n" not in str(next_m)
    if not next_m or "\n" in str(next_m):
        try:
            from tools.ops.health_score import next_milestone as _nm

            next_m = _nm()
        except Exception:  # noqa: BLE001
            next_m = "—"
    next_m = str(next_m).replace("\n", " ").strip()

    # Next Milestone title + date (display only)
    next_title = next_m
    next_date = "—"
    if "(" in next_m and next_m.endswith(")"):
        next_title = next_m[: next_m.rfind("(")].strip()
        next_date = next_m[next_m.rfind("(") + 1 : -1].strip()
    if not report_provided:
        try:
            from tools.ops.health_score import DRILL_CLOCK, next_milestones

            items = next_milestones()
            if items:
                next_title = str(items[0].get("title") or next_title).replace("（今天）", "")
                next_date = str(items[0].get("when") or next_date)
        except Exception:  # noqa: BLE001
            if next_date and " " not in next_date and next_date != "—":
                next_date = f"{next_date} 09:45"

    exposure = h.get("exposure_usdt")
    cap_max = h.get("capital_max_usdt")
    try:
        exp_n = float(exposure) if exposure is not None else None
    except (TypeError, ValueError):
        exp_n = None
    try:
        cap_n = float(cap_max) if cap_max is not None else None
    except (TypeError, ValueError):
        cap_n = None

    incidents = m.get("incident_count")
    if incidents is None:
        incidents = len(report.get("incidents") or [])

    if v_raw == "PASS":
        verdict = "PASS"
    elif v_raw == "WARNING":
        verdict = "WARNING"
    else:
        verdict = "ERROR"

    recovery = "PASS" if recovery_ok else "ERROR"
    emerg_raw = str(h.get("emergency_status") or "UNKNOWN").upper()
    if emerg_raw in {"CLEAR", "UNKNOWN"}:
        emergency = "CLEAR"
    elif emerg_raw == "WARNING":
        emergency = "WARNING"
    else:
        emergency = "ERROR"

    db_ok = bool(h.get("database_ok"))
    # Soak Feishu display: capital always INFO（非阻断）
    capital = "INFO"

    # Human Action display: YES/NO for color rules
    if action == "NO":
        human_display = "NO（无需人工介入）"
        human_color = "NO"
    elif action == "CHECK":
        human_display = "CHECK（建议查看）"
        human_color = "WARNING"
    else:
        human_display = "YES（需人工介入）"
        human_color = "YES"

    if verdict == "PASS":
        verdict_display = "PASS（系统运行正常）"
    elif verdict == "WARNING":
        verdict_display = "WARNING（需关注）"
    else:
        verdict_display = "ERROR（需处理）"

    # Daily report absolute path (display section 8 only)
    from tools.ops.paths import DAILY_DIR

    date_s = report.get("date")
    report_path = report.get("daily_report_path") or report.get("report_path")
    if not report_path or str(report_path).startswith("("):
        if date_s:
            report_path = str(DAILY_DIR / f"daily-report-{date_s}.json")
        else:
            report_path = str(DAILY_DIR / "daily-report.json")
    else:
        report_path = str(report_path)

    return {
        "day": day,
        "score_s": f"{score} / 100" if score is not None else "—",
        "status": status,
        "human_action": action,
        "human_display": human_display,
        "human_color": human_color,
        "verdict": verdict,
        "verdict_display": verdict_display,
        "recovery": recovery,
        "opens_blocked": opens_blocked,
        "recovery_state": recovery_state,
        "position_match_zh": "一致" if match_ok else "不一致",
        "position_ok": match_ok,
        "orders": m.get("oms_orders", 0),
        "fills": m.get("fills", 0),
        "live_alpha": m.get("live_alpha", 0),
        "restarts": m.get("restart_count", 0),
        "incidents": incidents,
        "database": "True" if db_ok else "False",
        "database_ok": db_ok,
        "emergency": emergency,
        "capital": capital,
        "capital_display": "INFO（非阻断）" if capital == "INFO" else capital,
        "exposure_usdt": exp_n,
        "exposure_display": f"{exp_n} USDT" if exp_n is not None else "—",
        "live_thin_max": cap_n,
        "live_thin_max_display": f"{cap_n} USDT" if cap_n is not None else "—",
        "next_title": next_title,
        "next_date": next_date,
        "report_path": report_path,
        "healthy": status == "GREEN" and verdict == "PASS" and recovery == "PASS" and match_ok,
    }


def _status_template(status: str) -> str:
    s = status.upper()
    if s == "GREEN":
        return "green"
    if s == "YELLOW":
        return "orange"
    if s == "RED":
        return "red"
    return "blue"


def _font_color(token: str) -> str | None:
    t = str(token).upper()
    if t in {"GREEN", "PASS", "CLEAR", "NO"}:
        return "green"
    if t in {"YELLOW", "WARNING", "CHECK"}:
        return "orange"
    if t in {"RED", "ERROR", "YES"}:
        return "red"
    if t == "INFO":
        return "blue"
    return None


def _lark_value(text: str, *, color_token: str | None = None) -> str:
    token = color_token if color_token is not None else text
    # Prefer token from leading status word when value has Chinese suffix
    if color_token is None:
        head = str(text).split("（", 1)[0].strip().upper()
        if _font_color(head):
            token = head
    color = _font_color(str(token))
    if color:
        return f"<font color='{color}'>{text}</font>"
    return text


def _kv_field(
    key: str,
    value: str,
    *,
    color_token: str | None = None,
    short: bool = True,
) -> dict[str, Any]:
    return {
        "is_short": short,
        "text": {
            "tag": "lark_md",
            "content": f"**{key}**\n{_lark_value(value, color_token=color_token)}",
        },
    }


def _fields_row(*pairs: tuple[Any, ...]) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    for item in pairs:
        if len(item) >= 3:
            key, value, color_token = item[0], item[1], item[2]
            short = item[3] if len(item) > 3 else True
            fields.append(
                _kv_field(str(key), str(value), color_token=color_token, short=short)
            )
        else:
            fields.append(_kv_field(str(item[0]), str(item[1])))
    return {"tag": "div", "fields": fields}


def _section(title: str) -> dict[str, Any]:
    return {
        "tag": "div",
        "text": {"tag": "lark_md", "content": f"**{title}**"},
    }


def _note(text: str) -> dict[str, Any]:
    return {
        "tag": "div",
        "text": {"tag": "lark_md", "content": text},
    }


def render_feishu_card(report: dict[str, Any]) -> dict[str, Any]:
    """Native Soak Daily Report — Feishu Interactive Card (display only)."""
    view = _notify_view(report)

    if view["healthy"]:
        note1 = (
            "当前 Native OMS、Recovery、RiskGuard 与 Binance Testnet 运行正常，"
            "无需人工处理。"
        )
    elif view["human_color"] == "YES":
        note1 = "当前需要人工介入，请按 Recommendation 处理；保持 Code Freeze。"
    else:
        note1 = "系统可运行但存在关注项，请核对 Dashboard；保持 Code Freeze。"

    if view["recovery"] == "PASS":
        note2 = "Recovery 已通过，当前允许正常交易，仓位同步状态正常。"
    else:
        note2 = "Recovery 未通过或仍拦截开仓，请优先处理仓位同步。"

    if view["position_ok"]:
        note3 = "OMS 仓位与交易所仓位一致，成交链路正常。"
    else:
        note3 = "OMS 与交易所仓位不一致，请检查 Position Mismatch。"

    if view["emergency"] == "CLEAR":
        note4 = "系统运行正常，未触发 Emergency Gate。"
    else:
        note4 = "Emergency 状态异常，请执行 Emergency Review。"

    note5 = (
        "当前敞口高于 LIVE Thin Limit。\n"
        "由于当前运行模式为 Binance Testnet Soak，capital_thin_limits 不参与阻断，"
        "仅作为观察指标，不需要人工减仓或修改配置。"
    )
    note6 = (
        "Day3 将验证：\n"
        "restart -> native-recovery -> trade -> fill -> live_alpha\n"
        "验证系统在重启后的恢复能力。"
    )
    note7 = (
        "继续进行 Native Testnet Soak 观察。\n"
        "当前阶段禁止：Promotion / 新功能 / 架构调整 / Recovery / OMS / "
        "RiskGuard / 策略优化。\n"
        "仅允许：Critical Bug Fix / 运维脚本更新 / 文档更新。"
    )

    elements: list[dict[str, Any]] = [
        _section("一、总体状态"),
        _fields_row(
            ("Status", view["status"], view["status"]),
            ("Health Score", view["score_s"], None),
        ),
        _fields_row(
            ("Human Action", view["human_display"], view["human_color"]),
            ("Overall Verdict", view["verdict_display"], view["verdict"]),
        ),
        _note(note1),
        {"tag": "hr"},
        _section("二、Recovery 状态"),
        _fields_row(
            ("Recovery Status", view["recovery"], view["recovery"]),
            ("opens_blocked", str(view["opens_blocked"]), None),
        ),
        _fields_row(
            ("recovery_state", view["recovery_state"], None),
        ),
        _note(note2),
        {"tag": "hr"},
        _section("三、仓位与成交统计"),
        _fields_row(
            ("Position Match", view["position_match_zh"], None),
            ("Orders", view["orders"], None),
        ),
        _fields_row(
            ("Fills", view["fills"], None),
            ("live_alpha", view["live_alpha"], None),
        ),
        _note(note3),
        {"tag": "hr"},
        _section("四、运行统计"),
        _fields_row(
            ("Restart Count", view["restarts"], None),
            ("Incident Count", view["incidents"], None),
        ),
        _fields_row(
            ("Database", view["database"], None),
            ("Emergency Status", view["emergency"], view["emergency"]),
        ),
        _fields_row(
            ("Capital Status", view["capital_display"], view["capital"]),
        ),
        _note(note4),
        {"tag": "hr"},
        _section("五、资金状态"),
        _fields_row(
            ("Current Exposure", view["exposure_display"], None),
            ("Live Thin Max", view["live_thin_max_display"], None),
        ),
        _note(note5),
        {"tag": "hr"},
        _section("六、下一阶段计划"),
        _fields_row(
            ("Next Milestone", view["next_title"], None),
            ("Date", view["next_date"], None),
        ),
        _note(note6),
        {"tag": "hr"},
        _section("七、建议动作"),
        _fields_row(
            ("Recommendation", "继续进行 Native Testnet Soak 观察。", None, False),
        ),
        _note(note7),
        {"tag": "hr"},
        _section("八、报告路径"),
        _fields_row(
            ("Daily Report", view["report_path"], None, False),
        ),
    ]

    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": _status_template(str(view["status"])),
            "title": {
                "tag": "plain_text",
                "content": "Native Testnet Soak Daily Report",
            },
            "subtitle": {
                "tag": "plain_text",
                "content": (
                    f"Soak Day {view['day']} / 14\n"
                    "Code Freeze：2026-07-22 ~ 2026-08-05"
                ),
            },
        },
        "elements": elements,
    }


def render_notify_body(report: dict[str, Any]) -> str:
    """Plain-text / SMTP fallback aligned with daily card sections."""
    view = _notify_view(report)
    lines = [
        "Native Testnet Soak Daily Report",
        f"Soak Day {view['day']} / 14",
        "Code Freeze：2026-07-22 ~ 2026-08-05",
        f"Status {view['status']} · Health Score {view['score_s']}",
        f"Human Action {view['human_display']}",
        f"Overall Verdict {view['verdict_display']}",
        f"Recovery {view['recovery']} · opens_blocked={view['opens_blocked']} · {view['recovery_state']}",
        f"Position Match {view['position_match_zh']} · Orders {view['orders']} · Fills {view['fills']} · live_alpha {view['live_alpha']}",
        f"Restart {view['restarts']} · Incident {view['incidents']} · Database {view['database']} · Emergency {view['emergency']}",
        f"Capital {view['capital_display']} · Exposure {view['exposure_display']} / ThinMax {view['live_thin_max_display']}",
        f"Next {view['next_title']} · {view['next_date']}",
        "Recommendation：继续进行 Native Testnet Soak 观察。保持 Code Freeze。",
        f"Daily Report {view['report_path']}",
    ]
    return "\n".join(lines) + "\n"


def render_day14_markdown(report: dict[str, Any]) -> str:
    m = report.get("metrics") or {}
    agg = report.get("aggregate") or {}
    lines = [
        "# Native Testnet Soak Report (Day14)",
        "",
        "## Aggregate (Operational Review)",
        f"- Uptime Days: {agg.get('uptime_days', m.get('continuous_running_days'))}",
        f"- Recovery PASS Rate: {agg.get('recovery_pass_rate', m.get('recovery_pass_rate'))}",
        f"- Position Match Rate: {agg.get('position_match_rate')}",
        f"- Fill Success Rate: {agg.get('fill_success_rate', m.get('fill_success_rate'))}",
        f"- Incident Count: {agg.get('incident_count', m.get('incident_count'))}",
        "",
        "## Snapshot Metrics",
        f"- Trade/Fill counts: orders={m.get('oms_orders')} fills={m.get('fills')}",
        f"- live_alpha: {m.get('live_alpha')}",
        f"- Restart Count: {m.get('restart_count')}",
        f"- Mismatch Count: {m.get('mismatch_reports')}",
        "",
        "## Restart Drill Results",
    ]
    for d in agg.get("restart_drill_results") or report.get("drills") or []:
        lines.append(
            f"- {d.get('name')}: {d.get('verdict')} (day={d.get('soak_day')}) ({d.get('path')})"
        )
    if not (agg.get("restart_drill_results") or report.get("drills")):
        lines.append("- (none yet)")
    lines.extend(
        [
            "",
            f"## Operational Verdict: **{report.get('operational_verdict')}**",
            "",
            report.get("verdict_rationale") or "",
            "",
            "Day14 前禁止：自动策略交易 / Alpha 优化 / 新功能 / 架构调整 / Promotion / Live。",
            "目标：证明 Native Trading Infrastructure 可稳定运行 14 天。",
            "",
        ]
    )
    return "\n".join(lines)

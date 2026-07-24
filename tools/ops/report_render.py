"""Render daily / drill / day14 reports + Feishu interactive card.

Ops display layer only — uses unified OperationalStatus (no trading logic).
"""

from __future__ import annotations

from typing import Any

from sigforge.ops.status import (
    OperationalStatus,
    map_capital_status,
    map_emergency_status,
    map_position_status,
    map_recovery_status,
    map_runtime_status,
    normalize_status,
)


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
    overall = normalize_status(hs.get("status") or report.get("verdict") or "PASS").value
    lines = [
        f"# Native Soak Daily Report — Day {report.get('soak_day')}/14",
        "",
        f"- **Date:** {report.get('date')}",
        f"- **Overall Status:** **{overall}**",
        f"- **Continuous Running Days:** {m.get('continuous_running_days')}",
        f"- **Health Score:** {hs.get('score')}/100 ({overall})",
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


def verdict_zh(verdict: str) -> str:
    return {
        "PASS": "通过",
        "INFO": "观察",
        "WARNING": "警告",
        "BLOCKED": "阻断",
        "ERROR": "异常",
        "INCIDENT": "事件",
        "FAIL": "失败",
    }.get(str(verdict).upper(), str(verdict))


def _human_action_label(report: dict[str, Any], hs: dict[str, Any]) -> str:
    action = hs.get("human_action")
    if action in {"NO", "CHECK", "ACTION REQUIRED"}:
        return str(action)
    if hs.get("human_action_required") or report.get("verdict") in {"BLOCKED", "INCIDENT"}:
        return "ACTION REQUIRED"
    st = normalize_status(hs.get("status") or "PASS")
    if st == OperationalStatus.WARNING:
        return "CHECK"
    return "NO"


def _oms_venue_sizes(report: dict[str, Any]) -> tuple[str, str]:
    symbols = (report.get("recovery") or {}).get("symbols") or []
    for s in symbols:
        if str(s.get("symbol", "")).upper().startswith("BTC"):
            return str(s.get("oms_size", "—")), str(s.get("venue_size", "—"))
    if symbols:
        s0 = symbols[0]
        return str(s0.get("oms_size", "—")), str(s0.get("venue_size", "—"))
    return "—", "—"


def _notify_view(report: dict[str, Any]) -> dict[str, Any]:
    """Unified status view for Feishu / dashboard (display only)."""
    m = report.get("metrics") or {}
    r = report.get("recovery") or {}
    h = report.get("health") or {}
    hs = report.get("health_score") or {}

    match_ok = bool(report.get("position_match"))
    day = report.get("soak_day")
    score = hs.get("score")
    action = _human_action_label(report, hs)

    recovery_verdict = str(r.get("verdict") or "UNKNOWN").upper()
    opens_blocked = bool(r.get("opens_blocked"))
    recovery_state = str(r.get("recovery_state") or "—")
    mismatch = (not match_ok) or recovery_verdict == "BLOCKED"
    failed = recovery_verdict in {"ERROR", "FAIL", "FAILED"}
    synced = recovery_verdict == "PASS" and not opens_blocked and match_ok
    recovery_st = map_recovery_status(synced=synced, mismatch=mismatch, failed=failed)
    position_st = map_position_status(matched=match_ok)

    capital_raw = str(h.get("capital_status") or "PASS").upper()
    if capital_raw == "INFO":
        capital_st = map_capital_status(kind="testnet_over_live_ref")
    elif capital_raw in {"PASS", "OK"}:
        capital_st = map_capital_status(kind="within")
    elif capital_raw == "WARNING":
        capital_st = map_capital_status(kind="soft_limit")
    elif capital_raw == "BLOCKED":
        capital_st = map_capital_status(kind="hard_limit")
    else:
        capital_st = map_capital_status(kind="unknown")

    emergency_st = map_emergency_status(h.get("emergency_status"))
    db_ok = bool(h.get("database_ok"))
    runtime_st = map_runtime_status(ok=db_ok, soft=False)
    db_st = map_runtime_status(ok=db_ok)

    # normalize_status maps legacy GREEN/YELLOW/RED → PASS/WARNING/ERROR
    overall = normalize_status(hs.get("status") or report.get("verdict") or "PASS")

    next_m = hs.get("next_milestone")
    if not next_m or "\n" in str(next_m):
        try:
            from tools.ops.health_score import next_milestone as _nm

            next_m = _nm()
        except Exception:  # noqa: BLE001
            next_m = "—"
    next_m = str(next_m).replace("\n", " ").strip()
    next_title = next_m
    next_date = "—"
    try:
        from tools.ops.health_score import next_milestones

        items = next_milestones()
        if items:
            next_title = str(items[0].get("title") or next_title).replace("（今天）", "")
            next_date = str(items[0].get("when") or next_date)
    except Exception:  # noqa: BLE001
        if "(" in next_m and next_m.endswith(")"):
            next_title = next_m[: next_m.rfind("(")].strip()
            next_date = next_m[next_m.rfind("(") + 1 : -1].strip()

    exposure = h.get("exposure_usdt")
    cap_max = h.get("capital_max_usdt")
    try:
        exp_n = round(float(exposure), 2) if exposure is not None else None
    except (TypeError, ValueError):
        exp_n = None
    try:
        cap_n = round(float(cap_max), 2) if cap_max is not None else None
    except (TypeError, ValueError):
        cap_n = None

    if action == "NO":
        next_action_st = OperationalStatus.INFO
        next_action_note = "继续观察，无需人工操作。"
    elif action == "CHECK":
        next_action_st = OperationalStatus.WARNING
        next_action_note = "建议查看 Dashboard 核对状态。"
    else:
        next_action_st = OperationalStatus.BLOCKED
        next_action_note = "需要人工处理后恢复。"

    oms_size, venue_size = _oms_venue_sizes(report)

    return {
        "day": day,
        "score_s": f"{score} / 100" if score is not None else "—",
        "overall": overall,
        "recovery": recovery_st,
        "recovery_state": recovery_state if recovery_state != "—" else (
            "synced" if synced else ("mismatch" if mismatch else "failed")
        ),
        "position": position_st,
        "oms_size": oms_size,
        "venue_size": venue_size,
        "capital": capital_st,
        "exposure_display": f"{exp_n} USDT" if exp_n is not None else "—",
        "reference_display": f"{cap_n} USDT" if cap_n is not None else "—",
        "runtime": runtime_st,
        "database": db_st,
        "emergency": emergency_st,
        "next_action": next_action_st,
        "next_action_note": next_action_note,
        "next_title": next_title,
        "next_date": next_date,
        "orders": m.get("oms_orders", 0),
        "fills": m.get("fills", 0),
        "live_alpha": m.get("live_alpha", 0),
        "human_action": action,
    }


# ---------------------------------------------------------------------------
# Feishu Message Card presentation mapping (display only — no backend writes)
# ---------------------------------------------------------------------------

# Feishu lark_md font colors for card display tokens
_CARD_COLOR: dict[str, str] = {
    "GREEN": "green",
    "PASS": "green",
    "WARNING": "orange",
    "ERROR": "red",
    "INFO": "blue",  # 浅蓝色（Feishu lark_md）
    "YES": "red",
    "NO": "green",
    "CLEAR": "green",
    "ACTIVE": "red",
}

_HEADER_TEMPLATE: dict[str, str] = {
    "GREEN": "green",
    "PASS": "green",
    "WARNING": "orange",
    "ERROR": "red",
    "INFO": "blue",
}


def _card_color(token: str) -> str:
    return _CARD_COLOR.get(str(token).upper(), "grey")


def _card_colored(token: str) -> str:
    """Colored status token for Feishu lark_md (values not bold; labels/titles are)."""
    t = str(token)
    return f"<font color='{_card_color(t)}'>{t}</font>"


def _card_value(value: str) -> str:
    return str(value)


def _map_health_status_display(score: Any, backend_status: Any = None) -> str:
    """Health Score band → GREEN / WARNING / ERROR (card only)."""
    try:
        s = int(score)
    except (TypeError, ValueError):
        raw = str(backend_status or "").upper()
        if raw in {"GREEN", "PASS", "OK"}:
            return "GREEN"
        if raw == "WARNING":
            return "WARNING"
        if raw in {"ERROR", "BLOCKED", "RED", "FAIL", "FAILED"}:
            return "ERROR"
        return "ERROR"
    if s >= 90:
        return "GREEN"
    if s >= 70:
        return "WARNING"
    return "ERROR"


def _map_human_action_display(raw: Any, *, required: bool = False) -> str:
    """Backend human_action → YES / NO only."""
    token = str(raw or "").strip().upper()
    if required or token in {"YES", "ACTION REQUIRED", "CHECK", "REQUIRED"}:
        return "YES"
    if token == "NO":
        return "NO"
    return "YES" if token else "NO"


def _map_verdict_display(raw: Any) -> str:
    """Overall / Recovery verdict → PASS / WARNING / ERROR."""
    token = str(raw or "").strip().upper()
    if token in {"PASS", "OK", "SUCCESS", "GREEN"}:
        return "PASS"
    if token in {"WARNING", "YELLOW", "CHECK"}:
        return "WARNING"
    return "ERROR"  # BLOCKED / ERROR / INCIDENT / FAIL / …


def _map_capital_display(raw: Any) -> str:
    """Capital → INFO / WARNING / ERROR only (card display)."""
    token = str(raw or "").strip().upper()
    if token == "INFO":
        return "INFO"
    if token == "WARNING":
        return "WARNING"
    if token in {"ERROR", "BLOCKED", "RED"}:
        return "ERROR"
    # PASS / OK / within-limit → INFO observation channel on soak card
    return "INFO"


def _map_emergency_display(raw: Any) -> str:
    token = str(raw or "").strip().upper()
    if token in {"CLEAR", "PASS", "OK", "GREEN"}:
        return "CLEAR"
    if token in {"WARNING", "YELLOW"}:
        return "WARNING"
    if token in {"ACTIVE", "TRIGGERED", "BLOCKED", "ON", "ERROR", "RED"}:
        return "ACTIVE"
    return "WARNING"


def _fmt_exposure(value: Any) -> str:
    if value is None:
        return "—"
    # Preserve raw precision from probe (e.g. 613.4196)
    try:
        f = float(value)
        s = format(f, ".10f").rstrip("0").rstrip(".")
        return f"{s} USDT"
    except (TypeError, ValueError):
        return f"{value} USDT"


def _fmt_thin_max(value: Any) -> str:
    if value is None:
        return "—"
    try:
        f = float(value)
        if f == int(f):
            return f"{int(f)} USDT"
        return f"{f} USDT"
    except (TypeError, ValueError):
        return f"{value} USDT"


def _daily_report_path(report: dict[str, Any]) -> str:
    date_s = str(report.get("date") or "").strip()
    if not date_s:
        from datetime import date as _date

        date_s = _date.today().isoformat()
    try:
        from tools.ops.paths import DAILY_DIR

        return str(DAILY_DIR / f"daily-report-{date_s}.json")
    except Exception:  # noqa: BLE001
        return f"data/soak_testnet/ops/daily/daily-report-{date_s}.json"


def _feishu_card_model(report: dict[str, Any]) -> dict[str, Any]:
    """Build Feishu-only display model from backend report (no side effects)."""
    m = report.get("metrics") or {}
    r = report.get("recovery") or {}
    h = report.get("health") or {}
    hs = report.get("health_score") or {}

    score = hs.get("score")
    status = _map_health_status_display(score, hs.get("status"))
    human = _map_human_action_display(
        hs.get("human_action"),
        required=bool(hs.get("human_action_required")),
    )

    overall_verdict = _map_verdict_display(report.get("verdict") or hs.get("status"))
    recovery_status = _map_verdict_display(r.get("verdict"))
    if bool(r.get("opens_blocked")) and recovery_status == "PASS":
        recovery_status = "ERROR"

    match_ok = bool(report.get("position_match"))
    capital = _map_capital_display(h.get("capital_status"))
    emergency = _map_emergency_display(h.get("emergency_status"))

    next_m = hs.get("next_milestone")
    next_title = "—"
    next_date = "—"
    try:
        from tools.ops.health_score import next_milestones

        items = next_milestones()
        if items:
            next_title = str(items[0].get("title") or "").replace("（今天）", "")
            next_date = str(items[0].get("when") or "—")
    except Exception:  # noqa: BLE001
        pass
    if next_title == "—" and next_m:
        nm = str(next_m).replace("\n", " ").strip()
        if "(" in nm and nm.endswith(")"):
            next_title = nm[: nm.rfind("(")].strip()
            next_date = nm[nm.rfind("(") + 1 : -1].strip()
        else:
            next_title = nm

    recovery_state = str(r.get("recovery_state") or ("synced" if match_ok else "mismatch"))
    opens_blocked = bool(r.get("opens_blocked"))

    return {
        "day": report.get("soak_day"),
        "status": status,
        "score_s": f"{score} / 100" if score is not None else "—",
        "human": human,
        "overall_verdict": overall_verdict,
        "recovery_status": recovery_status,
        "opens_blocked": opens_blocked,
        "recovery_state": recovery_state,
        "position_match_zh": "一致" if match_ok else "不一致",
        "orders": m.get("oms_orders", 0),
        "fills": m.get("fills", 0),
        "live_alpha": m.get("live_alpha", 0),
        "restart_count": m.get("restart_count", 0),
        "incident_count": m.get("incident_count", 0),
        "database": bool(h.get("database_ok")),
        "emergency": emergency,
        "capital": capital,
        "exposure": _fmt_exposure(h.get("exposure_usdt")),
        "thin_max": _fmt_thin_max(h.get("capital_max_usdt")),
        "next_title": next_title,
        "next_date": next_date,
        "report_path": _daily_report_path(report),
        "header_template": _HEADER_TEMPLATE.get(status, "green"),
    }


def _kv(key: str, value: str, *, short: bool = True) -> dict[str, Any]:
    # Core field labels bold; values stay plain (status tokens use color only)
    return {
        "is_short": short,
        "text": {"tag": "lark_md", "content": f"**{key}**\n{value}"},
    }


def _fields(*items: tuple[str, str] | tuple[str, str, bool]) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    for item in items:
        if len(item) == 3:
            fields.append(_kv(item[0], item[1], short=item[2]))
        else:
            fields.append(_kv(item[0], item[1]))
    return {"tag": "div", "fields": fields}


def _section(title: str) -> dict[str, Any]:
    # Section / 大标题加粗（主标题由 Feishu header 加粗）
    return {"tag": "div", "text": {"tag": "lark_md", "content": f"**{title}**"}}


def _note(text: str) -> dict[str, Any]:
    return {"tag": "div", "text": {"tag": "lark_md", "content": text}}


def render_feishu_card(report: dict[str, Any]) -> dict[str, Any]:
    """Native Soak Feishu Interactive Card — presentation mapping only."""
    d = _feishu_card_model(report)

    overall_zh = (
        "当前 Native OMS、Recovery、RiskGuard 与 Binance Testnet 运行正常，无需人工处理。"
        if d["status"] == "GREEN" and d["overall_verdict"] == "PASS" and d["human"] == "NO"
        else (
            "存在需要关注的观察项，请核对 Dashboard。"
            if d["status"] == "WARNING"
            else "系统异常或安全阻断，需要人工处理后恢复。"
        )
    )
    recovery_zh = (
        "Recovery 已通过，当前允许正常交易，仓位同步状态正常。"
        if d["recovery_status"] == "PASS"
        else "Recovery 未通过或仓位不同步，已阻止新增风险，需要处理。"
    )
    position_zh = (
        "OMS 仓位与交易所仓位一致，成交链路正常。"
        if d["position_match_zh"] == "一致"
        else "OMS 仓位与交易所仓位不一致，需要人工核对。"
    )
    runtime_zh = (
        "系统运行正常，未触发 Emergency Gate。"
        if d["emergency"] == "CLEAR" and d["database"]
        else "运行状态异常或 Emergency 已触发，需要人工排查。"
    )
    capital_zh = (
        "当前敞口高于 LIVE Thin Limit。"
        "由于当前运行模式为 Binance Testnet Soak，"
        "capital_thin_limits 不参与阻断，仅作为观察指标。"
        "不需要人工减仓或修改配置。"
        if d["capital"] == "INFO"
        else (
            "资金指标接近限制，需要关注。"
            if d["capital"] == "WARNING"
            else "资金超过硬限制，需要处理。"
        )
    )

    elements: list[dict[str, Any]] = [
        # 一、总体状态
        _section("一、总体状态"),
        _fields(
            ("Status", _card_colored(d["status"])),
            ("Health Score", _card_value(d["score_s"])),
        ),
        _fields(
            ("Human Action", _card_colored(d["human"])),
            ("Overall Verdict", _card_colored(d["overall_verdict"])),
        ),
        _note(f"说明：{overall_zh}"),
        {"tag": "hr"},
        # 二、Recovery
        _section("二、Recovery 状态"),
        _fields(
            ("Recovery Status", _card_colored(d["recovery_status"])),
            ("opens_blocked", _card_value(str(d["opens_blocked"]))),
        ),
        _fields(("recovery_state", _card_value(str(d["recovery_state"])), False)),
        _note(f"说明：{recovery_zh}"),
        {"tag": "hr"},
        # 三、仓位与成交
        _section("三、仓位与成交统计"),
        _fields(
            ("Position Match", _card_value(d["position_match_zh"])),
            ("Orders", _card_value(str(d["orders"]))),
        ),
        _fields(
            ("Fills", _card_value(str(d["fills"]))),
            ("live_alpha", _card_value(str(d["live_alpha"]))),
        ),
        _note(f"说明：{position_zh}"),
        {"tag": "hr"},
        # 四、运行统计
        _section("四、运行统计"),
        _fields(
            ("Restart Count", _card_value(str(d["restart_count"]))),
            ("Incident Count", _card_value(str(d["incident_count"]))),
        ),
        _fields(
            ("Database", _card_value(str(d["database"]))),
            ("Emergency Status", _card_colored(d["emergency"])),
        ),
        _fields(("Capital Status", _card_colored(d["capital"]), False)),
        _note(f"说明：{runtime_zh}"),
        {"tag": "hr"},
        # 五、资金
        _section("五、资金状态"),
        _fields(
            ("Current Exposure", _card_value(d["exposure"])),
            ("Live Thin Max", _card_value(d["thin_max"])),
        ),
        _note(f"说明：{capital_zh}"),
        {"tag": "hr"},
        # 六、下一阶段
        _section("六、下一阶段计划"),
        _fields(
            ("Next Milestone", _card_value(str(d["next_title"]))),
            ("Date", _card_value(str(d["next_date"]))),
        ),
        _note(
            "说明：Day3 将验证： restart → native-recovery → trade → fill → live_alpha\n"
            "验证系统在重启后的恢复能力。"
        ),
        {"tag": "hr"},
        # 七、建议
        _section("七、建议动作"),
        _fields(("Recommendation", "继续进行 Native Testnet Soak 观察。", False)),
        _note(
            "当前阶段禁止：\n"
            "- Promotion\n"
            "- 新功能开发\n"
            "- 架构调整\n"
            "- Recovery 修改\n"
            "- OMS 修改\n"
            "- RiskGuard 修改\n"
            "- 策略优化\n"
            "\n"
            "仅允许：\n"
            "- Critical Bug Fix\n"
            "- 运维脚本更新\n"
            "- 文档更新"
        ),
        {"tag": "hr"},
        # 八、路径
        _section("八、报告路径"),
        _fields(("Daily Report", d["report_path"], False)),
    ]

    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": d["header_template"],
            "title": {
                "tag": "plain_text",
                "content": "Native Testnet Soak Daily Report",
            },
            "subtitle": {
                "tag": "plain_text",
                "content": f"Soak Day {d['day']} / 14",
            },
        },
        "elements": elements,
    }


def render_notify_body(report: dict[str, Any]) -> str:
    """Plain-text / SMTP fallback mirroring Feishu card vocabulary."""
    d = _feishu_card_model(report)
    overall_zh = (
        "当前 Native OMS、Recovery、RiskGuard 与 Binance Testnet 运行正常，无需人工处理。"
        if d["status"] == "GREEN" and d["overall_verdict"] == "PASS" and d["human"] == "NO"
        else (
            "存在需要关注的观察项，请核对 Dashboard。"
            if d["status"] == "WARNING"
            else "系统异常或安全阻断，需要人工处理后恢复。"
        )
    )
    lines = [
        "Native Testnet Soak Daily Report",
        f"Soak Day {d['day']} / 14",
        "",
        "一、总体状态",
        f"Status：{d['status']}",
        f"Health Score：{d['score_s']}",
        f"Human Action：{d['human']}",
        f"Overall Verdict：{d['overall_verdict']}",
        f"说明：{overall_zh}",
        "",
        "二、Recovery 状态",
        f"Recovery Status：{d['recovery_status']}",
        f"opens_blocked：{d['opens_blocked']}",
        f"recovery_state：{d['recovery_state']}",
        "",
        "三、仓位与成交统计",
        f"Position Match：{d['position_match_zh']}",
        f"Orders：{d['orders']}  Fills：{d['fills']}  live_alpha：{d['live_alpha']}",
        "",
        "四、运行统计",
        f"Restart Count：{d['restart_count']}  Incident Count：{d['incident_count']}",
        f"Database：{d['database']}  Emergency Status：{d['emergency']}",
        f"Capital Status：{d['capital']}",
        "",
        "五、资金状态",
        f"Current Exposure：{d['exposure']}",
        f"Live Thin Max：{d['thin_max']}",
        "",
        "六、下一阶段计划",
        f"Next Milestone：{d['next_title']}",
        f"Date：{d['next_date']}",
        "",
        "七、建议动作",
        "Recommendation：继续进行 Native Testnet Soak 观察。",
        "",
        "八、报告路径",
        f"Daily Report：{d['report_path']}",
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

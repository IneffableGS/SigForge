"""SigForge daily report (每日日报; owner 2026-11-04: one e-mail a day at 09:00 Beijing time, five
sections, Simplified Chinese; HG-NOTIFY-DIGEST-1104).

Read-only: it summarizes files the system already writes and the paper-account state; it never
decides, trades or changes a threshold. A missing input is shown as "无数据" (and as an action
item where it matters), never filled in. Action items come from the data only:

- an external data source not OK for at least ``DOWN_ACTION_AFTER``;
- a local collector or panel that is not OK;
- a scheduler error, a research unit with a final verdict in the last ``NEW_VERDICT_WINDOW``;
- the trading service not answering.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import (
    DAILY_REPORT_EVENT,
    DAILY_REPORT_STATE,
    EXPERIMENTAL_LIVE_EVENT,
    EXPERIMENTAL_LIVE_STATES,
    EXPERIMENTAL_LIVE_SUMMARY_EVENT,
    EXPERIMENTAL_LIVE_SUMMARY_STATE,
)

SECTIONS = ("今日总览", "交易", "研究进展", "数据与系统", "需要你处理的事")
BEIJING = timezone(timedelta(hours=8))
DOWN_ACTION_AFTER = timedelta(hours=2)
NEW_VERDICT_WINDOW = timedelta(hours=36)
WEEKDAYS = "一二三四五六日"
STATUS_COLORS = {"正常": "#1a7f37", "注意": "#b26a00", "异常": "#c62828"}
LEVEL_COLORS = {"ok": "#1a7f37", "info": "#57606a", "warn": "#b26a00", "bad": "#c62828"}
STATE_LABELS = {"WAITING": "评估中", "FINAL": "已出结论", "WITHDRAWN": "已撤回", "INVALID": "锁不符（暂停）"}
#: The report is Simplified Chinese end to end (owner 2026-11-07): the stable codes the producers write stay as
#: they are in the data files and the API; only what the owner reads is translated, and an unknown code is shown as is.
VERDICT_LABELS = {"PASS": "通过", "FAIL": "未通过", "INCONCLUSIVE": "无定论", "INSUFFICIENT": "数据不足",
                  "NOT_RUN": "未运行", "UNKNOWN": "未知"}
HEALTH_LABELS = {"OK": "正常", "DEGRADED": "降级", "DOWN": "不可用", "UNKNOWN": "状态未知", "NOT_PROBED": "未探测"}
LOCAL_NAMES = {"market_streams": "Binance 实时行情采集", "derivatives_accumulation": "衍生品数据累积",
               "binance_vision": "Binance Data Vision 历史数据同步", "binance_announcements": "Binance 公告采集",
               "deribit_dvol": "Deribit 波动率指数", "research_sources": "Coin Metrics / DefiLlama / 关注度数据",
               "factor_panels_v2": "Universe v2 因子面板", "single_evaluations": "预注册单元评估",
               "crypto_index": "Crypto 20 指数合同"}
_LOCAL_REASONS = {"status file is stale": "状态文件过期", "status file missing or unreadable": "状态文件缺失或无法读取"}
_LOCAL_DETAILS = {"healthy": "正常", "degraded": "降级", "stale": "过期", "all panels ok": "全部正常"}
_DETAIL_PARTS = {"failed": "失败", "stale": "过期"}


def _read(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _at(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value)).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _span(delta: timedelta) -> str:
    minutes = int(delta.total_seconds() // 60)
    if minutes < 60:
        return f"{minutes} 分钟"
    hours = minutes // 60
    return f"{hours} 小时" if hours < 48 else f"{hours // 24} 天"


def _item(text: str, level: str = "info") -> dict[str, str]:
    return {"text": text, "level": level}


def _health(status: Any) -> str:
    return HEALTH_LABELS.get(str(status), str(status))


def _verdict(verdict: Any) -> str:
    return VERDICT_LABELS.get(str(verdict), str(verdict))


def _local_detail(row: Mapping[str, Any]) -> str:
    """A local collector's detail (``source_health.local_collectors``) in Chinese; an unknown form is shown as is."""
    if row.get("status") == "UNKNOWN":  # the detail is the last run's, the reason is why the state is unknown
        reason = _LOCAL_REASONS.get(str(row.get("reason")), str(row.get("reason") or "原因未记录"))
        at = _at(row.get("updated_at"))
        return reason + (f"，最后更新 {at.astimezone(BEIJING):%m-%d %H:%M}" if at else "")
    detail = str(row.get("detail") or "")
    if detail in _LOCAL_DETAILS:
        return _LOCAL_DETAILS[detail]
    if match := re.fullmatch(r"exit_code=(-?\d+|None)", detail):
        return f"退出码 {match[1]}" if match[1] != "None" else "退出码未记录"
    if match := re.fullmatch(r"errors=(\d+)", detail):
        return f"{match[1]} 个错误"
    parts = []
    for part in detail.split("; "):
        head, sep, names = part.partition(": ")
        if not sep or head not in _DETAIL_PARTS:
            return detail
        parts.append(f"{_DETAIL_PARTS[head]}：{'、'.join(names.split(', '))}")
    return "；".join(parts)


def _paper_book(data: Path, actions: list[str]) -> list[dict[str, str]]:
    """The H-LOWVOL-1W book on the paper account (``scripts/ops/paper_low_vol.py``)."""
    status = _read(data / "research" / "paper_low_vol" / "status.json")
    if status is None:
        return [_item("低波动模拟组合：未启动")]
    positions = status.get("positions") or []
    longs = sum(1 for p in positions if p.get("side") == "long")
    shorts = sum(1 for p in positions if p.get("side") == "short")
    pnl = float(status.get("pnl_usdt") or 0.0)
    items = [_item(f"低波动模拟组合（模拟账户，本金 {status.get('start_equity_usdt', 120):.0f} USDT）："
                   f"权益 {float(status.get('equity_usdt') or 0):.2f} USDT，累计 {pnl:+.2f}，"
                   f"多头 {longs} 个、空头 {shorts} 个，上次调仓 {status.get('last_rebalance')}",
                   "ok" if pnl >= 0 else "warn")]
    for pos in sorted(positions, key=lambda p: -float(p.get("notional_usdt") or 0))[:6]:
        side = "多" if pos.get("side") == "long" else "空"
        items.append(_item(f"{pos.get('symbol')}：{side} {float(pos.get('notional_usdt') or 0):.1f} USDT"))
    missing = status.get("missing_quotes") or []
    if missing:
        actions.append(f"低波动模拟组合有 {len(missing)} 个币缺报价，未能成交：{', '.join(missing)}")
    return items


ENV_LABELS = {"demo": "模拟环境", "mainnet": "主网"}


def _experimental(data: Path, actions: list[str]) -> list[dict[str, str]]:
    """The experimental trader's accounts (``scripts/ops/experimental_trader.py status|monitor``)."""
    items = []
    for env in ("demo", "mainnet"):
        status = _read(data / "experimental_live" / env / "status.json")
        if status is None:
            continue
        positions = status.get("positions") or []
        longs = sum(1 for p in positions if float(p.get("amount") or 0) > 0)
        shorts = sum(1 for p in positions if float(p.get("amount") or 0) < 0)
        pnl = float(status.get("pnl_usdt") or 0.0)
        state = "已停止" if status.get("stopped") else "运行中"
        items.append(_item(f"实验交易（{ENV_LABELS[env]}）：{state}，累计 {pnl:+.2f} USDT（止损线 "
                           f"{float(status.get('stop_at_usdt') or 0):.0f}），多 {longs} 个、空 {shorts} 个，"
                           f"授权至 {str(status.get('scope_expires_at', ''))[:10]}",
                           "bad" if status.get("stopped") else ("ok" if pnl >= 0 else "warn")))
        if status.get("stopped"):
            actions.append(f"实验交易（{ENV_LABELS[env]}）已停止，恢复需要你确认")
        run = status.get("last_unattended_run")
        if run:  # HG-EXEC-INFRA-1105 decision 4 (demo only)
            day = str(run.get("at", ""))[:10]
            if run.get("result") == "OK":
                items.append(_item(f"无人值守调仓 {day}：成功，{int(run.get('executed') or 0)} 笔", "ok"))
            elif run.get("result") == "STOPPED":
                items.append(_item(f"无人值守调仓 {day}：已停止，未交易", "warn"))
            elif run.get("result") == "DISABLED":  # HG-UNATTENDED-1105 two-failure circuit breaker
                items.append(_item(f"无人值守调仓 {day}：已熔断停用，未交易", "bad"))
                actions.append(f"实验交易（{ENV_LABELS[env]}）无人值守调仓已熔断：查明原因后删除 "
                               f"data/experimental_live/{env}/STOP_UNATTENDED 才会恢复")
            else:
                items.append(_item(f"无人值守调仓 {day}：失败，已成交 {int(run.get('executed') or 0)} 笔"
                                   f"（{run.get('error', '')}）", "bad"))
                actions.append(f"实验交易（{ENV_LABELS[env]}）无人值守调仓 {day} 失败，未重试；请查看原因后手动调仓")
    return items


LADDER_LABELS = {"PROMOTABLE": "可进级", "OBSERVING": "观察中", "DEMOTE": "跌破预期下限，降级", "STOPPED": "已停止"}
_CRITERIA_LABELS = {"weeks": "观察期", "rebalances": "调仓次数", "operations": "执行", "cost": "成本", "returns": "收益",
                    "events": "完成事件"}


def _ladder(data: Path, actions: list[str]) -> list[dict[str, str]]:
    """The weekly ladder report (``scripts/ops/ladder_report.py``; staged capital, CHG-2026-11-033)."""
    items = []
    for env in ("demo", "mainnet"):
        report = _read(data / "experimental_live" / env / "ladder_report.json")
        for s in (report or {}).get("strategies") or []:
            verdict = s.get("verdict")
            marks = "、".join(f"{_CRITERIA_LABELS.get(k, k)}{'✓' if v else '✗'}" for k, v in (s.get("criteria") or {}).items())
            weeks = f"，已观察 {int(s.get('weeks') or 0)} 周" + (f"，还差 {int(s['weeks_to_go'])} 周" if s.get("weeks_to_go") else "")
            text = (f"资金阶梯（{ENV_LABELS[env]}）{s.get('id')} 第 {s.get('tier')} 级：{LADDER_LABELS.get(verdict, verdict)}"
                    f"{weeks}，累计 {float(s.get('cum_pnl_usdt') or 0):+.2f} USDT" + (f"（{marks}）" if marks else ""))
            items.append(_item(text, {"PROMOTABLE": "ok", "OBSERVING": "info", "DEMOTE": "bad", "STOPPED": "bad"}.get(
                verdict, "info")))
            if verdict == "PROMOTABLE":
                nxt = int(s.get("tier") or 0) + 1
                actions.append(f"资金阶梯：{ENV_LABELS[env]} {s.get('id')} 满足进入第 {nxt} 级的条件；如同意，"
                               f"转入第 {nxt} 级的资金并回复确认（AI 不会自行放开额度）")
            elif verdict == "DEMOTE":
                actions.append(f"资金阶梯：{ENV_LABELS[env]} {s.get('id')} 跌破预期下限，应降一级")
    return items


ACCOUNT_EVENTS_STALE_AFTER = timedelta(hours=1)


def _account_events(data: Path, now: datetime, actions: list[str]) -> list[dict[str, str]]:
    """The read-only account event stream (``scripts/ops/account_event_stream.py run``; HG-EXEC-INFRA-1105 1a).

    The stream rewrites its status at least once a minute while it runs, idle or not, so a status older
    than an hour means the process is not running (the laptop slept, or it died).
    """
    items = []
    for env in ("demo", "mainnet"):
        status = _read(data / "account_events" / env / "status.json")
        if status is None:
            continue
        fills = status.get("fills_by_source") or {}
        counts = f"实时 {int(fills.get('stream', 0))} 笔、补齐 {int(fills.get('rest_backfill', 0))} 笔"
        try:
            age = now - datetime.fromisoformat(str(status.get("updated_at")))
        except ValueError:
            age = None
        if age is None or age > ACCOUNT_EVENTS_STALE_AFTER:
            items.append(_item(f"成交事件流（{ENV_LABELS[env]}）：已停止更新（最后更新 "
                               f"{str(status.get('updated_at', ''))[:16]}），{counts}", "bad"))
            actions.append(f"成交事件流（{ENV_LABELS[env]}）超过 1 小时未更新：进程没有运行，"
                           "检查计划任务 SigForge-Account-Events；重启后会自动补齐缺口")
        else:
            state = "在线" if status.get("connected") else "重连中"
            items.append(_item(f"成交事件流（{ENV_LABELS[env]}）：{state}，{counts}，"
                               f"重连 {int(status.get('reconnects') or 0)} 次", "ok" if status.get("connected") else "warn"))
    return items


def _trading(data: Path, paper_state: Mapping[str, Any] | None, actions: list[str],
             now: datetime) -> list[dict[str, str]]:
    items = (_paper_book(data, actions) + _experimental(data, actions) + _ladder(data, actions)
             + _account_events(data, now, actions))
    if paper_state is None:
        actions.append("交易服务（本机 8000 端口）无响应")
        items.append(_item("交易服务无响应", "bad"))
    if not any("主网" in i["text"] for i in items):
        items.append(_item("实盘：未开通"))
    return items


def _research(data: Path, now: datetime, actions: list[str]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    status = _read(data / "research" / "single_evaluations" / "status.json")
    if status is None:
        items.append(_item("前瞻评估状态：无数据", "warn"))
    else:
        for err in status.get("errors") or []:
            actions.append(f"每日评估运行出错：{err}")
        for unit in status.get("units") or []:
            uid, state = unit.get("unit_id"), unit.get("state")
            label = STATE_LABELS.get(state, state)
            if state == "WAITING":
                tail = f"，预计 {unit['projected_completion']} 到达下一次查看" if unit.get("projected_completion") else ""
                items.append(_item(f"{uid}：{label} {unit.get('progress')}/{unit.get('required')}{tail}"))
            elif state == "FINAL":
                items.append(_item(f"{uid}：{label} {_verdict(unit.get('verdict'))}", "warn"))
                at = _at(unit.get("evaluated_at"))
                if at and now - at <= NEW_VERDICT_WINDOW:
                    actions.append(f"研究单元 {uid} 出结论：{_verdict(unit.get('verdict'))}，请查看")
            elif state == "INVALID":
                items.append(_item(f"{uid}：{label}", "bad"))
                actions.append(f"研究单元 {uid} 的锁校验不符，评估已暂停")
            else:
                items.append(_item(f"{uid}：{label}"))
    for path in sorted((data / "research" / "two_stage").glob("*/holdout.json")):
        body = _read(path) or {}
        for uid, unit in (body.get("units") or {}).items():
            items.append(_item(f"{uid}（两段式第 1 段，{str(body.get('evaluated_at', ''))[:10]}）："
                               f"{_verdict(unit.get('verdict'))}"))
    return items


def _systems(data: Path, now: datetime, actions: list[str]) -> tuple[list[dict[str, str]], tuple[int, int] | None]:
    latest = _read(data / "source_health" / "latest.json")
    if latest is None:
        actions.append("数据源健康快照缺失，无法确认采集状态")
        return [_item("数据源健康：无数据", "bad")], None
    sources = latest.get("sources") or []
    probed = [s for s in sources if s.get("status") != "NOT_PROBED"]
    ok = sum(1 for s in probed if s.get("status") == "OK")
    items = [_item(f"外部数据源 {ok}/{len(probed)} 正常", "ok" if ok == len(probed) else "warn")]
    for s in probed:
        if s.get("status") == "OK":
            continue
        last_ok = _at(s.get("last_ok_at"))
        since = f"已持续 {_span(now - last_ok)}" if last_ok else "从未正常"
        shown = since
        if last_ok and last_ok == _at(s.get("last_probed_at")):  # degraded over the window, the latest probe passed
            shown = "最近一次探测正常"
        if s.get("availability_pct") is not None and latest.get("window_hours"):
            shown += f"，近 {latest['window_hours']} 小时可用率 {float(s['availability_pct']):.0f}%"
        reason = f"，{s['reason']}" if s.get("reason") else ""
        items.append(_item(f"{s.get('name')}：{_health(s.get('status'))}（{shown}{reason}）",
                           "bad" if s.get("status") == "DOWN" else "warn"))
        if last_ok is None or now - last_ok >= DOWN_ACTION_AFTER:
            actions.append(f"数据源「{s.get('name')}」{_health(s.get('status'))}，{since}")
    for s in latest.get("local") or []:
        if s.get("status") != "OK":
            name = LOCAL_NAMES.get(str(s.get("source_id")), s.get("name"))
            detail = _local_detail(s)
            detail = f"（{detail}）" if detail else ""
            items.append(_item(f"本地采集「{name}」：{_health(s.get('status'))}{detail}", "warn"))
            actions.append(f"本地采集「{name}」{_health(s.get('status'))}{detail}")
    return items, (ok, len(probed))


def build_report(data_dir: str | Path, *, now: datetime, paper_state: Mapping[str, Any] | None) -> dict[str, Any]:
    data = Path(data_dir)
    now = now.astimezone(timezone.utc)
    local = now.astimezone(BEIJING)
    actions: list[str] = []
    trading = _trading(data, paper_state, actions, now)
    research = _research(data, now, actions)
    systems, counts = _systems(data, now, actions)
    critical = paper_state is None or counts is None
    status = "异常" if critical else ("注意" if actions else "正常")
    waiting = sum(1 for i in research if "评估中" in i["text"])
    sources = f"外部数据源 {counts[0]}/{counts[1]} 正常" if counts else "数据源状态无数据"
    mainnet = _read(data / "experimental_live" / "mainnet" / "status.json")
    live = ("实盘未开通" if mainnet is None
            else f"实盘：主网实验交易{'已停止' if mainnet.get('stopped') else '运行中'}")
    overview = [_item(f"{sources}；前瞻评估中的研究单元 {waiting} 个；{live}。",
                      {"正常": "ok", "注意": "warn", "异常": "bad"}[status])]
    todo = [_item(a, "warn") for a in actions] or [_item("暂无", "ok")]
    return {"date": local.date().isoformat(), "weekday": WEEKDAYS[local.weekday()], "generated_at": now.isoformat(),
            "status": status, "actions": actions,
            "sections": [{"title": t, "items": i} for t, i in zip(SECTIONS, (overview, trading, research, systems, todo))]}


def report_subject(report: Mapping[str, Any]) -> str:
    return f"[SigForge 日报] {report['date'][5:]} · {report['status']} / {len(report['actions'])} 项需处理"


def render_text(report: Mapping[str, Any]) -> str:
    lines = [f"SigForge 日报 · {report['date']}（周{report['weekday']}）· {report['status']}", ""]
    for section in report["sections"]:
        lines.append(f"【{section['title']}】")
        lines.extend(f"  · {item['text']}" for item in section["items"])
        lines.append("")
    lines.append("本邮件由 SigForge 自动生成；数据只读汇总，不构成交易指令。")
    return "\n".join(lines)


def render_html(report: Mapping[str, Any]) -> str:
    esc = _html.escape
    color = STATUS_COLORS[report["status"]]
    cards = []
    for section in report["sections"]:
        rows = "".join(
            f'<tr><td style="width:14px;vertical-align:top;padding:6px 0 6px 0;">'
            f'<span style="display:inline-block;width:8px;height:8px;border-radius:4px;margin-top:6px;'
            f'background:{LEVEL_COLORS.get(item["level"], LEVEL_COLORS["info"])};"></span></td>'
            f'<td class="sf-item" style="padding:4px 0 4px 6px;font-size:14px;line-height:1.6;color:#1f2328;">'
            f'{esc(item["text"])}</td></tr>' for item in section["items"])
        cards.append(
            f'<tr><td style="padding:0 16px 14px 16px;"><table role="presentation" width="100%" cellspacing="0" '
            f'cellpadding="0" class="sf-card" style="background:#ffffff;border:1px solid #d0d7de;border-radius:10px;">'
            f'<tr><td style="padding:12px 16px 4px 16px;font-size:15px;font-weight:600;color:#1f3a5f;" class="sf-h">'
            f'{esc(section["title"])}</td></tr><tr><td style="padding:0 16px 10px 16px;">'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{rows}</table></td></tr>'
            f'</table></td></tr>')
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>{esc(report_subject(report))}</title>
<style>
@media (prefers-color-scheme: dark) {{
  .sf-body {{ background:#0d1117 !important; }}
  .sf-card {{ background:#161b22 !important; border-color:#30363d !important; }}
  .sf-item {{ color:#e6edf3 !important; }}
  .sf-h {{ color:#8ab4f8 !important; }}
  .sf-foot {{ color:#8b949e !important; }}
}}
</style></head>
<body class="sf-body" style="margin:0;padding:0;background:#f3f5f8;font-family:-apple-system,'PingFang SC','Microsoft YaHei',Segoe UI,sans-serif;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" class="sf-body" style="background:#f3f5f8;">
<tr><td align="center" style="padding:20px 8px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:640px;">
<tr><td style="padding:0 16px 14px 16px;"><table role="presentation" width="100%" cellspacing="0" cellpadding="0"
 style="background:#1f3a5f;border-radius:10px;"><tr><td style="padding:16px 18px;color:#ffffff;">
<div style="font-size:12px;letter-spacing:1px;opacity:.8;">SIGFORGE 日报</div>
<div style="font-size:20px;font-weight:600;margin-top:4px;">{esc(report['date'])}（周{esc(report['weekday'])}）</div>
</td><td align="right" style="padding:16px 18px;">
<span style="display:inline-block;padding:6px 12px;border-radius:14px;background:{color};color:#ffffff;font-size:14px;font-weight:600;">
{esc(report['status'])} · {len(report['actions'])} 项需处理</span></td></tr></table></td></tr>
{''.join(cards)}
<tr><td class="sf-foot" style="padding:4px 16px 24px 16px;font-size:12px;color:#57606a;line-height:1.6;">
本邮件由 SigForge 自动生成，只汇总系统已有的数据，不构成交易指令。生成时间 {esc(report['generated_at'][:19])} UTC。
</td></tr></table></td></tr></table></body></html>"""


def daily_report_event(date: str, *, subject: str, text: str, html: str, evidence_ref: str | None,
                       observed_at: datetime) -> NotificationEvent:
    return NotificationEvent(event_type=DAILY_REPORT_EVENT, entity="daily_report", entity_id=date,
                             state=DAILY_REPORT_STATE, source="scheduled", observed_at_utc=observed_at,
                             evidence_ref=evidence_ref,
                             payload={"subject": subject, "title": subject, "body": text, "html": html})


def _occurrence(observed_at: datetime, *parts: str) -> str:
    """Hour bucket + a short digest: the same alert repeated within the hour is one e-mail, a new one is not."""
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:8]
    return f"{observed_at.astimezone(timezone.utc):%Y-%m-%dT%H}-{digest}"


def experimental_alert_event(env: str, state: str, *, title: str, body: str, evidence_ref: str | None,
                             observed_at: datetime, occurrence: str | None = None) -> NotificationEvent:
    """An immediate alert of the experimental trader (P0 with evidence, or a P2 notice; EXPERIMENTAL-LIVE-2026-11-04).

    Each occurrence has its own dedup key (``<env>#<occurrence>``, CHG-2026-11-055): every alert of an environment
    used to share one key, so after the first ``monitor_failed`` e-mail the dedup suppressed every later one as
    "persistent_state". ``occurrence`` defaults to the UTC hour plus a digest of state and title.
    """
    urgent = state in EXPERIMENTAL_LIVE_STATES
    subject = f"[SigForge{' 紧急' if urgent else ''}] 实验交易（{ENV_LABELS.get(env, env)}）{title}"
    key = occurrence or _occurrence(observed_at, state, title)
    return NotificationEvent(event_type=EXPERIMENTAL_LIVE_EVENT, entity="experimental_live", entity_id=f"{env}#{key}",
                             state=state, source="scheduled", observed_at_utc=observed_at, evidence_ref=evidence_ref,
                             payload={"subject": subject, "title": subject, "body": body})


def experimental_summary_event(env: str, *, title: str, body: str, evidence_ref: str | None,
                               observed_at: datetime) -> NotificationEvent:
    """A summary after an unattended rebalance (P2, sent at once; HG-UNATTENDED-1105 decision 4)."""
    subject = f"[SigForge] 实验交易（{ENV_LABELS.get(env, env)}）{title}"
    key = _occurrence(observed_at, EXPERIMENTAL_LIVE_SUMMARY_STATE, title)  # every rebalance its own key (CHG-2026-11-055)
    return NotificationEvent(event_type=EXPERIMENTAL_LIVE_SUMMARY_EVENT, entity="experimental_live",
                             entity_id=f"{env}#{key}",
                             state=EXPERIMENTAL_LIVE_SUMMARY_STATE, source="scheduled", observed_at_utc=observed_at,
                             evidence_ref=evidence_ref, payload={"subject": subject, "title": subject, "body": body})

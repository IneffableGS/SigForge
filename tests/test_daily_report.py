"""SigForge daily report (owner 2026-11-04: one e-mail a day at 09:00, five sections, Simplified
Chinese; HG-NOTIFY-DIGEST-1104). Data source status changes are no longer e-mailed one by one."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.notifications.adapters.email import SmtpSettings, build_message
from sigforge.notifications.daily_report import (
    SECTIONS,
    build_report,
    daily_report_event,
    render_html,
    render_text,
    report_subject,
)
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import NotificationPolicy

NOW = datetime(2026, 11, 5, 1, 0, tzinfo=timezone.utc)  # 09:00 Beijing


def _write(path: Path, body) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


def _data(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    _write(data / "source_health" / "latest.json", {
        "generated_at": NOW.isoformat(),
        "sources": [
            {"source_id": "binance_futures", "name": "Binance USDT-M REST", "status": "OK",
             "last_ok_at": NOW.isoformat()},
            {"source_id": "farside", "name": "Farside ETF", "status": "DOWN", "reason": "HTTP 403",
             "last_ok_at": (NOW - timedelta(hours=5)).isoformat()},
            {"source_id": "coinmetrics", "name": "Coin Metrics", "status": "DEGRADED", "reason": "slow",
             "last_ok_at": (NOW - timedelta(minutes=40)).isoformat()},
        ],
        "local": [{"source_id": "binance_vision", "name": "Binance Data Vision sync", "status": "DEGRADED",
                   "detail": "errors=10"}]})
    _write(data / "research" / "single_evaluations" / "status.json", {
        "finished_utc": NOW.isoformat(), "errors": [],
        "units": [
            {"unit_id": "H-FUND-4H", "state": "WAITING", "progress": 120, "required": 360,
             "projected_completion": "2026-12-25"},
            {"unit_id": "H-TAKER-4H", "state": "WITHDRAWN", "amendment": "UNIT-WITHDRAWAL-2026-11-04"},
            {"unit_id": "H-HLPOS-24H", "state": "FINAL", "verdict": "FAIL", "evaluated_at": NOW.isoformat()}]})
    _write(data / "research" / "two_stage" / "HOLDOUT-B2" / "holdout.json", {
        "family_id": "HOLDOUT-B2", "evaluated_at": "2026-11-04T13:31:42+00:00",
        "units": {"HO-TAKER-4H": {"verdict": "FAIL", "net_mean_bps": -20.67, "sharpe_annualized": -8.5}}})
    return data


def test_report_has_the_five_sections_in_simplified_chinese(tmp_path):
    report = build_report(_data(tmp_path), now=NOW, trading_service={"status": "ok"})
    assert [s["title"] for s in report["sections"]] == list(SECTIONS) == [
        "今日总览", "交易", "研究进展", "数据与系统", "需要你处理的事"]
    html, text = render_html(report), render_text(report)
    for title in SECTIONS:
        assert title in html and title in text
    assert "<html" in html and "Farside ETF" in html


def test_action_items_come_from_the_data_only(tmp_path):
    report = build_report(_data(tmp_path), now=NOW, trading_service={"status": "ok"})
    actions = report["actions"]
    assert any("Farside ETF" in a for a in actions)  # down for 5 h
    assert not any("Coin Metrics" in a for a in actions)  # degraded for 40 min: shown, not an action
    assert any("H-HLPOS-24H" in a for a in actions)  # a new final verdict to review
    assert report["status"] == "注意"
    assert report_subject(report) == "[SigForge 日报] 11-05 · 注意 / 3 项需处理"


def test_missing_inputs_are_reported_as_missing_not_invented(tmp_path):
    report = build_report(tmp_path / "empty", now=NOW, trading_service=None)
    text = render_text(report)
    assert "无数据" in text
    assert any("交易服务" in a for a in report["actions"])


def test_policy_reports_source_changes_in_the_digest_and_delivers_the_report():
    policy = NotificationPolicy()
    change = NotificationEvent(event_type="data.source_health", entity="data_source", entity_id="farside",
                               state="down", source="scheduled", observed_at_utc=NOW, evidence_ref="x")
    assert policy.evaluate(change).human_priority == "P3"  # recorded, in the daily report, no e-mail
    report = daily_report_event("2026-11-05", subject="s", text="t", html="<html></html>",
                                evidence_ref="notifications/reports/2026-11-05.html", observed_at=NOW)
    decision = policy.evaluate(report)
    assert decision.human_priority == "P2" and decision.deliver
    unbacked = daily_report_event("2026-11-05", subject="s", text="t", html="h", evidence_ref=None, observed_at=NOW)
    assert policy.evaluate(unbacked).human_priority == "P3"


def test_report_mail_is_html_with_a_plain_text_part_and_its_own_subject():
    event = daily_report_event("2026-11-05", subject="[SigForge 日报] 11-05 · 正常 / 0 项需处理", text="纯文本",
                               html="<html><body>卡片</body></html>", evidence_ref="r.html", observed_at=NOW)
    decision = NotificationPolicy().evaluate(event)
    settings = SmtpSettings(enabled=True, host="smtp.qq.com", auth_user="me@qq.com", recipient_emails=["me@qq.com"])
    msg = build_message(event, decision, settings)
    assert msg["Subject"] == "[SigForge 日报] 11-05 · 正常 / 0 项需处理"
    kinds = [part.get_content_type() for part in msg.iter_parts()]
    assert kinds == ["text/plain", "text/html"]
    assert "卡片" in msg.get_body(preferencelist=("html",)).get_content()


def _sender(tmp_path, monkeypatch):
    import importlib.util

    from sigforge.notifications.adapters import email as email_mod

    sent = []

    class FakeServer:
        def send_message(self, msg):
            sent.append(msg)
            return {}

        def quit(self):
            pass

    monkeypatch.setattr(email_mod, "_connect", lambda settings: FakeServer())
    monkeypatch.setenv("SIGFORGE_NOTIFY_MAX_ATTEMPTS", "1")
    spec = importlib.util.spec_from_file_location(
        "send_daily_report", Path(__file__).resolve().parents[1] / "scripts" / "ops" / "send_daily_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "fetch_trading_service", lambda api: {"status": "ok"})
    monkeypatch.setattr(module, "utcnow", lambda: NOW)
    return module, sent


def test_the_trading_service_is_probed_on_its_health_route(monkeypatch):
    # CHG-2026-11-066: the paper-account route the report used as its probe is gone; :8000 must still be checked
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "send_daily_report", Path(__file__).resolve().parents[1] / "scripts" / "ops" / "send_daily_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    seen = []

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"status": "ok"}'

    def answers(url, timeout):
        seen.append(url)
        return _Resp()

    def refused(url, timeout):
        raise OSError("connection refused")

    monkeypatch.setattr(module.urllib.request, "urlopen", answers)
    assert module.fetch_trading_service("http://127.0.0.1:8000") == {"status": "ok"}
    assert seen == ["http://127.0.0.1:8000/api/health"]
    monkeypatch.setattr(module.urllib.request, "urlopen", refused)
    assert module.fetch_trading_service("http://127.0.0.1:8000") is None


def test_dry_run_writes_the_preview_and_sends_nothing(tmp_path, monkeypatch):
    module, sent = _sender(tmp_path, monkeypatch)
    data = _data(tmp_path)
    assert module.main(["--data-dir", str(data), "--dry-run"]) == 0
    assert (data / "notifications" / "reports" / "2026-11-05.html").read_text(encoding="utf-8").startswith("<!doctype")
    assert sent == []


def test_sends_one_report_a_day(tmp_path, monkeypatch):
    module, sent = _sender(tmp_path, monkeypatch)
    data = _data(tmp_path)
    (data / "notifications").mkdir(parents=True, exist_ok=True)
    (data / "notifications" / "config.json").write_text(json.dumps({"smtp": {
        "enabled": True, "host": "smtp.qq.com", "port": 465, "secure": True, "auth_user": "me@qq.com",
        "auth_pass": "code", "recipient_emails": ["me@qq.com"]}}), encoding="utf-8")
    assert module.main(["--data-dir", str(data)]) == 0
    assert module.main(["--data-dir", str(data)]) == 0
    assert len(sent) == 1 and sent[0]["Subject"].startswith("[SigForge 日报] 11-05")


def test_trading_section_no_longer_shows_the_retired_paper_book(tmp_path):
    # CHG-2026-11-061: the quote-based paper book was retired with the stream collector; a leftover
    # status file is neither shown nor turned into an action item.
    data = _data(tmp_path)
    _write(data / "research" / "paper_low_vol" / "status.json", {
        "at": NOW.isoformat(), "equity_usdt": 118.4, "pnl_usdt": -1.6, "last_rebalance": "2026-11-02",
        "positions": [{"symbol": "ETHUSDT", "side": "long", "qty": 0.01, "notional_usdt": 38.0}],
        "missing_quotes": ["TAOUSDT"], "authority": "PAPER_EVIDENCE_ONLY"})
    report = build_report(data, now=NOW, trading_service={"status": "ok"})
    trading = next(s for s in report["sections"] if s["title"] == "交易")
    assert not any("低波动模拟组合" in i["text"] for i in trading["items"])
    assert not any("TAOUSDT" in a for a in report["actions"])


def test_experimental_live_alerts_are_immediate_p0_and_need_evidence():
    from sigforge.notifications.daily_report import experimental_alert_event

    event = experimental_alert_event("mainnet", "stopped", title="止损触发", body="累计 -30.10 USDT，已全部平仓",
                                     evidence_ref="experimental_live/mainnet/ledger.jsonl", observed_at=NOW)
    decision = NotificationPolicy().evaluate(event)
    assert decision.human_priority == "P0" and decision.deliver
    unbacked = experimental_alert_event("demo", "order_failed", title="t", body="b", evidence_ref=None,
                                        observed_at=NOW)
    assert NotificationPolicy().evaluate(unbacked).human_priority == "P3"


@pytest.mark.parametrize("state", ["rebalance_failed", "warning_line", "unattended_disabled", "event_exit", "sleeve_stopped"])
def test_every_unattended_rebalance_alert_reaches_the_owner_at_once(state):
    # 2026-11-05: "rebalance_failed" was sent but not mapped, so the policy demoted it to P3 (never e-mailed)
    from sigforge.notifications.daily_report import experimental_alert_event

    event = experimental_alert_event("mainnet", state, title="t", body="b",
                                     evidence_ref="experimental_live/mainnet/unattended_runs.jsonl", observed_at=NOW)
    decision = NotificationPolicy().evaluate(event)
    assert decision.human_priority == "P0" and decision.deliver


def test_every_alert_state_the_trader_sends_reaches_the_owner():
    # 2026-11-06: exit_orders_failed, scope_expired, scope_expiring, s4_stopped, s4_failed, s4_disabled and
    # sleeve_gated were sent but not mapped, so the policy demoted them to P3 (never e-mailed)
    import re
    from pathlib import Path

    from sigforge.notifications.daily_report import experimental_alert_event

    source = (Path(__file__).resolve().parents[1] / "scripts" / "ops" / "experimental_trader.py").read_text(
        encoding="utf-8")
    states = set(re.findall(r'send_alert\(\s*data,\s*(?:args\.)?env,\s*"([a-z0-9_]+)"', source))
    states |= set(re.findall(r'MONITOR_[A-Z_]*STATE\s*=\s*"([a-z0-9_]+)"', source))
    assert {"monitor_failed", "monitor_recovered", "scope_expired", "s4_stopped"} <= states
    for state in sorted(states):
        event = experimental_alert_event("mainnet", state, title="t", body="b",
                                         evidence_ref="experimental_live/mainnet/ledger.jsonl", observed_at=NOW)
        decision = NotificationPolicy().evaluate(event)
        assert decision.deliver and decision.human_priority in ("P0", "P2"), state
        assert ("紧急" in event.payload["subject"]) == (decision.human_priority == "P0"), state


@pytest.mark.parametrize("state, priority", [("kill_switch_blocked", "P0"), ("kill_switch_unknown", "P0"),
                                             ("kill_switch_cleared", "P2")])
def test_a_kill_switch_stop_is_urgent_and_its_end_a_notice(state, priority):
    # HG-EXP-KILL-1110 decision 5 (CHG-2026-11-064): a stop alerted once at P0, its end once
    from sigforge.notifications.daily_report import experimental_alert_event

    event = experimental_alert_event("mainnet", state, title="t", body="b",
                                     evidence_ref="experimental_live/mainnet/kill_switch.json", observed_at=NOW)
    decision = NotificationPolicy().evaluate(event)
    assert decision.deliver and decision.human_priority == priority


def test_a_new_alert_is_not_swallowed_by_an_earlier_one(tmp_path):
    # 2026-11-06: every alert of an environment shared one dedup key, so after the first monitor_failed
    # e-mail (11-05) the next 85 were suppressed as "persistent_state"; the same held for a second stop
    from datetime import timedelta

    from sigforge.notifications.daily_report import experimental_alert_event
    from sigforge.notifications.dedup import NotificationDedupStore

    def alert(state, title, at, occurrence=None):
        return experimental_alert_event("mainnet", state, title=title, body="b", evidence_ref="e", observed_at=at,
                                        occurrence=occurrence)

    first = alert("stopped", "止损触发", NOW)
    assert alert("stopped", "止损触发", NOW + timedelta(minutes=5)).dedup_key == first.dedup_key  # same hour: once
    assert alert("stopped", "止损触发", NOW + timedelta(days=3)).dedup_key != first.dedup_key
    assert alert("sleeve_stopped", "策略 S1 达到停止线", NOW).dedup_key != \
        alert("sleeve_stopped", "策略 S4 达到停止线", NOW).dedup_key
    assert alert("monitor_failed", "t", NOW, "outage-a").dedup_key != alert("monitor_failed", "t", NOW, "outage-b").dedup_key
    assert first.entity_id.startswith("mainnet")

    store = NotificationDedupStore(tmp_path / "dedup_state.json")
    for at in (NOW, NOW + timedelta(days=3)):
        event = alert("stopped", "止损触发", at)
        assert store.observe(event, human_priority="P0", deliverable=True, now=at).deliver
        store.mark_notified(event, human_priority="P0", now=at)


def test_every_rebalance_summary_is_sent():
    from datetime import timedelta

    from sigforge.notifications.daily_report import experimental_summary_event

    week1 = experimental_summary_event("mainnet", title="调仓完成", body="b", evidence_ref="e", observed_at=NOW)
    week2 = experimental_summary_event("mainnet", title="调仓完成", body="b", evidence_ref="e",
                                       observed_at=NOW + timedelta(days=7))
    assert week1.dedup_key != week2.dedup_key


def test_a_rebalance_summary_is_sent_at_once_but_not_as_an_emergency():
    from sigforge.notifications.daily_report import experimental_summary_event

    event = experimental_summary_event("mainnet", title="调仓完成", body="成交 5 笔",
                                       evidence_ref="experimental_live/mainnet/ledger.jsonl", observed_at=NOW)
    decision = NotificationPolicy().evaluate(event)
    assert decision.human_priority == "P2" and decision.deliver
    assert "紧急" not in event.payload["subject"]


def test_trading_section_shows_the_experimental_accounts(tmp_path):
    data = _data(tmp_path)
    _write(data / "experimental_live" / "demo" / "status.json", {
        "at": NOW.isoformat(), "env": "demo", "pnl_usdt": 0.42, "stop_at_usdt": -30.0, "stopped": False,
        "positions": [{"symbol": "ETHUSDT", "amount": 0.015}, {"symbol": "UNIUSDT", "amount": -1.0}],
        "scope_expires_at": "2026-12-04T23:59:59+00:00"})
    _write(data / "experimental_live" / "mainnet" / "status.json", {
        "at": NOW.isoformat(), "env": "mainnet", "pnl_usdt": -30.5, "stop_at_usdt": -30.0, "stopped": True,
        "positions": [], "scope_expires_at": "2026-12-04T23:59:59+00:00"})
    report = build_report(data, now=NOW, trading_service={"status": "ok"})
    trading = " ".join(i["text"] for s in report["sections"] if s["title"] == "交易" for i in s["items"])
    assert "实验交易（模拟环境）" in trading and "+0.42" in trading and "多 1 个、空 1 个" in trading
    assert "实验交易（主网）" in trading and "已停止" in trading
    assert any("主网" in a and "停止" in a for a in report["actions"])


def _trading_with_unattended_run(tmp_path, run: dict) -> tuple[str, list[str]]:
    data = _data(tmp_path)
    _write(data / "experimental_live" / "demo" / "status.json", {
        "at": NOW.isoformat(), "env": "demo", "pnl_usdt": 0.42, "stop_at_usdt": -30.0, "stopped": False,
        "positions": [], "scope_expires_at": "2026-12-04T23:59:59+00:00", "last_unattended_run": run})
    report = build_report(data, now=NOW, trading_service={"status": "ok"})
    trading = " ".join(i["text"] for s in report["sections"] if s["title"] == "交易" for i in s["items"])
    return trading, report["actions"]


def test_trading_section_shows_a_successful_unattended_rebalance(tmp_path):
    trading, actions = _trading_with_unattended_run(tmp_path, {
        "at": "2026-11-09T00:45:10+00:00", "result": "OK", "executed": 5, "plan_id": "202611090045"})
    assert "无人值守调仓 2026-11-09：成功，5 笔" in trading
    assert not any("无人值守调仓" in a for a in actions)


def _trading_with_account_events(tmp_path, updated_at: datetime) -> tuple[str, list[str]]:
    data = _data(tmp_path)
    _write(data / "account_events" / "demo" / "status.json", {
        "environment": "demo", "sessions": 3, "reconnects": 2, "connected": True, "last_message_at": None,
        "last_error": None, "fills_by_source": {"rest_backfill": 11, "stream": 3}, "events": 5,
        "parse_errors": 0, "updated_at": updated_at.isoformat()})
    report = build_report(data, now=NOW, trading_service={"status": "ok"})
    trading = " ".join(i["text"] for s in report["sections"] if s["title"] == "交易" for i in s["items"])
    return trading, report["actions"]


def test_trading_section_shows_a_live_account_event_stream(tmp_path):
    trading, actions = _trading_with_account_events(tmp_path, NOW - timedelta(minutes=5))
    assert "成交事件流（模拟环境）：在线" in trading and "实时 3 笔、补齐 11 笔" in trading
    assert not any("成交事件流" in a for a in actions)


def test_a_silent_account_event_stream_becomes_an_action_item(tmp_path):
    trading, actions = _trading_with_account_events(tmp_path, NOW - timedelta(hours=2))
    assert "成交事件流（模拟环境）：已停止更新" in trading
    assert any("成交事件流" in a for a in actions)


def test_a_tripped_circuit_breaker_is_shown_and_becomes_an_action_item(tmp_path):
    trading, actions = _trading_with_unattended_run(tmp_path, {
        "at": "2026-11-16T00:45:10+00:00", "result": "DISABLED", "executed": 0})
    assert "无人值守调仓 2026-11-16：已熔断停用" in trading
    assert any("STOP_UNATTENDED" in a for a in actions)


def test_a_rebalance_held_still_by_the_kill_switch_is_shown_as_such_not_as_a_failure(tmp_path):
    # CHG-2026-11-064: the run stood still on purpose; resuming is the Kill Switch's own
    trading, actions = _trading_with_unattended_run(tmp_path, {
        "at": "2026-11-16T00:45:10+00:00", "result": "KILL_SWITCH", "executed": 0,
        "detail": "KILL_SWITCH: backend Kill Switch stopped - state halted"})
    assert "无人值守调仓 2026-11-16：Kill Switch 停止中，未交易" in trading and "失败" not in trading
    assert not any("失败" in a for a in actions)


def test_a_stopped_kill_switch_in_the_monitor_status_becomes_an_action_item(tmp_path):
    data = _data(tmp_path)
    _write(data / "experimental_live" / "mainnet" / "status.json", {
        "at": NOW.isoformat(), "env": "mainnet", "pnl_usdt": 0.42, "stop_at_usdt": -30.0, "stopped": False,
        "positions": [], "scope_expires_at": "2027-01-31T23:59:59+00:00",
        "kill_switch": {"state": "unreadable", "detail": "store missing", "store": "D:/x/sigforge.db",
                        "read_at": NOW.isoformat()}})
    report = build_report(data, now=NOW, trading_service={"status": "ok"})
    trading = " ".join(i["text"] for s in report["sections"] if s["title"] == "交易" for i in s["items"])
    assert "后端 Kill Switch（主网）：读不到，停开新仓" in trading
    assert any("Kill Switch" in a and "主网" in a for a in report["actions"])


def test_a_failed_unattended_rebalance_becomes_an_action_item(tmp_path):
    trading, actions = _trading_with_unattended_run(tmp_path, {
        "at": "2026-11-09T00:45:10+00:00", "result": "FAILED", "executed": 0,
        "error": "BOOK_DATA_STALE: newest daily bar 2026-11-06"})
    assert "无人值守调仓 2026-11-09：失败" in trading
    assert any("无人值守调仓" in a and "失败" in a for a in actions)


def _systems_report(tmp_path, local, mainnet=None):
    data = _data(tmp_path)
    body = json.loads((data / "source_health" / "latest.json").read_text(encoding="utf-8"))
    _write(data / "source_health" / "latest.json", {**body, "local": local})
    if mainnet is not None:
        _write(data / "experimental_live" / "mainnet" / "status.json", mainnet)
    return build_report(data, now=NOW, trading_service={"status": "ok"})


def _section(report, title: str) -> list[str]:
    return [i["text"] for s in report["sections"] if s["title"] == title for i in s["items"]]


def test_the_data_and_system_section_reads_in_simplified_chinese(tmp_path):
    report = _systems_report(tmp_path, [
        {"source_id": "derivatives_accumulation", "name": "Derivatives accumulation", "status": "DEGRADED",
         "detail": "exit_code=2"},
        {"source_id": "binance_vision", "name": "Binance Data Vision sync", "status": "DEGRADED", "detail": "errors=18"},
        {"source_id": "factor_panels_v2", "name": "Universe v2 factor panels", "status": "DEGRADED",
         "detail": "failed: 4h, 1h, 1d; stale: 4h, 1h, 4h_deriv, 1h_flow"},
        {"source_id": "crypto_index", "name": "Crypto 20 index contract", "status": "UNKNOWN", "detail": "errors=0",
         "reason": "status file is stale", "updated_at": "2026-11-03T01:03:36+00:00"}])
    systems, actions = _section(report, "数据与系统"), report["actions"]
    assert "本地采集「衍生品数据累积」：降级（退出码 2）" in systems
    assert "本地采集「Binance Data Vision 历史数据同步」：降级（18 个错误）" in systems
    assert "本地采集「Universe v2 因子面板」：降级（失败：4h、1h、1d；过期：4h、1h、4h_deriv、1h_flow）" in systems
    assert "本地采集「Crypto 20 指数合同」：状态未知（状态文件过期，最后更新 11-03 09:03）" in systems
    assert any(t.startswith("Farside ETF：不可用") for t in systems)
    assert any(t.startswith("Coin Metrics：降级") for t in systems)
    assert any("本地采集「衍生品数据累积」降级（退出码 2）" in a for a in actions)
    assert any("数据源「Farside ETF」不可用" in a for a in actions)
    text = " | ".join(systems + actions)
    for english in ("DEGRADED", "UNKNOWN", "DOWN", "exit_code", "errors=", "failed:", "stale:", "status file"):
        assert english not in text


def test_research_verdicts_read_in_simplified_chinese(tmp_path):
    report = _systems_report(tmp_path, [])
    research = _section(report, "研究进展")
    assert "H-HLPOS-24H：已出结论 未通过" in research
    assert "HO-TAKER-4H（两段式第 1 段，2026-11-04）：未通过" in research
    assert "研究单元 H-HLPOS-24H 出结论：未通过，请查看" in report["actions"]


def test_the_overview_says_live_trading_runs_when_the_mainnet_trader_runs(tmp_path):
    running = {"at": NOW.isoformat(), "env": "mainnet", "pnl_usdt": -3.19, "stop_at_usdt": -30.0, "stopped": False,
               "positions": [], "scope_expires_at": "2027-01-31T23:59:59+00:00"}
    overview = _section(_systems_report(tmp_path / "a", [], mainnet=running), "今日总览")[0]
    assert "实盘：主网实验交易运行中" in overview and "未开通" not in overview
    stopped = _section(_systems_report(tmp_path / "b", [], mainnet={**running, "stopped": True}), "今日总览")[0]
    assert "实盘：主网实验交易已停止" in stopped
    assert "实盘未开通" in _section(_systems_report(tmp_path / "c", []), "今日总览")[0]


def test_a_degraded_source_whose_last_probe_passed_shows_its_availability_not_a_duration(tmp_path):
    data = _data(tmp_path)
    body = json.loads((data / "source_health" / "latest.json").read_text(encoding="utf-8"))
    recovered = {"source_id": "binance_spot", "name": "Binance spot REST", "status": "DEGRADED",
                 "availability_pct": 47.5, "last_probed_at": NOW.isoformat(), "last_ok_at": NOW.isoformat()}
    failing = {"source_id": "gateio", "name": "Gate.io REST", "status": "DEGRADED", "availability_pct": 90.0,
               "last_probed_at": NOW.isoformat(), "last_ok_at": (NOW - timedelta(minutes=30)).isoformat()}
    _write(data / "source_health" / "latest.json", {**body, "window_hours": 24,
                                                    "sources": [*body["sources"], recovered, failing]})
    systems = _section(build_report(data, now=NOW, trading_service={"status": "ok"}),
                       "数据与系统")
    assert "Binance spot REST：降级（最近一次探测正常，近 24 小时可用率 48%）" in systems
    assert "Gate.io REST：降级（已持续 30 分钟，近 24 小时可用率 90%）" in systems
    assert any(t.startswith("Farside ETF：不可用（已持续 5 小时") for t in systems)  # no availability recorded

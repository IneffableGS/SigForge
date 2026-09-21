"""Wave 1 producer migration: watchdog alerts go through the dispatcher."""
from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

from scripts.ops.watchdog import _deliver_alert, _parse_args, build_watchdog_event
from sigforge.application.watchdog import WatchdogAlert
from sigforge.notifications.dispatcher import NotificationDispatcher
from sigforge.notifications.event import NotificationEvent, SEVERITY_HINTS
from sigforge.notifications.policy import P3, NotificationPolicy

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "ops" / "watchdog.py"

T0 = datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc)
POLICY = NotificationPolicy()


class RecordingChannel:
    name = "feishu"

    def __init__(self) -> None:
        self.sent: list[NotificationEvent] = []

    def send(self, event: NotificationEvent, decision) -> dict:
        self.sent.append(event)
        return {"ok": True}


def _alert(*, alert_type: str = "heartbeat_stale", status: str = "raised") -> WatchdogAlert:
    return WatchdogAlert(
        severity="SEV1",
        alert_type=alert_type,
        fingerprint="inst-1:heartbeat_stale",
        status=status,
        detected_at=T0.isoformat(),
        service_instance_id="inst-1",
        pid=4242,
        last_heartbeat=T0.isoformat(),
        reason="heartbeat stale 240s",
    )


def _event(**kwargs) -> NotificationEvent:
    return build_watchdog_event(_alert(**kwargs), evidence_ref="heartbeat_file:data/health/hb.json")


def test_watchdog_emits_scheduled_runtime_facts():
    event = _event()
    assert event.event_type == "runtime.health"
    assert (event.entity, event.entity_id) == ("service", "inst-1")
    assert event.state == "heartbeat_stale"
    assert event.source == "scheduled"
    assert event.evidence_ref == "heartbeat_file:data/health/hb.json"
    assert event.observed_at_utc == T0
    assert event.payload["severity"] == "SEV1"
    assert "[SigForge Watchdog] SEV1 heartbeat_stale" == event.payload["title"]


def test_producer_sets_no_human_priority_and_no_severity_mapping():
    event = _event()
    assert not hasattr(event, "human_priority")
    # SEV1..SEV3 must not be silently translated into a hint vocabulary.
    assert event.severity_hint is None
    assert event.payload["severity"] in {"SEV1", "SEV2", "SEV3"}
    assert SEVERITY_HINTS == ("INFO", "NOTICE", "WARNING", "CRITICAL")


def test_recovered_alert_maps_to_a_nominal_state():
    event = _event(alert_type="service_recovered", status="recovered")
    assert event.state == "healthy"


def test_operational_state_fails_closed_until_the_mapping_is_closed():
    for alert_type in ("heartbeat_stale", "service_degraded", "truth_unverified"):
        decision = POLICY.evaluate(build_watchdog_event(_alert(alert_type=alert_type)))
        assert (decision.human_priority, decision.deliver) == (P3, False)
        assert decision.reason == "unmapped_non_signal_state_p3"


def test_recovery_alert_is_not_delivered_while_the_mapping_is_open():
    decision = POLICY.evaluate(_event(alert_type="service_recovered", status="recovered"))
    assert (decision.human_priority, decision.deliver) == (P3, False)


def test_watchdog_dispatch_stops_at_the_policy_and_touches_no_business_state(tmp_path):
    channel = RecordingChannel()
    dispatcher = NotificationDispatcher.for_data_dir(
        tmp_path, channels={channel.name: channel}, now=lambda: T0, sleep=lambda _s: None
    )
    outcome = dispatcher.dispatch(_event())

    assert (outcome.delivered, outcome.human_priority) == (False, P3)
    assert outcome.suppressed == "policy:unmapped_non_signal_state_p3"
    assert channel.sent == []
    assert not (tmp_path / "notifications" / "delivery_ledger.jsonl").exists()
    # The observation is still recorded for dedup/audit.
    assert (tmp_path / "notifications" / "dedup_state.json").exists()


def test_deliver_alert_result_shapes(tmp_path):
    dry = _deliver_alert(None, _alert(), evidence_ref=None, dry_run=True)
    assert dry == {"ok": True, "dry_run": True, "alert_type": "heartbeat_stale"}

    log_only = _deliver_alert(None, _alert(), evidence_ref=None, dry_run=False)
    assert log_only == {"ok": True, "alert_type": "heartbeat_stale", "delivered": "log_only"}

    dispatcher = NotificationDispatcher.for_data_dir(
        tmp_path, channels={"feishu": RecordingChannel()}, now=lambda: T0, sleep=lambda _s: None
    )
    dispatched = _deliver_alert(
        dispatcher, _alert(), evidence_ref="heartbeat_file:hb.json", dry_run=False
    )
    assert dispatched["ok"] is False
    assert dispatched["suppressed"] == "policy:unmapped_non_signal_state_p3"
    assert dispatched["human_priority"] == P3


def test_notification_state_lands_under_the_operators_data_dir(tmp_path):
    args = _parse_args(
        ["--once", "--data-dir", str(tmp_path), "--state", str(tmp_path / "health" / "wd.json")]
    )
    from scripts.ops.watchdog import _notification_data_dir

    assert _notification_data_dir(args) == tmp_path

    fallback = _parse_args(["--once", "--state", str(tmp_path / "health" / "wd.json")])
    assert _notification_data_dir(fallback) == tmp_path / "health"


def test_watchdog_script_has_no_direct_feishu_egress():
    """Static guard: the watchdog producer must not own Feishu delivery any more."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    referenced: set[str] = set()
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            referenced.add(node.id)
        elif isinstance(node, ast.Attribute):
            referenced.add(node.attr)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)

    for forbidden in ("FeishuNotifier", "FeishuAppClient", "send_text", "send_alert"):
        assert forbidden not in referenced, f"direct egress call: {forbidden}"
    assert "sigforge.notifications.feishu" not in imported
    assert "sigforge.notifications.adapters.feishu" in imported
    assert "sigforge.notifications.dispatcher" in imported


def test_watchdog_script_does_not_run_the_dispatcher_on_dry_run():
    from scripts.ops.watchdog import _build_dispatcher

    args = _parse_args(["--once", "--dry-run"])
    assert _build_dispatcher(args) is None

    args = _parse_args(["--once", "--no-feishu"])
    assert _build_dispatcher(args) is None

"""Notification foundation: end-to-end chain and cross-cutting invariants."""
from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.notifications.delivery import DeliveryConfig
from sigforge.notifications.dispatcher import NotificationDispatcher
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import P1, P2, P3

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE = REPO_ROOT / "src" / "sigforge" / "notifications"

# Notification is a horizontal plane: it may observe business facts, never own them.
FORBIDDEN_IMPORT_PREFIXES = (
    "sigforge.layer5_execution",
    "sigforge.core.secrets",
    "sigforge.application.live_preflight",
)
FORBIDDEN_IMPORT_TOKENS = ("oms", "truth", "approval", "certification", "authority", "risk")

# D3: the producer-facing event contract must not be able to carry a P-level.
FORBIDDEN_EVENT_FIELDS = ("human_priority", "priority", "p_level", "producer_priority")

T0 = datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc)


class RecordingChannel:
    name = "recording"

    def __init__(self, *results) -> None:
        self.sent: list[NotificationEvent] = []
        self.decisions: list = []
        self._results = list(results) or [{"ok": True}]

    def send(self, event: NotificationEvent, decision) -> dict:
        self.sent.append(event)
        self.decisions.append(decision)
        return self._results[min(len(self.sent) - 1, len(self._results) - 1)]


def _event(
    state: str,
    *,
    minutes: int = 0,
    severity_hint: str | None = None,
    evidence: str | None = "trace:abc",
) -> NotificationEvent:
    return NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id="BTCUSDT",
        state=state,
        source="scheduled",
        observed_at_utc=T0 + timedelta(minutes=minutes),
        severity_hint=severity_hint,
        evidence_ref=evidence,
    )


def _dispatcher(tmp_path, channel, **kwargs) -> NotificationDispatcher:
    return NotificationDispatcher.for_data_dir(
        tmp_path,
        channels={channel.name: channel},
        now=lambda: T0,
        sleep=lambda _s: None,
        **kwargs,
    )


def _package_files() -> list[Path]:
    return sorted(path for path in PACKAGE.rglob("*.py") if "__pycache__" not in path.parts)


def _imports(source: str) -> list[str]:
    modules: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def _dataclass_fields(tree: ast.Module, class_name: str) -> list[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            names: list[str] = []
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    names.append(stmt.target.id)
                elif isinstance(stmt, ast.Assign):
                    names.extend(t.id for t in stmt.targets if isinstance(t, ast.Name))
            return names
    raise AssertionError(f"class not found: {class_name}")


def test_full_chain_event_policy_dedup_dispatcher_adapter_ledger(tmp_path):
    channel = RecordingChannel()
    dispatcher = _dispatcher(
        tmp_path,
        channel,
        config=DeliveryConfig(max_attempts=1, initial_backoff_seconds=0.0),
    )
    outcome = dispatcher.dispatch(_event("open_long"), channel="recording")

    assert (outcome.delivered, outcome.human_priority) == (True, P2)
    assert channel.decisions[0].human_priority == P2
    base = tmp_path / "notifications"
    rows = [
        json.loads(line)
        for line in (base / "delivery_ledger.jsonl").read_text().splitlines()
    ]
    assert rows[0]["notification_event_id"] == channel.sent[0].event_id
    assert rows[0]["channel"] == "recording"
    dedup_state = json.loads((base / "dedup_state.json").read_text())
    assert dedup_state["alert.signal|symbol:BTCUSDT"]["notified_priority"] == P2


def test_producer_cannot_push_a_priority_through_the_event_or_its_payload(tmp_path):
    channel = RecordingChannel()
    dispatcher = _dispatcher(tmp_path, channel)
    event = NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id="BTCUSDT",
        state="hold",
        source="scheduled",
        observed_at_utc=T0,
        severity_hint="CRITICAL",
        evidence_ref="trace:abc",
        payload={"human_priority": "P0", "priority": "P0"},
    )
    outcome = dispatcher.dispatch(event, channel="recording")

    assert (outcome.human_priority, outcome.delivered) == (P3, False)
    assert outcome.suppressed == "policy:hold_p3"
    assert channel.sent == []


def test_escalation_is_delivered_once_and_recovery_is_announced_once(tmp_path):
    channel = RecordingChannel()
    dispatcher = _dispatcher(tmp_path, channel)

    for minutes in (0, 10, 20, 30, 40, 50):
        dispatcher.dispatch(_event("open_long", minutes=minutes), channel="recording")
    assert len(channel.sent) == 1

    reversal = dispatcher.dispatch(_event("open_short", minutes=60), channel="recording")
    assert (reversal.human_priority, reversal.delivered) == (P1, True)
    dispatcher.dispatch(_event("open_short", minutes=70), channel="recording")
    assert len(channel.sent) == 2

    recovered = dispatcher.dispatch(_event("hold", minutes=80), channel="recording")
    assert (recovered.human_priority, recovered.delivered, recovered.recovered) == (
        P3,
        True,
        True,
    )
    dispatcher.dispatch(_event("hold", minutes=90), channel="recording")
    assert len(channel.sent) == 3


def test_delivery_failure_cannot_touch_business_state(tmp_path):
    business_file = tmp_path / "business" / "execution_truth_state.json"
    business_file.parent.mkdir(parents=True)
    business_file.write_text('{"truth_verified": true}', encoding="utf-8")
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    channel = RecordingChannel({"ok": False, "error": "feishu down"})
    dispatcher = _dispatcher(
        tmp_path,
        channel,
        config=DeliveryConfig(max_attempts=2, initial_backoff_seconds=0.0),
    )
    outcome = dispatcher.dispatch(_event("open_long"), channel="recording")
    assert (outcome.delivered, outcome.terminal) == (False, True)

    after = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    changed = {path for path in set(before) | set(after) if before.get(path) != after.get(path)}
    assert changed, "delivery failure must still leave delivery evidence"
    for path in changed:
        assert path.is_relative_to(tmp_path / "notifications"), f"leaked write: {path}"
    assert business_file.read_text(encoding="utf-8") == '{"truth_verified": true}'


def test_notification_package_never_imports_business_authority_modules():
    offenders: list[str] = []
    for path in _package_files():
        for module in _imports(path.read_text(encoding="utf-8")):
            lowered = module.lower()
            if module.startswith(FORBIDDEN_IMPORT_PREFIXES) or any(
                token in lowered for token in FORBIDDEN_IMPORT_TOKENS
            ):
                offenders.append(f"{path.name}: {module}")
    assert offenders == []


def test_delivery_is_invoked_from_exactly_one_place():
    callers = [
        path.name
        for path in _package_files()
        if path.name != "delivery.py" and "deliver_message(" in path.read_text(encoding="utf-8")
    ]
    assert callers == ["dispatcher.py"]


@pytest.mark.parametrize("name", ["event.py", "policy.py", "dedup.py", "delivery.py"])
def test_lower_layers_never_call_a_channel_directly(name):
    source = (PACKAGE / name).read_text(encoding="utf-8")
    assert ".send(" not in source


def test_producer_facing_event_has_no_p_level_authority():
    """D3 static guard: NotificationEvent cannot carry a human-disturbance level."""
    source = (PACKAGE / "event.py").read_text(encoding="utf-8")
    fields = _dataclass_fields(ast.parse(source), "NotificationEvent")

    assert "severity_hint" in fields
    for forbidden in FORBIDDEN_EVENT_FIELDS:
        assert forbidden not in fields, f"NotificationEvent must not own {forbidden}"
    # The producer-facing contract does not even define the P-level vocabulary.
    for token in ('"P0"', '"P1"', '"P2"', '"P3"'):
        assert token not in source


def test_p_level_vocabulary_is_defined_only_by_the_policy():
    defining = [
        path.name
        for path in _package_files()
        if "HUMAN_PRIORITIES" in path.read_text(encoding="utf-8")
    ]
    assert defining == ["policy.py"]

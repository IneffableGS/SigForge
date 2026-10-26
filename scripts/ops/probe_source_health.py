"""Probe every key-free external data source once and store the samples (observation only).

Writes ONLY data/source_health/probes.db (samples older than 30 days are pruned),
data/source_health/latest.json (the current health report) and
data/source_health/transitions.ndjson (sources entering or leaving
DEGRADED / DOWN). Each transition is also emitted as a ``data.source_health``
NotificationEvent through the NotificationDispatcher on the e-mail channel
(SMTP settings from data/notifications/config.json; the policy maps these
transitions to P2, HG-NOTIFY-EMAIL-1026). No
decision, research or execution command is run. Keyed sources are probed with
the key from the environment (memory only; never stored or printed).

Exit codes: 0 = every probed source answered usably, 2 = some failed, 3 = all failed.

Usage:
    python scripts/ops/probe_source_health.py [--data-dir data] [--config-dir config]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.source_health import (
    DB_PATH,
    SourceHealthStore,
    configured_targets,
    default_targets,
    health_report,
    probe_targets,
    status_transitions,
)


def build_health_event(transition: dict, *, evidence_ref: str | None = None):
    """Producer-side fact for one status transition (no priority decided here)."""
    from sigforge.notifications.event import NotificationEvent

    at = datetime.fromisoformat(transition["at"]) if transition.get("at") else datetime.now(timezone.utc)
    title = f"[SigForge Data] {transition['name']}: {transition['from']} -> {transition['to']}"
    body = (f"source={transition['source_id']} category={transition['category']} "
            f"availability={transition.get('availability_pct')}% last_error={transition.get('last_error')}")
    return NotificationEvent(
        event_type="data.source_health",
        entity="data_source",
        entity_id=transition["source_id"],
        state="healthy" if transition["to"] == "OK" else transition["to"].lower(),
        source="scheduled",
        observed_at_utc=at,
        evidence_ref=evidence_ref,
        payload={"title": title, "body": body, **transition},
    )


def _dispatch(data_dir: Path, transitions: list[dict]) -> list[dict]:
    if not transitions:
        return []
    from sigforge.notifications.adapters.email import EmailChannelAdapter
    from sigforge.notifications.dispatcher import NotificationDispatcher

    adapter = EmailChannelAdapter.for_data_dir(data_dir)
    if not adapter.configured:
        return [{"source_id": t["source_id"], "delivered": "log_only", "reason": "smtp_not_configured"}
                for t in transitions]
    dispatcher = NotificationDispatcher.for_data_dir(data_dir, channels={adapter.name: adapter})
    evidence = f"source_health:{(data_dir / DB_PATH.parent / 'latest.json').as_posix()}"
    return [{"source_id": t["source_id"],
             **dispatcher.dispatch(build_health_event(t, evidence_ref=f"{evidence}@{t.get('at')}"),
                                   channel=adapter.name).to_dict()}
            for t in transitions]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--config-dir", default="config")
    args = parser.parse_args(argv)

    settings = load_sigforge_settings(args.config_dir)
    apply_data_proxy(settings)
    targets = configured_targets(default_targets(settings.news_feeds), settings)
    # Keys stay in this process's memory; probes store status / latency / error codes only.
    from sigforge.core.config.settings import load_provider_env_settings

    env = load_provider_env_settings()
    keys = {t.key_field: str(getattr(env, t.key_field, "") or "") for t in targets if t.key_field}
    samples = asyncio.run(probe_targets(targets, keys=keys))

    data_dir = Path(args.data_dir)
    store = SourceHealthStore(data_dir / DB_PATH)
    store.append(samples)
    store.prune(now=datetime.now(timezone.utc))
    report = health_report(data_dir, targets)
    latest = data_dir / DB_PATH.parent / "latest.json"
    try:
        previous = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    latest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    transitions = status_transitions(previous, report)
    if transitions:
        outcomes = _dispatch(data_dir, transitions)
        with (latest.parent / "transitions.ndjson").open("a", encoding="utf-8") as fh:
            for t, o in zip(transitions, outcomes):
                fh.write(json.dumps({**t, "notification": o}, sort_keys=True) + "\n")
        print(f"transitions={len(transitions)}")

    failed = sorted(s["source_id"] for s in samples if not s["ok"])
    print(f"probed={len(samples)} failed={len(failed)} {' '.join(failed)}".rstrip())
    if not samples or len(failed) == len(samples):
        return 3
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

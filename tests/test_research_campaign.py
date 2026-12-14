"""Campaign authority and accounting on isolated, non-trading samples only."""
import json
from datetime import datetime, timezone

import pytest

from scripts.research import research_campaign as runner
from sigforge.application import research_campaign as rc
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord


def test_grant_lifetime_and_revocation(tmp_path):
    now = datetime(2026, 12, 13, 15, tzinfo=timezone.utc)
    grant = dict(not_before="2026-12-13T14:00:00+00:00", expires="2026-12-13T22:00:00+00:00", limit_seconds=28800)
    assert rc.remaining(grant, tmp_path, now) == 25200
    for hour in (13, 22):
        with pytest.raises(ValueError, match="WINDOW"):
            rc.remaining(grant, tmp_path, now.replace(hour=hour))
    (tmp_path / "REVOKED").touch()
    with pytest.raises(ValueError, match="REVOKED"):
        rc.remaining(grant, tmp_path, now)


def test_claim_is_never_retried(tmp_path):
    path = tmp_path / "slot"
    rc.claim(path, {"sha256": "a"})
    (path / "claim.json").write_text("{")
    with pytest.raises(FileExistsError):
        rc.claim(path, {"sha256": "b"})


def test_worker_consumes_failures_and_refuses_replay(tmp_path, monkeypatch):
    ledger = tmp_path / "data" / rc.DEFAULT_LEDGER_RELPATH
    ledger.parent.mkdir(parents=True)
    ledger.touch()
    source = tmp_path / "snapshot"
    source.touch()
    grant = dict(campaign_id="test", source_sha256="example", protocol_sha256="plan",
                 ledger_prefix_sha256=rc.digest(ledger))
    monkeypatch.setattr(rc, "load_grant", lambda _: (grant, tmp_path, {"snapshot": "fixed"}))
    monkeypatch.setattr(rc, "remaining", lambda *_: 60)
    monkeypatch.setattr(rc, "verify_inputs", lambda *_: source)
    records = [dict(record_id=f"IS-{i}", spec_sha256=str(i)) for i in range(3)]
    monkeypatch.setattr(rc, "preflight", lambda *_: records)

    def run(data, protocol, kind, index, proposal, directory):
        if index == 1:
            raise RuntimeError("failure")
        return (dict(stat_kind="EXPLORATORY", authorizes_orders=index == 2),
                ExplorationRecord(str(index), proposal["record_id"], "2026-12-13", "fixture", "RECORDED"))

    monkeypatch.setattr(runner, "_execute", run)
    assert runner.execute_stage(source, "momentum") == 1
    assert [json.loads(line)["outcome"] for line in ledger.read_text().splitlines()] == [
        "RECORDED", "FAILED", "FAILED"]
    assert runner.runs.result(tmp_path / "data", "IS-1") is None
    assert runner.runs.result(tmp_path / "data", "IS-2") is None
    assert runner.runs.result(tmp_path / "data", "IS-0")["authorizes_orders"] is False
    with pytest.raises(FileExistsError):
        runner.execute_stage(source, "momentum")
    assert len(ledger.read_text().splitlines()) == 3

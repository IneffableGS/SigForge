from __future__ import annotations

from sigforge.layer5_execution.ops.health import OpsHealth


def _h(**kw):
    base = dict(
        truth_verified=True, safety_state="normal",
        heartbeat_age_sec=10.0, api_failure_count=0,
    )
    base.update(kw)
    return OpsHealth().evaluate(**base)


def test_healthy_baseline():
    r = _h()
    assert r.ok and r.score == "healthy" and r.block_open is False


def test_truth_untrusted_critical():
    r = _h(truth_verified=False)
    assert r.score == "critical" and r.block_open is True and not r.ok


def test_truth_none_is_critical():
    assert _h(truth_verified=None).score == "critical"


def test_heartbeat_warn_degraded():
    r = _h(heartbeat_age_sec=60.0)
    assert r.score == "degraded" and r.block_open is False


def test_heartbeat_critical_blocks():
    r = _h(heartbeat_age_sec=300.0)
    assert r.score == "critical" and r.block_open is True


def test_heartbeat_none_skips():
    r = _h(heartbeat_age_sec=None)
    assert all(c.name != "heartbeat" for c in r.checks)
    assert r.score == "healthy"


def test_api_failures_critical():
    r = _h(api_failure_count=5)
    assert r.score == "critical" and r.block_open is True


def test_safety_halted_blocks_open_not_critical():
    r = _h(safety_state="halted")
    assert r.block_open is True
    assert r.score == "degraded"  # safety warn, no critical failure


def test_to_report_shape():
    d = _h().to_report()
    assert set(d) == {"ok", "score", "block_open", "checks"}
    assert isinstance(d["checks"], list) and d["checks"]

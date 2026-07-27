from __future__ import annotations

from sigforge.layer5_execution.ops.runner import OpsReliabilityRunner


class FakeService:
    def __init__(self):
        self.calls = []

    def evaluate(self, **kw):
        self.calls.append(kw)

        class R:
            def to_report(self):
                return {"ok": True, "score": "healthy", "block_open": False, "checks": []}

        return R()


class FakeRepo:
    def __init__(self, truth=None):
        self._truth = truth

    def load_execution_truth_state(self):
        return self._truth

    def get_state(self, k, d="0"):
        return d

    def set_state(self, k, v):
        pass

    def load_safety_state(self):
        return None


def test_no_repository_skips():
    r = OpsReliabilityRunner(FakeService(), repository=None)
    assert r.tick() == {"skipped": True, "reason": "no_repository"}


def test_tick_passes_inputs():
    svc = FakeService()
    r = OpsReliabilityRunner(svc, repository=FakeRepo(truth={"truth_verified": True}), data_dir="data")
    r._safety_state = lambda: "normal"
    r._heartbeat_age_sec = lambda: None
    out = r.tick()
    assert out["score"] == "healthy"
    assert svc.calls[0]["truth_verified"] is True
    assert svc.calls[0]["heartbeat_age_sec"] is None
    assert svc.calls[0]["api_failure_count"] == 0


def test_truth_none_when_no_blob():
    r = OpsReliabilityRunner(FakeService(), repository=FakeRepo(truth=None))
    assert r._truth_verified() is None

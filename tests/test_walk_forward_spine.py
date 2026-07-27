from __future__ import annotations
from sigforge.application.walk_forward_spine import WalkForwardSpineRunner


def test_disabled_returns_empty_report():
    r = WalkForwardSpineRunner(spine_runner_factory=None, walk_forward_spine_v0=False)
    rep = r.run([], symbol='BTC/USDT')
    assert rep.passed is False and rep.windows == []


def test_enabled_uses_factory():
    calls: list = []
    class FakeRunner:
        def run_bar(self, b):
            calls.append(b)
            return {'filled': True, 'pnl': 1.0}
    r = WalkForwardSpineRunner(spine_runner_factory=FakeRunner, walk_forward_spine_v0=True)
    bars = [{'close': 100 + i} for i in range(200)]
    rep = r.run(bars, train_size=100, test_size=50, step=50)
    assert len(rep.windows) >= 1 and len(calls) > 0

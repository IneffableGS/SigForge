from __future__ import annotations
from types import SimpleNamespace
from sigforge.workflow.nodes.alpha_gate import _check_research_trust


class FakeCtx:
    def __init__(self, research=None):
        self.research = research
        self.symbol = 'BTC/USDT'
        self.stop_requested = False


def _r(**kw):
    return SimpleNamespace(**kw)


def test_flag_off_passes():
    ctx = FakeCtx(research=_r(assumptions=[], live_gap='', data_period=''))
    assert _check_research_trust(ctx, {'research_trust_v0': False}) == []


def test_no_research_passes():
    assert _check_research_trust(FakeCtx(), {'research_trust_v0': True}) == []


def test_missing_assumptions_blocked():
    ctx = FakeCtx(research=_r(assumptions=[], live_gap='x', data_period='2024/2026'))
    r = _check_research_trust(ctx, {'research_trust_v0': True})
    assert any('assumptions' in x for x in r)


def test_missing_live_gap_blocked():
    ctx = FakeCtx(research=_r(assumptions=['ok'], live_gap='', data_period='2024/2026'))
    r = _check_research_trust(ctx, {'research_trust_v0': True})
    assert any('live_gap' in x for x in r)


def test_all_filled_passes():
    ctx = FakeCtx(research=_r(assumptions=['no slip'], live_gap='x', data_period='2024/2026'))
    assert _check_research_trust(ctx, {'research_trust_v0': True}) == []

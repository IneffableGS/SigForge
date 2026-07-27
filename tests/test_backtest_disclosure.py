from __future__ import annotations
from sigforge.contracts.backtest_disclosure import BacktestDisclosure


def _full(**kw) -> BacktestDisclosure:
    base = dict(assumptions=['no slippage'], live_gap='zero slippage vs real',
                slippage_model='zero', funding_included=False,
                partial_fill_model='full', data_period='2024/2026')
    base.update(kw)
    return BacktestDisclosure(**base)


def test_trust_label_unverified_when_empty_assumptions():
    d = _full(assumptions=[])
    assert d.trust_label() == 'UNVERIFIED'


def test_trust_label_indicative_when_filled_no_wf():
    d = _full(walk_forward_passed=None)
    assert d.trust_label() == 'INDICATIVE'


def test_trust_label_trusted_when_wf_passed():
    d = _full(walk_forward_passed=True)
    assert d.trust_label() == 'TRUSTED'


def test_trust_label_indicative_when_wf_false():
    d = _full(walk_forward_passed=False)
    assert d.trust_label() == 'INDICATIVE'


def test_trust_label_unverified_empty_live_gap():
    d = _full(live_gap='')
    assert d.trust_label() == 'UNVERIFIED'


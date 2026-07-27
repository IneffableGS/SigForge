from __future__ import annotations

from sigforge.contracts.intent import IntentType
from sigforge.layer5_execution.risk.guard import RiskGuard


class FakeEngine:
    def pre_check(self, intent, ctx):
        raise AssertionError("not reached in these tests")


def _intent(intent_type):
    class I:
        pass

    i = I()
    i.intent_type = intent_type
    return i


def _guard(provider):
    return RiskGuard(FakeEngine(), ops_block_open_provider=provider)


def test_block_open_denies_open_long():
    g = _guard(lambda: True)
    hits = g._ops_block_open_hits(_intent(IntentType.OPEN_LONG))
    assert hits and "OPS_BLOCK_OPEN" in hits[0]


def test_block_open_allows_close():
    g = _guard(lambda: True)
    assert g._ops_block_open_hits(_intent(IntentType.CLOSE)) == []


def test_provider_false_no_hit():
    g = _guard(lambda: False)
    assert g._ops_block_open_hits(_intent(IntentType.OPEN_LONG)) == []


def test_no_provider_no_hit():
    g = _guard(None)
    assert g._ops_block_open_hits(_intent(IntentType.OPEN_LONG)) == []


def test_provider_raises_swallowed():
    def boom():
        raise RuntimeError("x")

    g = _guard(boom)
    assert g._ops_block_open_hits(_intent(IntentType.OPEN_LONG)) == []

"""I6: seam delegates to the canonical producer; REJECT never persists (offline)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.strategy_decision_seam import (
    StrategyDecisionSeamError,
    orchestrate_strategy_decision,
)


class _Store:
    def __init__(self) -> None:
        self.saved: list = []
        self.find_calls: int = 0

    def find_by_id(self, decision_id: str):
        self.find_calls += 1
        for item in self.saved:
            if getattr(item, "strategy_decision_id", None) == decision_id:
                return item
        raise KeyError(decision_id)


def _content(action: str = "ENTER", decision_id: str = "") -> SimpleNamespace:
    return SimpleNamespace(action=action, strategy_decision_id=decision_id)


def test_reject_short_circuits_without_store_touch() -> None:
    store = _Store()
    content = _content(action="REJECT")
    out = orchestrate_strategy_decision(
        content, authority=None, candidate=None, certification_decision=None,
        strategy_definition=None, strategy_decision_store=store,
        foundation_resolver=None, canonical_adapter=None, symbol="SOL/USDT",
)
    assert out is content
    assert store.saved == [] and store.find_calls == 0


def test_non_reject_delegates_and_reads_back(monkeypatch: pytest.MonkeyPatch) -> None:
    import sigforge.application.strategy_decision_seam as seam
    persisted = _content(action="ENTER", decision_id="d1")
    monkeypatch.setattr(seam, "produce_canonical_strategy_decision", lambda *a, **k: persisted)
    store = _Store()
    store.saved.append(persisted)
    out = orchestrate_strategy_decision(
        _content(), authority=None, candidate=None, certification_decision=None,
        strategy_definition=None, strategy_decision_store=store,
        foundation_resolver=None, canonical_adapter=None, symbol="SOL/USDT",
)
    assert out is persisted
    assert store.find_calls == 1


def test_readback_mismatch_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    import sigforge.application.strategy_decision_seam as seam
    persisted = _content(action="ENTER", decision_id="d1")
    monkeypatch.setattr(seam, "produce_canonical_strategy_decision", lambda *a, **k: persisted)
    with pytest.raises(StrategyDecisionSeamError):
        orchestrate_strategy_decision(
            _content(), authority=None, candidate=None, certification_decision=None,
            strategy_definition=None, strategy_decision_store=_Store(),
            foundation_resolver=None, canonical_adapter=None, symbol="SOL/USDT",
)


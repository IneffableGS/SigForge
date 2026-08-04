"""B1-I3 tests: Memory known_sources / known_contexts projection queries."""
from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import (
    build_memory_view,
    known_contexts,
    known_sources,
)


class TestKnownSources:
    def test_full_set_includes_all_statuses(self, tmp_path: Path):
        lifecycle = LifecycleLedger(tmp_path / "l.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        registry.update_status("H02", "killed", reason_primary="IC_BELOW_RANGE", evidence="x")
        memories = build_memory_view(registry)
        sources = known_sources(memories)
        for h in registry.all():
            assert h.source in sources
        assert len(sources) == len({h.source for h in registry.all()})

    def test_empty_memory(self):
        assert known_sources([]) == set()
        assert known_contexts([]) == set()

    def test_known_contexts_from_regimes(self, tmp_path: Path):
        lifecycle = LifecycleLedger(tmp_path / "l.db")
        registry = HypothesisRegistry(ledger=lifecycle)
        memories = build_memory_view(registry)
        contexts = known_contexts(memories)
        for h in registry.all():
            assert h.effective_regime in contexts
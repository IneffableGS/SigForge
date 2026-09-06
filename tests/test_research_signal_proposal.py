"""Task 1: IntentSource.RESEARCH_ADVISORY exists."""

from __future__ import annotations

from sigforge.contracts.intent_source import IntentSource


def test_research_advisory_source_exists():
    assert IntentSource.RESEARCH_ADVISORY == "RESEARCH_ADVISORY"

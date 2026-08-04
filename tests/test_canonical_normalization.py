"""Tests for canonical evaluation layer (ADR-EP1 #2 / AD-2) — I5."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.canonical import canonical_ic_value, canonicalize_ic_series


class TestCanonicalIcValue:
    def test_long_unchanged(self):
        assert canonical_ic_value(-0.03, "long") == -0.03
        assert canonical_ic_value(0.05, "long") == 0.05

    def test_short_negated(self):
        assert canonical_ic_value(-0.03, "short") == 0.03
        assert canonical_ic_value(0.03, "short") == -0.03

    def test_neutral_unchanged(self):
        assert canonical_ic_value(-0.03, "neutral") == -0.03

    def test_invalid_direction_rejected(self):
        with pytest.raises(ValueError):
            canonical_ic_value(0.1, "sideways")


class TestCanonicalizeIcSeries:
    def test_short_series_negated(self):
        ics = [-0.05, -0.04, -0.06, -0.03, -0.05]
        normalized = canonicalize_ic_series(ics, "short")
        assert normalized == [0.05, 0.04, 0.06, 0.03, 0.05]

    def test_original_series_preserved(self):
        ics = [-0.05, -0.04, -0.06]
        canonicalize_ic_series(ics, "short")
        # original evidence is NOT mutated (memory keeps the raw series)
        assert ics == [-0.05, -0.04, -0.06]

    def test_long_identity(self):
        ics = [0.01, 0.02, 0.03]
        assert canonicalize_ic_series(ics, "long") == ics

    def test_neutral_identity(self):
        ics = [0.01, -0.02, 0.03]
        assert canonicalize_ic_series(ics, "neutral") == ics

    def test_invalid_direction_rejected(self):
        with pytest.raises(ValueError):
            canonicalize_ic_series([0.1], "sideways")

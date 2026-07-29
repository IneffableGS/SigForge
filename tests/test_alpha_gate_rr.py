from __future__ import annotations

from sigforge.core.config.settings import AlphaSettings


def test_rr_defaults():
    s = AlphaSettings()
    assert s.rr_gate_enabled is False
    assert s.min_rr_ratio == 1.5

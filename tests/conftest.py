"""Shared pytest hooks."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _guard_timesfm_weight_load(request, monkeypatch):
    """Prevent loading 200M TimesFM weights during routine unit tests (OOM on Windows)."""
    if request.node.get_closest_marker("timesfm_integration"):
        return
    from sigforge.layer2_forecast.training import timesfm_inference as tfm

    monkeypatch.setattr(tfm, "_LOAD_ATTEMPTED", False)
    monkeypatch.setattr(tfm, "_RUNTIME", None)
    monkeypatch.setattr(tfm, "_LOAD_ERROR", None)

    def _skip_load(**_kwargs):
        tfm._LOAD_ERROR = "skipped in unit tests (use @pytest.mark.timesfm_integration)"
        return None

    monkeypatch.setattr(tfm, "_load_timesfm_runtime", _skip_load)

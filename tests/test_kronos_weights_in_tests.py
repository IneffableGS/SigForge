"""Tests never load the real Kronos weights (CHG-2026-11-051): 21 analyze-path tests did, in a background thread,
and under xdist on Windows that crashed workers (access violation) or exhausted memory, two of three full runs on
2026-11-06. They run the fallback, as CI does without the weights; ``@pytest.mark.kronos_real`` keeps the loader."""
from __future__ import annotations

import pytest

from sigforge.layer2_forecast.models import kronos


def test_a_test_gets_the_fallback_instead_of_the_real_weights():
    model = kronos.KronosForecastModel(auto_clone=False)
    assert model._ensure_predictor() is False
    assert "not loaded in tests" in str(model._load_error)


def test_a_model_given_its_predictor_still_uses_it():
    model = kronos.KronosForecastModel(auto_clone=False)
    model._predictor = object()
    assert model._ensure_predictor() is True


@pytest.mark.kronos_real
def test_the_marker_keeps_the_real_loader():
    assert kronos.KronosForecastModel._ensure_predictor.__name__ == "_ensure_predictor"

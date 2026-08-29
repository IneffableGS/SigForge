"""Offline tests for the independent verifier framework."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.research_data.verify import (  # noqa: E402
    compare_records,
    field_delta,
    run_independent,
)


def test_field_delta():
    assert field_delta(1.0, 1.0) == 0.0
    assert field_delta(1.0, 1.5) == pytest.approx(0.5)


def test_delta_detects_mismatch():
    problems = compare_records({"n": 10, "net": 1.0}, {"n": 10, "net": 1.5}, ["n", "net"])
    assert problems == ["net: delta=0.5 (runner=1.0 verifier=1.5)"]


def test_compare_none_vs_value_is_problem():
    problems = compare_records({"a": None}, {"a": 0.0}, ["a"])
    assert problems


def test_run_independent_problems_empty_when_equal():
    def producer():
        return {"n": 10, "net": 1.0}

    def verifier():
        return {"n": 10, "net": 1.0}

    out = run_independent(producer, verifier, ["n", "net"])
    assert out["problems"] == []
    assert out["verdict"] == "PASS"


def test_run_independent_problems_nonempty_when_differ():
    def producer():
        return {"n": 10, "net": 1.0}

    def verifier():
        return {"n": 10, "net": 2.0}

    out = run_independent(producer, verifier, ["n", "net"])
    assert out["problems"]
    assert out["verdict"] == "FAIL"

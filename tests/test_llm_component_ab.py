"""OI-27: scoring of the prospective LLM-component A/B records (no network)."""

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/research/llm_component_ab.py"


@pytest.fixture()
def ab(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("llm_component_ab_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "RECORDS", tmp_path / "records.jsonl")
    return module


def _row(batch, symbol, profile, bias, hours_ago=24, price=100.0):
    return {"batch": batch, "recorded_at": (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat(),
            "bar_ts_ms": 1_000_000_000_000, "price": price, "symbol": symbol, "profile": profile,
            "trace_id": "t", "bias": bias, "confidence": 0.6, "action": None, "horizon_hours": 12}


def test_scores_direction_against_the_realized_return_and_pairs_variants(ab, tmp_path, monkeypatch):
    rows = [
        _row("b1", "BTC/USDT", "analyze_fast", "bullish"), _row("b1", "BTC/USDT", "single_deep", "bearish"),
        _row("b2", "BTC/USDT", "analyze_fast", "bullish"), _row("b2", "BTC/USDT", "single_deep", "bullish"),
        _row("b3", "ETH/USDT", "analyze_fast", "neutral"), _row("b3", "ETH/USDT", "single_deep", "bullish"),
        _row("b4", "ETH/USDT", "analyze_fast", "bullish", hours_ago=1),  # horizon not reached yet
    ]
    ab.RECORDS.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr(ab, "_close_at", lambda symbol, at_ms: 110.0)  # +10% for everyone
    report = ab._evaluate(tmp_path / "report.json")
    assert report["scored"] == 6
    fast, deep = report["by_profile"]["analyze_fast"], report["by_profile"]["single_deep"]
    assert (fast["directional"], fast["hit_rate"]) == (2, 1.0)  # neutral is not a direction
    assert deep["hit_rate"] == pytest.approx(2 / 3)
    assert report["paired_mcnemar"]["only_fast_correct"] == 1  # b1: fast right, deep wrong
    assert report["paired_mcnemar"]["only_deep_correct"] == 0  # b3: fast neutral -> not paired


def test_exact_mcnemar(ab):
    assert ab._mcnemar_p(0, 0) is None
    assert ab._mcnemar_p(5, 5) == 1.0
    assert ab._mcnemar_p(0, 6) == pytest.approx(2 / 64)

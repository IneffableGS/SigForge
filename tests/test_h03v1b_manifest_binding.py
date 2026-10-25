"""v1b manifest explicit contract binding (minimal test).

Reads the run-root manifest only. No computation, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from tests.conftest import requires_local_data

# Verifies frozen research artifacts that exist only on the research machine.
pytestmark = requires_local_data("data/foundation_runs/h03-v1b")

ROOT = Path("data/foundation_runs/h03-v1b")

EXPECTED = {
    "hypothesis": "H03",
    "symbol": "SOLUSDT",
    "venue": "Binance Futures",
    "instrument": "USDT-margined perpetual",
    "timeframe": "1h",
    "price_field": "close",
    "fast_ma": "SMA20",
    "slow_ma": "SMA50",
    "event_semantics": "EVENT",
    "directions": ["LONG", "SHORT"],
    "regime_type": "PIT_MOMENTUM_TRENDING",
    "momentum_lookback": 25,
    "momentum_threshold": 0.02,
    "horizon": 9,
    "label_version": "pit_momentum_25_002",
}


def _manifest():
    return json.loads((ROOT / "run_manifest.json").read_text(encoding="utf-8"))


def test_contract_explicitly_bound():
    contract = _manifest()["contract"]
    for key, value in EXPECTED.items():
        assert contract[key] == value, key


def test_event_conditions_explicit():
    contract = _manifest()["contract"]
    assert "fast[t-1] <= slow[t-1]" in contract["event_long_condition"]
    assert "fast[t] > slow[t]" in contract["event_long_condition"]
    assert "fast[t-1] >= slow[t-1]" in contract["event_short_condition"]
    assert "fast[t] < slow[t]" in contract["event_short_condition"]


def test_timestamps_explicit():
    ts = _manifest()["contract"]["timestamps"]
    assert ts["signal_ts"] and ts["label_ts"] and ts["entry_ts"]
    assert ts["forward_start"] == "entry_ts"


def test_run_id_unchanged():
    assert _manifest()["research_run_id"].startswith("204d74ee")
    assert _manifest()["admission"].startswith("ELIGIBLE")

"""Focused slice: H03 Tier-1 market profile mapping (offline, no window)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application.h03_research_market_profile import (
    H03MarketProfileError,
    assert_h03_symbol,
    h03_canonical_symbol,
    h03_ccxt_symbol,
    h03_market_profile,
)


def test_canonical_to_ccxt_exact() -> None:
    assert h03_ccxt_symbol("SOLUSDT") == "SOL/USDT"


def test_ccxt_to_canonical_exact() -> None:
    assert h03_canonical_symbol("SOL/USDT") == "SOLUSDT"


def test_either_form_asserts_to_canonical() -> None:
    assert assert_h03_symbol("SOLUSDT") == "SOLUSDT"
    assert assert_h03_symbol("SOL/USDT") == "SOLUSDT"


def test_unknown_symbols_fail_closed() -> None:
    with pytest.raises(H03MarketProfileError):
        h03_ccxt_symbol("BTCUSDT")
    with pytest.raises(H03MarketProfileError):
        h03_canonical_symbol("BTC/USDT")
    with pytest.raises(H03MarketProfileError):
        assert_h03_symbol("SOLUSDT.P")
    with pytest.raises(H03MarketProfileError):
        assert_h03_symbol("")


def test_profile_matches_admission_tier1() -> None:
    admission = json.loads(
        Path("docs/research/H03-SOL-1H-V1/admission.json").read_text(encoding="utf-8")
    )
    profile = h03_market_profile()
    universe = admission["data_universe"]
    assert profile["research_unit_id"] == admission["research_unit_id"] == "H03-SOL-1H-V1"
    assert profile["symbol_canonical"] == universe["symbols"][0] == "SOLUSDT"
    assert profile["venue"] == universe["venue"] == "binance"
    assert profile["market"] == universe["market"] == "usdt-m-futures"
    assert profile["bar_timeframe_intent"] == universe["bar_timeframe_intent"] == "1h"
    assert profile["bar_semantics"] == universe["bar_semantics"] == "closed-candle"
    assert profile["timezone"] == universe["timezone"] == "UTC"
    assert profile["window_policy"] == universe["window_policy"]
    # no window dates, no Tier-2 smuggled into the profile
    assert "window_start" not in profile
    assert "window_end" not in profile
    assert "hypothesis_family_id" not in profile
    assert "evaluation_contract" not in profile
    assert "dataset_ref" not in profile

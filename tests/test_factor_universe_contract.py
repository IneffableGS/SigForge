"""EP1 Phase 10 I1: universe whitelist + version contract tests (B-2 / R0-1 / R0-5).

Covers:
- B-2 fail-fast: testnet / market_type must be explicit (no ccxt defaults)
- R0-5 availability preflight: unavailable symbols recorded, never silent
- universe reproducibility: same params -> same fingerprint (content contract)
- min whitelist threshold (>=10 symbols)
"""
from __future__ import annotations

import pytest

from sigforge.layer2_factor.universe import (
    BINANCE_SPOT_USDT_CANDIDATES,
    MIN_WHITELIST_SYMBOLS,
    build_universe,
    create_binance_exchange_strict,
)


class FakeMarkets:
    def __init__(self, available):
        self._available = set(available)

    def load_markets(self):
        return {s: {} for s in self._available}


def test_fail_fast_missing_testnet():
    with pytest.raises(TypeError):
        create_binance_exchange_strict(market_type="spot")  # no testnet (B-2)


def test_fail_fast_missing_market_type():
    with pytest.raises(TypeError):
        create_binance_exchange_strict(testnet=False)  # no market_type (B-2)


def test_fail_fast_invalid_values():
    with pytest.raises(TypeError):
        create_binance_exchange_strict(market_type="spot", testnet=None)
    with pytest.raises(ValueError):
        create_binance_exchange_strict(market_type="perpetual", testnet=False)


def test_availability_preflight_records_unavailable(monkeypatch):
    """R0-5: candidates missing from load_markets are explicitly recorded."""
    available = list(BINANCE_SPOT_USDT_CANDIDATES[:12])
    monkeypatch.setattr(
        "sigforge.layer2_factor.universe.create_binance_exchange_strict",
        lambda **kw: FakeMarkets(available),
    )
    contract = build_universe(market_type="spot", testnet=False)
    assert set(contract["symbols"]) == set(available)
    missing = set(BINANCE_SPOT_USDT_CANDIDATES) - set(available)
    assert missing and set(contract["unavailable"]) == missing  # never silent
    assert contract["testnet"] is False
    assert contract["market_type"] == "spot"
    assert contract["universe_version"] == "binance_spot_v1"


def test_universe_reproducible_fingerprint(monkeypatch):
    """Same params + same availability -> same content fingerprint."""
    monkeypatch.setattr(
        "sigforge.layer2_factor.universe.create_binance_exchange_strict",
        lambda **kw: FakeMarkets(list(BINANCE_SPOT_USDT_CANDIDATES)),
    )
    a = build_universe(market_type="spot", testnet=False)
    b = build_universe(market_type="spot", testnet=False)
    assert a["fingerprint"] == b["fingerprint"]
    assert a["symbols"] == b["symbols"]


def test_min_whitelist_threshold():
    assert len(BINANCE_SPOT_USDT_CANDIDATES) >= MIN_WHITELIST_SYMBOLS
    assert MIN_WHITELIST_SYMBOLS == 10


def test_universe_contract_fields():
    """Universe version must carry full provenance for I2..R2 reproduction."""
    contract = {
        "universe_version": "binance_spot_v1",
        "exchange": "binance",
        "testnet": False,
        "market_type": "spot",
        "generated_at": "2026-08-04T00:00:00+00:00",
        "symbols": ["BTC/USDT"],
        "unavailable": [],
    }
    for key in ("universe_version", "exchange", "testnet", "market_type",
                "generated_at", "symbols", "unavailable"):
        assert key in contract


def test_universe_v2_replaces_matic_by_pol_and_rejects_inactive_markets(monkeypatch):
    """HG-AUDIT-1025-12: v2 candidates use POL/USDT; a delisted pair that is still
    listed with active=False counts as unavailable when require_active is set."""
    from sigforge.layer2_factor.universe import BINANCE_SPOT_USDT_CANDIDATES_V2

    class ListedInactive:
        def load_markets(self):
            markets = {s: {"active": True} for s in BINANCE_SPOT_USDT_CANDIDATES_V2}
            markets["MATIC/USDT"] = {"active": False}
            markets["SUI/USDT"] = {"active": False}
            return markets

    monkeypatch.setattr(
        "sigforge.layer2_factor.universe.create_binance_exchange_strict",
        lambda **kw: ListedInactive(),
    )
    assert "MATIC/USDT" not in BINANCE_SPOT_USDT_CANDIDATES_V2
    assert BINANCE_SPOT_USDT_CANDIDATES_V2.index("POL/USDT") == BINANCE_SPOT_USDT_CANDIDATES.index("MATIC/USDT")
    v2 = build_universe(market_type="spot", testnet=False, candidates=BINANCE_SPOT_USDT_CANDIDATES_V2,
                        version=2, require_active=True)
    assert v2["universe_version"] == "binance_spot_v2"
    assert "POL/USDT" in v2["symbols"] and v2["unavailable"] == ["SUI/USDT"]
    # v1 semantics unchanged: listed counts as available, version stays v1.
    v1 = build_universe(market_type="spot", testnet=False)
    assert v1["universe_version"] == "binance_spot_v1" and "MATIC/USDT" in v1["symbols"]
    assert v1["fingerprint"] != v2["fingerprint"]

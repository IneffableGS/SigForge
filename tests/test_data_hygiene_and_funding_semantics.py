"""Isolated unit tests for read-only data hygiene (tradable_mask) and funding semantics."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pytest

from sigforge.contracts.funding_semantics import (
    FundingCoverageStatus,
    FundingStatus,
    summarize_book_funding_coverage,
    summarize_funding_window,
)
from sigforge.layer7_evolution.research.data_hygiene import (
    KNOWN_SYMBOL_REUSE_EXCLUSIONS,
    build_tradable_mask,
    load_tradable_daily_bars,
)

HOUR_MS = 3_600_000


def test_build_tradable_mask_explicit_exclusions_and_counts() -> None:
    closes = {
        "BTCUSDT": [50000.0, 51000.0, 52000.0, 53000.0],
        "PUMPUSDT": [1.0, 1.0, 1.2, 1.3],
        "ANTUSDT": [5.0, 5.1, 5.2, 5.3],
        "NUUSDT": [0.5, 0.6, 0.7, 0.8],
        "TSLAUSDT": [200.0, 205.0, 210.0, 215.0],
        "BADCLOSE": [10.0, 0.0, float("nan"), 11.0],
    }
    volumes = {
        "BTCUSDT": [1e9, 1.1e9, 1.2e9, 1.3e9],
        "PUMPUSDT": [0.0, float("nan"), 5e6, 6e6],  # 2 pre-listing zero/null volume bars
        "ANTUSDT": [1e6, 1e6, 1e6, 1e6],
        "NUUSDT": [1e6, 1e6, 1e6, 1e6],
        "TSLAUSDT": [1e7, 1e7, 1e7, 1e7],
        "BADCLOSE": [1e6, 1e6, 1e6, 1e6],
    }
    contract_types = {
        "BTCUSDT": ("PERPETUAL", "COIN"),
        "PUMPUSDT": ("PERPETUAL", "COIN"),
        "TSLAUSDT": ("TRADIFI_PERPETUAL", "EQUITY"),
    }

    masks, summary = build_tradable_mask(
        closes,
        volumes_by_symbol=volumes,
        contract_types=contract_types,
    )
    assert summary.total_rows_scanned == 24
    assert summary.excluded_reuse_symbols == ("ANTUSDT", "NUUSDT")
    assert summary.excluded_reuse_symbol_rows == 8
    assert summary.excluded_non_crypto_symbols == ("TSLAUSDT",)
    assert summary.excluded_non_crypto_rows == 4
    assert summary.excluded_zero_or_null_volume_rows == 2
    assert summary.excluded_invalid_close_rows == 2
    assert summary.tradable_rows == 8
    assert summary.total_excluded_rows() == 16
    assert summary.symbols_retained == 3

    assert masks["BTCUSDT"].tolist() == [True, True, True, True]
    assert masks["PUMPUSDT"].tolist() == [False, False, True, True]
    assert masks["ANTUSDT"].tolist() == [False, False, False, False]
    assert masks["NUUSDT"].tolist() == [False, False, False, False]
    assert masks["TSLAUSDT"].tolist() == [False, False, False, False]
    assert masks["BADCLOSE"].tolist() == [True, False, False, True]
    assert summary.to_dict()["stat_kind"] == "EXPLORATORY"
    assert summary.reason_counts()["zero_or_null_volume"] == 2
    assert KNOWN_SYMBOL_REUSE_EXCLUSIONS == frozenset({"ANTUSDT", "NUUSDT"})


def test_load_tradable_daily_bars_read_only_full_and_minimal_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "research" / "universe100" / "perp_daily.db"
    db_path.parent.mkdir(parents=True)

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE contract_types (symbol TEXT, contract_type TEXT, underlying_type TEXT)"
        )
        conn.execute(
            "CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)"
        )
        conn.executemany(
            "INSERT INTO contract_types VALUES (?, ?, ?)",
            [
                ("BTCUSDT", "PERPETUAL", "COIN"),
                ("PUMPUSDT", "PERPETUAL", "COIN"),
                ("XAUUSDT", "TRADIFI_PERPETUAL", "COMMODITY"),
            ],
        )
        conn.executemany(
            "INSERT INTO daily_bars VALUES (?, ?, ?, ?)",
            [
                ("BTCUSDT", "2025-01-01", 90000.0, 2e9),
                ("BTCUSDT", "2025-01-02", 91000.0, 2.1e9),
                ("PUMPUSDT", "2025-01-01", 1.0, 0.0),
                ("PUMPUSDT", "2025-01-02", 1.1, None),
                ("PUMPUSDT", "2025-01-03", 1.2, 5e6),
                ("ANTUSDT", "2025-01-01", 5.0, 1e6),
                ("XAUUSDT", "2025-01-01", 2600.0, 1e8),
                ("FOOTBALLUSDT", "2025-01-01", 10.0, 1e6),
            ],
        )
        conn.commit()

    before_bytes = db_path.read_bytes()
    loaded = load_tradable_daily_bars(tmp_path, include_mask=True)
    assert db_path.read_bytes() == before_bytes  # Strictly read-only, zero DB mutation

    assert set(loaded.closes) == {"BTCUSDT", "PUMPUSDT"}
    assert loaded.closes["PUMPUSDT"] == {"2025-01-03": 1.2}
    assert loaded.hygiene.excluded_zero_or_null_volume_rows == 2
    assert loaded.hygiene.excluded_reuse_symbols == ("ANTUSDT",)
    assert set(loaded.hygiene.excluded_non_crypto_symbols) == {"XAUUSDT", "FOOTBALLUSDT"}
    assert loaded.hygiene.volume_column_checked is True
    assert loaded.tradable_mask is not None
    assert loaded.tradable_mask["PUMPUSDT"]["2025-01-01"] is False
    assert loaded.tradable_mask["PUMPUSDT"]["2025-01-03"] is True

    # Minimal schema without quote_volume / contract_types degrades transparently
    min_root = tmp_path / "minimal"
    min_db = min_root / "research" / "universe100" / "perp_daily.db"
    min_db.parent.mkdir(parents=True)
    with sqlite3.connect(min_db) as conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL)")
        conn.executemany(
            "INSERT INTO daily_bars VALUES (?, ?, ?)",
            [("ETHUSDT", "2025-01-01", 3000.0), ("ANTUSDT", "2025-01-01", 5.0)],
        )
        conn.commit()
    loaded_min = load_tradable_daily_bars(min_root)
    assert loaded_min.hygiene.volume_column_checked is False
    assert set(loaded_min.closes) == {"ETHUSDT"}
    assert loaded_min.hygiene.excluded_reuse_symbols == ("ANTUSDT",)


def test_funding_semantics_inferred_interval_source_and_mixed_partial_missing() -> None:
    t0 = 1_735_689_600_000  # 2025-01-01 00:00:00 UTC
    # Mixed 4h & 8h settlement spacing
    mixed_settle = [
        (t0, 0.0001),
        (t0 + 4 * HOUR_MS, 0.0002),
        (t0 + 12 * HOUR_MS, 0.0001),
    ]
    ws = summarize_funding_window(mixed_settle, t0, t0 + 24 * HOUR_MS)
    assert ws.status is FundingStatus.OBSERVED
    assert ws.interval_status is FundingStatus.MIXED_INTERVAL
    assert ws.funding_interval_source == "inferred"
    assert ws.to_dict()["funding_interval_source"] == "inferred"
    assert ws.total_rate == pytest.approx(0.0004)

    # Missing funding must NOT silently pretend to be 0.0
    ws_miss = summarize_funding_window([], t0, t0 + 24 * HOUR_MS)
    assert ws_miss.status is FundingStatus.MISSING
    assert ws_miss.total_rate is None
    assert ws_miss.missing_data_fallback_zero is True
    assert ws_miss.funding_interval_source == "inferred"

    periods = [{"day": "2025-01-01", "weights": {"BTCUSDT": 0.5, "MISSINGUSDT": -0.5}}]
    cov = summarize_book_funding_coverage(periods, {"BTCUSDT": mixed_settle})
    assert cov["status"] == str(FundingCoverageStatus.PARTIAL_MISSING)
    assert cov["missing_slots"] == 1
    assert cov["mixed_interval_slots"] == 1
    assert cov["funding_interval_source"] == "inferred"
    assert cov["has_silent_zero_fallback"] is True
    assert cov["schema_mutation"] is False
    assert cov["missing_symbols_sample"] == ["MISSINGUSDT"]

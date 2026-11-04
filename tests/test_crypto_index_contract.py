"""The crypto 20 index contract file: write, verify, read the month in force."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from sigforge.layer0_universe.crypto_index import (
    IndexContractError,
    IndexMonth,
    IndexRule,
    load_index_contract,
    month_view,
    perp_spot_symbol,
    write_index_contract,
)

RULE = IndexRule()


def _history():
    return [IndexMonth(month=m, members=("BTCUSDT", "ETHUSDT"), core=("BTCUSDT",), watch=("SOLUSDT",),
                       collection=("BTCUSDT", "ETHUSDT", "SOLUSDT"), ranks={"BTCUSDT": 1, "ETHUSDT": 2, "SOLUSDT": 3},
                       flags=("UNDERFILLED",)) for m in ("2026-10", "2026-11")]


def test_round_trip_and_month_in_force(tmp_path):
    path = tmp_path / "idx.json"
    write_index_contract(path, _history(), RULE, generated_at="2026-11-04T00:00:00+00:00", sources={"x": "y"},
                         perp_symbols={"PEPEUSDT": "1000PEPEUSDT"})
    contract = load_index_contract(path)
    assert contract.rule == RULE
    assert contract.perp_symbol("PEPEUSDT") == "1000PEPEUSDT" and contract.perp_symbol("BTCUSDT") == "BTCUSDT"
    view = month_view(contract, datetime(2026, 11, 4, 9, tzinfo=timezone.utc))
    assert (view.month, view.core, view.members) == ("2026-11", ("BTCUSDT",), ("BTCUSDT", "ETHUSDT"))
    assert contract.latest.month == "2026-11"


def test_tampered_contract_is_rejected(tmp_path):
    path = tmp_path / "idx.json"
    write_index_contract(path, _history(), RULE, generated_at="2026-11-04T00:00:00+00:00", sources={})
    body = json.loads(path.read_text(encoding="utf-8"))
    body["months"][0]["members"].append("DOGEUSDT")
    path.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(IndexContractError):
        load_index_contract(path)


def test_missing_month_and_missing_file_raise(tmp_path):
    path = tmp_path / "idx.json"
    write_index_contract(path, _history(), RULE, generated_at="2026-11-04T00:00:00+00:00", sources={})
    with pytest.raises(IndexContractError):
        month_view(load_index_contract(path), datetime(2026, 12, 1, tzinfo=timezone.utc))
    with pytest.raises(IndexContractError):
        load_index_contract(tmp_path / "absent.json")


@pytest.mark.parametrize("perp,spot", [("BTCUSDT", "BTCUSDT"), ("1000PEPEUSDT", "PEPEUSDT"),
                                       ("1000000MOGUSDT", "MOGUSDT"), ("1MBABYDOGEUSDT", "BABYDOGEUSDT")])
def test_perp_symbols_map_to_spot(perp, spot):
    assert perp_spot_symbol(perp) == spot


def test_a_perp_whose_spot_ticker_keeps_the_multiplier_maps_to_itself():
    # spot lists 1000SATSUSDT itself; stripping would invent SATSUSDT
    assert perp_spot_symbol("1000SATSUSDT", spot_symbols={"1000SATSUSDT", "BTCUSDT"}) == "1000SATSUSDT"
    assert perp_spot_symbol("1000PEPEUSDT", spot_symbols={"PEPEUSDT"}) == "PEPEUSDT"
    assert perp_spot_symbol("1000XYZUSDT", spot_symbols={"BTCUSDT"}) is None  # no spot pair at all

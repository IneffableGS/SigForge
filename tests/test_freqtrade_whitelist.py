import json

import pytest

from sigforge.application.factory import build_app
from sigforge.layer2_factor.schema import FactorRow
from sigforge.layer5_execution.bridge.whitelist import (
    build_whitelist_snapshot,
    intent_allowed_by_whitelist,
    load_whitelist,
    save_whitelist,
    symbol_to_ft_pair,
    sync_freqtrade_config_pairs,
    sync_whitelist_from_rows,
)


def test_symbol_to_ft_pair_swap():
    assert symbol_to_ft_pair("BTC/USDT", market_type="swap") == "BTC/USDT:USDT"


def test_build_and_load_whitelist(tmp_path):
    rows = [
        FactorRow(symbol="BTC/USDT", factors={"return_7d": 0.2}, composite_score=0.5),
        FactorRow(symbol="ETH/USDT", factors={"return_7d": 0.1}, composite_score=0.3),
    ]
    snapshot = build_whitelist_snapshot(
        rows,
        profile="live_alpha",
        timeframe="1h",
        max_positions=2,
    )
    path = tmp_path / "wl.json"
    save_whitelist(path, snapshot)
    loaded = load_whitelist(path)
    assert loaded is not None
    assert loaded.symbols == ["BTC/USDT", "ETH/USDT"]
    assert loaded.entries[0].pair == "BTC/USDT:USDT"


def test_intent_allowed_by_whitelist_blocks_open_only():
    snapshot = build_whitelist_snapshot(
        [FactorRow(symbol="BTC/USDT", factors={}, composite_score=0.1)],
        profile="live_alpha",
        timeframe="1h",
        max_positions=1,
    )
    assert intent_allowed_by_whitelist("open_long", "ETH/USDT", snapshot, enabled=True) is False
    assert intent_allowed_by_whitelist("open_long", "BTC/USDT", snapshot, enabled=True) is True
    assert intent_allowed_by_whitelist("close", "ETH/USDT", snapshot, enabled=True) is True


def test_sync_whitelist_from_rows(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    rows = [FactorRow(symbol="SOL/USDT", factors={}, composite_score=0.4)]
    snapshot = sync_whitelist_from_rows(sf, rows, profile="live_alpha", timeframe="1h")
    assert snapshot.entries[0].symbol == "SOL/USDT"
    loaded = load_whitelist(tmp_path / "data" / "freqtrade_whitelist.json")
    assert loaded is not None
    assert loaded.symbols == ["SOL/USDT"]


def test_sync_freqtrade_config_pairs(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    cfg_path = tmp_path / "ft.json"
    cfg_path.write_text(
        json.dumps({"max_open_trades": 2, "exchange": {"pair_whitelist": []}}),
        encoding="utf-8",
    )
    sf.settings = sf.settings.model_copy(
        update={
            "execution": sf.settings.execution.model_copy(
                update={
                    "freqtrade": sf.settings.execution.freqtrade.model_copy(
                        update={"config_path": str(cfg_path)},
                    )
                }
            )
        }
    )
    snapshot = build_whitelist_snapshot(
        [FactorRow(symbol="BTC/USDT", factors={}, composite_score=0.2)],
        profile="live_alpha",
        timeframe="1h",
        max_positions=1,
    )
    sync_freqtrade_config_pairs(sf, snapshot)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["exchange"]["pair_whitelist"] == ["BTC/USDT:USDT"]

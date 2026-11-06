"""Every consumer reads its symbols from the crypto 20 index contract (symbol standard,
CHG-2026-11-013) and fails closed without it."""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sigforge.api import binance_market_contracts as mc
from sigforge.layer0_universe.crypto_index import (
    CONTRACT_RELPATH,
    IndexContractError,
    IndexMonth,
    IndexRule,
    current_symbols,
    write_index_contract,
)

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)
CORE = tuple(f"C{i}USDT" for i in range(10))
MEMBERS = CORE + tuple(f"M{i}USDT" for i in range(10))
WATCH = ("W1USDT", "PEPEUSDT")


def write_fixture_contract(data_dir: Path) -> Path:
    month = IndexMonth(month="2026-11", members=MEMBERS, core=CORE, watch=WATCH,
                       collection=tuple(sorted(MEMBERS + WATCH)),
                       ranks={s: i + 1 for i, s in enumerate(MEMBERS + WATCH)})
    path = data_dir / CONTRACT_RELPATH
    write_index_contract(path, [month], IndexRule(), generated_at=NOW.isoformat(), sources={},
                         perp_symbols={"PEPEUSDT": "1000PEPEUSDT"})
    return path


def _script(rel: str):
    spec = importlib.util.spec_from_file_location(Path(rel).stem, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_current_symbols_by_part_and_venue(tmp_path):
    write_fixture_contract(tmp_path)
    assert current_symbols(tmp_path, part="core", now=NOW) == list(CORE)
    assert "1000PEPEUSDT" in current_symbols(tmp_path, part="collection", perp=True, now=NOW)
    with pytest.raises(IndexContractError):
        current_symbols(tmp_path / "nowhere", part="core", now=NOW)


def test_stream_collector_subscribes_the_20_members_and_fails_closed(tmp_path):
    # owner 2026-11-04: the paper account trades the whole index (H-LOWVOL-1W), so every member needs quotes
    streams = _script("scripts/ops/run_market_streams.py")
    write_fixture_contract(tmp_path)
    assert streams.universe_symbols(tmp_path, now=NOW) == list(MEMBERS)
    with pytest.raises(IndexContractError):
        streams.universe_symbols(tmp_path / "nowhere", now=NOW)


def test_derivatives_collect_the_collection_set_plus_frozen_unit_symbols(tmp_path):
    deriv = _script("scripts/ops/accumulate_derivatives.py")
    write_fixture_contract(tmp_path)
    (tmp_path / "universe").mkdir(exist_ok=True)
    (tmp_path / "universe" / "binance_spot_v2.json").write_text(
        json.dumps({"symbols": ["BTC/USDT", "C0/USDT"]}), encoding="utf-8")
    symbols = deriv.universe_symbols(tmp_path, now=NOW)
    assert "1000PEPEUSDT" in symbols and "BTCUSDT" in symbols and "W1USDT" in symbols
    assert len(symbols) == len(set(symbols))
    with pytest.raises(IndexContractError):
        deriv.universe_symbols(tmp_path / "nowhere", now=NOW)


def test_display_tiers_come_from_the_index(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "INDEX_CONTRACT_PATH", write_fixture_contract(tmp_path))
    cfg = mc.load_universe_tiers(now=NOW)
    assert cfg.tier6_symbols == frozenset(CORE)
    assert cfg.tier5_symbols == frozenset(MEMBERS)
    assert cfg.default_ticker_symbols == CORE and cfg.default_funding_symbols == CORE
    assert cfg.liquidity_min_quote_volume == 10_000_000  # thresholds stay in config/universe_tiers.yaml
    assert cfg.source.startswith("index:binance_index20_v1:2026-11")


def test_display_tiers_fail_closed_without_the_index(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "INDEX_CONTRACT_PATH", tmp_path / "absent.json")
    cfg = mc.load_universe_tiers(now=NOW)
    assert cfg.tier6_symbols == frozenset() and cfg.default_ticker_symbols == ()
    assert cfg.source.startswith("unavailable:index")


def test_no_hand_written_curated_lists_remain_in_the_tier_config():
    import yaml

    doc = yaml.safe_load((ROOT / "config/universe_tiers.yaml").read_text(encoding="utf-8"))
    assert not {"tier6_symbols", "tier5_symbols", "default_ticker_symbols", "default_funding_symbols"} & set(doc)


def test_collection_bases_cover_the_index_and_the_amended_units(tmp_path):
    from sigforge.layer0_universe.crypto_index import collection_bases

    write_fixture_contract(tmp_path)
    (tmp_path / "universe").mkdir(exist_ok=True)
    (tmp_path / "universe" / "binance_spot_v2.json").write_text(json.dumps({"symbols": ["BTC/USDT"]}), encoding="utf-8")
    bases = collection_bases(tmp_path, now=NOW)
    assert "PEPE" in bases and "BTC" in bases and "W1" in bases and len(bases) == len(set(bases))


def test_historical_symbol_constants_are_marked_and_unchanged():
    from sigforge.layer1_data.panel_symbols import PANEL_SYMBOLS
    from sigforge.layer2_factor.universe import BINANCE_SPOT_USDT_CANDIDATES_V2

    assert len(PANEL_SYMBOLS) == 19 and len(BINANCE_SPOT_USDT_CANDIDATES_V2) == 20  # reproducibility of past research
    for rel in ("src/sigforge/layer1_data/panel_symbols.py", "src/sigforge/layer2_factor/universe.py"):
        assert "crypto 20 index" in (ROOT / rel).read_text(encoding="utf-8"), rel

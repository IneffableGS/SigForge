"""LunarCrush / Arkham keyed snapshots (raw JSON kept, plan errors reported, never data)."""

import json
import sqlite3

import pytest

from sigforge.layer1_data.source_health import default_targets
from sigforge.layer1_data.sources import keyed_research_sources as krs


def test_lunarcrush_keeps_universe_coins_and_raw_payload(tmp_path):
    payload = {"data": [{"symbol": "btc", "galaxy_score": 71, "alt_rank": "3", "social_dominance": 21.5},
                        {"symbol": "PEPE", "galaxy_score": 50},
                        {"symbol": "ETH", "price": 4000}]}
    store = krs.KeyedSourceStore(tmp_path / "k.db")
    out = krs.sync_lunarcrush(store, lambda url, params: payload, ["BTC", "ETH"])
    assert out == {"rows": 2, "rows_with_social_fields": 1}  # ETH: market data only (free plan)
    with sqlite3.connect(store.path) as conn:
        rows = dict(conn.execute("SELECT symbol, galaxy_score FROM lunarcrush_coins").fetchall())
        raw = conn.execute("SELECT payload FROM lunarcrush_coins WHERE symbol='ETH'").fetchone()[0]
    assert rows == {"BTC": 71.0, "ETH": None} and json.loads(raw)["price"] == 4000


def test_arkham_totals_and_errors(tmp_path):
    def get(url, params):
        if "binance" in url:
            return {"totalBalance": {"ethereum": 1e10, "bitcoin": "2e10"}}
        if "coinbase" in url:
            return {"totalBalance": 5e9}
        raise TimeoutError("slow")

    store = krs.KeyedSourceStore(tmp_path / "k.db")
    out = krs.sync_arkham(store, get, entities=["binance", "coinbase", "okx"])
    assert out["rows"] == 2 and len(out["errors"]) == 1 and "okx" in out["errors"][0]
    with sqlite3.connect(store.path) as conn:
        totals = dict(conn.execute("SELECT entity, total_usd FROM arkham_entity_balances").fetchall())
    assert totals == {"binance": 3e10, "coinbase": 5e9}
    assert krs.arkham_total_usd({}) is None


def test_access_denied_stops_arkham_instead_of_storing(tmp_path):
    def denied(url, params):
        raise krs.AccessDenied("HTTP 402")

    store = krs.KeyedSourceStore(tmp_path / "k.db")
    with pytest.raises(krs.AccessDenied):
        krs.sync_arkham(store, denied, entities=["binance"])
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM arkham_entity_balances").fetchone()[0] == 0


def test_keyed_probes_exist_but_need_a_key():
    targets = {t.source_id: t for t in default_targets()}
    assert not targets["lunarcrush"].probed and not targets["arkham"].probed
    params, headers = targets["arkham"].request_parts("k")
    assert headers["API-Key"] == "k"
    assert targets["lunarcrush"].request_parts("k")[1]["Authorization"] == "Bearer k"

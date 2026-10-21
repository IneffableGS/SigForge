from __future__ import annotations

import pytest

from sigforge.layer2_factor.registry import ALL_FACTOR_IDS, FACTOR_SETS

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_app

API_KEY = "test-secret-key-0001"


def test_catalog_covers_exactly_the_registered_factors():
    from sigforge.layer2_factor.catalog import FACTOR_CATALOG

    assert set(FACTOR_CATALOG) == set(ALL_FACTOR_IDS)
    assert len(ALL_FACTOR_IDS) == 32


def test_catalog_category_matches_factor_sets():
    from sigforge.layer2_factor.catalog import FACTOR_CATALOG

    for fid, meta in FACTOR_CATALOG.items():
        assert meta.factor_id == fid
        assert fid in FACTOR_SETS[meta.category]


def test_catalog_entries_are_fully_populated():
    from sigforge.layer2_factor.catalog import FACTOR_CATALOG

    for meta in FACTOR_CATALOG.values():
        assert meta.description.strip()
        assert meta.formula.strip()
        assert meta.unit.strip()
        assert meta.inputs
        assert all(i.strip() for i in meta.inputs)


def test_catalog_wording_matches_compute_code():
    from sigforge.layer2_factor.catalog import FACTOR_CATALOG

    # _rsi: losses == 0 -> 1.0 if gains > 0 else 0.5
    assert "losses == 0" in FACTOR_CATALOG["rsi_14"].formula
    # defi_graph.defi_systemic_score: no chains -> 0.0; stablecoin fallback only
    # when chains exist but none carries a numeric tvl_change_7d_pct.
    defi = FACTOR_CATALOG["defi_systemic_score"].formula
    assert "无链数据时用" not in defi and "0.0" in defi
    # macro sentiment: news_macro_symbol snapshot; symbol sentiment: per-symbol snapshot.
    macro = FACTOR_CATALOG["macro_news_sentiment"]
    symbol = FACTOR_CATALOG["symbol_news_sentiment"]
    assert "news_macro_symbol" in macro.description + " ".join(macro.inputs)
    assert "同一快照" not in symbol.description
    assert "news_macro_symbol" not in symbol.description + " ".join(symbol.inputs)


def test_catalog_rows_sorted_by_factor_id():
    from sigforge.layer2_factor.catalog import catalog_rows

    rows = catalog_rows()
    ids = [r["factor_id"] for r in rows]
    assert ids == sorted(ids)
    assert len(rows) == len(ALL_FACTOR_IDS)
    assert isinstance(rows[0]["inputs"], list)


def _client(tmp_path, api_key):
    qf_app = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    return TestClient(create_app(qf_app, api_key=api_key))


def test_factor_registry_route_requires_key_and_lists_rows(tmp_path):
    client = _client(tmp_path, API_KEY)
    assert client.get("/factor/registry").status_code == 401
    resp = client.get("/factor/registry", headers={"X-API-Key": API_KEY})
    assert resp.status_code == 200
    body = resp.json()
    assert body["source"] == "layer2_factor.catalog"
    assert len(body["factors"]) == len(ALL_FACTOR_IDS)

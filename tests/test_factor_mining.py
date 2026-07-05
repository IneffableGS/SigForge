from __future__ import annotations

import pytest

gplearn = pytest.importorskip("gplearn")

from sigforge.layer2_factor.mining.gp import mine_gp_factors  # noqa: E402


def test_mine_gp_requires_panel(tmp_path):
    from sigforge.layer2_factor.store import FactorPanelStore

    store = FactorPanelStore(str(tmp_path / "panel.db"))
    results = mine_gp_factors(
        store,
        exchange="binance",
        base_factor_ids=["return_7d", "rsi_14"],
        horizon="4h",
        window_days=30,
    )
    assert results
    assert results[0].message

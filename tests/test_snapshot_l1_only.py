"""Task 7: additive l1-only snapshot mode for engineering spikes."""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.research.microstructure import MicrostructureStore
from sigforge.layer7_evolution.research.snapshot import (
    create_snapshot,
    load_snapshot_manifest,
)


def test_create_snapshot_l1_only(tmp_path) -> None:
    store = MicrostructureStore(tmp_path / "l1.db")
    store.ingest(
        [
            {
                "symbol": "BTC/USDT",
                "ts_ms": 1000,
                "best_bid": 100.0,
                "best_ask": 100.1,
                "source": "binance-ws:binance-usds-m-futures:book_ticker",
            }
        ]
    )
    snap = create_snapshot(
        snapshot_dir=tmp_path / "snap",
        label="spike-7d-engineering-only",
        l1_db=tmp_path / "l1.db",
        include_research_datasets=False,
    )
    assert "l1_book_ticker" in snap["datasets"]
    assert "sol_1h_klines" not in snap["datasets"]
    assert "fingerprint" in snap
    manifest = load_snapshot_manifest(tmp_path / "snap")
    assert manifest["fingerprint"] == snap["fingerprint"]
    assert not (tmp_path / "snap" / "sol_1h").exists()
    assert not (tmp_path / "snap" / "panel").exists()


def test_create_snapshot_l1_only_with_probe_and_audit(tmp_path) -> None:
    store = MicrostructureStore(tmp_path / "l1.db")
    store.ingest(
        [
            {
                "symbol": "BTC/USDT",
                "ts_ms": 1000,
                "best_bid": 100.0,
                "best_ask": 100.1,
                "source": "binance-ws:x",
            }
        ]
    )
    probe = {"manifest_id": "probe-1", "probes": {"BTC/USDT": [1000]}}
    cov = {"overall": "PASS"}
    snap = create_snapshot(
        snapshot_dir=tmp_path / "snap2",
        label="spike-7d-engineering-only",
        l1_db=tmp_path / "l1.db",
        probe_manifest=probe,
        coverage_audit=cov,
        include_research_datasets=False,
    )
    assert snap["datasets"]["l1_probe_manifest"]["sha256"]
    assert snap["datasets"]["l1_coverage_audit"]["sha256"]


def test_research_mode_requires_research_paths(tmp_path) -> None:
    with pytest.raises(ValueError, match="research"):
        create_snapshot(
            snapshot_dir=tmp_path / "snap3",
            label="must-fail",
            include_research_datasets=True,
        )

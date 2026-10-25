"""Slice 3 — SOLUSDT futures 1h dataset integrity (materialized real data).

Reads the materialized dataset only; never downloads, never synthesizes.
"""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    verify_dataset_identity,
)
from sigforge.layer2_factor.ma_crossover import detect_crossover_events
from tests.conftest import requires_local_data

# Verifies frozen research artifacts that exist only on the research machine.
pytestmark = requires_local_data("data/foundation_runs/h03-v1/dataset")

ROOT = Path("data/foundation_runs/h03-v1/dataset")


def _bars():
    return [json.loads(line) for line in
            (ROOT / "bars.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def test_dataset_present_and_monotonic():
    bars = _bars()
    assert len(bars) == 8000
    for row in bars:
        assert {"timestamp", "open", "high", "low", "close", "volume"} <= set(row)
    assert all(bars[i]["timestamp"] < bars[i + 1]["timestamp"]
               for i in range(len(bars) - 1))


def test_dataset_identity_verifies():
    manifest = json.loads((ROOT / "dataset_manifest.json").read_text(encoding="utf-8"))
    identity = build_dataset_identity(
        dataset_ref=manifest["dataset_ref"],
        files=["bars.jsonl"],
        lock_sha256=manifest["lock_sha256"],
        root=ROOT,
        dataset_window=manifest.get("dataset_window") or {},
        rows=manifest.get("rows", 0),
    )
    assert identity.files[0].sha256 == manifest["files"][0]["sha256"]
    ok, reasons = verify_dataset_identity(identity, root=ROOT)
    assert ok, reasons


def test_dataset_ref_carries_futures_market():
    manifest = json.loads((ROOT / "dataset_manifest.json").read_text(encoding="utf-8"))
    assert manifest["dataset_ref"].startswith("binance-futures-solusdt-1h-")


def test_fetch_provenance_present():
    prov = json.loads((ROOT / "fetch_provenance.json").read_text(encoding="utf-8"))
    assert prov["venue"] == "binance"
    assert prov["market_type"] == "future"
    assert prov["symbol"] == "SOL/USDT"
    assert prov["timeframe"] == "1h"
    assert prov["testnet"] is False
    assert prov["fetched_bars"] == 8000
    assert prov["monotonic"] is True


def test_event_population_symmetric_and_sufficient():
    bars = _bars()
    closes = [float(b["close"]) for b in bars]
    events = detect_crossover_events(closes, fast=20, slow=50)
    longs = [e for e in events if e.direction == 1]
    shorts = [e for e in events if e.direction == -1]
    assert len(longs) >= 50 and len(shorts) >= 50
    usable = [e for e in events if e.index + 1 + 9 < len(bars)]
    assert len([e for e in usable if e.direction == 1]) >= 50
    assert len([e for e in usable if e.direction == -1]) >= 50

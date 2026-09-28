"""Slice A — Canonical Research Entry (focused tests A-F).

Static bars are SYNTHETIC test-only scaffolding. Real-data proof: Test F
(live public klines) + the VS-02B 1000-bar real run. No orders, no venue
writes, no admission fabrication, no synthetic evidence.
"""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest

import json

from sigforge.application.canonical_research_entry import (
    ADMISSION_STATUS,
    CanonicalResearchEntryError,
    ResearchIntent,
    canonical_research_entry,
)
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource


def _synthetic_bars(n: int = 120) -> list[dict]:
    """SYNTHETIC test-only bars (never production input)."""
    bars = []
    price = 30000.0
    for i in range(n):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0,
                     "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    return bars


def _intent(tmp_path: Path, **overrides) -> ResearchIntent:
    values = dict(hypothesis_id="H03", symbol="BTC/USDT", timeframe="1h",
                  bars=120, run_root=tmp_path / "entry",
                  producer_identity="slice-a-test-v1")
    values.update(overrides)
    return ResearchIntent(**values)




def _req_file(tmp_path: Path) -> Path:
    """Test-only static requirement record (never production)."""
    path = tmp_path / "req.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "kind": "registry_research_requirement",
        "hypothesis_id": "H03",
        "declared_by": "slice-a-test",
        "declared_at": "2026-09-28",
        "declared_reason": "test-only static fixture scope",
        "requirement": {
            "requirement_id": "req-h03-test-v1",
            "research_unit_ref": "H03-direct-no-unit",
            "required_provider": "static_ohlcv",
            "required_ordering": "MONOTONIC_REQUIRED",
            "required_seal": "SEALED_REQUIRED",
            "required_provenance": True,
            "required_byte_identity": "BYTE_IDENTITY_REQUIRED",
            "required_replay_semantics": True,
            "gaps_tolerated": False,
            "tolerance_constraints": [],
        },
    }
    path.write_text(json.dumps(record, sort_keys=True) + chr(10), encoding="utf-8")
    return path



# Test A — canonical construction with correct provenance

def test_a_canonical_construction(tmp_path) -> None:
    entry = asyncio.run(canonical_research_entry(
        _intent(tmp_path), source=StaticOHLCVSource(bars=_synthetic_bars()),
        requirements_path=_req_file(tmp_path)))
    assert entry.run.research_run_id
    assert entry.sequence.is_canonical is True
    assert entry.dataset_ref.startswith("binance-spot-btcusdt-1h-")
    assert entry.manifest.dataset_ref == entry.dataset_ref
    assert entry.admission.admitted is True
    assert entry.admission.requirement_id == "req-h03-test-v1"
    assert entry.run.has_admission_binding is True
    assert (entry.run_root / "dataset" / "bars.jsonl").is_file()
    assert (entry.run_root / "replay_manifest.json").is_file()
    assert (entry.run_root / "no_unit_lock.json").is_file()


# Test B — invalid input fails closed (no pseudo-canonical run)

@pytest.mark.parametrize("overrides", [
    {"hypothesis_id": "HXX"},
    {"symbol": "BTCUSDT"},
    {"symbol": ""},
    {"timeframe": "15m"},
    {"bars": 10},
    {"bars": 5000},
])
def test_b_invalid_intent_rejected(tmp_path, overrides) -> None:
    with pytest.raises(CanonicalResearchEntryError):
        asyncio.run(canonical_research_entry(
            _intent(tmp_path, **overrides),
            source=StaticOHLCVSource(bars=_synthetic_bars())))
    assert not (tmp_path / "entry" / "dataset" / "bars.jsonl").is_file()


# Test C — identity determinism (same input -> same identities)

def test_c_identity_determinism(tmp_path) -> None:
    bars = _synthetic_bars()
    req_a = _req_file(tmp_path / "a")
    req_b = _req_file(tmp_path / "b")
    first = asyncio.run(canonical_research_entry(
        _intent(tmp_path / "a"), source=StaticOHLCVSource(bars=bars),
        requirements_path=req_a))
    second = asyncio.run(canonical_research_entry(
        _intent(tmp_path / "b"), source=StaticOHLCVSource(bars=bars),
        requirements_path=req_b))
    assert (first.dataset_identity.dataset_identity_fingerprint
            == second.dataset_identity.dataset_identity_fingerprint)
    assert first.run.research_run_id == second.run.research_run_id


# Test D — no synthetic contamination (import edges)

def test_d_no_synthetic_imports() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    tree = ast.parse((root / "application" / "canonical_research_entry.py").read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    forbidden = ("bench", "injected", "analyze", "trade_service", "workflow",
                 "shadow", "paper", "legacy_adapter", "freqtrade")
    assert [m for m in modules if any(t in m for t in forbidden)] == []


# Test E — boundary (no execution contact)

def test_e_no_execution_contact() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge"
    text = (root / "application" / "canonical_research_entry.py").read_text(encoding="utf-8")
    for token in ("C06", "C07", "C08", "execute_intent", "submit_order",
                  "REAL_TRADING_ELIGIBLE", "ResearchDataAdmission"):
        assert token not in text, token


# Test F — real-data smoke (live public klines, read-only, no orders)

def test_f_real_data_smoke(tmp_path) -> None:
    entry = asyncio.run(canonical_research_entry(_intent(tmp_path, bars=60)))
    assert entry.dataset_ref.startswith("binance-spot-btcusdt-1h-")
    assert entry.sequence.is_canonical is True
    assert (entry.run_root / "dataset" / "bars.jsonl").is_file()

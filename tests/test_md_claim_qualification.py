"""M-D — Evidence -> Claim -> Qualification (canonical orchestration).

Static bars are SYNTHETIC test-only scaffolding. Claim semantics untouched;
all verdicts come from the existing plane. No orders.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from sigforge.application.claim_plane_adapter import (
    PANEL_FACTOR_ID,
    assemble_claim_panel,
    claim_to_qualification,
    fetch_panel_bars,
    read_universe_fingerprint,
    run_claim,
)
from sigforge.application.research_foundation_run import (
    FoundationRunConfig,
    run_foundation,
)
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from tests.conftest import requires_local_data

SYMBOLS = ["BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT",
           "ADA/USDT", "DOGE/USDT", "AVAX/USDT", "LINK/USDT", "DOT/USDT"]


def _synthetic_bars(n: int = 120, *, seed: float = 30000.0) -> list[dict]:
    """SYNTHETIC test-only bars (never production input)."""
    bars = []
    price = seed
    for i in range(n):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0,
                     "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    return bars


def _req_file(directory: Path) -> Path:
    import json as _json
    Path(directory).mkdir(parents=True, exist_ok=True)
    path = Path(directory) / "req.jsonl"
    record = {
        "kind": "registry_research_requirement", "hypothesis_id": "H03",
        "declared_by": "md-test", "declared_at": "2026-09-28",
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
    path.write_text(_json.dumps(record, sort_keys=True) + chr(10), encoding="utf-8")
    return path


def _config(tmp_path: Path) -> FoundationRunConfig:
    return FoundationRunConfig(bars=120, ma_fast=5, ma_slow=10,
                               run_root=tmp_path / "run",
                               producer_identity="md-test-v1")


def _run(tmp_path: Path) -> dict:
    bars = _synthetic_bars()
    return asyncio.run(run_foundation(
        _config(tmp_path), bars=bars,
        source=StaticOHLCVSource(bars=bars),
        requirements_path=_req_file(tmp_path)))


def _claim_inputs(out: dict, tmp_path: Path):
    root = tmp_path / "run"
    manifest = json.loads((root / "run_manifest.json").read_text())
    record = json.loads((root / "evidence" / "alpha_evidence.json").read_text())["record"]
    return root, manifest, record


# M-D-1 — multi-symbol panel assembly (real structure, 10 symbols)

def test_panel_assembly_ten_symbols(tmp_path) -> None:
    symbols_bars = {s: _synthetic_bars() for s in SYMBOLS}
    db = assemble_claim_panel(symbols_bars=symbols_bars,
                              panel_db=tmp_path / "panel.db")
    assert db.is_file()
    import sqlite3
    with sqlite3.connect(str(db)) as conn:
        symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM factor_values")]
        factors = [r[0] for r in conn.execute("SELECT DISTINCT factor_id FROM factor_values")]
        count = conn.execute("SELECT COUNT(*) FROM factor_values").fetchone()[0]
    assert len(symbols) == 10
    assert factors == [PANEL_FACTOR_ID]
    assert count == 10 * (120 - 50)


# M-D-2 — full claim with real multi-symbol panel (plane decides honestly)

@requires_local_data("data/universe/binance_spot_v1.json")
def test_full_claim_multi_symbol_panel(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record = _claim_inputs(out, tmp_path)
    symbols_bars = {s: _synthetic_bars(seed=30000.0 + i * 1000.0) for i, s in enumerate(SYMBOLS)}
    panel_db = assemble_claim_panel(symbols_bars=symbols_bars,
                                    panel_db=root / "claim" / "panel10.db")
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=_synthetic_bars(),
                        falsifiable_ic_range=(-0.015, 0.015),
                        panel_db=panel_db)
    verdict = claimed["verdict"]
    assert verdict.status in ("CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED")
    assert verdict.status != "CLAIMED" or verdict.reason == "and_gates_passed"
    persisted = json.loads((root / "claim" / "verdict.json").read_text())
    assert persisted["status"] == verdict.status


# M-D-3 — nine-symbol panel honestly fails the panel gate

@requires_local_data("data/universe/binance_spot_v1.json")
def test_nine_symbol_panel_fails_closed(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record = _claim_inputs(out, tmp_path)
    symbols_bars = {s: _synthetic_bars() for s in SYMBOLS[:9]}
    panel_db = assemble_claim_panel(symbols_bars=symbols_bars,
                                    panel_db=root / "claim" / "panel9.db")
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=_synthetic_bars(),
                        falsifiable_ic_range=(-0.015, 0.015),
                        panel_db=panel_db)
    assert claimed["verdict"].status == "INSUFFICIENT"
    assert claimed["verdict"].reason == "panel_unavailable"


# M-D-4 — verdict feeds Qualification through existing producer only

@requires_local_data("data/universe/binance_spot_v1.json")
def test_verdict_to_qualification(tmp_path) -> None:
    out = _run(tmp_path)
    root, manifest, record = _claim_inputs(out, tmp_path)
    symbols_bars = {s: _synthetic_bars() for s in SYMBOLS}
    panel_db = assemble_claim_panel(symbols_bars=symbols_bars,
                                    panel_db=root / "claim" / "panel10.db")
    claimed = run_claim(run_root=root, manifest=manifest, evidence_record=record,
                        bars=_synthetic_bars(),
                        falsifiable_ic_range=(-0.015, 0.015),
                        panel_db=panel_db)
    qualification = claim_to_qualification(
        run_root=root, manifest=manifest, verdict=claimed["verdict"],
        evidence_identity_fp=out["evidence"]["identity"].evidence_identity_fingerprint,
        lock_sha=out["run"]["lock_sha"], producer_identity="md-test-v1")
    assert qualification.qualification_status in ("QUALIFIED", "NOT_QUALIFIED", "INSUFFICIENT")
    if claimed["verdict"].status != "CLAIMED":
        assert qualification.qualification_status != "QUALIFIED"
    assert (root / "claim" / "qualification.json").is_file()

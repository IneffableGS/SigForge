"""Slice 4 — H03 v1 canonical run binding (focused tests).

Synthetic bars are test-only scaffolding in tmp dirs (never production input).
"""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.application.canonical_research_entry import (
    ResearchIntent,
    build_entry_run,
)


def _bars(n: int = 120) -> list[dict]:
    out = []
    price = 100.0
    for i in range(n):
        price += 0.5 if i % 2 == 0 else -0.3
        out.append({"timestamp": 1700000000000 + i * 3600000,
                    "open": price - 0.2, "high": price + 0.3,
                    "low": price - 0.4, "close": price, "volume": 10.0})
    return out


def _dataset(tmp_path: Path, bars: list[dict], ref: str) -> dict:
    d = tmp_path / "run" / "dataset"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "bars.jsonl", "w", encoding="utf-8") as fh:
        for b in bars:
            fh.write(json.dumps(b, sort_keys=True) + "\n")
    return {"dataset_ref": ref,
            "bars_path": d / "bars.jsonl",
            "manifest": {"first_ts_ms": bars[0]["timestamp"],
                         "last_ts_ms": bars[-1]["timestamp"],
                         "bars": len(bars)}}


def _intent(tmp_path: Path) -> ResearchIntent:
    return ResearchIntent(
        hypothesis_id="H03",
        symbol="SOL/USDT",
        timeframe="1h",
        bars=120,
        run_root=tmp_path / "run",
        producer_identity="slice-4-test-v1",
    )


def test_replay_provider_default_preserved(tmp_path):
    bars = _bars()
    built = build_entry_run(dataset=_dataset(tmp_path, bars, "test-ref"),
                            run_root=tmp_path / "run",
                            intent=_intent(tmp_path), bars=bars,
                            provider_id="ccxt_ohlcv")
    assert built["manifest"].provider_id == "ccxt-binance-spot-public"
    assert built["run"].research_run_id


def test_replay_provider_override_for_futures(tmp_path):
    bars = _bars()
    built = build_entry_run(dataset=_dataset(tmp_path, bars, "test-ref"),
                            run_root=tmp_path / "run",
                            intent=_intent(tmp_path), bars=bars,
                            provider_id="ccxt_ohlcv",
                            replay_provider_id="ccxt-binance-futures-public")
    assert built["manifest"].provider_id == "ccxt-binance-futures-public"
    assert built["admission"].admitted
    assert built["requirement"].requirement_id == "req-h03-direct-v1"
    assert built["run"].has_admission_binding


def test_admission_eligible_on_clean_dataset(tmp_path):
    bars = _bars()
    built = build_entry_run(dataset=_dataset(tmp_path, bars, "test-ref"),
                            run_root=tmp_path / "run",
                            intent=_intent(tmp_path), bars=bars,
                            provider_id="ccxt_ohlcv")
    assert built["admission"].admitted
    assert built["admission"].verdict.status.value == "ELIGIBLE"

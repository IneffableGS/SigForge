"""H07 campaign readiness: cutoff parameterization + read-only CLI (Item 1).

Covers:
- pure campaign_readiness: strict `ts > cutoff`, C1/C2/C3, tiers;
- read-only panel loader: missing/invalid -> [], ascending, zero writes;
- CLI `alpha campaign-status`: JSON report, no files created/modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.cli import alpha as cli_alpha
from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.campaign_readiness import (
    campaign_readiness,
    classify_campaign_readiness,
    load_distinct_panel_ts,
    remaining_bars,
)

CUTOFF = "2026-08-11T02:07:06.515639+00:00"


def _ts(hours: int) -> str:
    return (datetime(2026, 8, 10, tzinfo=timezone.utc) + timedelta(hours=hours)).isoformat()


def _ts_list(n: int, start_hour: int = 0) -> list[str]:
    return [_ts(start_hour + i * 4) for i in range(n)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _seed_panel(path: Path, *, n_ts: int = 12) -> None:
    store = FactorPanelStore(path)
    symbols = ["A/USDT", "B/USDT", "C/USDT"]
    # timestamps start after the H07 cutoff so every seeded ts is OOS-eligible
    for i, ts in enumerate(_ts_list(n_ts, start_hour=28)):
        for idx, sym in enumerate(symbols):
            store.upsert_factors(
                ts=ts, exchange="binance", symbol=sym,
                factors={"probe": float(i) + idx * 10.0},
            )
            store.upsert_forward_returns(
                ts=ts, exchange="binance", symbol=sym,
                returns={"4h": 0.01 * (i % 3) * (idx + 1)},
            )


def test_strict_cutoff_excludes_equal_timestamp() -> None:
    ts_list = [_ts(0), _ts(4), _ts(8), _ts(12)]
    report = campaign_readiness(ts_list, _ts(8))
    assert report["post_approval_ts_count"] == 1  # strict >; equal excluded
    assert report["total_distinct_ts"] == 4
    assert report["latest_closed_bar"] == _ts(12)


def test_readiness_tiers_and_remaining() -> None:
    assert classify_campaign_readiness(0, window_days=2, independent_windows=3) == "NOT_READY"
    assert classify_campaign_readiness(1, window_days=2, independent_windows=3) == "NOT_READY"
    assert classify_campaign_readiness(2, window_days=2, independent_windows=3) == "CYCLE_1_READY"
    assert classify_campaign_readiness(3, window_days=2, independent_windows=3) == "CYCLE_1_READY"
    assert classify_campaign_readiness(4, window_days=2, independent_windows=3) == "CYCLE_2_READY"
    assert classify_campaign_readiness(5, window_days=2, independent_windows=3) == "CYCLE_2_READY"
    assert classify_campaign_readiness(6, window_days=2, independent_windows=3) == "CYCLE_3_READY"
    bars = remaining_bars(33)
    assert bars == {"C1_remaining": 177, "C2_remaining": 387, "C3_remaining": 597}
    report = campaign_readiness(
        _ts_list(7, start_hour=28), CUTOFF, window_days=2, independent_windows=3
    )
    assert report["post_approval_ts_count"] == 7
    assert report["readiness"] == "CYCLE_3_READY"
    assert report["independent_windows_available"] == 3


def test_loader_missing_and_invalid(tmp_path) -> None:
    assert load_distinct_panel_ts(Path("no_such_panel.db")) == []
    empty = tmp_path / "not_a_panel.db"
    empty.write_text("{}", encoding="utf-8")
    try:
        assert load_distinct_panel_ts(empty) == []
    finally:
        empty.unlink(missing_ok=True)


def test_loader_ascending_readonly(tmp_path) -> None:
    panel = tmp_path / "factor_panel_phase13.db"
    _seed_panel(panel, n_ts=12)
    before = _sha256(panel)
    ts_list = load_distinct_panel_ts(panel, exchange="binance")
    assert ts_list == sorted(ts_list)
    assert len(ts_list) == 12
    assert _sha256(panel) == before  # zero write
    assert sorted(p.name for p in tmp_path.iterdir()) == ["factor_panel_phase13.db"]


def test_cli_campaign_status_readonly(tmp_path, capsys) -> None:
    panel = tmp_path / "factor_panel_phase13.db"
    _seed_panel(panel, n_ts=12)
    before = _sha256(panel)
    args = argparse.Namespace(
        alpha_command="campaign-status",
        hypothesis="H07",
        cutoff=CUTOFF,
        panel_db=str(panel),
        exchange="binance",
        window_days=210,
        independent_windows=3,
        data_dir=str(tmp_path),
        json=True,
    )
    rc = cli_alpha.dispatch("alpha", args)
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hypothesis_id"] == "H07"
    assert out["post_approval_ts_count"] == 12  # all seeded ts > cutoff
    assert out["readiness"] == "NOT_READY"
    assert out["remaining_bars"]["C1_remaining"] == 198
    assert out["hypothesis"] is None  # no alpha_lifecycle.db -> no registry read
    assert _sha256(panel) == before
    # zero writes: only the seeded panel exists (alpha_lifecycle.db NOT created)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["factor_panel_phase13.db"]

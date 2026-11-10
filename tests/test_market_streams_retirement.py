"""The stream collector's retirement (CHG-2026-11-061, docs/governance/2026-11-10-market-streams-retirement.md).

Readers of the retired stores must neither report the missing collector as a failure nor create an empty
store by opening one; a store that is still there (not yet archived) is read as before.
"""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer1_data.source_health import RETIRED_LOCAL, STATUS_OK, local_collectors

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)
RETIRED_SCRIPTS = (
    "run_market_streams.py", "run_market_streams_hidden.ps1", "register_market_streams_task.ps1",
    "fill_stream_gaps.py", "fill_stream_gaps_hidden.ps1", "register_stream_gap_fill_task.ps1",
    "paper_low_vol.py", "paper_low_vol_hidden.ps1", "register_paper_low_vol_task.ps1",
    "aggregate_exit_info_hidden.ps1", "register_exit_info_task.ps1",
)


def test_a_retired_collector_without_its_status_file_is_not_listed(tmp_path):
    assert "market_streams" in RETIRED_LOCAL
    rows = {r["source_id"] for r in local_collectors(tmp_path, now=NOW)}
    assert "market_streams" not in rows
    assert "derivatives_accumulation" in rows  # an active collector without a status file is still listed


def test_a_retired_collector_whose_status_file_remains_is_still_read(tmp_path):
    (tmp_path / "market_streams").mkdir()
    (tmp_path / "market_streams" / "heartbeat.json").write_text(
        json.dumps({"utc": (NOW - timedelta(seconds=20)).isoformat(), "health": "healthy"}), encoding="utf-8")
    rows = {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}
    assert rows["market_streams"]["status"] == STATUS_OK


def _account_event_cli():
    spec = importlib.util.spec_from_file_location("account_event_stream_cli",
                                                  ROOT / "scripts" / "ops" / "account_event_stream.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_markouts_without_the_quote_store_fail_closed_and_create_nothing(tmp_path, capsys):
    cli = _account_event_cli()
    data = tmp_path / "data"
    assert cli.main(["markouts", "--env", "demo", "--since", "2026-11-06", "--data-dir", str(data)]) == 3
    assert "MARKOUT_QUOTES_UNAVAILABLE" in capsys.readouterr().out
    assert not (data / "market_streams").exists()
    assert not (data / "account_events" / "demo" / "markouts.json").exists()


def test_the_retired_tasks_have_no_entry_scripts_left():
    ops = ROOT / "scripts" / "ops"
    assert [name for name in RETIRED_SCRIPTS if (ops / name).exists()] == []
    # the H-EXITINFO-1 aggregation stays as locked: its lock pins these bytes (withdrawn, kept as history)
    assert (ops / "aggregate_exit_info.py").exists() and (ROOT / "src/sigforge/layer1_data/exit_info.py").exists()

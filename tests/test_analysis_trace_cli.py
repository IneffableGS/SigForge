"""CLI surface for Analysis Trace: list / show / export / replay / gc."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.cli.main import main
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.core.observability.analysis_trace.models import (
    SpanKind,
    SpanRecord,
    TierPolicy,
)
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore


def _seed_store(root: Path, *, symbol: str = "BTC/USDT") -> str:
    store = AnalysisTraceStore(root)
    trace_id = "cli-trace-1"
    store.start_trace(trace_id, symbol=symbol, profile="sigforge")
    promote = store.put_artifact(
        trace_id,
        media_type="application/json",
        data=b'{"decision":"long"}',
        tier_policy=TierPolicy.PROMOTE_TO_COLD,
    )
    store.upsert_span(
        SpanRecord(
            span_id="s-root",
            trace_id=trace_id,
            parent_span_id=None,
            kind=SpanKind.LAYER,
            name="l1",
            status="ok",
            started_at="2026-01-01T00:00:00+00:00",
            ended_at="2026-01-01T00:00:02+00:00",
            artifact_refs=[promote.artifact_id],
        )
    )
    store.upsert_span(
        SpanRecord(
            span_id="s-child",
            trace_id=trace_id,
            parent_span_id="s-root",
            kind=SpanKind.CALC,
            name="rule:ma",
            status="ok",
            started_at="2026-01-01T00:00:01+00:00",
            ended_at="2026-01-01T00:00:01+00:00",
        )
    )
    store.finalize_trace(
        trace_id,
        status="ok",
        decision_summary={"action": "long"},
    )
    return trace_id


def _patch_data_root(monkeypatch, root: Path) -> None:
    real_load = load_sigforge_settings

    def _load(*args, **kwargs):
        settings = real_load(*args, **kwargs)
        settings.observability.analysis_trace.data_root = str(root)
        return settings

    monkeypatch.setattr(
        "sigforge.cli.trace_cmd.load_sigforge_settings",
        _load,
    )


def test_trace_list_json(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    _seed_store(root)
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "list", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] >= 1
    ids = {row["trace_id"] for row in payload["traces"]}
    assert "cli-trace-1" in ids
    row = next(r for r in payload["traces"] if r["trace_id"] == "cli-trace-1")
    assert row["symbol"] == "BTC/USDT"
    assert row["storage_tier"] == "hot"


def test_trace_list_filters_symbol(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    _seed_store(root, symbol="BTC/USDT")
    store = AnalysisTraceStore(root)
    store.start_trace("eth-1", symbol="ETH/USDT", profile="sigforge")
    store.finalize_trace("eth-1", status="ok", decision_summary={})
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "list", "--symbol", "ETH/USDT", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 1
    assert payload["traces"][0]["trace_id"] == "eth-1"


def test_trace_show_tree_and_full(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    tid = _seed_store(root)
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "show", tid]) == 0
    out = capsys.readouterr().out
    assert "l1" in out
    assert "rule:ma" in out
    assert "layer" in out or "LAYER" in out.lower() or "kind" in out.lower() or "ok" in out

    assert main(["trace", "show", tid, "--full"]) == 0
    full = capsys.readouterr().out
    assert "decision" in full or "long" in full


def test_trace_show_json_and_layer(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    tid = _seed_store(root)
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "show", tid, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["trace"]["trace_id"] == tid
    assert len(payload["spans"]) == 2

    assert main(["trace", "show", tid, "--layer", "l1", "--json"]) == 0
    filtered = json.loads(capsys.readouterr().out)
    names = {s["name"] for s in filtered["spans"]}
    assert "l1" in names
    # child under l1 may still appear when filtering by layer subtree
    assert "rule:ma" in names or names == {"l1"}


def test_trace_export(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    tid = _seed_store(root)
    dest = tmp_path / "export-out"
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "export", tid, "-o", str(dest)]) == 0
    assert (dest / "manifest.json").is_file()
    assert (dest / "spans.jsonl").is_file()
    out = capsys.readouterr().out
    assert str(dest) in out or "export" in out.lower() or dest.name in out


def test_trace_replay_json_and_md(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    tid = _seed_store(root)
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "replay", tid, "--format", "json"]) == 0
    events = json.loads(capsys.readouterr().out)
    assert isinstance(events, list)
    assert len(events) == 2
    assert events[0]["span"]["name"] == "l1"

    assert main(["trace", "replay", tid, "--format", "md"]) == 0
    md = capsys.readouterr().out
    assert "l1" in md
    assert "rule:ma" in md


def test_trace_gc_dry_run(tmp_path: Path, monkeypatch, capsys):
    root = tmp_path / "data"
    tid = _seed_store(root)
    _patch_data_root(monkeypatch, root)

    assert main(["trace", "gc", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry" in out.lower() or "candidate" in out.lower() or "0" in out or tid in out
    # freshly ended trace is within retention; dry-run must not mutate tier
    store = AnalysisTraceStore(root)
    assert store.get_trace(tid).storage_tier == "hot"


def test_trace_replay_export_missing_cold_bundle(tmp_path: Path, monkeypatch, capsys):
    """Cold tier with missing archive → clear CLI error, not a traceback."""
    root = tmp_path / "data"
    tid = _seed_store(root)
    store = AnalysisTraceStore(root)
    store.set_tier(tid, "cold", archive_path="traces/archive/missing.bundle")
    _patch_data_root(monkeypatch, root)

    # show can still summarize metadata / span tree without hydrating
    assert main(["trace", "show", tid]) == 0
    show_out = capsys.readouterr().out
    assert tid in show_out or "cold" in show_out

    assert main(["trace", "replay", tid]) == 1
    replay_cap = capsys.readouterr()
    assert "error" in (replay_cap.err + replay_cap.out).lower()
    assert "cold bundle" in (replay_cap.err + replay_cap.out).lower()

    dest = tmp_path / "export-missing"
    assert main(["trace", "export", tid, "-o", str(dest)]) == 1
    export_cap = capsys.readouterr()
    assert "error" in (export_cap.err + export_cap.out).lower()
    assert "cold bundle" in (export_cap.err + export_cap.out).lower()

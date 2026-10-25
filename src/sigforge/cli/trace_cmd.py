"""CLI for Analysis Trace: list / show / export / replay / gc."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.core.config.settings import load_sigforge_settings
from sigforge.core.observability.analysis_trace.export import (
    ColdBundleIncompleteError,
    export_trace,
    read_artifact_bytes,
)
from sigforge.core.observability.analysis_trace.gc import gc_hot_traces
from sigforge.core.observability.analysis_trace.models import AnalysisTraceRecord, SpanRecord
from sigforge.core.observability.analysis_trace.replay import replay_trace
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore, trace_root

_PREVIEW_CHARS = 500
_TRACE_LOAD_ERRORS = (KeyError, FileNotFoundError, ColdBundleIncompleteError)


def _store() -> AnalysisTraceStore:
    settings = load_sigforge_settings()
    return AnalysisTraceStore(trace_root(settings.observability.analysis_trace.data_root))


def _trace_to_dict(tr: AnalysisTraceRecord) -> dict[str, Any]:
    return tr.model_dump(mode="json")


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt


def _duration_ms(span: SpanRecord) -> float | None:
    start = _parse_ts(span.started_at)
    end = _parse_ts(span.ended_at)
    if start is None or end is None:
        return None
    return (end - start).total_seconds() * 1000.0


def _build_children(spans: list[SpanRecord]) -> dict[str | None, list[SpanRecord]]:
    children: dict[str | None, list[SpanRecord]] = {}
    for span in spans:
        children.setdefault(span.parent_span_id, []).append(span)
    return children


def _filter_layer_spans(spans: list[SpanRecord], layer: str) -> list[SpanRecord]:
    """Keep matching layer span and its descendants (by parent_span_id)."""
    roots = {s.span_id for s in spans if s.name == layer}
    if not roots:
        return []

    keep: set[str] = set(roots)
    changed = True
    while changed:
        changed = False
        for span in spans:
            if span.span_id in keep:
                continue
            if span.parent_span_id in keep:
                keep.add(span.span_id)
                changed = True
    return [s for s in spans if s.span_id in keep]


def _print_one_span(
    span: SpanRecord,
    depth: int,
    *,
    full: bool,
    store: AnalysisTraceStore | None,
    archive_path: str | None,
) -> None:
    dur = _duration_ms(span)
    dur_s = f"{dur:.0f}ms" if dur is not None else "-"
    indent = "  " * depth
    print(f"{indent}{span.kind}/{span.name}  status={span.status}  duration={dur_s}")
    if full and store is not None:
        for artifact_id in span.artifact_refs:
            data = read_artifact_bytes(
                store,
                artifact_id,
                archive_path=archive_path,
            )
            if data is None:
                print(f"{indent}  artifact:{artifact_id}  <missing>")
                continue
            preview = data.decode("utf-8", errors="replace")[:_PREVIEW_CHARS]
            print(f"{indent}  artifact:{artifact_id}")
            print(f"{indent}    {preview}")


def _print_span_tree(
    spans: list[SpanRecord],
    *,
    full: bool = False,
    store: AnalysisTraceStore | None = None,
    archive_path: str | None = None,
) -> None:
    children = _build_children(spans)
    known_ids = {s.span_id for s in spans}

    def walk(parent_id: str | None, depth: int) -> None:
        for span in children.get(parent_id, []):
            _print_one_span(
                span,
                depth,
                full=full,
                store=store,
                archive_path=archive_path,
            )
            walk(span.span_id, depth + 1)

    walk(None, 0)
    # Filtered subtrees may start at a non-null parent that is outside the set
    for span in spans:
        if span.parent_span_id is None:
            continue
        if span.parent_span_id in known_ids:
            continue
        _print_one_span(
            span,
            0,
            full=full,
            store=store,
            archive_path=archive_path,
        )
        walk(span.span_id, 1)


def cmd_list(args: argparse.Namespace) -> int:
    store = _store()
    traces = store.list_traces(symbol=args.symbol, tier=args.tier)
    rows = [_trace_to_dict(t) for t in traces]
    if args.json:
        print(json.dumps({"traces": rows, "count": len(rows)}, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("(no traces)")
        return 0
    for row in rows:
        print(
            f"{row['trace_id']}\t{row['symbol']}\t{row['status']}\t"
            f"{row['storage_tier']}\t{row.get('started_at') or '-'}"
        )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    store = _store()
    tr = store.get_trace(args.trace_id)
    if tr is None:
        print(f"error: trace not found: {args.trace_id}", flush=True)
        return 1
    spans = store.list_spans(args.trace_id)
    if args.layer:
        spans = _filter_layer_spans(spans, args.layer)

    if args.json:
        payload = {
            "trace": _trace_to_dict(tr),
            "spans": [s.model_dump(mode="json") for s in spans],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(
        f"trace_id={tr.trace_id}  symbol={tr.symbol}  status={tr.status}  "
        f"tier={tr.storage_tier}"
    )
    if tr.decision_summary:
        print(f"decision_summary={json.dumps(tr.decision_summary, ensure_ascii=False)}")
    _print_span_tree(
        spans,
        full=bool(args.full),
        store=store if args.full else None,
        archive_path=tr.archive_path,
    )
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    store = _store()
    dest = Path(args.output) if args.output else Path(f"trace-export-{args.trace_id}")
    try:
        out = export_trace(store, args.trace_id, dest)
    except _TRACE_LOAD_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr, flush=True)
        return 1
    print(str(out))
    return 0


def _replay_md(events: list[dict[str, Any]]) -> str:
    lines = ["# Analysis Trace Replay", ""]
    for i, item in enumerate(events, start=1):
        span = item.get("span") or {}
        kind = span.get("kind", "?")
        name = span.get("name", "?")
        status = span.get("status", "?")
        started = span.get("started_at", "-")
        lines.append(f"{i}. `{kind}/{name}` status={status} started={started}")
        if item.get("artifact_missing"):
            lines.append("   - artifact_missing=true")
        arts = item.get("artifacts") or []
        if arts:
            lines.append(f"   - artifacts={len(arts)}")
    return "\n".join(lines) + "\n"


def cmd_replay(args: argparse.Namespace) -> int:
    store = _store()
    try:
        events = replay_trace(store, args.trace_id)
    except _TRACE_LOAD_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr, flush=True)
        return 1

    fmt = args.format or "json"
    if fmt == "md":
        print(_replay_md(events), end="")
        return 0

    # JSON: bytes are not serializable — encode as utf-8 preview / base64-ish text
    serializable: list[dict[str, Any]] = []
    for item in events:
        row: dict[str, Any] = {"span": item["span"]}
        if "artifact_missing" in item:
            row["artifact_missing"] = item["artifact_missing"]
        arts = []
        for art in item.get("artifacts") or []:
            entry = {k: v for k, v in art.items() if k != "data"}
            data = art.get("data")
            if isinstance(data, (bytes, bytearray)):
                entry["data_preview"] = bytes(data).decode("utf-8", errors="replace")[
                    :_PREVIEW_CHARS
                ]
                entry["size"] = entry.get("size", len(data))
            arts.append(entry)
        if arts:
            row["artifacts"] = arts
        serializable.append(row)
    print(json.dumps(serializable, ensure_ascii=False, indent=2))
    return 0


def cmd_gc(args: argparse.Namespace) -> int:
    settings = load_sigforge_settings()
    store = AnalysisTraceStore(trace_root(settings.observability.analysis_trace.data_root))
    retention = settings.observability.analysis_trace.hot_retention_days
    dry_run = bool(args.dry_run)
    result = gc_hot_traces(store, retention_days=retention, dry_run=dry_run)
    if dry_run:
        print(f"dry-run candidates ({len(result)}): {', '.join(result) if result else '(none)'}")
    else:
        print(f"gced ({len(result)}): {', '.join(result) if result else '(none)'}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    trace = sub.add_parser("trace", help="Analysis Trace (state-frozen research replay)")
    trace_sub = trace.add_subparsers(dest="trace_command", required=True)

    lst = trace_sub.add_parser("list", help="List analysis traces")
    lst.add_argument("--symbol", help="Filter by symbol")
    lst.add_argument("--tier", choices=("hot", "cold"), help="Filter by storage tier")
    lst.add_argument("--json", action="store_true", help="Emit JSON")

    show = trace_sub.add_parser("show", help="Show span tree for a trace")
    show.add_argument("trace_id", help="Trace id")
    show.add_argument("--full", action="store_true", help="Include artifact previews")
    show.add_argument("--layer", help="Filter to a layer span name and its children")
    show.add_argument("--json", action="store_true", help="Emit JSON")

    export_p = trace_sub.add_parser("export", help="Export a self-contained trace package")
    export_p.add_argument("trace_id", help="Trace id")
    export_p.add_argument(
        "-o",
        "--output",
        dest="output",
        help="Destination directory (default: trace-export-<id>)",
    )

    replay = trace_sub.add_parser("replay", help="State-frozen replay (no network/LLM)")
    replay.add_argument("trace_id", help="Trace id")
    replay.add_argument(
        "--format",
        choices=("json", "md"),
        default="json",
        help="Output format (default: json)",
    )

    gc = trace_sub.add_parser("gc", help="Archive expired hot traces to cold bundles")
    gc.add_argument(
        "--dry-run",
        action="store_true",
        help="List candidates without mutating storage",
    )


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "trace":
        return None
    cmd = args.trace_command
    if cmd == "list":
        return cmd_list(args)
    if cmd == "show":
        return cmd_show(args)
    if cmd == "export":
        return cmd_export(args)
    if cmd == "replay":
        return cmd_replay(args)
    if cmd == "gc":
        return cmd_gc(args)
    return 1

# Task 6 Report: CLI + docs + regression

**Status:** DONE  
**Commit:** `43cd4a6` — feat(trace): add CLI list/show/export/replay/gc and docs  
**Branch:** `feature/full-analysis-trace`

## Summary

Added `sig-forge trace` CLI (`list` / `show` / `export` / `replay` / `gc`), wired through `main.py`, documented in the CLI manual (including the three-way replay distinction), and confirmed the regression slice is green.

## Deliverables

| File | Action |
|------|--------|
| `src/sigforge/cli/trace_cmd.py` | Created — `register_parsers` / `dispatch` + commands |
| `src/sigforge/cli/main.py` | Modified — register `trace_cmd` |
| `docs/cli-command-manual.md` | Modified — §E7 `trace` + tree entry |
| `docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md` | Modified — status → 计划已就绪 / 实现中 |
| `tests/test_analysis_trace_cli.py` | Created — 7 CLI tests |

## TDD Flow

1. Wrote failing tests (`ImportError: No module named 'sigforge.cli.trace_cmd'`).
2. Implemented `trace_cmd.py` + `main.py` registration + docs.
3. Verified green: **7 passed** in `test_analysis_trace_cli.py`.
4. Regression slice: **25 passed** (analysis_trace_* + analyze_service + foundation_integration + report_tool_trace).

## Interface Compliance

| Command | Behavior |
|---------|----------|
| `trace list [--symbol] [--tier hot\|cold] [--json]` | Store via settings `data_root`; JSON `{traces,count}` |
| `trace show <id> [--full] [--layer] [--json]` | Indented span tree (kind/name/status/duration); `--full` artifact preview ≤500 chars; `--layer` keeps matching span + descendants |
| `trace export <id> [-o PATH]` | `export_trace` → prints dest path |
| `trace replay <id> [--format json\|md]` | `json`: serializable list from `replay_trace`; `md`: human timeline |
| `trace gc [--dry-run]` | Uses `hot_retention_days` from settings |

Store resolution: `load_sigforge_settings().observability.analysis_trace.data_root`.

## Docs: three replays

Documented in `docs/cli-command-manual.md` §E7:

- `trace replay` = Analysis Trace state-frozen
- `GET /trace/{id}/replay` / EventStore = lean milestones
- `replay-backtest` = historical OHLCV recompute

## Global Constraints

| Constraint | Result |
|------------|--------|
| Replay state-frozen (zero LLM/exchange) | ✓ CLI calls `replay_trace` / `export_trace` only |
| CLI first entry | ✓ |
| EventStore lean API unchanged | ✓ (not modified) |

## Self-Review

| Check | Result |
|-------|--------|
| Mirrors `tools.py` (`register_parsers` / `dispatch`) | ✓ |
| Settings `data_root` for store | ✓ |
| `show` tree + `--full` preview | ✓ |
| `replay --format md` / `json` | ✓ |
| Docs clarify three replay meanings | ✓ |
| Commit scope matches brief file list | ✓ |
| Regression 25/25 | ✓ |

### Minor notes (non-blocking)

- `replay --format json` emits `data_preview` (UTF-8 truncated) instead of raw bytes (JSON-serializable).
- Working tree still has unstaged edits to `export.py` / `gc.py` from outside this task; **not** included in `43cd4a6`.
- PowerShell does not expand `tests/test_analysis_trace_*.py`; regression used `Get-ChildItem` expansion.

## Test Summary

```
tests/test_analysis_trace_cli.py — 7 passed
regression slice — 25 passed, 1 warning in ~9m22s
```

## Commit

```
43cd4a6 feat(trace): add CLI list/show/export/replay/gc and docs
```

## Final review fix

**Finding:** Cold bundle missing — CLI `trace replay` / `trace export` only caught `KeyError`; `hydrate_bundle` `FileNotFoundError` produced a traceback. Spec §6.2 requires a clear error. Also catch `ColdBundleIncompleteError` if surfaced.

**Status:** DONE  
**Commit:** `af11021` — fix(trace): return clear CLI errors when cold bundle is missing

### Changes

- `src/sigforge/cli/trace_cmd.py`: `cmd_replay` / `cmd_export` catch `(KeyError, FileNotFoundError, ColdBundleIncompleteError)`, print `error: ...` to stderr, return 1. `show` unchanged (still summarizes without hydrating).
- `tests/test_analysis_trace_cli.py`: `test_trace_replay_export_missing_cold_bundle` — cold tier + missing archive path; assert replay/export return 1 with `error`/`cold bundle`; show still succeeds.

### Test Summary

```
tests/test_analysis_trace_cli.py tests/test_analysis_trace_export_replay_gc.py — 11 passed in 5.01s
```

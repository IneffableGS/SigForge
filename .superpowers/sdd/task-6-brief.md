### Task 6: CLI + docs + regression

**Files:**
- Create: `src/sigforge/cli/trace_cmd.py`
- Modify: `src/sigforge/cli/main.py`
- Modify: `docs/cli-command-manual.md`
- Modify: `docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md` (status: 璁″垝宸插氨缁?/ 瀹炵幇涓?
- Test: `tests/test_analysis_trace_cli.py`

**Interfaces:**
- Commands under `sig-forge trace`:
  - `list [--symbol S] [--tier hot|cold] [--json]`
  - `show <trace_id> [--full] [--layer NAME] [--json]`
  - `export <trace_id> [-o PATH]`
  - `replay <trace_id> [--format json|md]`
  - `gc [--dry-run]`
- Resolve store via `load_sigforge_settings().observability.analysis_trace.data_root`.

- [ ] **Step 1: Write CLI tests** using `main(["trace", "list", "--json"])` pattern from other CLI tests (search `tests/test_cli` or `tools` tests). Seed a store under tmp_path and monkeypatch settings `data_root`.

- [ ] **Step 2: Run 鈥?expect FAIL**

- [ ] **Step 3: Implement `trace_cmd.py` and register in `main.py`**

Mirror `cli/tools.py` structure (`register_parsers` / `dispatch`).

`show` default: print indented span tree (kind/name/status/duration); `--full` prints artifact previews (truncate to 500 chars).

`replay --format md`: human timeline; `json`: list from `replay_trace`.

Document in `docs/cli-command-manual.md` a short section clarifying:
- `trace replay` = Analysis Trace state-frozen
- `GET /trace/{id}/replay` / event store = lean milestones
- `replay-backtest` = historical OHLCV recompute

- [ ] **Step 4: Full regression slice**

```powershell
pytest tests/test_analysis_trace_*.py tests/test_analyze_service.py tests/test_foundation_integration.py tests/test_report_tool_trace.py -v --tb=short
```

Expected: all PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/sigforge/cli/trace_cmd.py src/sigforge/cli/main.py docs/cli-command-manual.md docs/superpowers/specs/2026-07-16-full-analysis-trace-design.md tests/test_analysis_trace_cli.py
git commit -m "feat(trace): add CLI list/show/export/replay/gc and docs"
```

---

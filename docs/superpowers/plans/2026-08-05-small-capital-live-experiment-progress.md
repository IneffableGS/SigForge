# Small-Capital Live Experiment — Progress Ledger

**Plan:** `docs/superpowers/plans/2026-08-05-small-capital-live-experiment-plan.md`
**Worktree:** `D:\SigForge\.worktrees\small-live-experiment`
**Branch:** `codex/small-live-experiment`
**Baseline:** `4c468d4` (worktree clean, 229 safety tests PASS)

| Task | Title | Status | Commit | Evidence |
|---|---|---|---|---|
| 1 | CLI --config-dir/--data-dir (trade/trade-confirm) | DONE | 1fdb766 | 6 new tests GREEN; CLI regression 9 passed |
| 2 | small_live 4-YAML + profile/build/isolation tests | DONE | 7d99714 | 5 new tests GREEN; combined regression 17 passed; diff = only 6 allowed deltas |
| 3 | Safety regression sweep + new tests | DONE | (no commit) | 229 safety tests PASS; full suite 2520 passed / 1 pre-existing flaky test; isolation hashes verified |
| 4 | Operator pre-live verification | NOT EXECUTED | - | requires explicit user authorization |

## Blocker (2026-08-05)

**Status: STOPPED before Task 1 implementation.**

The subagent messaging channel is not delivering task content to spawned agents:
- `task1_implementer` (spawned with full Task 1 brief) replied "message came through without a task attached".
- `ping_test` (spawned with "Reply with exactly: PING_OK") replied with a generic greeting, not `PING_OK`.
- `followup_task` to `ping_test` ("Reply with exactly: PING_OK") also produced a generic reply, not `PING_OK`.

No code was changed. Worktree `D:\SigForge\.worktrees\small-live-experiment` (branch `codex/small-live-experiment`) is ready: baseline `4c468d4`, 229 safety tests PASS, import resolution verified to use worktree `src/`. The only untracked file is this progress ledger.

Awaiting direction: (a) fix/retry subagent delivery, or (b) explicit approval to execute Tasks 1-3 inline in this session (same TDD steps + two-stage review), or (c) other.

## Inline execution (user-approved 2026-08-05)

Tasks 1-3 executed inline in the worktree (subagent channel broken). See final report for evidence.

### Task 3 finding: pre-existing flaky test (NOT caused by this work)

`tests/test_ccxt_registry.py::test_register_ccxt_sources_fetches_snapshot` fails only in full/prefix suite contexts ("fallback miss source=ccxt_ohlcv kind=ohlcv error=timeout after 12s"), passes in isolation (5/6) and in direct replication. Proven pre-existing:
- pytest collection order puts `test_ccxt_registry.py` BEFORE the two new test files (position 314) — new tests cannot pollute it in-process.
- Reproduction with ONLY pre-existing files (65-file prefix, zero files from this diff) + ccxt test: FAILED (1 failed, 315 passed).
- Both halves of a bisect also reproduced (async-load/network-sensitive on this machine), so no single polluter; environment-dependent.
- Decision: do NOT fix (out of scope, pre-existing); documented.

### Isolation evidence

Phase 10 baseline hashes match `scripts/phase13_accumulate.py` PHASE10_FILES constants:
- `phase10_r1/sigforge_evaluation.db` = 156ab57d... ✓
- `phase10_r1/alpha_lifecycle.db` = 1a376e9c... ✓
- `factor_panel_phase10.db` = 5b91f0d8... ✓

Main repo working tree clean (no DB/data changes); all work confined to the worktree.

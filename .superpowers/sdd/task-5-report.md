# Task 5 Report — Planner 同步 —— 概率化路径一致

## What I implemented

1. **`src/sigforge/layer7_evolution/planner.py`** — replaced `EvolutionPlanner._dry_run_patch_sync` body to delegate to the shared optimizer:
   - Kept the `min_trades` guard with the existing 中文 error message (`f"评估数 {len(evaluations)} 不足最低 {self._optimizer._min_trades}"`).
   - Replaced the manual `_compute_adjustments` single-regime path with `return self._optimizer._dry_run_patch_sync(evaluations, regime=regime)` so flag-gated probabilistic behavior stays in sync with the async path.
   - Added docstring noting delegation to the shared optimizer.

2. **`src/sigforge/layer7_evolution/optimizer.py`** — added `RegimeWeightOptimizer._dry_run_patch_sync(evaluations, *, regime) -> ConfigPatch` (synchronous, never writes files):
   - Mirrors `propose_update`'s distribution-resolution logic: `resolved = regime`; when `self._use_probabilities` is on, resolves via `_regime_distribution_from_evaluations(evaluations, fallback=regime)`.
   - Dict regime → `_compute_probabilistic_adjustments`, summary `probability-weighted (N regimes)`; string regime → `_compute_adjustments`, summary `single-regime (X)`.
   - Empty adjustments → `ConfigPatch(dry_run=True, message="No meaningful adjustments found")`.
   - Final patch uses the **Task 4 user-approved message format** (per the message-consistency requirement): `message=f"Simulation mode - no configuration changes ({regime_summary})"` — NOT the static `'Simulation mode - no configuration changes'` from the brief.
   - `_dry_run_patch_sync` never writes files.

3. **`tests/test_evolution_propose.py`** — appended `test_planner_dry_run_probabilistic_when_flag_on` verbatim from the brief. All imports used (`EvolutionRegistry`, `EvolutionPlanner`, `Evaluation`, `AgentAttribution`, `yaml`, `Path`) already existed in the file; `RegimeWeightOptimizer` is imported inside the test as in the brief. No import changes needed.

## What I tested and results

- `python -m pytest tests/test_evolution_propose.py::test_planner_dry_run_probabilistic_when_flag_on -v` — RED first, then PASS.
- `python -m pytest tests/test_evolution_propose.py -v` — **8 passed** (all 8, including the new test).
- Regression `python -m pytest tests/test_agent_evaluation.py tests/test_evolution.py -q` — **7 passed**.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_evolution_propose.py::test_planner_dry_run_probabilistic_when_flag_on -v`

Key failure output:

```
tests/test_evolution_propose.py::test_planner_dry_run_probabilistic_when_flag_on FAILED [100%]
E       AssertionError: assert ('trending' != 'trending' or 'probability' in '预览模式，未写入配置')
E        +  where 'trending' = ConfigPatch(..., regime='trending', adjustments={'tech': 0.225}, dry_run=True, message='预览模式，未写入配置', ...).regime
1 failed in 2.06s
```

(Old planner returned single-regime `regime='trending'` with no probability marker.)

### GREEN

Command: `python -m pytest tests/test_evolution_propose.py -v`

```
tests/test_evolution_propose.py::test_planner_dry_run_probabilistic_when_flag_on PASSED [100%]
============================== 8 passed in 1.42s ==============================
```

Regression command: `python -m pytest tests/test_agent_evaluation.py tests/test_evolution.py -q`

```
.......                                                                  [100%]
7 passed in 1.23s
```

## Files changed

- `src/sigforge/layer7_evolution/planner.py` (modified, +6 −13)
- `src/sigforge/layer7_evolution/optimizer.py` (modified, +32)
- `tests/test_evolution_propose.py` (modified, +38)

Commit: `14cba67 refactor(evolution): sync planner dry-run with probabilistic optimizer path`

## Self-review findings

- Planner's `_dry_run_patch_sync` delegates to `self._optimizer._dry_run_patch_sync(evaluations, regime=regime)` — confirmed in diff.
- Optimizer's `_dry_run_patch_sync` uses `message=f"Simulation mode - no configuration changes ({regime_summary})"` — NOT static — confirmed in diff (matches Task 4 user-approved format).
- min_trades guard kept the existing 中文 message — confirmed in diff.
- New + regression tests all pass — confirmed above.
- `_dry_run_patch_sync` (both) never writes files; no file I/O added.
- No new imports needed in the test file; all symbols already available.

## Issues / concerns

- None blocking. Minor note: the sync `_dry_run_patch_sync` sets `regime=regime_summary` (e.g. `"single-regime (trending)"`) whereas the async `propose_update` dry-run sets `regime="trending"` for single-regime — this is exactly the brief's verbatim code, and the flag-OFF path still produces equivalent adjustment numbers; only the display label differs. Not changed to stay verbatim with the approved brief.
- `.superpowers/sdd/progress.md` had a pre-existing modification (unrelated to this task); left uncommitted.

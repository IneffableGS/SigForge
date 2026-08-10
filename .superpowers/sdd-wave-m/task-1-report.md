# Task 1 Report: Multi-Alpha Combination Core (pure, fail-closed)

## What I implemented

Created `src/sigforge/layer7_evolution/alpha/combination.py`:

- `AlphaCombination` frozen dataclass (state / selected_alpha_refs / weights /
  combined_score / regime / reasons) + `to_dict()`. Deliberately NO
  `expected_edge_bps` / `edge_bps` fields.
- `combine_alpha_signals(*, signals, regime="", weights=None)`:
  - empty -> `no_alpha`
  - duplicate / missing alpha_ref -> `blocked`
  - symbol / horizon / regime consistency -> `blocked` on mismatch
  - weights: must exactly cover all signals; negative / zero / non-finite /
    unknown key -> `blocked`; absent -> equal weights
  - normalized weights (sum 1); combined_score = weighted mean of per-signal
    composite scores (None when none scorable; NEVER an edge)
  - supports dataclass signals (AlphaSignalInput / ProductionAlphaSignal) and
    dict-form signals (resolver `state["alpha_signals"]` style)

## What I tested and test results

Created `tests/test_alpha_combination.py` (18 tests): empty no_alpha; single /
multi equal weights; explicit weights normalization; duplicate ref; invalid
weights (negative / zero / inf / nan / unknown key); weights must cover all;
symbol / regime / horizon mismatch; NO expected_edge_bps in output; no
scorable signals -> score None; dict-form signals; to_dict.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_alpha_combination.py -q --no-header`

Result: `ImportError: cannot import name 'combination'` - genuine RED.

### GREEN

Command: `python -m pytest tests/test_alpha_combination.py -q --no-header`

Result: `18 passed in 1.01s` (one precision fix: combined_score computed from
unrounded normalized weights, then rounded - avoids 1.999998 drift).

### Regression check

combination + runtime bridge/score + resolver wiring + authority gate/binding/
readiness + learning loop/driver/triggers + outcome closure + runtime seam +
decision orchestrator -> `116 passed in 171.49s`. No regressions; Wave K
authority semantics untouched.

## Files changed

- `src/sigforge/layer7_evolution/alpha/combination.py` - created
- `tests/test_alpha_combination.py` - created
- SDD ledger: `task-1-brief.md` / `task-1-report.md` / `progress.md`
  (+ `phase0-audit.md` from Phase 0)

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact
- canonical hashes unchanged (evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`); `data/model_governance`
  MISSING
- Wave K uncommitted files untouched; no new registry/ledger/persistence; no
  wiring into Decision Context / AlphaGate / L5 (pure seam only)

## Known findings / deferred

- Wave M Phase 2 boundary: Decision Context seam (`DecisionState.alpha_combination`
  advisory attach, default None zero change) - NOT started.

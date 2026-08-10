# Task 4 Report: Shadow vs Combined — read-only comparison seam

## What I implemented

Created `src/sigforge/layer7_evolution/alpha/combination_comparison.py`:

- `CombinationComparison` frozen dataclass: available, baseline, combined,
  changed, score_before/after/delta, refs_before/after + refs_changed,
  weights_before/after + weights_changed, reasons + `to_dict()` (no
  expected_edge_bps fields).
- `compare_combination(*, signals, combination=None, baseline_weights=None)`:
  - empty/invalid inputs -> available=False (fail-closed)
  - combination None / not "combined" -> available=True, changed=False
    (no combined advantage)
  - combined -> baseline = no-combination view (or caller-provided
    baseline_weights normalized + equal-weight score); score/refs/weights
    diffs reported; changed=True
  - invalid baseline_weights -> available=False (fail-closed)
  - accepts AlphaCombination object, its `to_dict()`, or state dict

Pure and read-only; no production wiring changed; no registry/ledger/
persistence; no expected_edge_bps.

## What I tested and test results

Created `tests/test_alpha_combination_comparison.py` (11 tests): empty inputs
fail-closed; no combination -> no advantage; blocked combination -> no
advantage; combined changed vs no-combination; baseline_weights score delta;
invalid baseline weights fail-closed; dict-form combination; subset refs
changed; no expected_edge_bps in output; to_dict; production path (analyze with
provider -> state combination -> comparison available + changed).

## TDD Evidence

### RED

Command: `python -m pytest tests/test_alpha_combination_comparison.py -q`

Result: `ImportError: cannot import name 'combination_comparison'` - genuine
RED.

### GREEN

Command: `python -m pytest tests/test_alpha_combination_comparison.py -q`

Result: `11 passed in 34.13s`.

### Regression check

comparison + combination/context/weights + authority comparison + runtime seam
+ resolver wiring + authority binding + learning loop/driver/triggers +
outcome closure + decision orchestrator + production alpha runtime ->
`126 passed`. Default path equivalent; no regressions.

## Files changed

- `src/sigforge/layer7_evolution/alpha/combination_comparison.py` - created
- `tests/test_alpha_combination_comparison.py` - created
- SDD ledger: `task-4-brief.md` / `task-4-report.md` / `progress.md`

## Checks

- `git diff --check`: clean
- Frozen Zone: 0 contact
- canonical hashes unchanged (evaluation `734EB568`, decision_ledger
  `ECA468C5`, signals `DA8981D0`, chroma `20B4D0BB`); `data/model_governance`
  MISSING
- No new registry/ledger/persistence; no expected_edge_bps; no AlphaGate /
  direction / size / symbol / portfolio / L5 / OMS contact

## Known findings / deferred

- Wave M Phase 5 boundary: Production Alpha Combination Readiness Gate
  (reuse Wave K readiness pattern; Production Enablement default BLOCKED) -
  NOT started.

# Task 4 Brief: Shadow vs Combined — read-only comparison seam

## Goal

Wave M Phase 4: pure comparison between baseline (no combination) and the
``AlphaCombination`` for the SAME alpha inputs. Mirrors the Wave K
``authority_comparison`` pattern. Read-only; no expected_edge_bps; no
AlphaGate/direction/size/symbol/portfolio/L5/OMS contact; no new
registry/ledger/persistence.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/combination_comparison.py`
- Create: `tests/test_alpha_combination_comparison.py`
- SDD ledger: `task-4-brief.md` / `task-4-report.md` / `progress.md`

## Interfaces

- `CombinationComparison` (frozen dataclass): available, baseline (dict),
  combined (dict), changed, score_before, score_after, score_delta,
  refs_before, refs_after, refs_changed, weights_before, weights_after,
  weights_changed, reasons + `to_dict()` (no expected_edge_bps fields).
- `compare_combination(*, signals, combination=None, baseline_weights=None)`:
  - empty signals -> available=False, changed=False
  - combination None / not "combined" -> available=True, changed=False with
    reasons (no misleading combined advantage)
  - combined -> baseline = no-combination (or equal/baseline_weights view);
    changed=True; score/refs/weights diffs reported
  - invalid baseline_weights -> available=False (fail-closed)
  - accepts `AlphaCombination` object or its `to_dict()` / state dict

## Steps

- [ ] Step 1: RED - `pytest tests/test_alpha_combination_comparison.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - comparison + combination/context/weights +
      orchestrator + authority comparison + learning production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent Phase 4 commit.

## Acceptance

- Same-input baseline vs combined comparison is pure and read-only; blocked /
  insufficient inputs never report a combined advantage.
- No expected_edge_bps; combined_score never converted to edge.
- Default / no-combination path equivalent (no production wiring change).

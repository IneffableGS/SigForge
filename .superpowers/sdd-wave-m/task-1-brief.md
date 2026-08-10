# Task 1 Brief: Multi-Alpha Combination Core (pure, fail-closed)

## Goal

Wave M Phase 1: pure ``combine_alpha_signals(...) -> AlphaCombination`` seam.
Multiple resolver-eligible alpha signals -> selected refs + normalized weights +
combined advisory score. STRICTLY no ``expected_edge_bps`` derivation; no
AlphaGate / L5 / portfolio / execution / registry / ledger / persistence.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/combination.py`
- Create: `tests/test_alpha_combination.py`
- SDD ledger: `task-1-brief.md` / `task-1-report.md` / `progress.md`

## Interfaces

- `AlphaCombination` (frozen dataclass): state (`combined|blocked|no_alpha`),
  selected_alpha_refs, weights (normalized, sum=1), combined_score | None,
  regime, reasons + `to_dict()` (MUST NOT contain `expected_edge_bps`).
- `combine_alpha_signals(*, signals, regime="", weights=None) -> AlphaCombination`:
  - empty signals -> `no_alpha`
  - duplicate alpha_ref -> `blocked`
  - symbol / regime / horizon consistency -> mismatch = `blocked`
  - weights: negative / non-finite / unknown key / does not cover all signals
    -> `blocked`; absent -> equal weights
  - normalize weights to sum 1.0
  - combined_score = weighted mean of per-signal composite scores (None when
    none scorable); NEVER an edge
  - supports dataclass signals (AlphaSignalInput / ProductionAlphaSignal) and
    dict-form signals (resolver ``state["alpha_signals"]`` style)

## Steps

- [ ] Step 1: RED - `pytest tests/test_alpha_combination.py` fails.
- [ ] Step 2: Implement `combination.py`.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - combination + alpha runtime bridge / resolver /
      authority gate / learning loop production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent Phase 1 commit.

## Acceptance

- Multi-signal combination works with equal and explicit weights.
- Every fail-closed case (empty / duplicate / inconsistency / invalid weights)
  returns blocked|no_alpha, never raises into production.
- No `expected_edge_bps` in any output; Wave K authority semantics untouched;
  default Decision Context / production behavior untouched (no wiring).

# Task 2 Brief: Decision Context Seam — AlphaCombination → DecisionState

## Goal

Wave M Phase 2: attach Phase 1 `AlphaCombination` to the DecisionState as an
optional advisory context (`state["alpha_combination"]`, default absent/None).
Derived from existing resolver-eligible signals via `combine_alpha_signals`.
Fail-closed and zero decision impact on the default path.

## Files

- Modify: `src/sigforge/layer7_evolution/alpha/combination.py`
  (add `attach_combination_to_state(state, *, regime="", weights=None)`)
- Modify: `src/sigforge/layer4_decision/state.py`
  (add `alpha_combination: dict | None` to DecisionState TypedDict)
- Modify: `src/sigforge/layer4_decision/orchestrator.py`
  (call the helper when `state["alpha_signals"]` present; default path untouched)
- Create: `tests/test_alpha_combination_context.py`
- SDD ledger: `task-2-brief.md` / `task-2-report.md` / `progress.md`

## Interfaces

- `attach_combination_to_state(state, *, regime="", weights=None) -> dict`:
  - no signals -> state unchanged (no key added)
  - signals + combined -> `state["alpha_combination"] = combination.to_dict()`
  - signals + blocked -> `state["alpha_combination"] = None` (fail-closed)
  - NEVER sets/derives `expected_edge_bps`
- Orchestrator: after alpha attach block, if `state.get("alpha_signals")` ->
  call helper with the resolved `regime`.

## Steps

- [ ] Step 1: RED - `pytest tests/test_alpha_combination_context.py` fails.
- [ ] Step 2: Implement (combination helper + state field + orchestrator call).
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - combination + orchestrator/decision + runtime seam +
      authority + learning production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent Phase 2 commit.

## Acceptance

- `alpha_provider=None` / default analyze path: no `alpha_combination` key,
  behavior byte-equivalent.
- Combination present only when resolver-eligible signals exist; blocked ->
  None; no edge fields anywhere.
- TradeIntent direction/size/symbol unchanged; no AlphaGate edge / portfolio /
  execution / L5 contact; no registry/ledger/persistence.

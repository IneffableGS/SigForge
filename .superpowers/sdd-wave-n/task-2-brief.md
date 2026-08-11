# Task 2 Brief: Production Shadow Runtime

## Goal

Wave N P2: wire the P1 production provider into the analyze path via a
profile flag (`AnalysisProfileSettings.alpha_runtime_enabled`, default False).
Enabled profile -> resolver -> shadow + combination context attach in real
analyze runs; default path (flag off / provider None) byte-equivalent.
Shadow/advisory only; no decision weighting; no authority enablement.

## Files

- Modify: `src/sigforge/core/config/settings.py`
  (`AnalysisProfileSettings.alpha_runtime_enabled: bool = False`)
- Modify: `src/sigforge/application/factory.py`
  (AnalyzeService.analyze: build production provider when profile flag enabled
  and `alpha_provider` param is None)
- Create: `tests/test_production_shadow_runtime.py`
- SDD ledger: `task-2-brief.md` / `task-2-report.md` / `progress.md`

## Steps

- [ ] Step 1: RED - `pytest tests/test_production_shadow_runtime.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - shadow runtime + provider + runtime seam +
      combination context + authority binding + learning production paths.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent P2 commit.

## Acceptance

- Flag default False; default analyze path unchanged.
- Enabled profile + seeded factor store -> analyze attaches
  alpha_signals/alpha_shadow/alpha_combination (production path).
- No edge derivation; no authority enablement; no Frozen contact.

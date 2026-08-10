# Task 2 Report: Production Shadow Runtime

## What I implemented

- `settings.py`: `AnalysisProfileSettings.alpha_runtime_enabled: bool = False`
  (default off -> zero change).
- `factory.py` (AnalyzeService.analyze): when `alpha_provider` param is None
  and the resolved profile has `alpha_runtime_enabled=True`, build the P1
  production provider and run it through the same advisory
  `build_alpha_runtime_resolver(mode="shadow")`. Default path untouched.
  Note: this file also carries an uncommitted Wave K hunk in the same region;
  documented boundary accommodation (same as Wave L P2 admin.py).

## What I tested and test results

Created `tests/test_production_shadow_runtime.py` (3 tests): flag default
False; enabled profile + seeded factor store -> analyze attaches
alpha_signals/alpha_shadow/alpha_combination + intent.alpha_ref (production
path); default (no flag) -> no alpha context.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_production_shadow_runtime.py -q`

Result: `AttributeError: AnalysisProfileSettings has no attribute
'alpha_runtime_enabled'` - genuine RED.

### GREEN

Command: `python -m pytest tests/test_production_shadow_runtime.py
tests/test_production_provider.py tests/test_alpha_runtime_seam.py -q`

Result: `13 passed in 81.38s`.

### Regression check

shadow runtime + provider + runtime seam + combination context + authority
binding + learning driver + outcome closure + decision orchestrator ->
`52 passed`. Default path byte-equivalence re-verified.

## Files changed

- `src/sigforge/core/config/settings.py` - modified (flag)
- `src/sigforge/application/factory.py` - modified (provider wiring; mixed
  Wave K hunk documented)
- `tests/test_production_shadow_runtime.py` - created
- SDD ledger: `task-2-brief.md` / `task-2-report.md` / `progress.md`

## Checks

- `git diff --check`: clean; Frozen Zone: 0 contact
- canonical hashes unchanged; `data/model_governance` MISSING
- No edge derivation; no authority enablement; shadow/advisory only

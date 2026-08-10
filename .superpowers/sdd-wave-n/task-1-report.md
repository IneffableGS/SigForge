# Task 1 Report: Production Alpha Provider

## What I implemented

Created `src/sigforge/layer7_evolution/alpha/production_provider.py`:
- `_profile_config_fingerprint(factor_sets)` - deterministic fingerprint from
  resolved profile factor sets.
- `produce_from_panel_store(...)` - reads latest factor panel from the profile
  `FactorPanelStore` and produces a `ProductionAlphaSignal` (fail-closed: no
  panel / no symbol -> `[]`; never derives `expected_edge_bps`).
- `ProductionAlphaProvider` - callable `(symbol, horizon, regime) -> list`.
- `build_production_alpha_provider(app, *, profile=None)` - returns None when
  the profile factor store is missing, else a provider bound to the profile
  factor-set fingerprint.

Read-only: no governance writes (the `alpha-produce` CLI remains the recording
path); no registry/ledger/persistence.

## What I tested and test results

Created `tests/test_production_provider.py` (8 tests): real panel -> signal with
provenance; empty store / missing symbol -> []; provider callable; stable config
fingerprint; build with/without store; no edge derivation.

## TDD Evidence

### RED

Command: `python -m pytest tests/test_production_provider.py -q`

Result: `ImportError: cannot import name 'production_provider'` - genuine RED.

### GREEN

Command: `python -m pytest tests/test_production_provider.py
tests/test_signal_production.py tests/test_alpha_runtime_bridge.py -q`

Result: `25 passed in 2.12s`.

## Files changed

- `src/sigforge/layer7_evolution/alpha/production_provider.py` - created
- `tests/test_production_provider.py` - created
- SDD ledger: `task-1-brief.md` / `task-1-report.md` / `progress.md`

## Checks

- `git diff --check`: clean; Frozen Zone: 0 contact
- canonical hashes unchanged; `data/model_governance` MISSING
- Default path untouched (no production wiring in this phase)

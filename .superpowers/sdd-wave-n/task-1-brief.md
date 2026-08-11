# Task 1 Brief: Production Alpha Provider

## Goal

Wave N P1: a real production alpha provider that reads the latest factor panel
from the profile `FactorPanelStore` and produces `ProductionAlphaSignal`
objects (fail-closed: no data -> `[]`). Reuses A1/A2 producer semantics; the
`alpha-produce` CLI remains the governance recording path (provider is
read-only). No expected_edge_bps; no registry/ledger writes.

## Files

- Create: `src/sigforge/layer7_evolution/alpha/production_provider.py`
- Create: `tests/test_production_provider.py`
- SDD ledger: `task-1-brief.md` / `task-1-report.md` / `progress.md`

## Interfaces

- `produce_from_panel_store(factor_store, *, symbol, horizon,
  config_fingerprint, hypothesis_id="ob_alpha_v1", model_id="",
  exchange="binance_futures") -> list[ProductionAlphaSignal]`
- `ProductionAlphaProvider(factor_store, config_fingerprint, hypothesis_id=...,
  model_id="", exchange="binance_futures")` with `__call__(symbol, horizon,
  regime) -> list[ProductionAlphaSignal]`
- `build_production_alpha_provider(app, *, profile=None) -> Callable | None`
  (None when the profile factor store is missing; config fingerprint derived
  from resolved profile factor_sets)

## Steps

- [ ] Step 1: RED - `pytest tests/test_production_provider.py` fails.
- [ ] Step 2: Implement.
- [ ] Step 3: GREEN.
- [ ] Step 4: Regression - provider + signal production + runtime bridge.
- [ ] Step 5: Checks - diff-check / Frozen / canonical / worktree.
- [ ] Step 6: Commit - independent P1 commit.

## Acceptance

- Real panel -> governed signal with provenance; no data -> [] (fail-closed).
- No expected_edge_bps; no governance writes; default path untouched.

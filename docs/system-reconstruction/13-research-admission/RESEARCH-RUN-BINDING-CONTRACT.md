# ResearchRun Binding Contract

## 1. Baseline

- Branch: `master`
- HEAD: `da74a1f1df694d59c682daf6ae0fd7eebb0c29cb`
- Existing WIP in `research_run.py`, `research_run_store.py`, and
  `hg13_research_run_builder.py` was reviewed and reused; unrelated WIP was
  preserved.
- Frozen Zone was zero-diff at baseline and after implementation.

## 2. Contract Resolution

- `ResearchIntent` remains an application request with no identity.
- `ResearchRequirement.requirement_id` remains the existing requirement
  reference; multiple intents may resolve to one requirement.
- `ResearchDataAdmission` remains an eligibility result and receives no ID or
  fingerprint. The admitted object itself is persisted in `ResearchRun`.
- `ReplayManifest` remains the L1 replay authority. `ResearchRun` stores only
  its existing `replay_manifest_ref`.

## 3. Contract Change

`ResearchRun` now carries the existing `ResearchDataAdmission`, its
`admission_dataset_ref` and `admission_requirement_id` references, and
`replay_manifest_ref`. These are provenance bindings, not identity inputs.
`research_run_id` and `run_fingerprint` semantics are unchanged.

## 4. ResearchRun Binding

The canonical builder and shared run verifier check:

- admitted status;
- admission dataset reference and `DatasetIdentity`;
- admission requirement reference and `ResearchRequirement`;
- admission replay reference, run replay reference, and `ReplayManifest`;
- replay manifest dataset reference and any supplied byte/logical identities.

The canonical path requires replay semantics and a manifest. NO_REPLAY was not
implemented.

## 5. Persistence / Reload

The canonical entry persists and reloads the manifest from its explicit
`replay_manifest.json` path before building the run. `ResearchRunStore` saves
the admission object with the run and applies the same verifier on save,
`find_run`, and `load_sequence`. Reload of a bound run requires the resolved
`ResearchRequirement` and `ReplayManifest`; it does not guess or search by
timestamp, symbol, or directory.

Old runs with no binding remain readable as unbound. Partial or tampered
bindings are not canonical. No migration or inferred binding is performed.

## 6. Negative Tests

`tests/test_research_admission_contract.py` covers dataset, requirement,
admission status, admission-to-replay, replay-to-dataset, missing binding,
tampered reload, legacy unbound reads, duplicate identity behavior, and absence
of new identity namespaces.

## 7. Real Binance Historical Test

Read-only live run through `CcxtOHLCVSource` (`ccxt_ohlcv`, Binance Spot public
OHLCV), then replayed from the persisted real dataset:

- Bars: `60`
- Dataset: `binance-spot-btcusdt-1h-1790481600000-1790694000000`
- Dataset identity: `3e30c0abc61a5ba996a5a2ade6bfaf2173ead5477585ea3d12aeb164626a7c0e`
- Admission: `ELIGIBLE`, requirement `req-h03-direct-v1`
- Replay manifest: `binance-spot-btcusdt-1h-1790481600000-1790694000000-replay`
- Run ID (both runs): `fa96131ca059077247ce6f1776b10c223d2fa66370e7132cbd84858f6f6086ce`
- Run fingerprint (both runs): `2a85e496a7672e892e12cec5a129aaf17b7bbfa0d3f3ceb07045c486756dd330`
- Reloaded admission matched the persisted admission; no orders or execution
  were performed.

## 8. Provenance

Producer: `canonical_research_entry` → `build_canonical_research_run`.
Contract: `ResearchRun` plus the existing L1 admission and replay contracts.
Verifier: `verify_run_binding` / `verify_run_references`.
Persistence: `ResearchRunStore`.
Evidence: 260 focused admission, ResearchRun, replay, dataset-identity, L1
eligibility, and consumer regression tests passed in the final verification;
this includes the live Binance smoke/reload/replay test. Ruff check,
format-check, and `git diff --check` passed.

## 9. Frozen Zone

`ZERO-DIFF` at baseline and final verification.

## 10. Git Commit

`feat(research): close canonical research admission binding` — commit SHA is
reported with the final delivery.

## 11. Remaining Blocker

None within this slice. Consumers that reload a bound run must supply the
existing requirement and replay manifest; Evidence and later stages remain out
of scope.

## 12. Final Verdict

`RESEARCH RUN BINDING CONTRACT = PASS`

# CryptoHFTData Adapter Reality / Contract Audit — Checkpoint 2

- Date: 2026-08-27
- Verdict: **PASS**
- Research-data test result: **29 passed**
  (`tests/test_research_data_cryptohftdata.py` +
  `tests/test_canonical_dataset.py`)

## Contract checks

1. The adapter is confined to `src/sigforge/research_data/`; a repository
   source scan found no production Python source importing
   `sigforge.research_data`.
2. SDK use remains pinned to `cryptohftdata==0.7.0`, the root API base URL is
   normalized to avoid the `/v1/v1` defect, and client construction explicitly
   passes `use_jwt=False`.
3. No-key operation selects the API transport; key presence only reports/selects
   S3 transport and does not rewrite data semantics.
4. Candle ingestion remains manifest-backed and `allow_partial=False`, then is
   independently checked for column shape, strict unique timestamps, exact 4h
   spacing, requested-range containment, finite positive OHLC, OHLC consistency,
   and non-negative volume.
5. Funding requires one exact `binance_futures/YYYY-MM-DD/{00|08|16}/...`
   mark-price object per settlement. Missing objects are hard failures.
6. Extraction accepts only rows whose `next_funding_time` is exactly boundary +
   8h and whose rate is finite; output rows must be strictly increasing/unique.
7. Canonical validation now fails closed on any missing required internal or
   edge funding boundary, in addition to causal missing alignment, non-finite
   rates, duplicates, non-grid timestamps, bar gaps/duplicates, out-of-bounds
   grids, and malformed candles.
8. New integrity metadata records requested and actual bounds, candle gaps and
   duplicates, common-grid omissions, funding duplicates/boundary violations/
   missing counts, exact successful mark-price object identifiers, and stable
   file hashes. Runtime wall-clock fields do not enter the fingerprint.

## Implementation decisions recorded

- Added `fetch_funding_boundary` so exact source keys can be retained without
  retaining large mark-price payloads.
- Added `build_dataset_integrity` instead of overloading funding tuples with
  provenance; this keeps the canonical row model simple and auditable.
- Kept canonical `runtime` fields outside the fingerprint while allowing their
  operational presence in manifest JSON, per explicit build-time requirement.
- Did not modify or stage the pre-existing working-tree changes to
  `scripts/chd_build_canonical.py` or the user operations incident log.

## Safety diff gate

- No changes to production execution/data providers.
- No changes to evaluator, cost, Gate, evidence, or Frozen Zone logic.
- No writes or semantic changes under `data/r3_window`.
- No mock/synthetic records are used as live evidence; unit fixtures exercise
  pure conversion/failure paths only and are separate from live E2E.

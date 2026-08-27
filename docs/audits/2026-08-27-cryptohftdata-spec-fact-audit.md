# CryptoHFTData Architecture / Spec — Fact Audit Gate #1

- Date: 2026-08-27
- Checkpoint: Architecture / Spec
- Scope: `docs/superpowers/specs/2026-08-27-cryptohftdata-adapter-design.md`,
  prior live-source audit, adapter implementation contract, Frozen Zone safety.
- Verdict: **PASS**

## Inputs checked

1. Prior live API audit evidence requires SDK `cryptohftdata==0.7.0`, the
   non-default root base URL because of the `/v1/v1` bug, `use_jwt=False`,
   venue `binance_futures`, manifest-backed candles with
   `allow_partial=False`, and mark-price-derived funding.
2. The H-XSEC research loader uses `{SYM}USDT-klines-4h.csv` plus
   `funding/{SYM}USDT.csv`, common timestamp intersection, open-time 4h bars,
   base-volume volume, and latest funding whose time is less than or equal to
   the bar timestamp.
3. Existing local state was inspected directly rather than inferred.

## Live facts checked

| Fact | Expected | Observed command/result |
|---|---:|---|
| Installed SDK version | `0.7.0` | local runtime printed `sdk 0.7.0` |
| Optional API key assumed absent? | no assumption | environment reports `api_key_present False` |
| Research-data tests | pass | 25 tests passed for source adapter and canonical logic |
| Frozen r3 fingerprint | unchanged | recomputed on disk and matched existing governance value |

## Hard-safety checks

- Requested E2E output remains isolated in `data/cryptohftdata_window/`.
- Writer rejects any resolved destination equal to or below
  `data/r3_window`; no r3 write path exists in the research package.
- No production module imports `sigforge.research_data`.
- Adapter instantiates the SDK with `use_jwt=False` and normalizes only the
  known trailing `/v1` default bug; it does not alter production semantics.
- Funding handling has no forward-fill fallback: missing boundary objects,
  malformed/non-finite values, duplicates, out-of-window rows, or missing
  causal alignment raise errors before canonical publication.
- Candles reject empty frames, missing columns, duplicate/out-of-order
  timestamps, spacing violations, range violations, NaN/non-positive OHLC,
  OHLC inconsistency, and negative volume.

## Spec correction applied before live execution

The original plan described the full modern window as its illustrative build.
Execution Amendment A now makes the required live E2E strictly bounded to
`2026-08-18T00:00:00Z..2026-08-26T20:00:00Z`, binds raw cache names to those
exact UTC dates, and requires per-boundary source identifiers and richer,
deterministic integrity metadata. This closes the ambiguity where previous
wider probe coverage could be mistaken for the bounded canonical dataset.

## Protected-path diff gate

At audit time, tracked modifications were limited to the pre-existing user
WIP files listed below; neither is staged by this checkpoint:

- `docs/ops/native-soak-incident-log.md`
- `scripts/chd_build_canonical.py`

No staged spec-audit change touches data, production logic, evaluator, cost,
Gate, evidence semantics, or any other Frozen Zone path.

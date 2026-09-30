# A2 — Directional Claim Implementation (IMPLEMENTED, real-data verified)

> **Status:** `IMPLEMENTED`. The approved A2 contract is realised and a REAL
> Binance-historical research run produced a real Directional `ClaimVerdict`
> that the EXISTING Qualification producer consumed.
> **Baseline:** branch `master`, base HEAD `4d0ec44`, 2026-09-30. Frozen Zone
> ZERO-DIFF.
> **Contract (normative):** `A2-DIRECTIONAL-CLAIM-CONTRACT.md` — APPROVED by the
> Human 2026-09-30 (`P4-A`, `P5-A`, `Q7-B`, `M1-A`; `R1`/`R2` `DEFERRED`).

---

## 1. Baseline

| Item | Value |
|---|---|
| Branch / base HEAD | `master` / `4d0ec44` |
| Frozen Zone | **ZERO-DIFF** |
| Pre-existing user WIP | untouched (12 tracked files + untracked set) |
| Success criterion | a real Research Evidence → Directional Claim → real `ClaimVerdict` → existing Qualification. **Not** `CLAIMED`/`QUALIFIED`. |

## 2. Authorized Scope

Human-authorised (capability-gap resolution, 2026-09-30): **additive, minimal**
changes to `src/sigforge/layer7_evolution/alpha/claim_evidence.py` and
`…/claim_verdict.py`, plus `src/sigforge/application/`, `tests/`, and this
directory. Everything else was forbidden, including any identity, threshold,
ledger-schema, Certification, D7 or execution-spine change.

## 3. Capability Gap (resolved)

The earlier phase was `BLOCKED` because the claim-plane contract files were
outside the permitted path and the existing Claim Plane is IC-only
(`load_claim_evidence` requires a universe + ≥10-symbol/≥210-ts 4h panel +
`factor_id`). The Human then authorised the two additive edits; this phase
implements exactly those and nothing more.

## 4. Implementation

| File | Change (additive only) |
|---|---|
| `src/sigforge/layer7_evolution/alpha/claim_evidence.py` | `VALID_CLAIM_TYPES` gains **`DIRECTIONAL_RETURN`**; `ClaimSubmission` gains `direction` / `run_id` / `evidence_id` / `sequence` with fail-closed validation (and a guard that those four are DIRECTIONAL-only); new `DIRECTIONAL_MEASUREMENT_KIND` + `DirectionalClaimEvidence` + `load_directional_claim_evidence()` (exact-binding, fail-closed). The IC loader and every IC rule are untouched. |
| `src/sigforge/layer7_evolution/alpha/claim_verdict.py` | `evaluate_claim` gains one dispatch line for `DIRECTIONAL_RETURN` **before** `load_claim_evidence`; new `_evaluate_directional_claim()` + `_directional_provenance_fingerprint()`. The IC path is byte-for-byte untouched. |
| `src/sigforge/application/directional_claim.py` | **new** producer/adapter: measurement, ledger append, submission builder, evaluator call, family multiplicity, qualification wiring, per-run evaluation contract, run orchestration. |
| `tests/test_a2_directional_claim.py` | **new** focused tests (T1–T26). |

Reused, never re-implemented: `build_directional_evidence` (canonical directional
evidence builder), `claim_stats.circular_block_bootstrap_means` /
`_bootstrap_ci` / `derive_window_seed`, `ClaimPolicy`, `ClaimVerdict`,
`build_qualification_result`, `evaluate_multiplicity` / `holm_step_down` /
`one_sided_p_value`.

## 5. ClaimSubmission

```text
claim_type = DIRECTIONAL_RETURN        direction = ±1  (Claim-level dimension)
run_id · evidence_id · sequence        explicit, deterministic binding
fail-closed: bad direction, missing run/evidence/sequence, invalid claim type,
             wrong binding, tampered statistic, ambiguous or injected evidence
no directional_min_samples · no effective_n · no new identity namespace
```

## 6. Directional `evaluate_claim`

```text
claim_type dispatch:  IC path (UNCHANGED) | DIRECTIONAL_RETURN -> directional evaluator
statistic   edge_bps = mean(direction-signed forward returns bps) - cost_bps (17.0, CONSERVATIVE_MODEL)
CI          circular block bootstrap, block = max(1, int(sqrt(n))), R = 5000,
            window seed = derive_window_seed(submission.seed, 0), single-sided
            lower = q(1-ci_level) = q(0.05), upper = q(ci_level) = q(0.95)
falsified   ci_upper < 0      (P4-A: no bps noise band)
criterion   edge_bps > 0 AND ci_low_bps > 0      (threshold 0)
lifecycle   CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED (existing ClaimVerdict)
            the verdict is RECOMPUTED from the raw signed returns, so a tampered
            stored statistic fails closed (INSUFFICIENT / measurement_tampered)
```

## 7. EvaluationLedger

The existing generic `EvaluationLedger` API is used with its own kind
`directional_claim_measurement` — **no schema change, no new ledger**. Each row
carries the six-field binding (claim_type, hypothesis_id, direction, run_id,
evidence_id, sequence), the raw `signed_returns_bps`, the recomputed statistic,
the approved bootstrap parameters and the evaluation-contract reference.
Lookups are exact-match only (never latest-record / time-window / fuzzy).

## 8. Qualification

`build_qualification_result` is called unchanged with the directional
`ClaimVerdict` and the claim's own OOS measurement artifact. `robustness` and
`replication` are deliberately absent ⇒ `NOT_RUN`, so **`QUALIFIED` stays
unreachable** exactly as `R1`/`R2 = DEFERRED` requires. No threshold was touched.

## 9. Real Research Run

Reused verified real run `data/foundation_runs/vs02b-h03` (BTC/USDT 1h, 1000 real
Binance klines); the run's dataset bytes were re-verified before re-measurement
(no new research protocol, no fixture, no synthetic data, no orders).

```text
dataset_ref  binance-spot-btcusdt-1h-1787000400000-1790596800000
run_id       50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736
sequence     6a2f8908b277c31b5fdf828df5e1dd4ebf68486b3739d9b0133d619818b17e9e
window       2026-08-19T23:00:00Z .. 2026-09-28T06:00:00Z   (purge_bars = horizon = 6)
```

| Direction | n | edge_bps | ci_low | ci_high | evidence_id | ClaimVerdict | Qualification |
|---|---|---|---|---|---|---|---|
| **LONG (+1)** | 497 | −3.9335 | −25.9431 | +19.5735 | `641cc97e…e877` | **NOT_CLAIMED** (`directional_criterion_failed`) | **NOT_QUALIFIED** |
| **SHORT (−1)** | 447 | −27.5737 | −37.6918 | **−17.5624** | `0ce1acbf…4850` | **FALSIFIED** (`ci_upper < 0`) | **NOT_QUALIFIED** |

Cross-check: the LONG net edge (−3.9335) reproduces the canonical run's
`net_edge_bps = -3.933` from an independent code path — the directional
measurement agrees with the existing measurement on the same real data.

Criteria on both: `oos = PASS`, `robustness = NOT_RUN`, `replication = NOT_RUN`,
`multiplicity = NOT_RUN` ⇒ `NOT_QUALIFIED`. Nothing was tuned to change the
outcome (`threshold / cost / sample / window / seed / R / CI / direction` all as
approved).

**Multiplicity (M1-A).** LONG + SHORT are one family (claim-level count
`attempt × direction`): `tests_conducted = 2`, `enumerated_attempt_count = 1`
(no attempt identity minted), `correction_required = True`, method
`holm-bonferroni` → status `DECLARED` (not VERIFIED ⇒ criterion `NOT_RUN`).

## 10. Tests

```text
Focused   : tests/test_a2_directional_claim.py — 28 passed (T1-T26 incl. binding
            fail-closed, tampered statistic, q(0.05)/q(0.95) CI, no noise band,
            family m=2, R1/R2 NOT_RUN, IC-path regression, no synthetic evidence)
Regression: claim/qualification/certification/threshold suites — 127 passed,
            5 skipped, 1 failed (PRE-EXISTING, unrelated: see §13)
            execution-plane set (VS-01A/B/C/D, C06/C07/C08, D7) — 130 passed /
            29 failed, ALL PRE-EXISTING (verified identical with HEAD's files)
Full pytest : NOT RUN (not claimed as PASS)
```

## 11. Provenance

```text
DatasetIdentity -> ReplayManifest -> ResearchRun (50ce0726…)
  -> AlphaEvidence + EvidenceIdentityV1 (RESEARCH_OOS_EDGE, horizon 6)
  -> Directional Claim Measurement (ledger kind directional_claim_measurement)
  -> ClaimSubmission (DIRECTIONAL_RETURN, direction ±1, run/evidence/sequence)
  -> EvaluationLedger -> ClaimVerdict (provenance_fingerprint binds the exact
     run + evidence + sequence + direction + trace)
  -> QualificationResult (claim_verdict_fingerprint = sha256(verdict payload))
```

Verdict provenance fingerprints: LONG `0051c06b…21cc`, SHORT `9b40ba47…4065`.
Artifacts: `data/foundation_runs/vs02b-h03/directional_claim/{evaluation_contract.json,
evaluation.db,multiplicity.json,long/*,short/*}`. The existing
`evaluation_contract.json`, `claim/*`, `criterion/*` and `evidence/*` artifacts
were **not** modified, so historical fingerprints remain valid.

## 12. Boundary

```text
R1: DEFERRED   R2: DEFERRED        EconomicBinding: NOT_AVAILABLE
Certification: NOT_RUN             D7 / C06 / C07 / C08 / OMS: unchanged
REAL_TRADING_ELIGIBLE: unchanged (FALSE)   Real orders: ZERO
Frozen Zone: ZERO-DIFF             Legacy claim path: untouched, never a source
New identity namespace: NONE       New Human Gate: NONE
Thresholds (22 / 17 / 50 / 200x3): unchanged    Ledger schema: unchanged
IC Claim path: unchanged (additive dispatch only)
```

## 13. Remaining Blocker

```text
NONE for this slice. Two PRE-EXISTING, unrelated test failures were measured and
are not attributable to this change:
  · tests/test_vs02b_real_research_foundation.py::test_t2_replay_and_run_from_real_data
    -> AdmissionBindingError ENTRY_ADMISSION_INELIGIBLE:PROVIDER_UNKNOWN
       (reproduced in isolation with no claim code in the path; none of the files
        in that path differ from HEAD)
  · 29 failures in the execution-plane set (VS-01C/D, C06, D7, ...)
    -> reproduced IDENTICALLY with HEAD's versions of the two files this slice
       modifies (11 failed/19 passed and 18 failed/111 passed, both exact matches)

Open (not blockers): R1 robustness and R2 replication criteria remain DEFERRED,
which keeps robustness/replication NOT_RUN and QUALIFIED unreachable by design.
```

## 14. Final Verdict

```text
A2 Contract Approval  = APPROVED
Implementation Ready  = YES
Directional Claim     = PASS (implemented; real-data verdict produced)
```

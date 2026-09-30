# A2-CLOSURE — Implementation Report

> **Status:** `PASS`. The real A2 Directional Claim results are now facts in the
> canonical `QualificationResultStore`, and the existing canonical certification
> path consumes them and stops honestly at `QUALIFIED` = false.
> **Baseline:** branch `master`, base HEAD `dde4007`, 2026-09-30. Frozen Zone
> ZERO-DIFF.
> **Scope:** one seam only. No new identity, no new Human Gate, no threshold or
> semantics change; `R1`/`R2` untouched.

---

## 1. Baseline

| Item | Value |
|---|---|
| Base HEAD | `dde4007` (post-A2 reconciliation) |
| Frozen Zone | **ZERO-DIFF** (before and after) |
| Pre-existing user WIP | untouched |
| A2 inputs | `data/foundation_runs/vs02b-h03/directional_claim/{long,short}/{measurement.json,submission.json,verdict.json,qualification.json}` |

## 2. Read-only Audit (Phase A)

| Question | Answer (code truth) |
|---|---|
| `QualificationResultStore` canonical owner | `src/sigforge/application/qualification_result_store.py` (HG-QR-08) |
| Write API | `store.write(result, target)` — append-only: same `result_id` idempotent, different content at the same target refused |
| Read / verify API | `store.find_by_id(result_id)` (exactly one match; 0 → `QUALIFICATION_ARTIFACT_NOT_FOUND`, >1 → `AMBIGUOUS`); `verify_qualification_result(result, store)`; `verify_qualification_result_reference(ref, store, …)` |
| Qualification identity | `result_id == qualification_result_fingerprint == SHA256(canonical sealed payload)` |
| How the A2 `qualification.json` was produced | `directional_claim.directional_claim_to_qualification` → `build_qualification_result` → written as a **bare** JSON file (no store envelope) |
| What was missing | **only persistence + the store envelope and identity lookup** — the result itself already existed |
| Is store persistence already implemented, just uncalled? | **Yes** — `write`/`find_by_id`/verifier all exist; the A2 adapter simply never called them |
| How does `form_candidate` look results up? | `qualification_store.find_by_id(qualification_result.result_id)` + `model_dump` equality + `verify_qualification_result` + `status == QUALIFIED` |
| Canonical certification path entry | `src/sigforge/application/canonical_certification_path.py` (`qualify_to_candidate`, `candidate_to_package`, `package_to_certification`) |
| Where should it stop on NOT_QUALIFIED? | `qualify_to_candidate` returns `StageRecord(stage="candidate", status="NO_CANDIDATE", detail="qualification=NOT_QUALIFIED")` and writes `candidate_status.json` — without touching `form_candidate` |
| Reusable stage records? | yes — that `StageRecord` + the three `*_status.json` artifacts |
| A second QualificationResult producer? | **none** |
| Legacy path bypassing the store? | **none** found |

## 3. Store Mapping

```text
A2 result file  data/foundation_runs/vs02b-h03/directional_claim/<dir>/qualification.json
      ↓  load_a2_qualification_result()   (accepts bare or enveloped doc; schema-validated)
QualificationResult (existing identity, unchanged)
      ↓  QualificationResultStore.write()  → {"kind":"qualification_result","result":…}
data/foundation_runs/vs02b-h03/closure/qualification/<dir>/qualification_result.json
      ↓  find_by_id(result_id)             (identity lookup only)
read-back  →  model_dump equality  →  verify_qualification_result(persisted, store)
```

## 4. Implementation

| File | Change |
|---|---|
| `src/sigforge/application/a2_closure.py` | **new**, thin adapter: `load_a2_qualification_result`, `persist_qualification_results`, `certify_stored_result`, `run_a2_closure`. Reuses the store, the verifier and `canonical_certification_path`; adds no semantics. |
| `tests/test_a2_closure.py` | **new**, 12 focused tests (T1–T17). |
| `data/foundation_runs/vs02b-h03/closure/**` | runtime artifacts (gitignored): `qualification/<dir>/qualification_result.json`, `qualification_store_refs.json`, `stage_result.json`, `<dir>/candidate_status.json`, `<dir>/evidence_package_status.json`, `<dir>/certification_status.json` |

## 5. Real A2 Inputs

```text
LONG   n=497  edge=-3.9335 bps   ci=[-25.9431,+19.5735]  ClaimVerdict NOT_CLAIMED
SHORT  n=447  edge=-27.5737 bps  ci=[-37.6918,-17.5624]  ClaimVerdict FALSIFIED
run_id    50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736
sequence  6a2f8908b277c31b5fdf828df5e1dd4ebf68486b3739d9b0133d619818b17e9e
```

## 6. Store Round-trip (real results)

| Direction | Stored `result_id` | qualification_status | claim_status | round-trip |
|---|---|---|---|---|
| LONG | `bdcfaecad36a8f0e026b0d37a79ad06762ba734f92a0b7278f0a63ce72349a38` | `NOT_QUALIFIED` | `NOT_CLAIMED` | verified (identical `model_dump`) |
| SHORT | `8800c2666e6accb689e8ad48a1db3a6851d6d860855d94817d9678e57d2a93d5` | `NOT_QUALIFIED` | `FALSIFIED` | verified (identical `model_dump`) |

```text
verify_qualification_result_reference(result_id, store, expected_research_unit=…,
                                      expected_hypothesis="H03")
  long  -> ok=False, reasons=("QUALIFICATION_STATUS:NOT_QUALIFIED",)
  short -> ok=False, reasons=("QUALIFICATION_STATUS:NOT_QUALIFIED",)
```

Both distinct identities coexist in one store without a new namespace. The only
reason the reference is not OK is the qualification status itself — the criterion
artifact (`oos`) re-hashed cleanly, and the research-unit / hypothesis / evaluation
bindings all matched.

## 7. Candidate Stop (real)

```text
stored NOT_QUALIFIED
      ↓ existing canonical_certification_path.qualify_to_candidate
StageRecord(stage="candidate", status="NO_CANDIDATE", detail="qualification=NOT_QUALIFIED")
candidate_status.json = {"stage":"candidate","status":"NO_CANDIDATE","detail":"qualification=NOT_QUALIFIED", …}
Candidate = NOT_CREATED   (form_candidate was never called; nothing fabricated)
```

Diagnostic (unchanged, not fixed here — see section 11):

```text
form_candidate hard requirements  : QUALIFIED + store lookup + evidence/strategy bindings
H03 downstream constraints        : production_hypothesis_id = "no-production-counterpart"
                                    (≠ "H03"), and no canonical H03 StrategyDefinition
```

## 8. EvidencePackage Diagnostic

```text
path taken: candidate is None  ->  candidate_to_package  ->  StageRecord(status="NOT_BUILT",
                                                                   detail="no candidate")
evidence_package_status.json = {"stage":"evidence_package","status":"NOT_BUILT","detail":"no candidate"}
EvidencePackage = NOT_CREATED
```

Recorded (unchanged) downstream fact: `build_evidence_package_from_alpha_evidence`
requires `evidence.evidence_gate_passed`, which is `ci_low >= 22 bps`; the
directional evidence has `ci_low = -25.9431` bps, so the producer would return
`None` even if a Candidate existed. **22 bps / 17 bps were not modified.**

## 9. Certification Diagnostic

```text
package is None  ->  package_to_certification  ->  StageRecord(status="NOT_RUN", detail="no package")
certification_status.json = {"stage":"certification","status":"NOT_RUN","detail":"no package"}
Certification = NOT_RUN   (no CertificationDecision fabricated)
```

This is `NOT_RUN` because Certification was never entered — it is not a criterion
`FAIL`. No Candidate or EvidencePackage was hand-built to reach it.

## 10. Tests

```text
Focused    : tests/test_a2_closure.py — 12 passed
             (T1/T2 both directions persisted, T3 identity, T4 evidence binding,
              T5 claim verdict, T6/T7 NOT_QUALIFIED blocks Candidate + honest stop,
              T8/T9/T10 no fabricated Candidate/Package/Certification,
              T11 wrong identity, T12 wrong run/unit binding,
              T13 tampered criterion artifact, T14 tampered stored payload,
              T15 missing store record / missing artifact, T16 no legacy import edge,
              T17 Frozen Zone unchanged)
Regression : A2 focused + qualification + claim + candidate + certification +
             VS-02B  = 202 passed, 3 skipped, 1 failed
             the single failure is the PRE-EXISTING
             tests/test_vs02b_real_research_foundation.py::test_t2_replay_and_run_from_real_data
             (ENTRY_ADMISSION_INELIGIBLE:PROVIDER_UNKNOWN, reproduced previously
              with HEAD's files and with no claim code in the path)
Full pytest : NOT RUN (not claimed as PASS)
```

## 11. Boundary

```text
R1: DEFERRED (semantic)          R2: DEFERRED (semantic)
H03 identity / LOCK / production_hypothesis_id / StrategyDefinition: NOT FIXED
multiplicity semantics: NOT CHANGED (still NOT_RUN; no VERIFIED producer invented)
EconomicBinding: NOT_AVAILABLE (zero fills)      Real Orders: ZERO
Certification: NOT_RUN            Candidate: NOT_CREATED   EvidencePackage: NOT_CREATED
D7 / C06 / C07 / C08 / OMS / Binance: untouched
REAL_TRADING_ELIGIBLE: unchanged (FALSE)
thresholds (22 / 17 / 50 / 200x3): unchanged
identity namespace / Human Gate: none created
Legacy: no import edge; untouched
Frozen Zone: ZERO-DIFF (before and after)
```

## 12. Git

```text
commit: feat(a2): close qualification persistence boundary
push  : NOT DONE
```

## 13. Remaining Blockers

```text
NONE for this slice. The mainline now stops for the RIGHT reasons and the stop is
machine-visible:

  R1/R2 undefined            -> semantic debt (Human)
  H03 identity/production    -> semantic/identity debt (Human)
  multiplicity VERIFIED      -> engineering debt (not this slice)
  package 22 bps gate        -> reached only via a QUALIFIED candidate

These were reported, not fixed. No candidate/economic shortcut was taken.
```

## 14. Final Verdict

```text
A2-CLOSURE                     = PASS
Qualification Store            = PASS (both real results persisted + round-trip verified)
Canonical Certification Path   = PASS (consumes the stored result, stops honestly)
Candidate                      = NOT_CREATED
EvidencePackage                = NOT_CREATED
Certification                  = NOT_RUN
EconomicBinding                = NOT_AVAILABLE
Real Orders                    = ZERO
```

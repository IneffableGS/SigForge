# VS-02D — Qualification Criteria Closure

> **Type:** Phase A read-only audit → **STOP (semantic definition gap)**.
> No implementation was performed because the audit found that two of the four
> qualification criteria have **no canonical statistical definition** and the
> third requires a verification step that no code produces.
> **Baseline:** `master` @ `35a784f`, 2026-10-01.

---

## 1. Baseline

```text
HEAD       35a784f919e12e124e17dbb15c7141bb11b0bd47   branch master
VS-01A..D  PASS · VS-02A/02B INCOMPLETE · VS-02C PASS
VS-02C real result (unchanged by this audit):
   LONG  claim CLAIMED      qualification NOT_QUALIFIED   criteria {oos PASS,
         robustness NOT_RUN, replication NOT_RUN, multiplicity NOT_RUN}
   SHORT claim NOT_CLAIMED  qualification NOT_QUALIFIED   criteria {oos PASS,
         robustness NOT_RUN, replication NOT_RUN, multiplicity NOT_RUN}
real run   data/foundation_runs/vs02c-h03-foundation/  (ResearchRun b50a4cbc…)
working tree: 19 modified tracked files (12 user WIP + 7 slice files) + untracked
          slice artefacts; untouched by this audit
Frozen Zone: ZERO-DIFF
```

---

## 2. Phase A Audit

### Q1 — OOS (canonical, real, PASS)

| item | finding |
|---|---|
| contract | `QualificationResult.criterion_artifacts` / `criterion_results` (`contracts/qualification_result.py:71-72`), criteria tuple `QUALIFICATION_CRITERIA = ("oos","robustness","replication","multiplicity")` |
| producer | `application/directional_claim.py :: directional_claim_to_qualification` supplies `entries["oos"] = (measurement_artifact, sha256)` for the **claim's own EVENT measurement artifact** |
| artifact | `data/foundation_runs/vs02c-h03-foundation/directional_claim/<dir>/measurement.json` |
| validator | `qualification_result_producer.build_qualification_result` — **existence + sha256 only** (`:63-73`); no statistical validator exists |
| store / consumer | `QualificationResultStore` + the certificate/candidate chain (not entered) |
| status | **PASS** (already real in VS-02C) |

### Q2 — ROBUSTNESS — **no canonical statistical definition → STOP-1**

| item | finding |
|---|---|
| contract | the criterion *slot* exists (`QUALIFICATION_CRITERIA`), but there is **no** robustness contract with an object / input / statistic / pass condition |
| producer | only the **legacy** VS-02B path writes `criterion/robustness.json` with the self-declared method `regime-sliced-edge-v1` (LONG-only, same dataset, 22 bps internal) |
| validator | none — `build_qualification_result` checks existence + sha256 only |
| store / consumer | n/a |
| evidence (file / symbol) | `docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9: "R1 = DEFERRED … `regime-sliced-edge-v1` … -> **NOT a canonical directional robustness criterion**"; `A2-DIRECTIONAL-CLAIM-APPROVAL.md:103` "Robustness \| unresolved \| HUMAN"; `A2-DIRECTIONAL-CLAIM-Q1-Q8-CALIBRATION.md:124/252` |
| status | **NOT_RUN** (nothing canonical to produce) |

### Q3 — REPLICATION — **no canonical statistical definition → STOP-2**

| item | finding |
|---|---|
| contract | criterion slot only; no definition of what replication requires (different window / symbol / sample / regime / run) |
| producer | only the legacy path's `cycle-agreement-v1` (same dataset split into thirds) |
| validator | none |
| evidence | `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9: "R2 = DEFERRED; `cycle-agreement-v1` … -> **NOT independent replication**; `h_xsec_4h_replication.py` = research-only, AUTHORITY=NONE"; approval doc: "Replication \| unresolved \| HUMAN" |
| status | **NOT_RUN** |

### Q4 — MULTIPLICITY — p-value basis **defined**; verification semantics **missing** (narrowed STOP-3)

| item | finding |
|---|---|
| family | `application/directional_claim.py :: directional_family_multiplicity` — M1-A: LONG+SHORT share ONE family, `tests_conducted = 2`, `enumerated_attempt_count = 1`, `correction_method = "holm-bonferroni"` |
| p-value basis | **DEFINED**: `application/multiplicity_governance.py :: one_sided_p_value(mean_bps, std_bps, n)` — "the normal approximation (consistent with the 1.96 × SE CI … used throughout the certification pipeline)", whose docstring states "For the purpose of Holm ordering, only the relative magnitude matters"; accepted by decision P5-A |
| status machine | `evaluate_multiplicity(tests_conducted=2, …)` → `correction_required = True`; with a declared method and no adjusted statistics the status is **DECLARED**; `COMPUTED` requires an `adjusted_statistics_ref`; **`VERIFIED` is documented ("independent verification produces VERIFIED") but no code path produces it** (grep: only the docstring and the Literal) |
| consumer | `build_qualification_result(..., multiplicity_governance=…)` maps status `VERIFIED`/`NOT_REQUIRED → PASS`, `BLOCKED → FAIL`, everything else (`DECLARED`/`COMPUTED`) → `NOT_RUN` (`qualification_result_producer.py:79-86`) |
| store | `directional_claim/multiplicity.json` (family dict, VS-02C) |
| status | **NOT_RUN** — not because the p-value basis is undefined, but because the *independent verification* step that the existing status machine requires for PASS has no canonical definition or implementation |

### Q5 — the criteria are hash-verified, not statistically validated

```text
FACT: build_qualification_result never inspects a criterion's statistical content.
      It resolves (path, sha256) and maps to PASS / FAIL / NOT_RUN
      (qualification_result_producer.py:58-73). Therefore "PASS" means "an artifact
      exists and its bytes hash as declared" — the statistical meaning of a
      criterion artifact lives entirely in its producer's semantics, which is why
      a missing producer definition cannot be worked around by writing a file.
```

---

## 3. Criterion Producer Matrix

| Criterion | Semantic owner | Producer | Input | Artifact | Validator | Store | Current status |
|---|---|---|---|---|---|---|---|
| OOS | claim measurement (`directional_claim_to_qualification`) | `application/directional_claim.py` (VS-02C path) | real EVENT claim measurement | `directional_claim/<dir>/measurement.json` | existence + sha256 (`qualification_result_producer`) | `QualificationResultStore` | **PASS** |
| ROBUSTNESS | **NONE — R1 DEFERRED / HUMAN** | only the legacy VS-02B self-declared `regime-sliced-edge-v1` (rejected as canonical) | — | — | existence + sha256 only | — | **NOT_RUN (STOP-1)** |
| REPLICATION | **NONE — R2 DEFERRED / HUMAN** | only the legacy `cycle-agreement-v1` (rejected as independent replication) | — | — | existence + sha256 only | — | **NOT_RUN (STOP-2)** |
| MULTIPLICITY | family = M1-A (defined); verification = **NONE** | `directional_family_multiplicity` + `evaluate_multiplicity` | 2 × p-value from `one_sided_p_value` | `directional_claim/multiplicity.json` | existence + sha256 only | — | **NOT_RUN (narrowed STOP-3)** |

---

## 4. Real Run (unchanged)

```text
no criterion artifact was produced by this slice; the VS-02C real results stand:
  LONG  CLAIMED      / NOT_QUALIFIED  (oos PASS, robustness NOT_RUN,
                                       replication NOT_RUN, multiplicity NOT_RUN)
  SHORT NOT_CLAIMED  / NOT_QUALIFIED  (same criterion profile)
ResearchRun b50a4cbc… · dataset_ref binance-spot-btcusdt-1h-1787176800000-1790773200000
EvidenceIdentity bc69f60d… · contract v2 c3dbf40d… (all unchanged)
```

---

## 5. STOP Conditions Triggered

```text
STOP-1  ROBUSTNESS has no canonical statistical definition
        (R1 = DEFERRED; the existing artifact is explicitly rejected as canonical;
         the approval record classifies the definition as HUMAN/unresolved)
STOP-2  REPLICATION has no canonical statistical definition
        (R2 = DEFERRED; same-dataset thirds are explicitly "NOT independent
         replication"; approval record: HUMAN/unresolved)
STOP-3  narrowed: the Holm p-value BASIS is defined (one_sided_p_value, P5-A),
        but the criterion can only PASS at governance status VERIFIED, and no
        canonical definition or implementation of "independent verification of the
        multiplicity correction" exists.

Everything else (OOS wiring, claim plane, real evidence, contract v2, MBB, EVENT
semantics, thresholds, Frozen Zone) is intact and unchanged.
```

```text
What a Human must decide before VS-02D can proceed (definition, not wiring):
  D-R1  the canonical robustness criterion for a directional EVENT claim —
        object, input, statistic, pass condition, and whether it may reuse the
        existing MBB artifact or must re-measure.
  D-R2  the canonical replication criterion — what counts as independent
        replication (independent time segment / symbol / dataset / run), and
        whether the project must acquire a second canonical dataset.
  D-R3  the meaning of "independent verification" for the m=2 Holm family
        (who verifies, over what artifact, producing which status).
```

---

## 6. Tests

```text
No test was added: nothing was implemented (a criterion with no statistical
definition cannot be tested without inventing that definition, which §3/§6 of the
order forbid).
Regression re-run to confirm this slice changed nothing:
   rtk pytest tests/test_vs02c_h03_claim_qualification.py -q   = 15 passed
   (VS-02C claim/qualification + H03 suites were green earlier this session:
    100 passed/5 skipped and 186 passed)
Full pytest: NOT RUN
```

---

## 7. Provenance / Boundary / Git

```text
provenance of this report's findings (file:line evidence)
  contracts/qualification_result.py:71-72,34 · contracts/qualification_result.py:27-31
  application/qualification_result_producer.py:39-99 (existence + sha256 mapping)
  application/directional_claim.py:257-300 (oos only) · :340-360 (multiplicity family)
  application/multiplicity_governance.py (statuses, one_sided_p_value docstring)
  docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-CONTRACT.md §2.9
  docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-APPROVAL.md:103-104

boundary
  code / contracts / thresholds / governance : UNCHANGED
  H03 EVENT · horizon 9 · contract v1/v2 · MBB · DatasetIdentity · ReplayManifest ·
  ResearchRun identity · Claim semantics · Qualification semantics : UNCHANGED
  new identity / Human Gate / synthetic artifact / legacy canonicalization : NONE
  Candidate / EvidencePackage / Certification / Authority / Execution : NOT ENTERED
  EconomicBinding : NOT_AVAILABLE · Real orders : ZERO
  Frozen Zone : ZERO-DIFF · Push : NOT DONE
  artefacts added: this file only (data/ runs untouched)
```

---

## 8. Final Verdict

```text
VS-02D Verdict:   BLOCKED

OOS:          PASS
ROBUSTNESS:   NOT_RUN   (STOP-1: no canonical definition)
REPLICATION:  NOT_RUN   (STOP-2: no canonical definition)
MULTIPLICITY: NOT_RUN   (narrowed STOP-3: verification semantics undefined)

Claim:         LONG CLAIMED / SHORT NOT_CLAIMED   (unchanged real verdicts)
Qualification: LONG NOT_QUALIFIED / SHORT NOT_QUALIFIED (unchanged, real)
Candidate:     NOT_RUN
Certification: NOT_RUN
EconomicBinding: NOT_AVAILABLE
Real Orders:   ZERO

STOP: three criterion definitions require a Human decision (D-R1 / D-R2 / D-R3).
No code was written; nothing was faked; the real QualificationResult stands as
NOT_QUALIFIED for both directions — which the order explicitly accepts as a
correct outcome.
```

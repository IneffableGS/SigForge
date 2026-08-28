# H-XSEC-4H-CHD-2026-08-R1 — Statistical / Family Closure -> Final Closure -> Independent Final Verification

* Date: 2026-08-28 · Mode: closure audit only. No OOS re-execution, no
  Discovery, no parameter search/adjustment, no result-driven cell selection,
  no new experiments, no push/PR/trading.
* Final verdict: **R1 NOT CERTIFIED / CLOSED**
* Independent final verifier: **PASS**

## 1. Fact reconciliation (evidence-first)

* Actual dataset fingerprint (stored = rebuilt = verified):
  `ee6a38645c08fa29aa8cab6f27f940efe72ea35a1eb9af9df52ba68668a5682a`
  Note: the fingerprint string supplied in the task background
  (`...ea6a6b8fa99cda6433d131c6341fc648`) does NOT match the repository value;
  per instruction the actual repository value is authoritative and was used
  throughout.
* Spec: `docs/research/2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md`
* Spec SHA-256: `1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648` (matches lock)
* Pre-OOS Readiness commit: `eba791e` (PASS)
* Frozen OOS commit: `af91931` (9/9 cells executed; independent verifier PASS;
  `certification_eligible_cells = NONE`)
* OOS results blob SHA: `bc4badf6d3bbeb9919e6454a1b3cb89ce26e60d5`
  (content SHA-256 normalized: `5ccb46ba4648c5bca631ccf60f41d10181c5ea233b1efc12fe5f1babf46a7d0b`)

## 2. Pre-registered multiplicity / family rule (audit result)

* CHD prereg section 7/9 and prereg lock define: `tests_conducted = 9`,
  `MULTIPLICITY_CORRECTION_REQUIRED` on every cell, eligible cells are only
  `CERTIFICATION_ELIGIBLE` and still require multiplicity correction + human
  replication; nothing auto-certifies.
* **No adjusted-inference method is pre-registered**: no method name, no alpha
  level, and no family-wise/FDR procedure appears in the prereg, prereg lock,
  `governance.py` (`MultiplicityStatus`), `validation.py`, or any existing
  evidence. The project's established multiplicity review (2026-08-27) states
  family-level adjusted evidence is "not established" until a correction /
  adjusted evidence exists.
* Conclusion (fail-closed): the pre-registered requirement is multiplicity
  **accounting + no promotion without correction**; this runner records that
  semantics and does **not** invent a correction method. Adjusted family
  inference = **NOT DEFINED / NOT EXECUTED**.
* Because raw eligibility is 0/9, the final verdict is fully determined by the
  frozen raw gate alone; no correction could change it.

## 3. Family closure (9 cells, raw gate recomputed from frozen OOS results)

| cell | OOSn | net bps | CI low bps | raw eligible |
|---|---:|---:|---:|---|
| k6-h6 | 282 | -1.89 | -19.36 | no |
| k6-h12 | 132 | +4.46 | -73.12 | no |
| k6-h24 | 60 | -21.51 | -150.26 | no |
| k12-h6 | 282 | +14.59 | -11.93 | no |
| k12-h12 | 132 | -12.95 | -99.98 | no |
| k12-h24 | 60 | +17.29 | -54.46 | no |
| k24-h6 | 282 | +4.49 | -13.57 | no |
| k24-h12 | 132 | -7.74 | -62.17 | no |
| k24-h24 | 60 | +69.03 | +0.64 | no |

* Raw eligible: **0/9** (recomputed == published for every cell).
* Every cell: `CI_BELOW_THRESHOLD`; k6-h6/k6-h24/k12-h12/k24-h12 also
  `NEGATIVE_NET_EDGE`; all cells carry `SPREAD_UNKNOWN_FAIL_CLOSED` and
  `MULTIPLICITY_CORRECTION_REQUIRED` (frozen semantics preserved).
* No cell is described as Alpha or Candidate; the outcome is not an assertion
  that alpha does not exist.

## 4. Final closure

* `R1_NOT_CERTIFIED_CLOSED` — no cell satisfies the complete frozen
  certification semantics; nothing was adjusted, and no substitute cell was
  sought.
* `certification_eligible_cells = NONE`; `adjusted_inference_executed = false`.

## 5. Independent final verification (PASS)

`final_verifier.py` re-read the dataset fingerprint, spec, frozen OOS results
(blob-verified against commit `af91931`), and the published closure evidence,
then independently recomputed family membership (9/9 exact ids+order), raw
eligibility (0/9), the final verdict, and confirmed that no unregistered
adjusted method was claimed. Problems: none.

## 6. Closure audit

* git status: only pre-existing USER WIP remains modified/untracked; nothing
  staged by this work.
* Frozen Zone diff: no changes to prereg, prereg lock, evaluator, validation,
  Gate, governance, production, or `data/r3_window`.
* Dataset: `data/cryptohftdata_long_window_s3` untouched (fingerprint verified
  before and after; closure only read it).
* USER WIP: preserved unstaged/uncommitted.
* Evidence completeness: `family_closure_runner.py`, `family_closure.json`,
  `final_closure.json`, `final_verifier.py`, `final_verify_report.json`, this
  report.
* No push/PR/trading; no new preregistration, Wave, Sprint, or backlog created.

Machine-readable evidence: `family_closure.json`, `final_closure.json`,
`final_verify_report.json`.

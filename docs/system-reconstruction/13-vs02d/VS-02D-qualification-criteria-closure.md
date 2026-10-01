# VS-02D — Qualification Criteria Semantic Closure

> **Type:** Phase A read-only audit + complete Human Decision Package.
> **Verdict:** `VS-02D = BLOCKED` (semantic definitions missing; nothing invented).
> **Baseline:** `master` @ `5f8d1e2`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **No implementation was performed.** This document is the only artefact of
> the slice (plus the audit-checkpoint commit of this file).

---

## 1. Baseline

```text
HEAD        5f8d1e2  (docs(vs02d): record qualification-criteria audit)
branch      master
prior slice 35a784f  feat(h03): lock H03 statistical contract (VS-02C)

VS-01A..D   PASS
VS-02A/B    INCOMPLETE
VS-02C      PASS

real run    data/foundation_runs/vs02c-h03-foundation/
ResearchRun b50a4cbc2e64553d91d5ab7235eb1285b9c2726d0f6b5413cfea77df1a89f5f5
dataset_ref binance-spot-btcusdt-1h-1787176800000-1790773200000 (1000 closed 1h bars)
evidence    EvidenceIdentityV1 bc69f60d… · statistical contract v2 c3dbf40d…

LONG   n 14 · gross 105.741182 · net 88.741182 · claim CI [27.571516, 148.748147]
       ClaimVerdict CLAIMED · QualificationResult NOT_QUALIFIED
SHORT  n 14 · gross 9.749105   · net -7.250895  · claim CI [-34.842094, 22.279265]
       ClaimVerdict NOT_CLAIMED · QualificationResult NOT_QUALIFIED

both   criterion_results = {oos PASS, robustness NOT_RUN,
                            replication NOT_RUN, multiplicity NOT_RUN}

working tree  19 modified tracked files (12 pre-existing user WIP + 7 slice files)
              + untracked slice artefacts; untouched by this audit
Frozen Zone   ZERO-DIFF
orders        ZERO          push: NOT DONE
```

---

## 2. Phase A Audit — trace to semantics, not to producers

Trace rule used for every criterion (§6 of the order):

```text
SEMANTICS → CONTRACT → INPUT → MEASUREMENT → STATISTIC → PASS CONDITION
          → PRODUCER → ARTIFACT → VALIDATOR → STORE → QUALIFICATION CONSUMER
```

### Q1 — OOS: canonical and already satisfied

| element | finding | evidence |
|---|---|---|
| contract | criterion slot `oos` in `QUALIFICATION_CRITERIA` | `contracts/qualification_result.py:34` |
| semantics | the claim's own OOS measurement artifact is the evidence; its statistical meaning comes from the claim plane, not from the qualification producer | `application/directional_claim.py:271-283` |
| producer | `directional_claim_to_qualification` supplies `entries["oos"] = (measurement.json, sha256)` | `directional_claim.py:279-281` |
| artifact | `directional_claim/<direction>/measurement.json` | VS-02C run |
| validator | existence + sha256 only | `qualification_result_producer.py:58-73` |
| store / consumer | `QualificationResultStore`; `verify_qualification_result*` | `qualification_result_verifier.py` |
| status | **PASS** — no re-implementation needed, nothing to decide | — |

### Q2 — ROBUSTNESS (R1): no canonical statistical definition

```text
R1  canonical object .............. NONE
R2  input population ............. NONE
R3  statistic .................... NONE
R4  pass condition ............... NONE
R5  may it reuse the MBB artifact? UNDEFINED (MBB today is an inference
                                  artifact; whether robustness *is* MBB, or MBB is
                                  merely an input, is exactly the undecided point)
R6  must it be re-measured? ...... UNDEFINED
R7  does it need independent data? UNDEFINED (a regime/block slice is the
                                  same dataset; only the partition is independent)
```

| element | finding | evidence |
|---|---|---|
| contract | the criterion *slot* exists; no object / input / statistic / pass condition is defined anywhere | `contracts/qualification_result.py:34` |
| only in-tree producer | `build_criterion_artifacts` → `criterion/robustness.json`, method `regime-sliced-edge-v1`: volatility-median regime split, `_edge_stats(..., min_edge_bps=22.0)` per regime, **LONG-only** (`p.raw_prob > 0.5`), same dataset, **no pass condition** | `application/research_foundation_run.py:146-155` |
| legal status of that artifact | **explicitly rejected as canonical** | `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9 |
| research-only precedent | `scripts/h_xsec_4h_robustness.py` — pre-declared checks (cost sensitivity 1.5x/2x, BTC-exposure/beta, degraded-parameter), verdict PASS/WEAK/FAIL; `AUTHORITY=NONE`, other hypothesis/cell/cost | `docs/audits/2026-08-27-h-xsec-official-evidence/robustness_result.json` |
| may it be canonicalised? | **NO** — adopting a research-only criterion is forbidden | `2026-09-30-directional-return-claim-a1-decision.md` §4 |
| available primitives | `filter_events_by_regime` (PIT regime slicing + lookback), `regime_label.annotate_regime_labels`, `_edge_stats`, `claim_stats.circular_block_bootstrap_means` / `_bootstrap_ci`, `research/evaluator.bootstrap_mean_ci`, `wave2b.time_block_bootstrap_mean_ci`, `purged_cv.walkforward_oos_indices` | `canonical_research_measurement.py:232`; `alpha/regime_label.py:186`; `claim_stats.py:46,76`; `evaluator.py:114`; `wave2b.py:51`; `purged_cv.py:19` |
| status | **NOT_RUN** (STOP-1) | — |

### Q3 — REPLICATION (R2): no canonical definition of independence

```text
P1  what makes it independent? .... UNDEFINED (time / symbol / dataset / run /
                                   regime / independent implementation)
P2  are same-dataset splits replication? NO — already ruled out in writing
P3  is a second DatasetIdentity required? UNDEFINED (follows from P1)
P4  statistic ..................... UNDEFINED
P5  pass condition ................ UNDEFINED
```

| element | finding | evidence |
|---|---|---|
| in-tree producer | `cycle-agreement-v1` — the run's own population split into chronological thirds, sign-agreement of the three edges | `research_foundation_run.py:156-163` |
| legal status | **"NOT independent replication"** | `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9 |
| genuine precedent | `scripts/h_xsec_4h_replication.py` — own loader, own common grid, own ranking, own funding alignment; reuses only frozen canonical primitives; parameters frozen in the pre-registration; first-round results used only for the final comparison | script docstring |
| what that precedent actually measures | a **delta / tolerance comparison** between first-round and replicated statistics — i.e. implementation-independence / determinism on the **same data**, not out-of-sample replication | `docs/audits/2026-08-27-h-xsec-official-evidence/replication_result.json` |
| may it be canonicalised? | **NO** — research-only, `AUTHORITY=NONE` | `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9 |
| status | **NOT_RUN** (STOP-2) | — |

### Q4 — MULTIPLICITY: family closed, verification semantics open

```text
CLOSED : Holm step-down procedure      (RG-06, Human Gate 2026-09-17)
CLOSED : correction_required = tests_conducted > 1   (RG-05)
CLOSED : family = declared attempt/hypothesis family, M1-A (LONG+SHORT share ONE)
CLOSED : p-value input = one_sided_p_value (i.i.d. normal approximation, P5-A)
OPEN   : what fact sets status VERIFIED, who produces it, what is verified
```

| element | finding | evidence |
|---|---|---|
| M1 | `VERIFIED` is a documented status ("independent verification produces VERIFIED") with **no producer anywhere**; only the docstring and the type literal mention it | `application/multiplicity_governance.py:28-34,1-18` |
| M2 | no actor is defined; `qualification_result_producer` never produces it | `qualification_result_producer.py:75-86` |
| M3 | verification object undefined (corrected statistics / ordering / family membership / ledger reconciliation) | `POST-A2-HUMAN-DECISION-OPTIONS.md` §8 |
| M4 | no input artifact contract | idem |
| M5 | no output contract (and creating a new identity is forbidden) | `A2-...-APPROVAL.md` §4 |
| M6 | `COMPUTED` = adjusted statistics exist (`adjusted_statistics_ref` present); `VERIFIED` = an independent verification act — the code shows the distinction, governance does not define the second | `multiplicity_governance.py:74-86,1-18` |
| M7 | `DECLARED → COMPUTED → VERIFIED` comes from `CHG-2026-09-018` (RG-05 multiplicity governance); the third stage was declared as a status vocabulary without an owning act | `docs/governance/CHANGE-LEDGER.md` CHG-2026-09-018 |
| mapping consumer | `VERIFIED`/`NOT_REQUIRED → PASS`; `BLOCKED → FAIL`; `DECLARED`/`COMPUTED → NOT_RUN` | `qualification_result_producer.py:79-86` |
| real H03 artifact | `p_values = [0.649507, 0.044353]`, `holm_reject = [false, false]`, `correction_method = holm-bonferroni`, `multiplicity_status = DECLARED` | `vs02c-h03-foundation/directional_claim/multiplicity.json` |
| why DECLARED and not COMPUTED | the producer calls `evaluate_multiplicity(...)` **without** `adjusted_statistics_ref` | `h03_event_claim.py:354-358` |
| status | **NOT_RUN** (narrowed STOP-3) | — |

> FACT worth recording explicitly: with the locked m = 2 Holm family and
> alpha = 0.05, the H03 LONG p-value (0.044353) does **not** clear the
> alpha/2 = 0.025 threshold, so neither direction survives the family-wise
> correction. Under the **current** qualification mapping this does not block the
> criterion (PASS is productionised by status `VERIFIED`, not by rejection).
> Whether PASS should require rejection is a Human decision (D-R3B).

### Q5 — the criteria are hash-verified, not statistically validated

```text
FACT  build_qualification_result never inspects a criterion artifact's statistical
      content: it resolves (path, sha256) and maps to PASS / FAIL / NOT_RUN
      (qualification_result_producer.py:58-73).
      Therefore "PASS" means "an artifact exists and its bytes hash as declared".
      The statistical meaning of a criterion lives entirely in its producer's
      semantics — which is why a missing definition cannot be worked around by
      writing a file, and why adding statistical validation to this producer is
      out of scope for this slice (it would change Qualification semantics).
```

### Q6 — QualificationResult logic (all consumers, read-only)

```text
QUALIFIED  ⇔  claim_status == "CLAIMED"
              AND all four criteria PASS
              AND research_unit_lock_sha256 non-empty
INSUFFICIENT ⇔ claim_status == "INSUFFICIENT"
NOT_QUALIFIED ⇔ everything else (NOT_CLAIMED / FALSIFIED / any FAIL / any NOT_RUN
                / unlocked unit)
```

| element | finding | evidence |
|---|---|---|
| producer | single canonical producer; no alternate path | `qualification_result_producer.py:88-99` |
| verifier | schema + fingerprint + identity binding + criterion resolution; **no** statistical check | `qualification_result_verifier.py:44-71` |
| lock condition | only "non-empty"; H03's value is the hash of a `no_unit_lock.json` declaration that forbids reading it as a LOCK | `vs02c-h03-foundation/.../long/qualification.json` (`research_unit_ref = H03-direct-no-unit`) |
| Candidate | `form_candidate` requires `QUALIFIED` — not entered here | `POST-A2-ARCHITECTURE-RECONCILIATION.md` §8 |
| Certification | qualification-backed criteria are forced `NOT_RUN` without a verifiable `qualification_result_ref`; integrity criteria require mechanically recomputed checks | `research_certification.py:15-38,100-115` |
| compatibility verdict | **compatible** — the four-criteria contract needs no change to express any outcome of the decisions below | — |

---

## 3. Criterion Producer Matrix (evidence: file / symbol / line)

| Criterion | Semantics | Contract | Input | Measurement / statistic | Pass condition | Producer | Artifact | Validator | Store | Qualification consumer | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `oos` | the claim's own OOS directional measurement | `qualification_result.py:34` | real EVENT measurement | `_edge_stats` net edge + claim CI | claim-plane criterion | `directional_claim_to_qualification` (`directional_claim.py:271-283`) | `directional_claim/<d>/measurement.json` | existence + sha256 (`qualification_result_producer.py:58-73`) | `QualificationResultStore` | `build_qualification_result` | **PASS** |
| `robustness` | **NONE (R1 DEFERRED / HUMAN)** | slot only | — | — | — | only the rejected run-defined `regime-sliced-edge-v1` (`research_foundation_run.py:146-155`) | — | existence + sha256 only | — | idem | **NOT_RUN (STOP-1)** |
| `replication` | **NONE (R2 DEFERRED / HUMAN)** | slot only | — | — | — | only the rejected `cycle-agreement-v1` (`research_foundation_run.py:156-163`) | — | existence + sha256 only | — | idem | **NOT_RUN (STOP-2)** |
| `multiplicity` | family + method + p-value CLOSED; **verification semantics OPEN** | `multiplicity_governance.py:28-34` | 2 x `one_sided_p_value` | `holm_step_down` | `VERIFIED` / `NOT_REQUIRED` | `directional_family_multiplicity` (`directional_claim.py:310-360`), called by `h03_event_claim.py:353-358` | `directional_claim/multiplicity.json` | existence + sha256 only | — | idem | **NOT_RUN (narrowed STOP-3)** |

---

## 4. VS-02D DECISION PACKAGE

All decisions that require a Human answer are listed **once**, here. Nothing is
dripped. Option text is grounded in the repository evidence cited per decision;
no statistical definition is invented. `Recommended` is decision support only and
is chosen for least semantic drift / least new identity / least governance change /
least implementation complexity / best H03 compatibility — never because it makes
a criterion easier to pass.

### D-R1 — ROBUSTNESS criterion

| field | content |
|---|---|
| **Question** | What is the canonical robustness criterion for one direction's directional EVENT claim: object, input population, partition, statistic, pass condition, minimum evidence, and producer? And may it reuse the already-locked MBB inference artifact? |
| **Why it matters** | `robustness` is one of the four criteria whose conjunction (with `claim_status = CLAIMED` and a real unit lock) is the only route to `QUALIFIED`. Today nothing canonical exists, so it is `NOT_RUN` and can never PASS. |
| **Current facts** | criterion slot exists (`qualification_result.py:34`); no object/input/statistic/pass-condition exists in code or governance; the only in-tree producer is the rejected `regime-sliced-edge-v1` (LONG-only, same dataset, 22 bps internal, no pass condition); no governance text mentions a directional robustness definition. |
| **Existing evidence** | `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9 (rejected); `A2-FINAL-HUMAN-DECISION-SHEET.md` §6 (`R1 = DEFERRED`); `POST-A2-HUMAN-DECISION-OPTIONS.md` §4 (S1-A/B/C menu); research-only precedent `scripts/h_xsec_4h_robustness.py` + `docs/audits/2026-08-27-h-xsec-official-evidence/robustness_result.json` (`AUTHORITY=NONE`); primitives `filter_events_by_regime:232`, `regime_label.annotate_regime_labels:186`, `_edge_stats`, `claim_stats.circular_block_bootstrap_means:46` / `_bootstrap_ci:76`, `evaluator.bootstrap_mean_ci:114`, `wave2b.time_block_bootstrap_mean_ci:51`, `purged_cv.walkforward_oos_indices:19`. |
| **Option A** | **S1-A — PIT regime-slice stability.** Object: the direction's edge is not an artefact of one market regime. Input: the claim's own EVENT observation population. Partition: pre-declared PIT regime labels (existing `filter_events_by_regime`, versioned label rules + lookback). Statistic: per-partition net edge + CI (the claim's own statistic, `_edge_stats`). Pass condition to be stated with the option: A1 every partition clears the claim criterion (`ci_low > 0`) · A2 sign consistency only (every partition net edge > 0) · A3 a declared minimum fraction of partitions clears. Minimum evidence per partition and the treatment of an under-populated partition must be stated with the option (fail-closed default: a partition below the measurement floor makes the criterion `NOT_RUN`, never PASS). |
| **Option B** | **S1-B — temporal sub-period stability.** Same object and statistic; partition = k disjoint contiguous pre-declared blocks of the evaluation window (`_window_bounds` thirds precedent); provenance = block boundaries + window refs; pass condition and minimum evidence as in Option A. |
| **Option C** | **S1-C — parameter-perturbation stability.** Object: the edge survives small pre-declared parameter perturbations. Input: sibling cells of a declared parameter neighbourhood. Note: perturbations are **not** independent samples, and no H03 parameter grid exists (the frozen H03 config is the single cell MA 20/50). |
| **Option D** | **DEFER** — keep `robustness = NOT_RUN`; `QUALIFIED` stays unreachable for this run. This is the state the signed A2 sheet already records. |
| **Recommended** | **Option A** with pass condition **A1** and a fail-closed under-populated-partition rule, because it reuses an already PIT-causal primitive, adds no threshold, no identity and no governance, and has the least semantic drift from the claim's own statistic. This is *harder* than A2/A3, not easier. |
| **Semantic impact** | creates the first canonical robustness semantics for the directional plane; no existing artifact is promoted; `regime-sliced-edge-v1` stays non-canonical. |
| **Implementation impact** | one minimal application-layer producer + artifact + wiring the artifact into the existing qualification call; no change to `QualificationResult`, `build_qualification_result` or the claim plane. |
| **Governance impact** | needs a recorded Human decision; no new gate, no threshold change, no governance rewrite. |
| **Identity impact** | none — reuse `ResearchRun`, `EvidenceIdentityV1`, run/evidence fingerprints; no new namespace. |
| **Data requirement** | none beyond the existing canonical run (`vs02c-h03-foundation`, 1000 closed 1h bars, 14 usable events per direction). |
| **Frozen Zone affected** | **NO** |
| **Later slices affected** | **YES** — this becomes the template criterion for every future directional claim, and D-R4's LOCK-time `evaluation_contract` must later carry the same clause. |
| **Material fact for the Human** | with only 14 usable observations per direction, any fine partition is under-powered; Option A/B may honestly yield `NOT_RUN` or `FAIL` for H03. Per the order, that is an acceptable outcome. |

### D-R2 — REPLICATION criterion

| field | content |
|---|---|
| **Question** | What counts as independent replication for a directional EVENT claim — which independence dimension is required (time / symbol / dataset instance / implementation), what statistic and pass condition apply, and is a second canonical dataset authorised? |
| **Why it matters** | `replication` is the second missing criterion of four; it also decides whether the project must acquire a second canonical dataset (a data-authority question, not an engineering one). |
| **Current facts** | `cycle-agreement-v1` (same dataset, chronological thirds) exists and is ruled `NOT independent replication`; the only genuine-independence precedent is research-only `AUTHORITY=NONE`; no independence axis, statistic or pass condition is adopted anywhere. |
| **Existing evidence** | `A2-DIRECTIONAL-CLAIM-CONTRACT.md` §2.9; `A2-FINAL-HUMAN-DECISION-SHEET.md` §7 (`R2 = DEFERRED`); `POST-A2-HUMAN-DECISION-OPTIONS.md` §5 (S2-A/B/C); `scripts/h_xsec_4h_replication.py` (own loader/grid/ranking/funding alignment; parameters frozen in pre-registration); `docs/audits/2026-08-27-h-xsec-official-evidence/replication_result.json` (delta + tolerance comparison, i.e. determinism on the same data). |
| **Option A** | **S2-A — independent time segment.** A disjoint, later/held-out evaluation window acquired as its own canonical dataset (own `DatasetIdentity` + `ReplayManifest` + `ResearchRun` + `EvidenceIdentityV1`); same symbol/interval; the link to the primary claim is a declared replication clause, not a new identity; statistic = the same claim statistic on the replication population; pass condition = stated with the option (e.g. the replication edge also clears the claim criterion). |
| **Option B** | **S2-B — independent symbol / market.** The same strategy measured on a different symbol with its own dataset and run; stronger independence, requires the symbol decision and its own data. |
| **Option C** | **S2-C — independent dataset instance / provider.** Same scope, second acquisition/provider; independence is at the data-source level. |
| **Option D** | **S2-D — independent re-implementation on the same dataset** (the literal h-xsec precedent): own code path, frozen parameters, compared by delta/tolerance. Recorded for completeness only — the contract already rules same-dataset constructions out of "independent replication", so choosing this redefines the word and duplicates D-R1's stability question. |
| **Option E** | **DEFER** — keep `replication = NOT_RUN`; `QUALIFIED` stays unreachable for this run. |
| **Recommended** | **Option A** (independent time segment) — the cheapest form that is genuinely independent, with an existing engineering precedent for "own path, frozen parameters, comparison only", and no new identity namespace (a new *instance* of existing identities is not a new namespace). Option E is equally legitimate if the Human wants to keep this VS's scope minimal. |
| **Semantic impact** | creates the first canonical replication semantics; `cycle-agreement-v1` stays non-canonical and is never presented as replication. |
| **Implementation impact** | one minimal application-layer producer + artifact + wiring; plus a second acquisition and a second canonical run if A/B/C is chosen. |
| **Governance impact** | needs a recorded Human decision; if A/B/C, also a data-acquisition authorisation (source / symbol / interval / window). No new gate. |
| **Identity impact** | none new — new *instances* of `DatasetIdentity` / `ReplayManifest` / `ResearchRun` / `EvidenceIdentityV1`; no new namespace, no new binding namespace. |
| **Data requirement** | A/B/C require a **second canonical dataset**; per order §20 no download or dataset creation happens before explicit Human approval naming symbol, interval, time window and source. Option E requires none. |
| **Frozen Zone affected** | **NO** |
| **Later slices affected** | **YES** — replication is a candidate and certification input; the chosen clause must later be carried by the unit's LOCK-time `evaluation_contract` (D-R4). |

### D-R3A — MULTIPLICITY verification semantics (`VERIFIED`)

| field | content |
|---|---|
| **Question** | What fact may set the multiplicity family's status to `VERIFIED`, who performs that act, what exactly is verified, and what artifact proves it? |
| **Why it matters** | `VERIFIED` (or `NOT_REQUIRED`) is the only status the qualification producer maps to PASS for `multiplicity`; without a definition the criterion is `NOT_RUN` and the four-criteria conjunction can never hold. |
| **Current facts** | the status vocabulary exists (`multiplicity_governance.py:28-34`) but no code path produces `VERIFIED`; the producer is never given an `adjusted_statistics_ref` in the H03 path, so H03 is `DECLARED` even though its artifact already stores `p_values` and `holm_reject`; `qualification_result_producer.py:79-86` is the only consumer of the status. |
| **Existing evidence** | `POST-A2-HUMAN-DECISION-OPTIONS.md` §8 (S5-A/B), `POST-A2-HUMAN-DECISION-PACK.md` §8, `CHG-2026-09-018` (status vocabulary introduced without an owning act), and the certification-plane precedent that a criterion "can never PASS from producer declaration alone" and must be mechanically recomputed by a canonical component (`research_certification.py:15-38,100-115`). |
| **Option A** | **independent recomputation** — a verifier separate from the producer recomputes the family's corrected statistics from the stored raw inputs (per-direction `edge_bps` / `returns_std_bps` / `sample_n`, existing `one_sided_p_value` + `holm_step_down`) and confirms the declared adjusted values and their fingerprint. Artifact: a verification record bound by sha256 to the declared enumeration and corrected-statistics reference; no new identity namespace. |
| **Option B** | **ledger / enumeration reconciliation** — the verification is the existing fail-closed `reconcile_attempts` check (unregistered attempt, executed > declared, duplicate attempt identity) applied to the claim family; PASS means "the declared family matches the executed attempts". |
| **Option C** | **DEFER** — leave `VERIFIED` undefined; `multiplicity` stays `NOT_RUN` for every multi-direction unit. |
| **Recommended** | **Option A**, because it is the only option that (a) matches the existing project principle that a criterion never PASSes on producer self-attestation, (b) needs no new identity, gate or threshold, and (c) produces a real artifact. **Self-verification by the same producer must be explicitly excluded.** |
| **Semantic impact** | defines the missing act, not the method (Holm, family and p-value input stay closed). |
| **Implementation impact** | one minimal verifier + verification record; the H03 `multiplicity.json` must be re-declared as `COMPUTED` (passing an `adjusted_statistics_ref`) and then verified — a new artifact with a new sha256 that cascades into a new claim/qualification artifact. Existing VS-02C artifacts are hash-referenced and must **not** be overwritten. |
| **Governance impact** | one recorded Human decision; no new gate, no threshold, no governance rewrite. |
| **Identity impact** | none — bind by sha256 to the existing family/enumeration; no new namespace (explicitly forbidden). |
| **Data requirement** | none — recomputation uses the already-locked H03 inputs. |
| **Frozen Zone affected** | **NO** |
| **Later slices affected** | **YES** — every multi-direction claim (m >= 2) reuses this verifier. |

### D-R3B — does `multiplicity` PASS require family-wise rejection?

| field | content |
|---|---|
| **Question** | Is `multiplicity = PASS` a statement that the correction was applied and verified (accounting), or a statement that the claim survived the family-wise correction (rejection)? |
| **Why it matters** | the two readings give different outcomes for H03 and one of them changes existing Qualification semantics. |
| **Current facts** | the code maps status `VERIFIED`/`NOT_REQUIRED` to PASS regardless of whether any null was rejected, so the present semantics is **accounting**. With the locked m = 2 family and alpha = 0.05, H03's raw p-values are 0.649507 and 0.044353, both above alpha/2 = 0.025, so `holm_reject = [false, false]`. |
| **Existing evidence** | `qualification_result_producer.py:79-86`; `vs02c-h03-foundation/directional_claim/multiplicity.json`; RG-06 result note ("4 cells Holm-significant but CI-low < 22 bps") showing significance and certification are separate planes. |
| **Option A** | **keep accounting semantics** — `VERIFIED` means the correction was applied and independently verified; no change to the mapping. Consequence: H03's LONG claim can reach a PASS multiplicity criterion without any family-wise rejection. |
| **Option B** | **require rejection** — PASS additionally requires the claim's null to be rejected by the family-wise correction. Consequence for H03: LONG p = 0.044353 > 0.025 => `multiplicity = FAIL` and `QUALIFIED` unreachable for this run. This **changes existing Qualification semantics** and therefore requires explicit Human authorisation; implementing it without that authorisation is a STOP condition. |
| **Option C** | **new status vocabulary** to express "accounted but not significant" — **BLOCKED**: it modifies the `QualificationResult` criterion vocabulary. |
| **Recommended** | **Option A** — least semantic drift, no Qualification change, no new state. If the Human wants significance to gate qualification, Option B must be authorised explicitly as its own semantic change. |
| **Semantic impact** | B is a semantic change to an existing mapping; A is none. |
| **Implementation impact** | A: none beyond D-R3A. B: modify the multiplicity mapping and re-declare artifacts. |
| **Governance impact** | A: none. B: a new governance decision changing an existing criterion meaning. |
| **Identity impact** | none for either option. |
| **Data requirement** | none. |
| **Frozen Zone affected** | **NO** |
| **Later slices affected** | **YES** (B) — every m >= 2 claim would be gated by significance. |

### D-R4 — H03 Research Unit identity / LOCK (not created by this VS; required for `QUALIFIED`)

| field | content |
|---|---|
| **Question** | Should H03 become a formally admitted and LOCKed Research Unit (Tier 1 admission -> LOCK -> FINAL classification), stay historical research evidence, or move to an already-LOCKed claim-bearing unit? |
| **Why it matters** | `QUALIFIED` requires a non-empty `research_unit_lock_sha256`, and H03's value is the hash of a `no_unit_lock.json` declaration (`research_unit_ref = H03-direct-no-unit`) whose own text forbids reading it as a LOCK. No amount of criterion closure can make this run QUALIFIED. |
| **Current facts** | the verifier checks only "non-empty"; the run carries `lock_sha256 = ac8f51f4…` from the no-unit declaration; the A1/A2 approval explicitly leaves RU identity out of scope. |
| **Existing evidence** | `vs02c-h03-foundation/directional_claim/long/qualification.json`; `qualification_result_verifier.py:44-71`; `POST-A2-HUMAN-DECISION-OPTIONS.md` §6 (S3) — already recorded, **not** produced by this slice. |
| **Option A** | admit H03 as a Research Unit (Tier 1 boundary -> Tier 2 LOCK -> FINAL). |
| **Option B** | keep H03 as historical research evidence only (honest `NOT_QUALIFIED` for this run, permanently). |
| **Option C** | continue on an already-LOCKed claim-bearing unit (`H-OI-CASCADE-8H-SOL-BTC-ETH`) or the Tier-1-admitted `H-BBO-CD-BTCUSDT-H6`. |
| **Option D** | DEFER (this VS's criterion closure is verifiable either way). |
| **Recommended** | **Option D** for this VS — do not expand scope; the criterion work is decidable and testable without a unit LOCK, and `NOT_QUALIFIED` remains the honest output. |
| **Semantic impact** | none for D; A/C create unit identity (separate governance act). |
| **Implementation impact** | D: none. A: admission + LOCK tooling. C: reuse an existing unit's contract. |
| **Governance impact** | D: none. A: a Unit admission/LOCK decision. |
| **Identity impact** | A/C create a unit identity under the existing namespace; D creates none. |
| **Data requirement** | A/C may require a new scope and data. |
| **Frozen Zone affected** | **NO** |
| **Later slices affected** | **YES** — Candidate eligibility depends on it. |

---

## 5. LOCKED / NO DECISION REQUIRED

```text
CLOSED — already adopted, do not re-ask, do not re-open in this VS
  OOS criterion and its producer ......................... PASS (real, unchanged)
  H03 EVENT semantics · horizon 9 · contract v1 and v2 ... LOCKED
  MBB L=3 · R=5000 · percentile construction ............. LOCKED
  Claim proposition / CI / falsification P4-A ............ LOCKED
  directional minimum n = Q7-B (none adopted) ............ LOCKED
  p-value input = one_sided_p_value (P5-A) ............... LOCKED
  multiplicity family = M1-A (m = 2, Holm step-down) ..... LOCKED
  research cost 17 bps (model only) ...................... LOCKED
  22 bps / n >= 50 / net > 0 (Certification plane) ....... LOCKED
  DatasetIdentity · ReplayManifest · ResearchRun identity . UNCHANGED
  EvidenceIdentityV1 · ClaimVerdict semantics ............. UNCHANGED
  QualificationResult contract .......................... UNCHANGED
  Certification / Authority / D7 / C06 / C07 / C08 / OMS .. NOT IN SCOPE
  EconomicBinding ........................................ NOT_AVAILABLE

NOT AUTHORISED — no decision is being requested; the alternatives are illegal here
  adding statistical validation to build_qualification_result
      (would change Qualification semantics; order §2 / §15)
  adding a fifth criterion or changing CRITERION_STATUSES vocabulary
  changing the VERIFIED -> PASS mapping without an explicit Human decision
  adopting the non-canonical event-qualification verdict criterion mapping
      (oos <- Long, replication <- Short, robustness <- stability recorded,
       multiplicity <- both directions ran) — forbidden by the A1 decision
  promoting regime-sliced-edge-v1 / cycle-agreement-v1 / h_xsec scripts
  any new identity namespace, binding namespace or Human Gate
  measurement-only (Option A) applicability — H03 is claim-bearing
```

---

## 6. Recommended Decision Set (decision support only; NOT approved)

```text
DEC-R1  = D-R1 Option A (PIT regime-slice, pass = every partition ci_low > 0,
          under-populated partition => NOT_RUN)
DEC-R2  = D-R2 Option A (independent time segment)   [or Option E = DEFER]
DEC-R3A = D-R3A Option A (independent recomputation, self-verification excluded)
DEC-R3B = D-R3B Option A (accounting semantics unchanged)
DEC-R4  = D-R4 Option D (defer the unit identity/LOCK question out of this VS)
```

```text
Consequence if the recommended set is adopted:
  rounding out the criteria is possible, but the H03 evidence (14 usable events
  per direction, no regime partition above the measurement floor, no second
  dataset today) is likely to yield robustness NOT_RUN/FAIL and replication
  NOT_RUN, so Qualification stays NOT_QUALIFIED — an accepted outcome per the
  order. Nothing in this set lowers 22 bps / 17 bps / n >= 50 / net > 0.
```

---

## 7. Real Run (unchanged by this slice)

```text
no criterion artifact was produced by this slice; the VS-02C real results stand:
  LONG  CLAIMED     / NOT_QUALIFIED  (oos PASS, robustness NOT_RUN,
                                      replication NOT_RUN, multiplicity NOT_RUN)
  SHORT NOT_CLAIMED / NOT_QUALIFIED  (same criterion profile)
ResearchRun b50a4cbc… · dataset_ref binance-spot-btcusdt-1h-1787176800000-1790773200000
EvidenceIdentity bc69f60d… · statistical contract v2 c3dbf40d… (all unchanged)
```

---

## 8. STOP Conditions Triggered

```text
STOP-1  ROBUSTNESS has no canonical statistical definition
        (R1 DEFERRED; the only in-tree artifact is explicitly rejected as
         canonical; the research-only precedent is AUTHORITY=NONE)
STOP-2  REPLICATION has no canonical definition of independence
        (R2 DEFERRED; same-dataset thirds are ruled "not independent
         replication"; the only genuine precedent is research-only and its
         artifact is a same-data determinism comparison)
STOP-3  narrowed: the Holm p-value BASIS is defined (one_sided_p_value, P5-A),
        but the criterion can only PASS at governance status VERIFIED, and no
        canonical definition or implementation of "independent verification"
        exists.

Everything else (OOS wiring, claim plane, real evidence, contract v2, MBB, EVENT
semantics, thresholds, DatasetIdentity, Frozen Zone) is intact and unchanged.
```

---

## 9. Tests

```text
No test was added: nothing was implemented — a criterion with no statistical
definition cannot be implemented or tested without inventing that definition,
which the order forbids (§6, §21, §22).

Regression re-run to prove this slice changed no behaviour:
   rtk pytest tests/test_vs02c_h03_claim_qualification.py -q   = 15 passed
   (VS-02C claim/qualification + H03 suites were green earlier this session:
    100 passed / 5 skipped and 186 passed)
Full pytest: NOT RUN
```

---

## 10. Provenance / Boundary / Git

```text
provenance of this document's findings (file:line evidence)
  contracts/qualification_result.py:27,34,71-72
  application/qualification_result_producer.py:39-99  (existence + sha256; :79-86 mapping)
  application/qualification_result_verifier.py:44-71
  application/directional_claim.py:257-300, :310-360
  application/h03_event_claim.py:353-378
  application/multiplicity_governance.py:28-34, :49-86, :129-160, :163-186
  application/research_foundation_run.py:129-171
  application/research_certification.py:15-38, :100-115
  application/canonical_research_measurement.py:232
  layer7_evolution/alpha/{claim_stats.py:46,76, regime_label.py:186}
  layer7_evolution/research/{evaluator.py:114, wave2b.py:51}
  layer2_forecast/training/purged_cv.py:19
  data/foundation_runs/vs02c-h03-foundation/directional_claim{/long,/short}/*
  docs/system-reconstruction/13-a2-directional-claim/{A2-DIRECTIONAL-CLAIM-CONTRACT.md, A2-DIRECTIONAL-CLAIM-APPROVAL.md, A2-FINAL-HUMAN-DECISION-SHEET.md}
  docs/system-reconstruction/16-post-a2-human-decision/POST-A2-HUMAN-DECISION-{PACK,OPTIONS}.md
  docs/governance/2026-09-30-directional-return-claim-a1-decision.md
  docs/governance/CHANGE-LEDGER.md (CHG-2026-09-018)
  docs/audits/2026-08-27-h-xsec-official-evidence/{robustness,replication,multiplicity}*.json

boundary
  code / contracts / thresholds / governance / config   : UNCHANGED
  H03 EVENT · horizon 9 · contract v1+v2 · MBB · DatasetIdentity ·
  ReplayManifest · ResearchRun identity · EvidenceIdentityV1 · ClaimVerdict ·
  QualificationResult contract                          : UNCHANGED
  new identity / Human Gate / synthetic artifact / legacy canonicalisation : NONE
  Candidate / EvidencePackage / Certification / Authority / Execution : NOT ENTERED
  EconomicBinding : NOT_AVAILABLE  ·  Real orders : ZERO
  Frozen Zone : ZERO-DIFF          ·  Push : NOT DONE
  artefacts added: this file only (data/ runs untouched)

git
  this slice = Phase A audit only; a single audit-checkpoint commit is allowed
  (order §27) and contains this document only. No implementation commit exists.
  No empty commit.
```

---

## 11. Final Verdict

```text
VS-02D Verdict:  BLOCKED

OOS:          PASS
ROBUSTNESS:   NOT_RUN     (STOP-1: no canonical definition)
REPLICATION:  NOT_RUN     (STOP-2: no canonical definition of independence)
MULTIPLICITY: NOT_RUN     (narrowed STOP-3: VERIFIED semantics undefined)

Claim:          LONG CLAIMED / SHORT NOT_CLAIMED        (unchanged, real)
Qualification:  LONG NOT_QUALIFIED / SHORT NOT_QUALIFIED (unchanged, real)
Candidate:      NOT_RUN
Certification:  NOT_RUN
EconomicBinding: NOT_AVAILABLE
Real Orders:    ZERO

Decision Package:  D-R1 · D-R2 · D-R3A · D-R3B · D-R4
Locked / No decision required: see section 5
Recommended Decision Set:      see section 6

No implementation performed.
No commit beyond audit checkpoint.
No push.
```

---

## 12. Phase B — STOP at the Human Decision precondition

> **Status:** `VS-02D = BLOCKED` · **Reason:** Human Decision not formally recorded.
> No code, contract, threshold or artifact was written in Phase B.

Phase B's own rule (§1 of the Phase B command) is that implementation may start
only after `DEC-R1 / DEC-R2 / DEC-R3A / DEC-R3B` are **formally approved and
on disk**, and that the recommended set in this document is explicitly **not**
an approval. A read-only precondition check was performed; the decisions are not
recorded anywhere in the repository.

```text
what was checked (read-only)                                  result
  git log -6 / git rev-parse HEAD                             ac7194f (this file only)
  newest docs/governance/* decision artifacts                 2026-09-30 (A1), none later
  rg "DEC-R1|DEC-R2|DEC-R3A|DEC-R3B|D-R3A|D-R3B" (repo-wide)   only this document
  rg "VS-02D" in CHANGE-LEDGER.md / KNOWN-AMBIGUITIES.md       0 hits
  files written since 2026-10-01 00:00 under docs/src/tests/
  config                                                      this document, one VS-02C
                                                              doc, one ops log — no decision
  Frozen Zone (layer5_execution, core/config, core/secrets,
  live_preflight, config/small_live, config/soak_demo)         ZERO-DIFF
```

```text
REQUIRED (all four, recorded before any implementation)
  DEC-R1  = D-R1  Option A / B / C / D          -> not recorded
  DEC-R2  = D-R2  Option A / B / C / D / E      -> not recorded
  DEC-R3A = D-R3A Option A / B / C              -> not recorded
  DEC-R3B = D-R3B Option A / B                  -> not recorded
  (DEC-R4 = Option D stays deferred and is not a Phase B precondition)
```

```text
what would unblock Phase B (one Human act, no engineering)
  1. a governance decision artifact recording the four choices, following the
     existing pattern of docs/governance/2026-09-30-directional-return-claim-a1-decision.md
     (Decision ID / Status / Approved by = HUMAN_GOVERNANCE_DECISION / Scope /
      Rollback) plus its append-only CHANGE-LEDGER row;
  2. because DEC-R1 and DEC-R2 define semantics against a LOCK-time contract
     (D-R4 is deferred) and DEC-R2 needs a second acquisition, the same act must
     also state either (a) the replication dataset scope — symbol, interval,
     window, provider — or (b) that DEC-R2 = Option E (DEFER), because Phase B
     §8.1 forbids Codex from selecting that scope and §8 forbids downloading
     data without it;
  3. for DEC-R1 the pass condition bundle must be stated explicitly
     (every sufficiently populated partition `ci_low > 0`; under-populated
     partition => `NOT_RUN`) so no per-partition measurement floor has to be
     invented at implementation time.
```

```text
Phase B action taken : none (STOP)     Code/contract/threshold changes : NONE
Tests run in Phase B : none (nothing implemented)
Candidate / EvidencePackage / Certification / Authority / Execution : NOT ENTERED
Real orders : ZERO     Frozen Zone : ZERO-DIFF     Push : NOT DONE
```

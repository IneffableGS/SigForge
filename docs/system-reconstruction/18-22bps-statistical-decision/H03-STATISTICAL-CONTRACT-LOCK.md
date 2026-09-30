# H03 — Statistical Contract Lock

> **Type:** Human Decision → Statistical Contract materialization (VS-02C).
> **Baseline:** `master` @ `26130fa`, 2026-09-30.
> **Scope:** lock the H03 *statistical design* only. No measurement, no CI, no
> Qualification, no Certification, no candidate, no authority, no execution.
> Inputs (unchanged): `H03-HD2-HD7-CANDIDATE-LEGALITY.md`,
> `H03-HD2-HD7-DECISION-SUPPORT.md`,
> `H03-HUMAN-STATISTICAL-DESIGN-DECISION-SURFACE.md` (+ Appendix A).

---

## 1. Human Decision

```text
HD-2 = F2 Moving Block Bootstrap        (F1 HAC = NOT SELECTED; F3 Stationary = NOT SELECTED;
                                         F4 Overlap-analytic = BLOCKED (no formulation))
HD-3 = block_length = 3                 block_length_rule = FIXED_PREDECLARED
       bootstrap_R = 5000               tail = CENTRAL_95_PERCENTILE
                                        (alpha 0.05; lower 0.025; upper 0.975)
HD-4 = P1 derive_event_seed             H03-specific identity binding
HD-5 = NONE                             (no t / BCa / studentised correction)
HD-6 = B standalone artifact            non-identity; content fingerprint carried
                                        through an existing reference field; overwrite
                                        protection
HD-7 = CONFIRM EXISTING C1 TAIL         construction = PERCENTILE
       (two-sided central 95%, lower endpoint, effective alpha 2.5%; 22 bps unchanged)

multiplicity: governing plane = CLAIM PLANE · m = 2 · method = HOLM_BONFERRONI
              (the historical m = 1 declaration is superseded by RE-DECLARATION)
```

```text
R = 5000 is Monte-Carlo approximation precision. It is NOT statistical evidence
and never adds sample information (recorded in the artifact as bootstrap_R only).
HD-5 = NONE is recorded as a declared absence of correction, not as a claim that
n = 13 establishes asymptotic validity; the small-sample limitation is carried as
provenance.
```

---

## 2. Contract Fields

Artifact (persisted):

```text
data/foundation_runs/vs02b-h03/statistical_contract/statistical_contract.json
```

| Group | Fields |
|---|---|
| kind / version | `contract_kind = h03-statistical-contract-v1` · `contract_version = 1` |
| run identity | `research_run_id` · `research_unit_ref` · `hypothesis_ref` · `dataset_ref` · `evidence_ref` |
| observation semantics | `observation_semantics = EVENT` · `observation_unit = EVENT_OPPORTUNITY` · `horizon_bars = 9` · `overlap_policy = ALLOW` · `economic_opportunity_semantics = UNDEFINED` · `direction_sample_n = {long: 13, short: 13}` |
| cost | `cost_model = CONSERVATIVE_MODEL` · `cost_bps = "17"` |
| inference | `inference_family = MOVING_BLOCK_BOOTSTRAP` · `block_length = 3` · `block_length_rule = FIXED_PREDECLARED` · `bootstrap_R = 5000` |
| seed | `seed_discipline = IDENTITY_DERIVED_DERIVE_EVENT_SEED` · `seed_material_definition = [bootstrap_R, cost_model, dataset_ref, evidence_ref, hypothesis_ref, observation_unit, research_run_id, research_unit_ref]` |
| correction | `small_sample_correction = NONE` |
| tail / construction | `tail_convention = CENTRAL_95_TWO_SIDED_LOWER_ENDPOINT` · `tail_alpha = "0.05"` · `lower_tail = "0.025"` · `upper_tail = "0.975"` · `ci_construction = PERCENTILE` |
| frozen thresholds (referenced, not redefined) | `certification_hurdle_bps = "22"` · `certification_min_samples = 50` · `net_edge_floor_bps = "0"` |
| multiplicity | `multiplicity_governing_plane = CLAIM_PLANE` · `multiplicity_m = 2` · `multiplicity_method = HOLM_BONFERRONI` |
| drift / supersession records | `historical_directional_contract_drift` (status `REGISTERED`) · `multiplicity_prior_declaration` (declared_m 1, status `HISTORICAL`) · `multiplicity_superseding_declaration` |
| declaration instant | `created_at_utc` |
| content binding | `content_fingerprint` |

```text
Numeric canonicalization: threshold fields are canonical decimal STRINGS
("22" / "17" / "0" / "0.05" / "0.025" / "0.975") so that the fingerprint uses the
HG-13 canonical substrate, which rejects floats in identity payloads
(`contracts/canonical_serialization.py`).

Threshold provenance (imported from their existing canonical owners, never
re-declared): 22 bps and 17 bps from
`layer7_evolution/alpha/production_contract.py`; n >= 50 from
`application/research_certification.DEFAULT_MIN_SAMPLES`; the net-edge floor 0
from `application/event_qualification_policy.MIN_NET_BPS`.

Run-specific provenance: `direction_sample_n = {long: 13, short: 13}` is the H03
run's realized EVENT observation count (26 usable events). The STATE-semantics
figures (n = 497 / 447, n = 944 bar observations) are NOT carried into this EVENT
contract.
```

---

## 3. Contract Fingerprint

```text
canonical serialization (sorted keys, tight separators, UTF-8, NFC)
        ↓
sha256  =  content_fingerprint

statistical_contract.json
    content_fingerprint = 366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64
    file sha256         = 602447e9aba864334960102cc2cd11606bdb25285e0b9078a3f5b9d867a3e764

multiplicity_declaration.json
    content_fingerprint = 0737a7655dce290957fa716401d3a95e3d1983d3f67d59ea473a970cb0a5e916
    file sha256         = c7e20e003d0b2fdc8f472741e7d09207b35268dfddb9af80ba1514b046d03b70
```

```text
The fingerprint is a real content hash:
  - computed over the canonical JSON of the contract content (all fields except
    content_fingerprint itself);
  - changing one parameter changes it (tested, T3);
  - identical content produces an identical fingerprint (tested, T4);
  - a label/constant-string hash (e.g. sha256("vs02b-run-evaluation-contract")) is
    NOT used and is explicitly rejected as a pattern (HD-6 condition; see AMB-005).
```

---

## 4. HD-1 → HD-7 Mapping

| Decision | Value in force | Contract field(s) | Consistency |
|---|---|---|---|
| HD-1 | B — LONG / SHORT separately, EVENT, h = 9, ALLOW, E1, UNDEFINED opportunity | `observation_semantics` `observation_unit` `horizon_bars` `overlap_policy` `economic_opportunity_semantics` `direction_sample_n` | C1 PASS |
| HD-2 | F2 Moving Block Bootstrap | `inference_family` | C2 PASS |
| HD-3 | L = 3 fixed pre-declared · R = 5000 · central 95% percentile | `block_length` `block_length_rule` `bootstrap_R` `tail_convention` `tail_alpha` `lower_tail` `upper_tail` | C3 PASS |
| HD-4 | P1 `derive_event_seed`, identity-derived, no random/timestamp/process/caller seed | `seed_discipline` `seed_material_definition` | C4 PASS |
| HD-5 | NONE (declared), limitation recorded | `small_sample_correction` | C5 PASS |
| HD-6 | B standalone, non-identity, content fingerprint, overwrite protection | the artifact itself + `content_fingerprint` | C6 PASS |
| HD-7 | confirm existing C1 tail · construction = PERCENTILE | `tail_convention` `tail_alpha` `lower_tail` `upper_tail` `ci_construction` | C7 PASS |
| multiplicity | CLAIM PLANE · m = 2 · Holm-Bonferroni | `multiplicity_*` + the declaration artifact | C8 PASS |
| frozen governance | 22 / 50 / 17 / net > 0 unchanged | `certification_hurdle_bps` `certification_min_samples` `cost_bps` `net_edge_floor_bps` | C9 PASS |
| identity | no new identity namespace, no `StatisticalContractId`, no binding identity | the validator rejects ANY unknown key | C10 PASS |

---

## 5. Multiplicity Declaration

```text
artifact   data/foundation_runs/vs02b-h03/statistical_contract/multiplicity_declaration.json
kind       h03-multiplicity-declaration-v1
m          2
method     HOLM_BONFERRONI
plane      CLAIM_PLANE
supersedes data/foundation_runs/vs02b-h03/criterion/multiplicity.json
           sha256 a08f86679f2e607d8c565f7c423702543d4f0d27602d3c3357b1fb1ea8087fcc
           declared_m 1 · declared_method holm-bonferroni · status HISTORICAL
binds      the statistical contract's content_fingerprint
```

```text
RE-DECLARE, not EDIT (verified):
  - the historical m = 1 criterion artifact is byte-unchanged: its on-disk sha256
    (a08f8667…) still equals the sha256 recorded in
    `data/foundation_runs/vs02b-h03/claim/qualification.json`
    (`criterion_artifacts.multiplicity.sha256`);
  - nothing was overwritten, nothing was deleted, and no artifact claims that
    m = 2 was ever declared before;
  - the new declaration is a new versioned / content-addressed artifact with its
    own fingerprint. It mints no identity and no namespace.
```

---

## 6. Contract Drift Handling

```text
FINDING (inherited from the legality review, unchanged):
  data/foundation_runs/vs02b-h03/directional_claim/evaluation_contract.json
      current sha256 = 1fe65b3d…   (SHORT closure result references this → resolves)
      LONG closure result references 749d85dd…  → no artifact in the run hashes to it
      both references recorded with "verified": true

HANDLING APPLIED: REGISTERED — historical artifacts untouched
  registered as  docs/governance/KNOWN-AMBIGUITIES.md # AMB-004  (drift)
                 docs/governance/KNOWN-AMBIGUITIES.md # AMB-005  (label-hash binding of
                                                                  the run evaluation contract)
  recorded in    statistical_contract.json → historical_directional_contract_drift
                 { status: REGISTERED, supersession: SUPERSEDED_FOR_STATISTICAL_DESIGN_ONLY,
                   historical_artifacts_modified: NONE }

NOT done, and not permitted: rewriting the LONG result, fabricating a file that
hashes to 749d85dd…, overwriting either contract file, substituting 1fe65b3d…
into the LONG result, or deleting any historical artifact.
```

---

## 7. Governance Status

```text
HUMAN DECISION RECORDED         (HD-2 … HD-7 + multiplicity, this command)
CONTRACT DRAFTED                (statistical_contract.json content)
CONTRACT LOCKED                 (validated → fingerprinted → persisted → re-verified)
MULTIPLICITY RE-DECLARED        (m = 2, new content-addressed artifact)
CONTRACT DRIFT REGISTERED       (AMB-004 / AMB-005; facts only, no history changed)
IMPLEMENTATION GATE             = PENDING  (TYPE D implementation of the MBB
                                  estimator itself is NOT authorized by this slice)
CONSUMER WIRING                 = NOT DONE (would change Qualification /
                                  Certification semantics — an explicit STOP
                                  condition of this slice)
CHANGE LEDGER ENTRY             = DEFERRED (see Remaining blocker)
COMMIT                          = created by this slice
PUSH                            = NOT DONE
```

```text
Change classification (constitution §F): TYPE C (governance artifact) +
TYPE D-preparation (research implementation preparation). No TYPE E/F/G/H work.
```

---

## 8. Producer / Validator / Consumer

```text
Producer   src/sigforge/application/statistical_contract.py
             build_statistical_contract()          -> canonical content + fingerprint
             persist_statistical_contract()        -> validate -> write -> verify
             build_multiplicity_declaration()      -> m = 2 declaration + fingerprint
             persist_multiplicity_declaration()    -> same overwrite protection

Validator  validate_statistical_contract() / load_statistical_contract()
             - rejects unknown keys (this is the mechanism that refuses any attempt
               to add an identity / namespace / gate field);
             - rejects missing keys;
             - rejects any deviation from the frozen design semantics (HD-1 … HD-7);
             - rejects m != 2 or a method other than HOLM_BONFERRONI;
             - recomputes the content fingerprint and refuses a mismatch.
           validate_multiplicity_declaration() re-derives the declaration content
             and refuses any mismatch or fingerprint drift.

Consumer   NOT WIRED. The contract is designed to be referenced by an existing
           reference field (e.g. the `evaluation_contract_ref` slot already carried
           by ResearchUnit / ResearchAttempt / QualificationResult / EvidencePackage)
           when a later slice performs measurement. Repointing a measurement,
           Qualification or Certification consumer at this artifact would change
           Qualification / Certification semantics, which this slice forbids — so it
           is deliberately left to the next slice.
```

```text
Overwrite behaviour (implemented and tested):
  file absent                     -> CREATED
  identical content present       -> IDEMPOTENT
  different content present       -> refused (STATISTICAL_CONTRACT_WRITE_CONFLICT);
                                     the caller must use a versioned path; nothing is
                                     deleted or overwritten
  invalid content                 -> refused before the file is touched
```

---

## 9. Tests

```text
tests/test_statistical_contract.py — T1 … T16, plus multiplicity-declaration tests
    emitted: 48 passed
```

| Test | Requirement | Implemented as |
|---|---|---|
| T1 | contract serializes deterministically | `test_t1_…` (two builds byte-identical under `sort_keys`; key order irrelevant to the fingerprint) |
| T2 | fingerprint matches content | `test_t2_…` |
| T3 | changing one parameter changes the fingerprint | `test_t3_…` (8 parameters parameterized) |
| T4 | same content produces the same fingerprint | `test_t4_…` |
| T5 | overwrite with different content is rejected | `test_t5_…` (+ idempotent re-persist; byte-unchanged original) |
| T6 | wrong `run_id` rejected | `test_t6_…` |
| T7 | wrong `evidence_ref` rejected | `test_t7_…` |
| T8 | wrong `hypothesis_ref` rejected | `test_t8_…` |
| T9 | HD-1 EVENT semantics mismatch rejected | `test_t9_…` (semantics, unit, horizon, overlap, opportunity, sample n) |
| T10 | L / R / seed / tail / correction mismatch rejected | `test_t10_…` (9 parameters parameterized) |
| T11 | multiplicity m = 1 rejected for the current contract | `test_t11_…` (+ method variants incl. lowercase `holm-bonferroni`) |
| T12 | m = 2 + Holm accepted | `test_t12_…` |
| T13 | 22 bps mutation rejected | `test_t13_…` |
| T14 | 17 bps mutation rejected | `test_t14_…` |
| T15 | n >= 50 mutation rejected | `test_t15_…` |
| T16 | new identity namespace rejected | `test_t16_…` (5 candidate identity keys) |
| extra | persisted tamper detection · declaration records m = 2 and supersedes m = 1 without editing it · declaration overwrite protection | `test_persisted_content_round_trips_and_tamper_is_detected`, `test_declaration_*` |

```text
Test scope discipline (this slice):
    Measurement    = NOT RUN
    CI             = NOT RUN
    Qualification  = NOT RUN
    Certification  = NOT RUN
No test in this slice triggers a research measurement, an interval computation, a
Qualification or a Certification.
```

---

## 10. Boundary

```text
22 bps                : UNCHANGED (referenced as certification_hurdle_bps = "22")
17 bps                : UNCHANGED (referenced as cost_bps = "17")
n >= 50               : UNCHANGED (referenced as certification_min_samples = 50)
net > 0               : UNCHANGED (referenced as net_edge_floor_bps = "0")
C1 tail convention    : UNCHANGED (confirmed; construction named as PERCENTILE)
HD-1                  : UNCHANGED (EVENT · h = 9 · ALLOW · UNDEFINED · B)
measurement floor     : UNCHANGED (10)
Frozen Zone           : ZERO-DIFF
Identity              : NONE created (no namespace, no id, no binding identity,
                        no Human Gate)
Qualification / Certification / Candidate / Authority semantics : UNCHANGED
C06 / C07 / C08 / D7 / OMS / REAL_TRADING_ELIGIBLE              : UNCHANGED
Orders                : ZERO (real / demo / testnet / mainnet)
Push                  : NOT DONE
```

```text
Artifact storage note: `data/` is gitignored (.gitignore:9), and no artifact under
`data/foundation_runs/` is tracked in git. The two contract artifacts therefore
exist on disk as run artifacts and are NOT part of the commit. Their
`content_fingerprint` values are the canonical way to verify them; the module that
re-derives them IS committed.
```

---

## 11. Remaining Blocker

```text
1. CONSUMER WIRING IS DELIBERATELY NOT DONE.
   Pointing measurement / Qualification / Certification at this contract changes
   those semantics, which this slice forbids. Next slice decides whether the
   contract's fingerprint is carried by the existing `evaluation_contract_ref`
   field and where the consumer reads it.

2. CHANGE LEDGER ENTRY IS DEFERRED (not skipped).
   `docs/governance/CHANGE-LEDGER.md` currently carries unrelated uncommitted work
   (pre-existing WIP rows CHG-063 / 064 / 068 / 069, none of them from this slice).
   Appending a row for this slice and committing the file would sweep that WIP
   into this commit, which would misattribute ownership. The required row is
   therefore written here verbatim, ready to append once the WIP is separated:

       | 2026-09-30 | CHG-2026-09-071 | **H03 STATISTICAL CONTRACT LOCK (VS-02C) — Human
       Decision HD-2 … HD-7 + multiplicity materialized as one content-addressed,
       non-identity artifact.** HD-2 = F2 Moving Block Bootstrap; HD-3 = L = 3
       (FIXED_PREDECLARED), R = 5000, tail = central 95% percentile; HD-4 = P1
       derive_event_seed with H03 identity-bound seed material; HD-5 = NONE (declared);
       HD-6 = B standalone non-identity artifact with a content-derived fingerprint and
       overwrite protection; HD-7 = confirm the existing C1 tail convention with
       PERCENTILE construction; multiplicity = CLAIM PLANE, m = 2, Holm-Bonferroni,
       re-declared (historical m = 1 artifact untouched). Historical directional
       contract drift and the label-hash evaluation-contract binding registered as
       AMB-004 / AMB-005. | The design parameters had to be frozen before any
       measurement to prevent post-hoc contract selection. | this document;
       `data/foundation_runs/vs02b-h03/statistical_contract/{statistical_contract,multiplicity_declaration}.json`;
       `src/sigforge/application/statistical_contract.py`;
       `tests/test_statistical_contract.py`; `docs/governance/KNOWN-AMBIGUITIES.md`
       (AMB-004 / AMB-005) | statistical-design artifact + one application module +
       tests + ambiguity registration only; NO threshold change (22 / 17 / n >= 50 /
       net > 0), NO measurement, NO CI, NO Qualification, NO Certification, NO
       Candidate / Authority / Execution, NO identity namespace, NO new Human Gate,
       NO Frozen Zone change, NO historical artifact modified |
       Human Decision HD-2 … HD-7 (this slice) | this commit |
       `pytest tests/test_statistical_contract.py -q` = 48 passed; artifacts
       re-verified by reload; Frozen Zone ZERO-DIFF; `git diff --check` clean |
       Withdraw = delete the two run artifacts, this document, the module and its
       tests, and remove the AMB-004 / AMB-005 entries; no threshold, identity,
       historical artifact or runtime behaviour is affected |

3. HUMAN DECISIONS OPENED BY REGISTRATION (not resolved here):
   AMB-004 — whether the per-run directional contract path rule must change;
   AMB-005 — whether the run evaluation contract gains content binding.

4. IMPLEMENTATION GATE = PENDING. Writing the MBB estimator, the seed derivation
   call and the percentile interval is a TYPE D implementation and belongs to the
   next vertical slice.
```

---

## 12. Final Status

```text
CONTRACT_LOCKED
```

```text
HD-2 = F2 (Moving Block Bootstrap)          HD-3 = L 3 / FIXED_PREDECLARED / R 5000 / percentile
HD-4 = P1 (identity-derived seed)           HD-5 = NONE (declared)
HD-6 = B (standalone, content-addressed)    HD-7 = existing C1 confirmed + PERCENTILE
multiplicity = CLAIM PLANE / m = 2 / HOLM_BONFERRONI

Measurement = NOT RUN   CI = NOT RUN   Qualification = NOT RUN   Certification = NOT RUN
```

# VS-02F — Qualification Consumption Semantic Options

> **Type:** read-only options analysis. No source, test, contract, governance, config, data or
> Frozen Zone change; no wiring; no commit; no push. Nothing here is selected or recommended.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs:** VS-02D report · VS-02E audit · the qualification contract / producer / verifier ·
> candidate formation · the certification consumer.

---

## 1. Baseline

```text
HEAD              416dfe5   branch master
tracked WIP       20 files modified (pre-existing; untouched)
untracked WIP     115 entries (pre-existing; includes the VS-02E audit)
Frozen Zone       ZERO-DIFF
git diff --check  clean
VS-02D            PASS   (R1 = COMPLETE · R3 = COMPLETE · R2 = BLOCKED)
VS-02E            COMPLETE (consumption boundary audited)
current posture   NO WIRING · NO QUALIFICATION CHANGE
```

---

## 2. VS-02E Facts (the basis of this analysis)

```text
F1  producer      exactly one canonical producer: build_qualification_result
                  (persisted by QualificationResultStore, verified by verify_qualification_result /
                   verify_qualification_result_reference, consumed by form_candidate and
                   evaluate_evidence_package)
F2  entry point   criterion_artifacts: name -> (path, declared sha256)
                  CriterionArtifactRef holds `ref` + `sha256` ONLY (contracts/qualification_result.py:47)
F3  consumption   existence + sha256 -> PASS · hash mismatch -> FAIL · missing/unreadable -> NOT_RUN
                  artifact CONTENT is never read by the producer
F4  exception     `multiplicity` may instead be governed by a MultiplicityGovernance object
                  (VERIFIED|NOT_REQUIRED -> PASS · BLOCKED -> FAIL · DECLARED|COMPUTED -> NOT_RUN)
                  — the only semantic (non-hash) input the producer accepts
F5  probe         an artifact whose content declares criterion_status = FAIL, correctly hashed,
                  was consumed as PASS, and with claim CLAIMED + lock present produced QUALIFIED
F6  verification  no relationship exists between the R3 verification records and the consumer
                  (verifier functions/kinds are referenced only inside the verifier module and its tests)
F7  classification VS-02E = A (contract-intended mechanism) + C (a content-aware rule requires a
                  Human decision); no STOP condition was triggered
```

### 2.1 Additional call-site inventory (established for this analysis)

| call site | criteria wired | multiplicity channel | claim status |
|---|---|---|---|
| `application/directional_claim.py:278-290` (A2 / directional) | **`oos` only** | optional `MultiplicityGovernance` | real verdict |
| `application/claim_plane_adapter.py:242-257` (IC claim path) | **all four** (`criterion/{oos,robustness,replication,multiplicity}.json`) | none (hash-only) | real verdict |
| `application/research_foundation_run.py:196-210` (legacy foundation run) | **all four** (run-defined artifacts) | none (hash-only) | `INSUFFICIENT` |

```text
=> hash-only consumption of robustness / replication / multiplicity is NOT hypothetical: two
   existing call sites already wire all four criteria that way, using the run-defined artifacts
   that the A2 contract marked non-canonical (`regime-sliced-edge-v1`, `cycle-agreement-v1`,
   `holm-single-test-vacuous-v1`).
```

---

## 3. Option O1 — Content Blind Contract (status quo)

```text
definition   artifact exists AND sha256 valid  =>  criterion PASS
             (no consumer change; producer, contract, verifier untouched)
```

### 3.1 Advantages

```text
* already implemented and exercised by two production call sites (2.1) — no migration at all
* keeps the producer's stated boundary literally true ("never invents alpha evidence or redefines
  statistical semantics")
* criterion artifacts stay opaque to the qualification plane: any future criterion type can be
  added by writing an artifact, with no consumer change
* no new identity, no contract field, no fingerprint change, so every historical
  QualificationResult id remains valid
```

### 3.2 Risks

```text
* the accepted criterion PASS means "an artifact was supplied and is intact" — it does NOT assert
  what the artifact concluded. Proven by F5: a FAIL-content artifact is consumed as PASS
* a fully wired unit therefore reaches QUALIFIED while every criterion artifact may declare FAIL
* the audit trail cannot distinguish "criterion actually passed" from "a file exists" without
  opening the artifact out-of-band
* the adopted 2026-10-01 semantics (DEC-VS02D-QUAL-CRITERIA-2026-10-01) define the criteria by what
  their artifacts assert (edge/CI, sign agreement, verification act); O1 leaves that assertion
  unenforced at the only boundary that turns it into a Qualification result
```

### 3.3 Audit implications

```text
* the artifact content remains the only record of the criterion's statistical outcome, so any
  future audit must read artifact content directly (the QualificationResult alone cannot answer
  "did robustness pass?")
* QualificationResult.criterion_results becomes a statement about file integrity, which is
  consistent with its current contract wording but easy to misread
```

### 3.4 Governance compatibility

```text
* compatible with the contract text as written (the docstring delegates statistical meaning to the
  artifact producer)
* NOT compatible with the intent of the adopted criterion decision unless that decision is amended
  to say explicitly that criterion PASS is an integrity statement
```

### 3.5 Where does `criterion_status` belong?

```text
FACT (today): the artifact carries it and qualification ignores it. The contract text assigns all
statistical meaning to the artifact's producer, and qualification owns only "supplied + intact".

so under O1 the answer is: criterion_status is an ARTIFACT-level (producer) fact, and it is NOT a
qualification semantic.

FACT (tension): the adopted decision defines the criterion BY that status, so the current split
means the adopted semantic has no enforcement point inside Qualification.
```

---

## 4. Option O2 — Consumer Reads Artifact Meaning

```text
definition   the qualification consumer reads the artifact's declared criterion status
             (and/or the R3 verification outcome) before mapping PASS
```

### 4.1 Impact on Qualification semantics

```text
* this is a Qualification-semantics change: criterion PASS would no longer mean "supplied + intact"
  but "supplied + intact + declares PASS" (and possibly "+ independently verified")
* it changes what `form_candidate` actually gates on, because QUALIFIED would then require four
  asserted PASS verdicts rather than four intact files
* it requires the Human decision recorded in §7; it cannot be absorbed as an implementation detail
```

### 4.2 Impact on the contract

```text
* `CriterionArtifactRef` currently carries `ref` + `sha256` only. Reading the artifact means the
  consumer needs a declared shape for what it reads (a status field and its legal vocabulary).
  Adding a field to CriterionArtifactRef would change the fingerprint payload and therefore every
  new QualificationResult id; keeping the ref as-is and reading the file keeps the contract but
  moves the expectation into an (unwritten) artifact-content contract
* either way the criterion-artifact content contract must be written down, which is a contract
  update (and, per the project's conventions, an ADR-level change)
```

### 4.3 Impact on the verifier

```text
* today the reference verifier checks existence / schema / fingerprint / binding / criterion-ref
  resolution. Under O2 it would additionally have to validate the artifact's internal consistency
  (does the declared status follow from the declared numbers?), which is the work the R3 verifier
  already performs for robustness and multiplicity — but O2 would make it mandatory for every
  criterion, including types that have no verifier yet
```

### 4.4 Impact on tests and existing artifacts

```text
tests              every qualification test that builds a criterion artifact would need the
                   artifact to carry a legal status vocabulary; negative tests would grow
                   substantially (status missing / unknown / inconsistent with the numbers)
existing artifacts the legacy run-defined criterion artifacts (`oos-window-edge-v1`,
                   `regime-sliced-edge-v1`, `cycle-agreement-v1`, `holm-single-test-vacuous-v1`)
                   carry `stats` but no `criterion_status` field. Under O2 they would become
                   unreadable as PASS, i.e. legacy qualification results could not be reproduced
migration          a compatibility rule would be needed (fail-closed default / legacy allowance /
                   re-derivation), and historical QualificationResult ids would remain valid only
                   if the contract payload itself is unchanged
```

### 4.5 Required acts

```text
Human Decision   YES   (defines criterion PASS and therefore Qualification semantics)
ADR              YES   (the project records claim/qualification semantic changes as ADR-level)
Contract update  YES   (at minimum an artifact-content contract; possibly the ref type)
```

---

## 5. Option O3 — Verified Wiring Boundary

```text
definition   the qualification producer stays unchanged (content blind), but the WIRING layer
             supplies a criterion artifact only when BOTH hold:
               (a) an R3 verification record exists for it and the outcome is VERIFIED
               (b) the artifact's declared criterion_status is PASS
```

### 5.1 Impact on the wiring layer

```text
* the wiring layer is the `entries` construction at each call site (2.1). It is where the policy
  would live: a filtered map rather than a directory listing
* the three call sites differ today — the directional path is the only one that selects criteria
  deliberately; the two legacy paths enumerate four files. Applying O3 uniformly would change the
  legacy call sites' behaviour (their run-defined artifacts have no verification record, so they
  would stop being wired → those criteria would read NOT_RUN instead of PASS)
```

### 5.2 Impact on the artifact lifecycle

```text
* artifacts may still be produced and persisted freely; verification becomes a PREREQUISITE for
  wiring rather than for existence
* an artifact that fails verification, or declares FAIL, simply is not wired — it remains on disk
  as audit evidence
* the lifecycle gains an explicit intermediate state: "produced but not wireable"
```

### 5.3 R3 verification dependency

```text
* wiring would depend on R3 for robustness and multiplicity, which now exists and passes for the
  real H03 run
* criteria without a verifier (oos today; replication while R2 is blocked) cannot satisfy (a), so
  O3 needs a per-criterion rule for "no verifier exists" — itself a decision item
```

### 5.4 Does O3 avoid a Qualification semantics change?

```text
FACT (mechanical): the producer, the contract, CriterionArtifactRef and every existing
  QualificationResult id would be untouched. No code in the qualification plane changes.

FACT (semantic): the rule still determines when a criterion may become PASS, i.e. it defines part
  of the criterion's PASS condition at the boundary. It is therefore a governance-level choice
  even though it needs no contract edit.

FACT (expressiveness limit): O3 cannot express a criterion FAIL either. A FAIL artifact would be
  excluded from wiring, so the criterion would read NOT_RUN ("not tested") rather than FAIL
  ("tested and failed"). Wiring FAIL artifacts as well would restore the F5 mislabeling for them.
  So O3 trades "false PASS" for "no FAIL signal", unless its rule is extended — which is another
  decision item.
```

---

## 6. Blast Radius Matrix (facts only)

| Option | Qualification | Contract | Producer | Verifier | Wiring | Migration |
|---|---|---|---|---|---|---|
| **O1** | unchanged | unchanged | unchanged | unchanged | unchanged (all three call sites keep current behaviour) | none |
| **O2** | **changes** (criterion PASS becomes content-aware) | **changes** (artifact-content contract; possibly the ref type → fingerprint impact) | may need to declare a status vocabulary it already emits for robustness | gains a mandatory content-consistency role for every criterion | unchanged mechanically, but what it supplies becomes decisive | **required** for legacy artifacts / historical results |
| **O3** | unchanged in code; PASS condition effectively moves to the wiring policy | unchanged | unchanged | becomes a wiring prerequisite (R3), not a qualification input | **changes** at all three call sites; needs a per-criterion "no verifier" rule | artifacts keep existing; legacy call sites' criteria change from PASS to NOT_RUN |

---

## 7. Existing System Compatibility — nature of the four current artifacts

| Criterion | Artifact today | Nature | Consumer channel |
|---|---|---|---|
| `oos` | the claim's own measurement artifact (`directional_claim/<dir>/measurement.json`) | **content-semantic in the CLAIM plane** (its meaning is fixed by ClaimVerdict / the claim criterion); at the qualification boundary it is used as integrity evidence | hash-only |
| `robustness` | VS-02D artifact `directional-pit-regime-robustness-v1`, carrying `criterion_status` and per-partition verdicts | **content-semantic** (the artifact IS the criterion verdict) | hash-only |
| `replication` | none canonical (R2 = BLOCKED). The legacy `cycle-agreement-v1` carried `stats.all_positive` but is non-canonical | would be content-semantic; today **absent** | hash-only for the legacy artifact only |
| `multiplicity` | `directional_claim/multiplicity.json` (family record) **plus** a `MultiplicityGovernance` object | family record = descriptive; **the governance object carries the semantic status** | **semantic channel exists** (status mapping), the only one |

```text
=> three of four criteria have no semantic channel at the qualification boundary; one
   (multiplicity) already does, through an object rather than through artifact content.
   That asymmetry is a fact about the current system, not a recommendation.
```

---

## 8. Governance Boundary

```text
who owns what (facts):

  criterion PASS definition ....... Human-owned. Nothing in the contract defines criterion
                                    semantics; the adopted decision defines them for robustness /
                                    replication / multiplicity, but not how the boundary reads them.
                                    -> HUMAN DECISION REQUIRED
  Qualification semantics ......... Human-owned (contract + B2/B3 lineage; changes require a
                                    decision and are recorded at ADR level).
                                    -> HUMAN DECISION REQUIRED for O2
  artifact meaning ................ split today: the producer owns statistical meaning, the
                                    consumer owns integrity. Aligning them is a decision, not an
                                    implementation detail. -> HUMAN DECISION REQUIRED
  verifier authority .............. the R3 owner is decided (qualification_result_verifier), but
                                    whether verification is a REQUIREMENT for consumption has not
                                    been decided (O2/O3 both imply it). -> HUMAN DECISION REQUIRED

Codex must not choose among O1 / O2 / O3, and must not implement any of them.
```

---

## 9. Human Decision Required (the questions this analysis prepares)

```text
D1  what does a criterion PASS assert at the qualification boundary?
      (integrity only  /  integrity + declared PASS  /  integrity + declared PASS + verification)
D2  where does the criterion's statistical meaning live: the artifact producer, the boundary, or both?
D3  is an R3-style verification record a prerequisite for a criterion to be wired?
D4  how are legacy run-defined criterion artifacts treated under the chosen rule
      (fail-closed / allowance / re-derivation)?
D5  does the chosen rule require a contract change (CriterionArtifactRef field / artifact-content
      contract) and therefore an ADR?
D6  is "wiring policy" itself a governance semantic (O3), or only an engineering convention?

each answer changes the blast radius in section 6; none of them is answered here.
```

---

## 10. No Implementation

```text
implementation .... NONE. No file under src/, tests/, contracts/, docs/governance/ or config/ was
                    created or modified; no wiring was performed; no artifact was consumed.
source / tests / contracts / governance / H03 contract v2 / H03 run / Frozen Zone ... ZERO-DIFF
orders ............ ZERO          commit / push ....... NOT DONE / NOT DONE (forbidden here)
files added ....... this document only

tests run (existing only, §10 of the order)
  tests/test_qualification_result.py + tests/test_vs02d_r1_r3.py + tests/governance = 186 passed
  Full pytest = NOT RUN
```

---

## 11. Final Verdict

```text
VS-02F = COMPLETE

O1  content-blind contract          — status quo; fully implemented; keeps every contract and
                                      fingerprint intact; does not enforce the adopted criterion
                                      semantics (F5 mislabeling is inherent)
O2  consumer reads artifact meaning — requires a Qualification-semantics decision, an ADR and a
                                      contract/artifact-content update; legacy artifacts need a
                                      compatibility rule
O3  verified wiring boundary        — producer and contract untouched, but the PASS condition moves
                                      to the wiring policy; cannot express FAIL, only "not wired";
                                      needs a per-criterion no-verifier rule

no option selected · no implementation · no wiring · no commit
next authorized action: Human decision on D1-D6 in section 9
```

```text
STOP.
```

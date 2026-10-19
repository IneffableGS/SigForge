# VS-02F — Human Decision Package (Qualification Consumption Semantic Boundary)

> **Type:** decision-support artifact. It is **not** a recommendation, **not** an architecture
> decision, **not** an implementation plan, and it decides nothing.
> `FACT / ANALYSIS / OPTION  !=  DECISION`.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Sources:** `12-vs02e/VS-02E-qualification-consumption-boundary-audit.md`,
> `12-vs02f/VS-02F-qualification-consumption-options.md` (both read-only inputs).

---

## 1. Executive Summary

```text
this is NOT a bug report.
it is a QUALIFICATION CONSUMPTION SEMANTIC BOUNDARY AMBIGUITY.

current system

  Artifact Producer
        |  creates the statistical meaning
        v
  Criterion Artifact  (carries the criterion's actual verdict)
        |  supplied as (path, sha256)
        v
  Qualification Consumer
        |  checks integrity only
        v
  QualificationResult

therefore, today:

  artifact semantic meaning          !=   qualification criterion PASS meaning
  (statistical condition satisfied)       (an artifact file exists and is intact)
```

```text
practical consequence (measured, VS-02E F5): an artifact whose content declares FAIL, supplied
with a correct hash, is consumed as PASS — and once every criterion slot carries a correctly
hashed artifact, QUALIFIED is reachable.

current exposure = ZERO, because `robustness` and `replication` are not wired.
the risk begins the moment criterion wiring is enabled.

no option is selected by this document. Sections 6-8 describe the options; section 13 describes a
process for deciding among them; section 14 is the blank record for the Human's answer.
```

---

## 2. Decision Background

```text
VS-02C   built the real Claim -> Qualification path (LONG CLAIMED / SHORT NOT_CLAIMED,
         both NOT_QUALIFIED with {oos PASS, robustness NOT_RUN, replication NOT_RUN,
         multiplicity NOT_RUN})
VS-02D   under the human-adopted governance decision DEC-VS02D-QUAL-CRITERIA-2026-10-01
         (CHG-2026-09-071), implemented the R1 robustness producer and the R3 independent
         verification; R2 stayed BLOCKED for lack of an authorized data scope
VS-02E   audited the consumption boundary and established that the consumer reads only
         existence + sha256, that no verification record reaches the consumer, and that the
         behaviour is contract design rather than an implementation defect
VS-02F   analysed the three candidate semantic directions (O1/O2/O3) and built the blast-radius
         picture; this package turns that into a decision-ready form
```

```text
the question surfaced exactly where the adopted criterion semantics (which are statements about
what an artifact ASSERTS) meet a boundary that consumes artifacts by INTEGRITY only.
```

---

## 3. Confirmed Facts

```text
F1  exactly one canonical Qualification producer exists:
    application/qualification_result_producer.py :: build_qualification_result
    (persisted by QualificationResultStore; verified by verify_qualification_result /
     verify_qualification_result_reference; consumed by form_candidate and
     evaluate_evidence_package)

F2  the criterion input contract is
    criterion_artifacts : criterion_name -> (artifact_path, sha256)

F3  CriterionArtifactRef carries `ref` + `sha256` only.
    It carries NO criterion_status, NO verification_status, NO statistical_result.

F4  the current PASS definition at this boundary is
    artifact exists AND sha256 valid  =>  criterion PASS
    (hash mismatch => FAIL; missing/unreadable => NOT_RUN). Artifact content is never read.
    Sole exception: `multiplicity` may be governed by a MultiplicityGovernance object instead
    (VERIFIED|NOT_REQUIRED -> PASS · BLOCKED -> FAIL · DECLARED|COMPUTED -> NOT_RUN).

F5  probe (executed against the existing producer, temporary files only):
    artifact content criterion_status = FAIL  +  correct hash  =>  consumer result = PASS
    (with claim CLAIMED + non-empty lock, qualification_status = QUALIFIED)

F6  current impact = NOT an immediate risk: exposure = ZERO, because robustness and replication
    are not wired. The risk begins when criterion wiring is enabled.

F7  call-site inventory (established in VS-02F):
      directional_claim.py:278-290        wires `oos` ONLY
      claim_plane_adapter.py:242-257      wires ALL FOUR criteria by hash (legacy IC path)
      research_foundation_run.py:196-210  wires ALL FOUR criteria by hash (legacy foundation run)
    => hash-only consumption of robustness / replication / multiplicity is already the behaviour
       of two existing call sites.

F8  no relationship exists between the R3 verification records and the qualification consumer:
    the verification kinds/functions are referenced only inside the verifier module and its tests.
```

---

## 4. Current Semantic Split

```text
ARTIFACT PLANE                                  QUALIFICATION PLANE
owner: producer                                 owner: qualification consumer
owns: statistical result                         owns: artifact existence
      criterion meaning                                artifact integrity
      verification evidence                            qualification state

current conflict
  adopted VS-02D criterion semantics say:  criterion PASS means the statistical condition is met
  the consumer says:                       criterion PASS means the artifact exists and is intact
```

```text
the split is not an error in either plane; it is the absence of a decided rule that connects them.
```

---

## 5. Decision Questions

```text
D1  at the qualification boundary, what does a criterion PASS represent?
      Option A   artifact integrity only
      Option B   artifact integrity + declared criterion PASS
      Option C   artifact integrity + declared criterion PASS + verification PASS
      (the Human may also state another definition)

D2  who owns the criterion's statistical meaning?
      Producer  /  Qualification Boundary  /  Both (with an explicit division)

D3  is R3-style verification an artifact-PRODUCTION requirement or a qualification-CONSUMPTION
    requirement?

D4  how are legacy artifacts treated under the chosen rule?
      reject  /  allow  /  re-derive  /  compatibility mode

D5  is a contract update, an ADR and/or a migration required?

D6  is the wiring policy an engineering detail or a governance semantic?
```

---

## 6. Option O1 — Content Blind Contract

```text
definition   keep the current rule: artifact exists + sha256 valid => criterion PASS
```

```text
facts — advantages
  * zero migration: the rule is already implemented and exercised by two production call sites (F7)
  * no contract change, no producer change, no verifier change
  * future criterion extensibility: a new criterion can be added by producing an artifact, with no
    consumer change
  * every historical QualificationResult id remains valid, because nothing in the hashed payload changes

facts — risks
  * QualificationResult cannot express the actual criterion outcome: criterion PASS means
    "a file exists", so the result alone cannot answer "did the criterion pass?"
  * an artifact FAIL can become PASS (F5), and a fully wired unit can reach QUALIFIED while every
    criterion artifact declares FAIL
  * the adopted criterion semantics have no enforcement point inside Qualification

facts — impact
  no contract change · no producer change · no verifier change · no wiring change
```

---

## 7. Option O2 — Consumer Reads Artifact Meaning

```text
definition   the qualification consumer reads the artifact's declared criterion status
             (and, if chosen, its verification outcome) before mapping PASS
```

```text
facts — impact
  Qualification semantics : CHANGES. Criterion PASS stops meaning "supplied + intact" and starts
                            meaning "supplied + intact + declares PASS (possibly + verified)".
                            This changes what form_candidate effectively gates on.
  Contract               : required. At minimum an artifact-content contract (the declared status
                           shape and its legal vocabulary); adding a field to CriterionArtifactRef
                           would alter the fingerprint payload and therefore new result ids.
  Verifier               : gains a mandatory content-consistency role for every criterion type —
                           including types that have no verifier today.
  Tests                  : every qualification test that constructs a criterion artifact must make
                           the artifact carry a legal status; negative coverage grows substantially.
  Legacy artifacts       : the legacy run-defined criterion artifacts carry `stats` but no
                           `criterion_status`; under O2 they could no longer be read as PASS, so
                           legacy qualification results would not be reproducible.
  Migration              : required (fail-closed default / allowance / re-derivation must be chosen).
  ADR                    : required (the project records claim/qualification semantic changes at
                           ADR level).

not implemented here.
```

---

## 8. Option O3 — Verified Wiring Boundary

```text
definition   the qualification producer stays unchanged (content blind); the WIRING layer supplies
             a criterion artifact only when it is both independently verified and declared PASS
```

```text
facts — mechanism
  producer unchanged
  wiring decides: artifact ELIGIBLE or NOT ELIGIBLE to be supplied
     eligible     -> the criterion can become PASS (subject to the unchanged consumer rule)
     not eligible -> the criterion reads NOT_RUN (the artifact is simply absent at the boundary)

facts — advantages
  * no contract change; producer and CriterionArtifactRef untouched; historical result ids intact
  * an artifact that fails verification or declares FAIL is never wired; it remains on disk as
    audit evidence

facts — limitations
  * cannot naturally express FAIL: the only two outcomes are "wired" and "not wired", i.e. PASS
    or NOT_RUN. A criterion that was tested and failed would read "not tested"
  * requires a per-criterion wiring policy (which criteria need verification; what happens for a
    criterion that has no verifier, e.g. `oos` today or `replication` while R2 is blocked)
  * applying it uniformly would change the two legacy call sites (F7) from PASS to NOT_RUN, because
    their run-defined artifacts have no verification record
```

---

## 9. Blast Radius Comparison

| Option | Qualification | Contract | Producer | Verifier | Wiring | Migration |
|---|---|---|---|---|---|---|
| **O1** | unchanged | unchanged | unchanged | unchanged | unchanged | none |
| **O2** | **change** | **change** | possible change (declare the status vocabulary it already emits for robustness) | change | same mechanism | **required** |
| **O3** | unchanged (code) | unchanged | unchanged | possible prerequisite | **change** (policy required) | policy required |

```text
the matrix records facts about each option; no column is a preference.
```

---

## 10. Migration Impact

```text
O1  none.

O2  required. Legacy run-defined criterion artifacts (oos-window-edge-v1, regime-sliced-edge-v1,
    cycle-agreement-v1, holm-single-test-vacuous-v1) do not carry a declared status. A rule must be
    chosen for them (fail-closed / allowance / re-derivation), and the effect on already-persisted
    QualificationResult artifacts must be stated (their ids remain valid only if the contract
    payload is unchanged).

O3  policy-level. Artifacts themselves do not change; what changes is which artifacts may be
    supplied. The two legacy call sites would move from PASS to NOT_RUN unless they are explicitly
    grandfathered — which is itself a decision.
```

---

## 11. Governance Impact

```text
the following are Human-owned and cannot be settled by Codex:

  criterion PASS definition ..................... Human-owned (no contract text defines criterion
                                                  semantics; the adopted decision defines the
                                                  criteria but not how the boundary reads them)
  Qualification semantics ....................... Human-owned; O2 changes it directly
  artifact meaning ownership .................... currently split between producer and consumer;
                                                  aligning them is a semantic decision
  verifier authority ............................ the R3 owner is decided; whether verification is a
                                                  REQUIREMENT for consumption is not
  wiring policy classification (D6) ............. decides whether O3 is an engineering convention
                                                  or a governance semantic

HUMAN DECISION REQUIRED — none of the above is decided by this package.
```

---

## 12. Contract Impact

```text
O1  none. CriterionArtifactRef stays `ref` + `sha256`; the fingerprint payload is unchanged.

O2  required. Either (a) the artifact-content contract is written down and enforced while the ref
    type stays as it is, or (b) the ref type gains a declared-status field, which changes the
    hashed payload and every newly produced result id.

O3  none at the contract level; the rule lives in the wiring layer. Note that the rule still
    determines when a criterion may become PASS, so it may require a governance record even
    without a contract edit.
```

---

## 13. Recommended Decision Process

```text
this section describes HOW to decide, not WHAT to decide. It recommends no option.

step 1  answer D1 first. It dominates the others: B/C make O2 or O3 necessary, A makes O1 the
        consistent choice.
step 2  derive D2 and D3 from D1 (ownership of statistical meaning; whether verification is a
        production or a consumption requirement).
step 3  answer D4 (legacy handling) — it is only well-defined once D1 is fixed, because the legacy
        artifacts have no declared status and no verification record.
step 4  answer D5 (contract / ADR / migration) from D1-D4; the project's convention is that
        qualification-semantic changes are recorded at ADR level.
step 5  answer D6 (wiring policy classification) — it determines which plane must record the rule
        and therefore which artifact the decision must be filed in.

evidence already available for the decision
  * the measured F5 behaviour (a FAIL artifact consumed as PASS)
  * the call-site inventory F7 (two existing call sites already wire four criteria by hash)
  * the R1/R3 implementation state: verification exists for robustness and multiplicity and passes
    on the real H03 run, while `replication` has no artifact and `oos` has no verifier
  * the current live exposure: ZERO

what remains unknown and would need to be established for O2 or O3 to be implementable
  * the artifact-content contract for each criterion type (which field carries the verdict)
  * the per-criterion verification requirement for types with no verifier today
  * the disposition of the legacy run-defined artifacts
```

---

## 14. Human Decision Record Template

```text
copy the block below into the same document (or a decision record) and fill it in.
no field is pre-filled, and Codex must not fill any of them.
```

```markdown
# VS-02F Decision Record — Qualification Consumption Boundary

## Decision
Chosen option:                 O1 / O2 / O3 / Other: ______

## Rationale
...

## Qualification PASS Meaning
...

## Artifact Meaning Ownership
Producer / Qualification Boundary / Both: ______

## Verification Requirement
production requirement / consumption requirement / not required: ______

## Legacy Handling
reject / allow / re-derive / compatibility mode: ______

## Contract Impact
none / artifact-content contract / CriterionArtifactRef change: ______

## ADR Required
YES / NO

## Migration Required
YES / NO

## Decided by / Date (UTC)
______ / ______
```

---

## 15. Boundary

```text
source .................. ZERO-DIFF
tests ................... ZERO-DIFF
contracts ............... ZERO-DIFF
governance .............. ZERO-DIFF
ADR / CHANGE-LEDGER ..... ZERO-DIFF
config / H03 contract ... ZERO-DIFF
H03 run artifacts ....... ZERO-DIFF
Frozen Zone ............. ZERO-DIFF
implementation .......... NONE
wiring .................. NONE
commit .................. NOT DONE
push .................... NOT DONE
orders .................. ZERO
files added by this task  this document only

verification performed: git diff --check (clean). No test was added or run (per the order).
```

```text
VS-02F HUMAN DECISION PACKAGE = COMPLETE
Decision Required: D1-D6 (section 5) — recorded via the template in section 14
Next Authorized Action: HUMAN DECISION
```

```text
STOP.
```

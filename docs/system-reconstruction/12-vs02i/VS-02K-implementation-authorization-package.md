# VS-02K — Implementation Authorization Package

> **Type:** read-only design package prepared for an implementation-authorization decision.
> **It authorizes nothing.** No source, test, contract, config, data or Frozen Zone change; no
> implementation; no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs:** ADR-0517 (Accepted) · `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` ·
> `12-vs02i/VS-02J-implementation-impact-audit.md` (and its VS-02D/E/F/G/H ancestry).

---

## A. Implementation scope

```text
the scope is the M1-M3 boundary established by VS-02J. Nothing else.
```

| item | what it is | why it is needed |
|---|---|---|
| **M1 — verifier ownership registry** | a criterion → verifier lookup that answers "does a verifier exist for this criterion, and which one". No new identity, namespace or contract. | the policy's G3 ("where a verifier exists, consumption-path verification is required") cannot be evaluated without that mapping; no registry exists today (VS-02J §3) |
| **M2 — verification record persistence** | a writer that stores a criterion verifier's record as an artifact in the existing provenance shape (`content_fingerprint` via `contract_fingerprint`, outcome inside the record), plus the reader the boundary uses. | the R3 verifiers currently return an in-memory `CriterionVerification`; nothing stores it and nothing reads it (VS-02J §3) |
| **M3 — qualification consumer update** | the consumer-layer eligibility rule inside the existing criterion loop of `build_qualification_result`: apply G1-G4 (canonical owner · declared verdict · verification where a verifier exists · policy coverage) with the explicit `oos` ownership clause (VS-02I B2) and fail-closed behaviour. | this is the only place where a criterion status is produced (VS-02J §1) |

```text
Allowed
  consumer-layer implementation only:
    * application-layer code that implements M1-M3 (the consumer rule, the lookup, the record
      writer/reader) and the focused tests for it
    * reading existing artifacts and existing verifiers

Forbidden
  * contract / schema change (QualificationResult, CriterionArtifactRef, CRITERION_STATUSES)
  * identity / fingerprint change (DatasetIdentity, ResearchRun, EvidenceIdentityV1, any fingerprint
    target or payload)
  * replay change (ReplayManifest authority, replay semantics)
  * threshold change (22 bps · 17 bps · n >= 50 · net > 0)
  * producer rewrite (the R1 robustness producer and the claim-measurement producer already emit what
    the rule needs; they must not be restructured to satisfy it)
  * Frozen Zone modification (ZERO-DIFF is a standing precondition)
  * wiring changes beyond the rule itself: which artifacts are actually SUPPLIED to the boundary for a
    given run is the F3/F5 decision, not part of M1-M3
  * new identity / binding namespace · new status vocabulary · new Human Gate
```

```text
IMPLEMENTATION AUTHORIZATION: NONE. This package is the input to that decision, not the decision.
```

---

## B. Final criterion wiring matrix

| criterion | semantic owner | verdict source | verifier | current gap | final disposition |
|---|---|---|---|---|---|
| **`oos`** | **claim plane** (ClaimVerdict) — per the explicit ownership clause (VS-02I B2) | the **claim verdict**; the measurement artifact is evidence only and carries no verdict field | none (and none required under B2; G3 applies only where a verifier exists) | G2 is not satisfied *by the artifact*; the clause resolves it by assigning ownership to the claim verdict | **wireable**: PASS requires a PASS-asserting claim verdict **and** artifact integrity; deriving PASS from `measurement.json` alone is prohibited; otherwise **NOT_RUN** |
| **`robustness`** | artifact plane (VS-02D producer) | the artifact's **declared verdict** (`criterion_status` + per-partition verdicts) | **R3 `verify_directional_robustness_artifact`** — required on the consumption path (M2/M3) | G3 satisfied by the verifier but not wired into consumption; the current H03 artifact declares **FAIL** | **wireable once the rule lands**, but only when wired (F3): the criterion then reads **FAIL** on H03 — the policy forbids overriding a declared verdict |
| **`multiplicity`** | **`MultiplicityGovernance`** (retained as the semantic owner, per section C) | the **governance object's status** (the family artifact is descriptive) | **R3 `verify_multiplicity_artifact`** — to become required by the reconciliation (section C) | the criterion can currently reach PASS through the object channel with no verification record consumed (D3 gap) | **wireable only after the reconciliation (C) is adopted and implemented**: PASS requires the object status **and** a positive verification record; until then the criterion must not assert PASS on the object channel alone |
| **`replication`** | **undecided** — no canonical artifact exists | **none** (legacy `stats.all_positive` is non-canonical) | none | R2 is BLOCKED: no authorized acquisition scope, therefore no canonical replication artifact | **NOT_RUN**; canonical wiring is prohibited until R2 produces a canonical, verdict-bearing, verified artifact (VS-02I B5) |

```text
the matrix is the final disposition under the adopted policy; it changes no contract and introduces no
new vocabulary. Note that "wireable" is an eligibility statement — whether the directional path
actually SUPPLIES a criterion remains the F3/F5 wiring decision.
```

---

## C. Multiplicity reconciliation proposal (minimal)

```text
proposal: KEEP `MultiplicityGovernance` as the semantic owner of the multiplicity criterion, and
          ADD consumption-path verification as a precondition for a PASS.
```

```text
mechanics (proposal only — nothing implemented)
  1  the governance object remains the carrier of the criterion's semantics (status vocabulary
     unchanged: NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED)
  2  the boundary is only allowed to map the multiplicity criterion to PASS when BOTH hold:
       (a) the object's status is VERIFIED (or NOT_REQUIRED), as today, AND
       (b) a positive `verify_multiplicity_artifact` record exists for the family (M2/M3)
  3  the verifier's existing rule is unchanged: it recomputes p-values with `one_sided_p_value` and
     the rejection vector with `holm_step_down`, compares them against the declared family record,
     and records the outcome inside the verification artifact
  4  a failed or absent verification yields NOT_RUN (fail-closed) — never PASS, never FAIL by
     assumption, and `BLOCKED` keeps its existing "correction method missing" meaning

what this reconciliation does NOT do (prohibited)
  * it does not change the family definition, m = 2, the Holm method or the p-value source
  * it does not add a status token or reinterpret one
  * it does not change any historical identity: existing family records, verification inputs,
    QualificationResult artifacts, fingerprints and result ids are preserved untouched; the change is
    prospective only and applies to results produced after the implementation
  * it does not retroactively re-judge any existing qualification result
```

```text
governance note: this reconciliation is the F4 item already recorded as open in
DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01 §E. It is stated here as the concrete minimal form, so
the authorization decision can cover it explicitly; adopting it as policy remains a governance act.
```

---

## D. Legacy disposition proposal

```text
default (adopted policy, VS-02I B6/L2): legacy run-defined criterion artifacts are HISTORICAL EVIDENCE
ONLY. As criterion artifacts they are NOT wireable, and the criteria they used to feed read NOT_RUN.
```

```text
consequences for the two legacy call sites (both outside the directional path — VS-02J §4)
  application/claim_plane_adapter.py:242-257   -> its four criteria read NOT_RUN under the default
  application/research_foundation_run.py:196-210 -> same

any continuation requires an INDEPENDENT GOVERNANCE DECISION (an explicit, named allowance),
stating for each criterion how its verdict is obtained from the legacy payload. Until such a decision
exists:
  * silence is not an allowance, and no implementation may introduce one by default
  * the legacy artifacts may remain readable and may remain historical evidence
  * no historical artifact, fingerprint or result identity is rewritten

this package proposes no allowance and grants none; it records the default so that the
implementation cannot quietly choose otherwise.
```

---

## E. Implementation sequence

```text
Stage 1 — registry + verification record (M1 + M2)
  * the criterion -> verifier lookup
  * the verification-record writer/reader in the existing provenance shape
  * no consumer rule yet; nothing in the live qualification path changes behaviour at this stage
  * exit: a criterion verifier can be looked up, its record persisted and read back

Stage 2 — consumer qualification rule (M3)
  * the eligibility rule G1-G4 + the `oos` ownership clause + fail-closed mapping, inside the existing
    criterion loop
  * exit: the rule is applied where a criterion status is produced, with the matrix of section B
    as its behaviour definition

Stage 3 — tests
  * focused tests for the rule, the lookup and the record (positive, negative, tamper, fail-closed)
  * regression over the existing qualification / multiplicity / governance suites
  * exit: focused tests green and the existing suites unchanged

constraints on the sequence
  * no new Wave, no roadmap change, no contract change
  * Stage 2 must not be merged ahead of Stage 1: without a verifier lookup and a persisted record the
    consumer rule cannot evaluate G3 and would have to guess
  * wiring any criterion into a run (F3 robustness integration; F5 legacy allowance) is a separate
    decision and is explicitly outside this sequence
```

---

## Result

```text
VS-02K = COMPLETE (design package prepared; no implementation)

new file ............... docs/system-reconstruction/12-vs02i/VS-02K-implementation-authorization-package.md
diff summary ........... ZERO for source/tests/contracts/config/data/Frozen Zone; this document only
STOP conditions ........ NONE TRIGGERED
   STOP-1 contract change ................ not required (section A/B/C: three status tokens and both
                                          reference/schema surfaces are untouched)
   STOP-2 fingerprint/identity/binding/replay ... not required (C explicitly preserves historical
                                          identity and is prospective only)
   STOP-3 H03 contract v2 ................ not touched
   STOP-4 new namespace/status vocabulary  not required
   STOP-5 new Human Gate ................. not required (F4/F5 remain governance decisions through
                                          the existing mechanism)
   STOP-6 threshold change ............... none
   STOP-7 Claim/Certification/Candidate/Authority semantics ... the `oos` clause is a statement about
                                          the qualification boundary's reading of the claim verdict,
                                          not a change to claim semantics
   STOP-8 Frozen Zone .................... ZERO-DIFF
   STOP-9 consumer-layer expressibility ... expressible (M1-M3 are consumer-layer only)
   STOP-10 criterion without a verifier ... resolved by the disposition matrix: `oos` is covered by
                                          the explicit ownership clause; `replication` is NOT_RUN
   STOP-11 legacy silent promotion ........ avoided by the default in section D (+ explicit allowance
                                          required for any change)

Source diff:    ZERO (this document is the only file created)
Frozen Zone:    ZERO-DIFF
Implementation: NONE
Wiring:         NONE
Commit:         NOT DONE
Push:           NOT DONE
Next authorized action: HUMAN DECISION — grant (or withhold) an implementation authorization for the
                        M1-M3 boundary and for the sequence in section E, and decide F4 (multiplicity
                        reconciliation, section C) and F5 (legacy allowance, section D)
```

```text
STOP.
```

# VS-02M — Implementation Design Plan (M1–M3)

> **Type:** design only. **Nothing is implemented.** No source, test, contract, fingerprint,
> identity, replay, threshold, config, data or Frozen Zone change; no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Governing documents read for this plan:** `docs/architecture/constitution.md` ·
> `docs/governance/2026-09-sigforge-development-constitution.md` ·
> `docs/governance/2026-09-research-qualification-and-planes.md` ·
> `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01` ·
> `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01` ·
> `DEC-VS02L-IMPLEMENTATION-AUTHORIZATION-2026-10-01` · ADR-0517 (Accepted).

---

## A. M1 — verifier ownership registry

### A.1 Current verifier distribution

```text
criterion-level (produced for the qualification criteria; currently unconsumed)
  verify_directional_robustness_artifact   application/qualification_result_verifier.py:240
  verify_multiplicity_artifact             application/qualification_result_verifier.py:351

result-level (already in consumer paths)
  verify_qualification_result / ..._reference       qualification_result_verifier.py:40, :72
  verify_measurement_qualification_result / ...      measurement_qualification_verifier.py:33, :67
  verify_certification_provenance                    certification_provenance.py:46
  verify_candidate_provenance_binding                candidate_provenance.py:176
  verify_production_execution_authorization           production_execution_authorization_verifier.py:81

there is NO registry and no criterion -> verifier mapping anywhere (VS-02J §3).
```

### A.2 Minimal registry design

```text
location   application/qualification_result_verifier.py (the D3-named verifier owner)
shape      one module-level immutable mapping plus one lookup function

  CRITERION_VERIFIER_OWNERS : Mapping[str, CriterionVerifierDescriptor]
      "robustness"  -> descriptor(verify_fn=verify_directional_robustness_artifact,
                                  record_kind=ROBUSTNESS_VERIFICATION_KIND)
      "multiplicity"-> descriptor(verify_fn=verify_multiplicity_artifact,
                                  record_kind=MULTIPLICITY_VERIFICATION_KIND)

  def criterion_verifier_for(name: str) -> CriterionVerifierDescriptor | None

absent on purpose
  "oos"          covered by the explicit ownership clause (B2) — no verifier required
  "replication"  not wireable while R2 is BLOCKED (B5) — no verifier, no allowance

consumers
  only the qualification consumer (M3) reads the registry
```

```text
no new identity / namespace / status
  the descriptor is an in-code (non-serialized) descriptor: no fingerprint, no artifact, no id
  the record_kind strings already exist in the module constants
  the registry adds no field to any contract and no token to any vocabulary
```

---

## B. M2 — verification record persistence

### B.1 Current verifier output

```text
both criterion verifiers return (in memory):
  CriterionVerification(ok: bool, reasons: tuple[str, ...], record: dict)
where `record` contains: kind · source_artifact_kind · source_content_fingerprint ·
  recomputed_content_fingerprint · source_measurement_ref · declared vs recomputed tables ·
  comparison {outcome, reasons} · verifier · created_at_utc · content_fingerprint

it is never written to disk and never read back (VS-02J §3).
```

### B.2 Persistence scheme

```text
writer     write_criterion_verification(record: Mapping[str, Any], path) -> Path
              * rejects an existing target (mirrors QualificationResult.save's
                "refuse to overwrite" convention) so a record is append-only in practice
              * verifies `content_fingerprint` recomputes before writing
reader     load_criterion_verification(path) -> Mapping[str, Any]
              * fail-closed: missing / malformed / non-canonicalizable / fingerprint mismatch
path       caller-supplied, conventionally
              <run_root>/criterion/verification/<criterion>.json
           (the run root already holds the criterion artifacts; no new directory semantics)
```

### B.3 Reader / writer boundary

```text
writer side : the caller of a criterion verifier (verification is the verifier's act; no producer
              ever writes a record)
reader side : the qualification consumer (M3) only
immutability: a record is never mutated; a re-verification produces a new file at a new path
```

### B.4 Provenance reuse

```text
the record's `content_fingerprint` is computed with the existing
`statistical_contract.contract_fingerprint` (the same helper the R1 artifact and the H03
contract/inference artifacts use), and the record carries `verifier` + `created_at_utc`, matching the
project's existing artifact convention. No new fingerprint target, no new identity.
```

---

## C. M3 — qualification consumer update

### C.1 Current flow (verified)

```text
for name in QUALIFICATION_CRITERIA:                    # qualification_result_producer.py:58-73
    entry = criterion_artifacts.get(name)
    absent / unreadable  -> NOT_RUN
    sha mismatch         -> FAIL
    otherwise            -> PASS  (+ CriterionArtifactRef)
if multiplicity_governance is not None:                # :75-86
    VERIFIED|NOT_REQUIRED -> PASS ; BLOCKED -> FAIL ; else -> NOT_RUN
unit mapping (:88-99): CLAIMED ∧ all PASS ∧ lock -> QUALIFIED ; INSUFFICIENT -> INSUFFICIENT ;
otherwise NOT_QUALIFIED
```

### C.2 Proposed consumer decision flow

```text
new optional inputs (additive, defaulted; no schema change)
  criterion_verifications: Mapping[str, str | Path] | None = None
      criterion -> verification-record path

per criterion:
  if name not covered by the policy table            -> NOT_RUN   (absence of a rule is not permission)

  oos  (ownership clause B2)
      claim_status != "CLAIMED"                      -> NOT_RUN
      artifact absent / unreadable                   -> NOT_RUN
      sha mismatch                                   -> FAIL
      otherwise                                      -> PASS

  robustness  (general rule; verifier exists)
      artifact absent / unreadable                   -> NOT_RUN
      sha mismatch                                   -> FAIL
      no declared verdict in the artifact            -> NOT_RUN
      declared verdict FAIL                           -> FAIL
      no verification record path / unreadable        -> NOT_RUN
      record outcome != VERIFIED, or record does not bind to this artifact
                                                     -> NOT_RUN
      declared PASS + verified + bound                -> PASS

  multiplicity  (reconciliation adopted in DEC-VS02L §3)
      no governance object                           -> NOT_RUN
      governance status BLOCKED                      -> FAIL      (existing meaning preserved)
      governance status not in (VERIFIED, NOT_REQUIRED) -> NOT_RUN
      no positive verification record                -> NOT_RUN
      status valid + positive record                 -> PASS

  replication  (B5)
      always NOT_RUN while R2 is BLOCKED (no canonical artifact, no verifier, no allowance)
```

### C.3 G1–G4 mapping

| policy clause | where it lands in the flow |
|---|---|
| **G1 canonical semantic owner** | satisfied structurally: `oos` by the claim plane (clause B2); `robustness` by its producer; `multiplicity` by `MultiplicityGovernance`; `replication` has none -> NOT_RUN |
| **G2 declared verdict** | `robustness` reads the artifact's declared verdict; `oos` is exempt through B2 (the claim verdict is the verdict); `multiplicity` takes its verdict from the governance object; artifacts without a verdict that are not covered by a clause -> NOT_RUN |
| **G3 verification where a verifier exists** | enforced through the M1 registry: `robustness` and `multiplicity` require a positive, bound verification record |
| **G4 policy coverage** | the covered set is exactly {`oos` (clause), `robustness`, `multiplicity`}; anything else -> NOT_RUN |

### C.4 `oos` ownership clause

```text
the claim verdict owns the `oos` criterion; the measurement artifact is evidence of the measured
result. A PASS therefore requires claim_status == "CLAIMED" (the PASS-asserting verdict for the
direction under qualification) plus artifact integrity. Deriving PASS from measurement.json alone is
prohibited, and a non-CLAIMED direction yields NOT_RUN.
```

### C.5 Multiplicity reconciliation (adopted)

```text
`MultiplicityGovernance` remains the semantic owner; PASS now additionally requires a positive
verification record (`verify_multiplicity_artifact`). No vocabulary change, no identity rewrite, no
retroactive re-judging.
```

### C.6 Fail-closed behaviour

```text
missing / unreadable / non-canonicalizable / fingerprint-mismatched / unbound verification record
  -> NOT_RUN
supplied artifact with a hash mismatch -> FAIL (existing behaviour preserved)
unknown criterion name or invalid status -> rejected by the contract validator (unchanged)
no branch may produce PASS from integrity alone
```

### C.7 Behaviour deltas this design will cause (must be reflected in Stage 4 expectations)

```text
1  `oos` for a NOT_CLAIMED direction: PASS -> NOT_RUN             (affects the current H03 SHORT leg)
2  `robustness` / `replication` supplied without a declared verdict / verifier -> NOT_RUN
   (affects both legacy call sites, matching the F5 decision)
3  `multiplicity` without a verification record -> NOT_RUN         (today PASS at VERIFIED/NOT_REQUIRED)
4  QUALIFIED's rule and every contract surface: UNCHANGED
```

---

## D. Testing plan

```text
focused (new file; no existing test file is repurposed)
  tests/test_vs02m_criterion_wiring_policy.py
    * registry returns a verifier for robustness / multiplicity and None for oos / replication
    * verification record write -> read round trip; fingerprint recomputes
    * oos: CLAIMED + intact artifact -> PASS ; NOT_CLAIMED -> NOT_RUN ; sha mismatch -> FAIL
    * robustness: declared PASS + verified -> PASS ; declared FAIL -> FAIL ;
      declared PASS but no record -> NOT_RUN ; record REJECTED -> NOT_RUN
    * multiplicity: VERIFIED + record -> PASS ; VERIFIED without record -> NOT_RUN ;
      BLOCKED -> FAIL ; DECLARED -> NOT_RUN
    * replication: supplied artifact -> NOT_RUN

negative
    * tampered verification record (content / fingerprint / binding) -> NOT_RUN, never PASS
    * record bound to a different artifact -> NOT_RUN
    * artifact whose declared verdict is absent -> NOT_RUN
    * unknown criterion name -> contract rejection (unchanged)
    * no-pass-from-integrity property: an artifact whose content declares FAIL never yields PASS

regression scope (Stage 0 baseline → Stage 4 re-run)
    * tests/test_qualification_result.py            (expectation updates required: see C.7)
    * tests/test_qualification_runtime_chain.py
    * tests/test_vs02d_r1_r3.py                     (R1/R3 behaviour must remain intact)
    * tests/test_rg05_attempt_governance.py
    * tests/governance
    * tests/test_certification_runtime_chain.py · tests/test_a2_closure.py ·
      tests/test_me_certification_path.py           (call sites that pass criterion_artifacts)

Stage 0 obligation
    capture the pre-change result of the above so that any subsequent change is attributable, and
    enumerate which assertions encode the OLD hash-only rule (they are test expectations, not
    contracts, and the implementation slice may revise them — this is a test change, not a contract
    change)
```

---

## E. Implementation file impact

```text
MODIFIED
  src/sigforge/application/qualification_result_verifier.py
      reason: add the M1 registry (mapping + lookup) and the M2 record writer/reader. It is the
      D3-named verification owner and the only place criterion verification records originate.

  src/sigforge/application/qualification_result_producer.py
      reason: add the M3 decision flow (G1-G4, the `oos` ownership clause, the multiplicity
      reconciliation condition, fail-closed mapping) and the additive optional input
      `criterion_verifications`. It is the only place a criterion status is produced.

ADDED
  tests/test_vs02m_criterion_wiring_policy.py
      reason: the focused + negative suite for the policy (section D).

REVISED TEST EXPECTATIONS (same slice, no new files)
  tests/test_qualification_result.py and any other suite whose assertions encode the old
  hash-only PASS behaviour (identified in Stage 0).

NOT TOUCHED
  * contracts (QualificationResult schema · CriterionArtifactRef · CRITERION_STATUSES)
  * fingerprint / identity / replay / thresholds / Frozen Zone
  * the R1 robustness producer and the claim-measurement producer (no producer rewrite)
  * the two legacy call sites' logic: their behaviour changes as a consequence of the consumer rule,
    not by an edit of those files; a future allowance would require its own governance decision
  * no wiring: which criteria are actually supplied for a given run remains outside this slice
```

---

## Result

```text
Source diff:        ZERO (this design plan is the only file created)
Frozen Zone diff:   ZERO-DIFF
STOP check:         NONE TRIGGERED
      the design requires no contract / identity / replay / fingerprint / threshold change, so the
      "if a contract/identity/replay/fingerprint change is needed -> STOP" condition is not met
Implementation boundary (what a later authorized slice may do)
      * modify exactly the two application files above and add the focused test file
      * apply the M3 flow with no new identity, namespace, status field or threshold
      * perform no wiring, and touch no contract, config, data, H03 artifact or Frozen Zone path
Next authorized action: IMPLEMENT M1-M3 per DEC-VS02L-IMPLEMENTATION-AUTHORIZATION-2026-10-01,
      following Stage 0 -> 1 -> 2 -> 3 -> 4 of this plan
```

```text
STOP.
```

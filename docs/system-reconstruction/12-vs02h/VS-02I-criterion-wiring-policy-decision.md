# VS-02I — Qualification Criterion Wiring Policy Decision Package (D6)

> **Type:** decision-support package for D6 only. **It decides nothing.** No source, test,
> contract, governance, ADR, CHANGE-LEDGER, config, data or Frozen Zone change; no implementation;
> no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Inputs:** ADR-0517 (Proposed) · `docs/governance/2026-10-01-vs02h-qualification-semantic-boundary-decision.md` ·
> `12-vs02h/VS-02H-A-adr-acceptance-review.md` · VS-02D / VS-02E / VS-02F / VS-02G.

---

## 1. D6 Decision Scope

```text
D6 (frozen in VS-02H / ADR-0517): THE CRITERION WIRING POLICY IS A GOVERNANCE SEMANTIC.
```

```text
what this means
  the policy answers: which criterion artifacts may be SUPPLIED to the qualification boundary for a
  given research unit, and under which conditions. Because the boundary's PASS now asserts
  CRITERION_SATISFIED (D1), the policy determines what the resulting QualificationResult claims
  about the world. That is a governance statement, not a code arrangement.

what it is NOT
  * NOT an engineering choice — it is not free to differ between call sites, phases or authors
  * NOT an implementation detail — it may not be decided by whichever producer happens to be written
    first, nor inferred from the current call-site behaviour
  * NOT a verifier implementation detail — whether verification is required for a criterion is a
    policy statement; the verifier's internals are not (D3 fixes only that verification belongs to
    the consumption path)

consequences of the classification
  * a policy change requires a governance record (the same mechanism that recorded D1-D6)
  * an implementation slice may ONLY apply the policy; it may not invent or extend it
  * a criterion that is not covered by the policy is NOT wireable — absence of a rule is not
    permission (this is the fail-closed direction of D4/STOP-10)
```

---

## 2. Canonical Wiring Eligibility Rule (candidate form)

```text
the candidate rule has four conditions; each is stated so that the Human can accept, amend or reject
it as a whole or per clause.
```

```text
C1  producer meaning
    the criterion's statistical meaning must be CONSTRUCTED by a canonical producer for that
    criterion (D2). A criterion whose meaning is fixed elsewhere (today: `oos`, whose meaning is
    fixed by the claim plane's ClaimVerdict) must be explicitly declared in the policy, because the
    rule otherwise cannot tell "constructed here" from "inherited".

C2  artifact declared verdict
    the artifact supplied to the boundary must carry a DECLARED VERDICT for that criterion, i.e. a
    field that states whether the criterion's statistical condition is met. An artifact that carries
    only statistics (`stats`, `edge_bps`, `p_values`, …) satisfies C2 only if the policy declares
    how that criterion's verdict is derived from them — otherwise the artifact yields NOT_RUN.

C3  verifier requirement
    where a registered criterion verifier exists, a PASSING verification record is a precondition
    for eligibility; where no verifier exists, the policy must either (a) declare that criterion
    not wireable, or (b) grant an explicit, enumerated allowance naming the criterion and its
    justification. Silence is not an allowance (STOP-10).

C4  fail-closed behavior
    if the artifact is missing, unreadable, hash-mismatched, not schema-legal, lacks a declared
    verdict, or lacks a required verification record, the criterion is NOT_RUN — never PASS, never
    FAIL-by-assumption, and never silently omitted from the criterion set.
```

```text
derived eligibility predicate (candidate)
  WIREABLE(criterion) := C1 ∧ C2 ∧ C3 ∧ (policy explicitly covers this criterion)

and the boundary mapping that follows from VS-02H §3
  declared PASS + verification PASS (where required) + artifact valid  -> criterion PASS
  declared FAIL, or an integrity/verification failure on a supplied artifact -> criterion FAIL
  otherwise (including "not wireable")                                  -> criterion NOT_RUN
```

---

## 3. Four Criterion Assessment

| criterion | current semantic owner | current artifact | declared verdict availability | verifier availability | current wiring | risk | decision options |
|---|---|---|---|---|---|---|---|
| **`oos`** | **claim plane** (the ClaimVerdict fixes the criterion; the measurement artifact carries aggregate statistics only) | `directional_claim/<dir>/measurement.json` — verified: **no `criterion_status`** | **NO** (statistics only: edge / CI / sample_n / std) | **none** | **wired** in the directional path (hash-only) | supplying it under the frozen rule without a declared verdict would either illegitimately produce PASS or force NOT_RUN — the current wiring cannot survive either way without a policy clause | (1) treat the claim plane's verdict as `oos`'s declared meaning and wire the measurement as evidence of it; (2) declare `oos` not wireable until a verdict-bearing artifact exists; (3) require an `oos` verifier and a verdict field |
| **`robustness`** | **artifact plane** (VS-02D producer constructs the verdict) | `directional-pit-regime-robustness-v1` — carries `criterion_status` + per-partition verdicts | **YES** | **R3 verifier exists** (`verify_directional_robustness_artifact`), no consumer | **not wired** in the directional path; the legacy call sites wire their own run-defined `robustness.json` | the honest H03 artifact declares **FAIL**, so eligibility + wiring would render the criterion FAIL (not PASS) — desirable under D1, but it changes the current NOT_QUALIFIED reading | (1) wire on verdict + verification (fully conforming); (2) wire on verdict only; (3) keep unwired pending the policy |
| **`replication`** | **undecided** (no canonical artifact; R2 = BLOCKED) | none canonical; legacy `cycle-agreement-v1` carries `stats.all_positive` and no verdict field | **N/A** | **none** | legacy call sites only (hash-only) | supplying the legacy artifact would grant canonical status to a non-canonical artifact (D4 violation) | (1) declare not wireable until R2 produces a verified, verdict-bearing artifact; (2) an explicit allowance for the legacy artifact (would need to state how its verdict is derived); (3) resolve R2's acquisition scope first |
| **`multiplicity`** | **split**: the family artifact is descriptive; the semantic status lives in the `MultiplicityGovernance` object | `directional_claim/multiplicity.json` (family record, carries `multiplicity_status`) **plus** the governance object | **YES — but not through the artifact** (the consumer reads the object's status) | **R3 verifier exists** (`verify_multiplicity_artifact`), no consumer | **wired through the object** (hash-only for the artifact) | the object channel already satisfies D1 in spirit, but D3 (verification on the consumption path) is not satisfied, and the existing behaviour does not read the artifact | (1) require the verifier record alongside the object before PASS; (2) keep the object channel and treat verification as an additional audit (violates D3); (3) declare multiplicity exempt until VERIFIED is reachable |

```text
matrix summary: exactly one criterion (`robustness`) is fully conforming today; `multiplicity` has a
semantic channel but no verification requirement; `oos` has neither a declared verdict nor a
verifier while being the only criterion actually wired; `replication` has nothing canonical.
```

---

## 4. Legacy Wiring Policy

| call site | current behaviour (verified) | what D4 permits | what must be decided |
|---|---|---|---|
| `application/claim_plane_adapter.py:242-257` (IC claim path) | builds `entries` for **all four** criteria from `criterion/{oos,robustness,replication,multiplicity}.json` and hashes them; passes no multiplicity governance object | the artifacts may stay readable and remain historical evidence; they may not silently become a canonical criterion PASS | whether these four criteria are wired at all, and if so under which of the section-3 options (any continuation is an explicit allowance, not a default) |
| `application/research_foundation_run.py:196-210` (legacy foundation run) | builds `entries` from `artifacts.items()` (the four run-defined artifacts); claim status is `INSUFFICIENT` | same | same |

```text
PROHIBITED: SILENT COMPATIBILITY.
  "the legacy schema keeps working because nothing changed" is precisely the silent promotion D4
  forbids. Any continuation of these call sites must be an explicit, named allowance recorded in the
  policy, stating for each legacy artifact how its criterion verdict is obtained — or the criteria
  must be declared not wireable and read NOT_RUN.

neutral fact: neither call site is in the directional (A2) path, which wires `oos` only.
```

---

## 5. D6 Decision Options

```text
each option is stated as a complete policy (not a patch), so that choosing one is unambiguous.
```

| | **Option A — Strict eligibility** | **Option B — Verdict-first with enumerated allowances** | **Option C — Claim-plane deference for `oos`, strict for the rest** |
|---|---|---|---|
| **rule** | a criterion is wireable only if it has a canonical producer, a declared verdict, AND a passing verification record from a registered verifier. No exceptions. | a criterion is wireable if it has a declared verdict; verification is required wherever a verifier exists; any criterion lacking a verdict or a verifier must be named individually in the policy with its justification (an explicit allowance list, reviewed as governance) | `oos`'s meaning is declared to be owned by the claim plane, so the claim's measurement artifact may be wired as evidence of the claim's own result; `robustness`, `replication`, `multiplicity` follow Option A's strict rule |
| **semantic impact** | maximal fidelity to D1/D2/D3 | fidelity preserved per criterion through explicit allowances; the allowance list becomes part of the semantic record | splits the doctrine: `oos` is evidenced by the claim plane, the other three by the artifact plane; requires a written statement of why the two are different |
| **contract impact** | none (no schema change needed) | none | none |
| **implementation impact** | `oos` and `replication` are not wireable → both read NOT_RUN; `robustness` and `multiplicity` need the verification record to be produced and consumed; the two legacy call sites stop wiring criteria | the implementation must carry an allowance lookup keyed by criterion; `oos` still needs a verdict or an allowance; the legacy call sites need per-criterion allowance entries to keep working | the implementation must implement two doctrines; `oos` keeps working as today (subject to the written justification), the other three become strict |
| **governance impact** | one clean rule; nothing else to record | an allowance list that must be maintained and reviewed (each addition is a governance act) | a doctrinal exception that must be recorded and justified; risk of precedent ("other criteria may also be deferred") |
| **immediate consequence on H03 today** | all four criteria NOT_RUN (including `oos`) → the existing qualification result's meaning changes | depends on the allowance list; with no allowances granted, identical to A | `oos` stays wired; `robustness` becomes FAIL once wired+verified; `replication` NOT_RUN; `multiplicity` per its clause |

```text
additional option (not one of the three, recorded because it is the strictly conservative choice):

Option D — WIRE NOTHING UNTIL EACH CRITERION QUALIFIES
  the policy declares the empty wiring list until a criterion independently satisfies C1-C4 and is
  added by a governance act. Consequence: the directional path's current `oos` wiring is removed,
  so every criterion reads NOT_RUN and the qualification outcome becomes uniformly unresolved.
  It is the least risky semantic posture and the largest behavioural change.
```

---

## 6. Recommendation

```text
NEED HUMAN DECISION
```

```text
this package does not select among Options A / B / C / D, does not resolve D6, and does not
authorize implementation or wiring.

what the Human must decide (at minimum)
  1  which option (or a stated variant) becomes the criterion wiring policy
  2  how `oos` is treated — deference to the claim plane (C), a new verdict-bearing artifact, or
     not wireable (A/B/D)
  3  whether any legacy allowance is granted, named per criterion, with an explicit statement of how
     each legacy artifact's verdict is obtained
  4  whether the policy is recorded as a new governance decision (it is, per D6) and whether it
     amends ADR-0517 or follows it
```

---

## 7. STOP Audit

| STOP | verdict | basis |
|---|---|---|
| STOP-1 contract change | **PASS** | none of the options requires a QualificationResult schema, CriterionArtifactRef or CRITERION_STATUSES change |
| STOP-2 fingerprint / identity / binding / replay change | **PASS** | no option touches them |
| STOP-3 H03 contract v2 / artefact change | **PASS** | no option touches them |
| STOP-4 new identity / binding namespace / status vocabulary | **PASS** | options use the existing three status tokens |
| STOP-5 new Human Gate | **PASS** | D6 uses the existing governance decision path |
| STOP-6 threshold change | **PASS** | no option involves 22 / 17 / n>=50 / net>0 |
| STOP-7 Claim / Certification / Candidate / Authority semantic change | **PASS for A, B, D**; **NEED REVIEW for C** — Option C declares that `oos`'s meaning is owned by the claim plane, which is a statement about the claim plane, not a change to it; if the Human reads it as a claim-plane change it must be escalated |
| STOP-8 Frozen Zone change | **PASS** | ZERO-DIFF verified |
| STOP-9 consumer-layer rule cannot express D1 without a contract change | **PASS for every option** — each reads the declared verdict / verification outcome at the consumer layer; **TRIGGERED if** the chosen option requires persisting the verdict or the verification reference inside QualificationResult (would add a field and change the fingerprint payload — a new decision) |
| STOP-10 criterion to be wired has no verifier and its disposition is undecided | **NEED DECISION** | this is D6 itself: `oos` has no verifier; `replication` has none while R2 is BLOCKED |
| STOP-11 legacy handling requires granting a silent canonical status | **PASS provided** the legacy policy is an explicit, named allowance (section 4) — a default continuation would trigger it |

```text
summary: 9 PASS · 0 TRIGGERED · 1 NEED DECISION (STOP-10) · 1 conditional NEED REVIEW under
Option C (STOP-7).
```

---

## Result

```text
Source diff:    ZERO (this document is the only file created)
Frozen Zone:    ZERO-DIFF
Implementation: NONE
Wiring:         NONE
Commit:         NOT DONE
Push:           NOT DONE
Next Authorized Action: HUMAN DECISION on the D6 criterion wiring policy
                        (Option A / B / C / D or a stated variant), recorded as a governance act
```

```text
STOP.
```

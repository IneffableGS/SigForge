# VS-02H-A — ADR Acceptance Review (ADR-0517)

> **Type:** read-only architecture acceptance review. **No file was modified** except this one;
> no source / tests / contracts / governance / ADR / CHANGE-LEDGER / config / data / Frozen Zone
> change; no implementation; no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Under review:** `docs/adr/0517-qualification-consumption-semantic-boundary.md` (Status: Proposed).
> **Inputs:** the ADR; `docs/governance/2026-10-01-vs02h-qualification-semantic-boundary-decision.md`;
> `docs/governance/CHANGE-LEDGER.md`; VS-02D / VS-02E / VS-02F / VS-02G / VS-02H.

---

## 1. Authority Boundary Review

| Authority | does ADR-0517 overstep? | evidence |
|---|---|---|
| **Qualification authority** | **NO** | the ADR states the rule by which the qualification boundary reads a criterion artifact's declared verdict; it creates no new producer, no new verifier authority and no parallel qualification path. Its Decision section explicitly leaves the wiring policy to a governance act (D6) rather than granting it to code. |
| **Certification authority** | **NO** | the ADR names Certification nowhere as a consumer; the certification entry (`evaluate_evidence_package`), its thresholds, its criteria and its verdicts are untouched, and the ADR's explicit statements list "no contract change / no threshold change". |
| **Candidate authority** | **NO** (with a recorded cross-plane consequence) | `form_candidate`'s rule is unchanged (still requires `qualification_status == QUALIFIED`); the ADR changes what QUALIFIED *means* (D1/D2), which is a qualification-plane semantics change that propagates as a precondition, not a candidate rule change. The ADR records this by listing PHASE D (Candidate Formation) in Phase Applicability. |
| **Production authority** | **NO** | execution, D7, C06/C07/C08, OMS, ExecutionTruth, EconomicSample and `REAL_TRADING_ELIGIBLE` are explicitly listed as non-changes; the ADR authorizes no implementation and no production act. |

```text
verdict: the ADR stays inside the qualification plane and defers the one item that is not an
architecture matter (the wiring policy) to the governance owner (D6).
```

---

## 2. Contract Stability Review (D5 = consumer-layer-first)

```text
question: can the consumer-layer rule express D1 WITHOUT any contract change?
```

| contract surface | change required? | evidence |
|---|---|---|
| `QualificationResult` schema | **NO** | the producer already receives `criterion_artifacts: dict[name -> (path, sha256)]` (`qualification_result_producer.py:48`), i.e. it holds a **path** and may open the file. Reading the declared verdict needs no new field. `canonical_payload()` (`contracts/qualification_result.py:115`) is unchanged. |
| `CriterionArtifactRef` | **NO** | it continues to record `ref` + `sha256` (`contracts/qualification_result.py:47`); the new rule changes how the boundary *interprets* the referenced artifact, not what the reference records. Keeping the type unchanged also keeps every fingerprint payload unchanged. |
| `CRITERION_STATUSES` | **NO** | the frozen mapping is expressible in the existing three tokens: PASS = CRITERION_SATISFIED · FAIL = artifact valid but not satisfied, or an integrity/verification failure on a supplied artifact · NOT_RUN = no verdict possible. No fourth token is needed. |
| verification record | **NOT required inside the result** | D5 keeps the rule at the consumer layer: the verification outcome is an *input* to the boundary's decision. Persisting a verification reference inside `QualificationResult` is **not** required by this decision. |
| artifact-content contract | **NOT a contract change** | the check "is the artifact schema-legal for its declared kind" is an artifact-plane property; the boundary reads it without any schema mutation. |

```text
verdict: D5 is expressible at the consumer layer with NO QualificationResult schema change, NO
CriterionArtifactRef change and NO CRITERION_STATUSES change.

=> STOP-9 is NOT TRIGGERED.

boundary condition (recorded so it cannot be lost): STOP-9 WOULD trigger if a future requirement
demanded that the verification outcome or the declared verdict be PERSISTED inside
QualificationResult (that would add a field and change the fingerprint payload). The freeze does not
require that, and any such requirement would be a new decision.
```

---

## 3. Criterion Wiring Matrix

| criterion | producer | artifact | declared verdict | verifier | current wiring | open decision |
|---|---|---|---|---|---|---|
| **`oos`** | the claim path (`h03_event_claim` / `directional_claim` measurement builder) | `directional_claim/<dir>/measurement.json` — **aggregate statistics only** (verified: no `criterion_status` field) | **NONE today** (its meaning is fixed in the claim plane by the ClaimVerdict) | none | **wired** (the directional path supplies it; hash-only) | does `oos` require a declared verdict and/or a verifier under the new rule, or is its claim-plane meaning accepted as sufficient? → **D6 wiring policy (NEED DECISION)** |
| **`robustness`** | VS-02D `build_directional_robustness_artifact` | `directional-pit-regime-robustness-v1` — carries `criterion_status` + per-partition verdicts (verified) | **YES** | R3 `verify_directional_robustness_artifact` (exists, **has no consumer**) | **NOT wired** in the directional path; the legacy call sites wire their own run-defined `robustness.json` | when may it be wired, and how are the legacy call sites brought into line? → **D6 (NEED DECISION)** |
| **`replication`** | none canonical (R2 = BLOCKED) | none canonical; the legacy `cycle-agreement-v1` carries `stats.all_positive` and no verdict field | **N/A** (no canonical artifact) | none | legacy call sites only (hash-only) | the acquisition scope (R2-1, Human data-scope decision) and the wiring policy → **D6 + R2 data scope (NEED DECISION)** |
| **`multiplicity`** | `directional_family_multiplicity` | `directional_claim/multiplicity.json` — a family record carrying `multiplicity_status` **plus** a separate `MultiplicityGovernance` object | **YES, but not through the artifact** — the consumed channel is the `MultiplicityGovernance` status (the artifact label is not read by the consumer) | R3 `verify_multiplicity_artifact` (exists, **has no consumer**) | **wired through the governance object** (the one criterion with a semantic channel today) | D3's requirement (verification on the consumption path) must be reconciled with the existing object channel, and the VERIFIED path needs a per-criterion disposition → **D6 (NEED DECISION)** |

```text
matrix reading: three criteria have no declared-verdict channel in the directional path today
(oos none, robustness present-but-unwired, replication absent), and one (multiplicity) reaches the
boundary through an object rather than through artifact content. The matrix is consistent with
VS-02G §4 and adds no new finding.
```

---

## 4. Legacy Compatibility Review

```text
legacy run-defined artifacts (oos-window-edge-v1 · regime-sliced-edge-v1 · cycle-agreement-v1 ·
holm-single-test-vacuous-v1) expose criterion/kind/method/method_note/protocol/research_run_id/
dataset_ref/dataset_identity_fingerprint/hypothesis_id/stats/produced_at_utc — no verdict field.
```

| ADR-0517 legacy principle | compatibility with the current tree | evidence |
|---|---|---|
| may remain **readable** | **CONFIRMED** | the files are untouched; nothing in the ADR deletes, moves or rewrites them (explicit statement: "no historical artefact, fingerprint or result identity is rewritten") |
| may remain **historical evidence** | **CONFIRMED** | the ADR keeps them as evidence; VS-02E/VS-02G recorded them as non-canonical, and the ADR does not promote them |
| **no canonical PASS** | **CONFIRMED as a principle, NOT YET CONFORMING in behaviour** | the principle follows from the frozen rule: an artifact with no declared verdict yields at most NOT_RUN. But two existing call sites (`claim_plane_adapter.py:242-257`, `research_foundation_run.py:196-210`) still wire all four criteria by hash, which would read as PASS under the old rule. Bringing them into line is the D6 wiring-policy item, not an ADR defect. |

```text
verdict: the ADR's legacy principles are correct and compatible; the tree's legacy call sites are
non-conforming and require the D6 policy → recorded as NEED DECISION (not as a revision request).
```

---

## 5. STOP Condition Audit (VS-02H §7)

| STOP | condition | verdict | basis |
|---|---|---|---|
| STOP-1 | change to QualificationResult schema / CriterionArtifactRef / CRITERION_STATUSES | **PASS** | §2: the rule is expressible without any of them |
| STOP-2 | change to fingerprint / identity / binding / replay semantics | **PASS** | the ADR explicitly declares them non-changed; no new reference type is introduced |
| STOP-3 | change to H03 statistical contract v2 or any H03 artefact | **PASS** | neither is touched or referenced as a change target |
| STOP-4 | new identity / binding namespace / status vocabulary | **PASS** | the frozen vocabulary is semantic terminology; the three contract tokens remain the only vocabulary |
| STOP-5 | new Human Gate | **PASS** | none created; D6 uses the existing governance decision path |
| STOP-6 | threshold change (22 / 17 / n>=50 / net>0) | **PASS** | explicitly listed as unchanged |
| STOP-7 | Claim / Certification / Candidate / Authority semantic change | **PASS** | §1: no overstep; the Candidate precondition's *meaning* sharpens, its rule is unchanged |
| STOP-8 | Frozen Zone change | **PASS** | ZERO-DIFF verified this phase |
| STOP-9 | the consumer-layer rule cannot express D1 without a contract change | **PASS** | §2, with the recorded boundary condition (only if persistence inside the result were later required) |
| STOP-10 | a criterion that must be wired has no verifier and its disposition is undecided | **NEED DECISION** | `oos` has no verifier today; `replication` has none while R2 is BLOCKED. This is the D6 wiring-policy item, explicitly delegated by the ADR |
| STOP-11 | legacy handling cannot be expressed without granting a silent canonical status | **PASS** | expressible via D4 + the explicit-governance-allowance rule; the two legacy call sites' conformance is a D6 item |

```text
summary: 10 PASS · 0 TRIGGERED · 1 NEED DECISION (STOP-10, delegated to the D6 wiring policy).
```

---

## 6. ADR Acceptance Recommendation

```text
ACCEPT
```

```text
basis
  * no authority overstep (section 1)
  * D5 is expressible at the consumer layer without any contract change, so STOP-9 is not triggered
    (section 2)
  * the wiring matrix exposes open items, but each is explicitly delegated by the ADR to the D6
    governance-owned wiring policy rather than being hidden inside the architecture (section 3)
  * the legacy principles are correct, and the non-conformance of the existing call sites is a
    wiring-policy consequence, not a defect of this ADR (section 4)
  * 10/11 STOP conditions PASS; the single NEED DECISION (STOP-10) is the D6 item the ADR already
    names as governance-owned (section 5)

this recommendation does NOT authorize implementation, does NOT resolve D6, and does NOT change any
file. It is an acceptance recommendation for the ADR's architecture review, which remains a
Human/architecture-owner act.
```

```text
carried into the implementation phase (not ADR revision requirements)
  1  D6 wiring policy must dispose of criteria without a verifier (oos today; replication while R2
     is BLOCKED)
  2  D6 wiring policy must bring the two legacy call sites into conformance
  3  an implementation authorization remains a separate, explicit Human act
```

---

## Result

```text
Source diff:   ZERO (this document is the only file created; no source/test/contract/governance/
               ADR/CHANGE-LEDGER/config/data change)
Frozen Zone:   ZERO-DIFF
Implementation: NONE
Wiring:        NONE
Commit:        NOT DONE
Push:          NOT DONE
Next Authorized Action: ADR-0517 architecture acceptance by the Human/architecture owner
                        (Status: Proposed → Accepted), followed by the D6 wiring-policy decision
```

```text
STOP.
```

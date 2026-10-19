# VS-02H-G — Governance Materialization Plan

> **Type:** mapping plan only. **No governance change is performed by this document.**
> No source, test, contract, governance, ADR, CHANGE-LEDGER, config, H03 or Frozen Zone change;
> no implementation; no wiring; no commit; no push.
> **Baseline:** `master` @ `416dfe5`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Input:** `12-vs02h/VS-02H-qualification-semantic-boundary-decision.md` (Human-approved).

---

## 0. Inputs and verification basis

```text
decision under materialization : VS-02H Qualification Semantic Boundary Decision
                                 (D1 criterion PASS = semantic satisfaction · D2 producer constructs /
                                  boundary verifies · D3 verifier on the consumption path ·
                                  D4 legacy = compatibility evidence · D5 consumer-layer rule first ·
                                  D6 wiring policy = governance semantic)
conventions read (read-only)
  docs/adr/README.md                              ADR trigger · naming · status machine · six required
                                                  sections · authority order
  docs/adr/0516-p5-i4-r7-phase13-decoupling.md    precedent: an ADR that RECORDS an approved
                                                  governance decision and changes no code
  docs/governance/CHANGE-LEDGER.md                entry format (10 columns) + current max id
  docs/governance/2026-09-sigforge-development-constitution.md
  docs/governance/2026-09-sigforge-development-roadmap.md
  docs/governance/2026-09-research-qualification-and-planes.md
  docs/governance/FORBIDDEN-SHORTCUTS.md
  docs/governance/KNOWN-AMBIGUITIES.md
identifier headroom
  ADR series 0501+ → last is 0516               ⇒ next available = 0517
  CHANGE-LEDGER  CHG-YYYY-MM-NNN → last is CHG-2026-09-071  ⇒ next available = CHG-2026-10-001
```

---

## A. What must enter an ADR

```text
ADR REQUIRED = YES.

trigger (docs/adr/README.md): the decision changes the meaning carried by the contract spine —
what a criterion PASS asserts at the qualification boundary — and assigns a new governance
responsibility (D6: wiring policy). That is a spine/authority-level change.
```

```text
proposed ADR      docs/adr/0517-qualification-consumption-semantic-boundary.md
status on creation  Proposed  →  Accepted only after architecture review (ADR status machine)
```

| ADR required section (README) | content to carry from VS-02H |
|---|---|
| 1. Context | the measured divergence: `build_qualification_result` maps `(path, sha256)` → PASS, so an artifact declaring FAIL is consumed as PASS (VS-02E probe); three of four criteria have no semantic channel while `multiplicity` has one (`MultiplicityGovernance`); R3 verification exists but has no consumer (VS-02G §6 Q7) |
| 2. Decision | D1–D6 verbatim, plus the frozen vocabulary: `ARTIFACT_VALID` (necessary, never sufficient), `CRITERION_SATISFIED` (what PASS means), `QUALIFICATION_ELIGIBLE` (what QUALIFIED means), and the derived status semantics for PASS / FAIL / NOT_RUN |
| 3. Consequences (incl. negative) | positive: criterion PASS regains its statistical meaning; the boundary fails closed; verification enters the consumption path. negative: some existing wiring behaviour becomes non-conforming; legacy artifacts yield at most NOT_RUN; criteria without a verifier need a D6 disposition; the two legacy call sites must be brought into line |
| 4. Alternatives Rejected | content-blind consumption as the permanent rule (O1), and the verified-wiring-only rule that cannot express FAIL (O3), each with the reason it was not chosen as the boundary meaning |
| 5. Phase Applicability | PHASE C (Research Qualification) and, through the QUALIFIED precondition, PHASE D (Candidate Formation); PHASE G untouched |
| 6. Review Trigger | a criterion must be wired without a verifier; a legacy allowance is requested; the consumer-layer rule cannot be expressed without a contract change; or any STOP condition in VS-02H §7 fires |

```text
the ADR must also state the two boundaries that keep it legal:
  * contract tokens PASS / FAIL / NOT_RUN and every schema, fingerprint, identity and replay
    semantic are UNCHANGED (no contract mutation)
  * the new terms are DISCUSSION VOCABULARY — not new fields, statuses, artifacts or namespaces
```

---

## B. What must enter the CHANGE-LEDGER

```text
exactly ONE row, appended (the ledger is append-only). Values below are proposed; the Human
supplies the final wording and the approver field.
```

| Column (ledger format) | value to record |
|---|---|
| Date | 2026-10-01 |
| Change ID | `CHG-2026-10-001` (next available) |
| Decision | Adopt the Qualification semantic boundary: criterion PASS = semantic satisfaction (D1); producer constructs meaning and the qualification boundary verifies it (D2); criterion verification belongs to the consumption path (D3); legacy run-defined artifacts remain compatibility evidence only (D4); the rule lives at the consumer layer with no immediate contract change (D5); the criterion wiring policy is a governance semantic (D6) |
| Reason | the measured divergence between artifact meaning and qualification PASS meaning (VS-02E), the architectural asymmetry between the four criteria, and R3 verification having no consumer (VS-02G) |
| Evidence | `12-vs02h/VS-02H-qualification-semantic-boundary-decision.md`; `12-vs02e/…`; `12-vs02f/…`; `12-vs02g/…`; `12-vs02d/VS-02D-robustness-replication-multiplicity.md`; the ADR created per section A |
| Affected boundary | governance + docs only (no production code, no contract, no config, no data, no Frozen Zone) |
| Human approver | Human Decision (D1–D6); no personal identity is inferred |
| Commit | `not committed` until the docs/ADR-only materialization commit is made |
| Tests | docs-only change: no code test applies; `git diff --check` plus doc-consistency review |
| Rollback | delete the ADR (or return it to `Proposed`) and append a superseding ledger row; no code, contract, identity, artifact or Frozen Zone content is affected |

```text
what must NOT enter the row: any claim of implementation, authorization or test evidence that does
not exist. The row records a semantic decision, not a delivery.
```

---

## C. Is a governance artifact needed (beyond the ADR)?

```text
YES.

evidence
  * FORBIDDEN-SHORTCUTS #14: governance evidence must be governance artifacts — a semantic change
    of this kind may not rest on a reconstruction document alone
  * the established precedent for Human decisions: a decision document under `docs/governance/`
    plus its append-only ledger row (2026-09-30 A1 decision + CHG-2026-09-070; 2026-10-01 VS-02D
    criteria decision + CHG-2026-09-071)
```

```text
proposed artifact: docs/governance/2026-10-01-vs02h-qualification-semantic-boundary-decision.md
required content (minimum)
  * Decision ID (Human-assigned) · Status · Date (UTC) · Approved by (Human; no identity inferred)
  * the D1-D6 decision text verbatim
  * the frozen vocabulary and the derived PASS / FAIL / NOT_RUN semantics
  * the explicit non-changes (contracts, schema, fingerprint, identity, replay, thresholds,
    Claim / Certification / Candidate / Authority, H03 contract v2, Frozen Zone)
  * scope and rollback, plus the precedence statement (below Accepted ADR, above working documents)
ownership
  the artifact and its ledger row are HUMAN-OWNED acts. Codex prepared the content above for
  review only and created no file under docs/governance/ and no ledger row.
```

---

## D. Conflict check against the existing governance corpus

| Source | clause checked | verdict |
|---|---|---|
| `docs/adr/README.md` | authority order (Accepted ADR > Constitution > …) | **no conflict** — the new ADR joins the existing series and supersedes nothing |
| ADR-0514 (alpha validity claim gate) | claim-plane semantics (per-regime / "all" baseline / cross-regime deferred) | **no conflict** — VS-02H concerns the qualification boundary; it neither restates nor redefines claim semantics |
| ADR-0516 | an ADR may record an already-approved decision and change no code | **compatible** — used as the model in section A |
| Development Constitution | production requires qualification then certification of human-authorized strategies | **no conflict** — VS-02H strengthens the qualification boundary and grants no production authority |
| Roadmap PHASE C | outputs include claim verdicts / multiplicity accounting; forbidden: bypassing multiplicity | **compatible** — no threshold, no sample semantics, no bypass; "qualified evidence" means more, not less |
| Roadmap PHASE D | precondition = PHASE C exit; inputs = Phase C qualified evidence | **compatible** — "qualified" is sharpened, not relaxed |
| Research Qualification and Planes §3.2/§3.3 | Qualification must reference the ClaimVerdict and combine validation / leakage / multiplicity / provenance; prohibited: a second claim sample-cycle semantics, restating 200/3/35d/1d thresholds, bypassing Candidate/Certification, treating a Tier 1 boundary as identity | **compatible** — the claim reference is kept, no threshold or sample semantics are introduced, no identity is created |
| FORBIDDEN-SHORTCUTS #5 / #6 / #8 / #14 | mainnet fills ≠ qualification · threshold edits need a Human Gate · candidate state edits · governance proof must be governance artifacts | **compatible** — no threshold touched, no state mutated; #14 is why section C is required |
| KNOWN-AMBIGUITIES AMB-001…AMB-005 | none addresses the criterion-consumption boundary; AMB-004/AMB-005 record reference/identity drift | **no conflict** — VS-02H resolves none of them and touches none of them |

```text
open items the materialization should record (consequences, not conflicts)
  1  criteria without a verifier (oos today; replication while R2 is blocked) need a disposition in
     the D6 wiring policy
  2  the two legacy call sites that wire all four criteria by hash must be brought into line by that
     policy, not by an implicit code change
  3  a new KNOWN-AMBIGUITIES entry for "legacy criterion artifacts carry no declared verdict" could
     be appropriate — a separate governance write, not part of this plan
```

---

## E. No implementation authorization

```text
this plan produces NO implementation authorization and NO wiring authorization.

  * the ADR records a semantic boundary; it authorizes no code (precedent ADR-0516, which states
    explicitly that it changes no production code, config, tests, thresholds or runtime state)
  * the CHANGE-LEDGER row records a decision, not a delivery
  * the governance artifact states the decision, not an authorization

still unchanged after materialization
  contract / schema / fingerprint / identity / replay / thresholds / Claim / Certification /
  Candidate / Authority / H03 contract v2 / Frozen Zone ...... UNCHANGED
  wiring .................................................... NONE
  implementation ............................................ NOT AUTHORIZED

an implementation slice needs its own separate Human authorization and remains subject to the STOP
conditions in VS-02H §7 (notably STOP-9: if the consumer-layer rule cannot express D1 without a
contract change, that is a NEW decision).
```

---

## Sequencing (proposed, for Human review)

```text
1  Human reviews this materialization plan
2  create `docs/governance/2026-10-01-vs02h-qualification-semantic-boundary-decision.md` (Human)
3  create `docs/adr/0517-qualification-consumption-semantic-boundary.md` with Status: Proposed
4  append the `CHG-2026-10-001` row (Human)
5  architecture review promotes the ADR to Accepted
6  only afterwards may a separate implementation-authorization decision be requested

steps 2-4 are "materialization"; steps 5-6 are separate acts.
```

---

## Files created by this task

```text
docs/system-reconstruction/12-vs02h/VS-02H-G-governance-materialization-plan.md   (this document)

NOT created (deliberately): the governance artifact, the ADR, the CHANGE-LEDGER row.
```

---

## Boundary

```text
source / tests / contracts / governance / ADR / CHANGE-LEDGER / config ......... ZERO-DIFF
H03 contract v2 / H03 run artifacts / Frozen Zone ............................. ZERO-DIFF
implementation / wiring ....................................................... NONE
orders ........................................................................ ZERO
commit / push ................................................................. NOT DONE
```

```text
VS-02H-G = COMPLETE
Next Authorized Action: HUMAN REVIEW
```

```text
STOP.
```

# ADR-0517: Qualification Consumption Semantic Boundary

* **Status: Accepted**
* Accepted (UTC): 2026-10-01 · Acceptance reference:
  `docs/system-reconstruction/12-vs02h/VS-02H-A-adr-acceptance-review.md` (recommendation: ACCEPT)
* Related governance decision: `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01`
* Related D6 policy: `DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01`
* Date (UTC): 2026-10-01 · Baseline: `master @ 416dfe5`
* Type: **Governance Decision Record** (documentation only). Derived from the read-only audits
  `docs/system-reconstruction/12-vs02e/VS-02E-qualification-consumption-boundary-audit.md`,
  `12-vs02f/VS-02F-qualification-consumption-options.md`,
  `12-vs02g/VS-02G-qualification-consumption-architecture-reality-audit.md` and the
  Human-approved decision `docs/system-reconstruction/12-vs02h/VS-02H-qualification-semantic-boundary-decision.md`
  (materialized as `DEC-VS02H-QUAL-SEMANTIC-BOUNDARY-2026-10-01`, `CHG-2026-10-001`).
* This ADR authorizes no code: **no production code change · no contract change · no identity
  change · no replay change · no threshold change · no implementation authorization.**

---

## 1. Context

```text
The qualification boundary consumed criterion artifacts by integrity only:
  qualification_result_producer.build_qualification_result maps (artifact_path, sha256) -> PASS,
  and never reads the artifact's content. The only semantic input it accepted was a
  MultiplicityGovernance object for one criterion.

Measured consequence (VS-02E probe): an artifact whose content declares `criterion_status = FAIL`,
supplied with a correct hash, was consumed as PASS — and with claim CLAIMED plus a non-empty unit
lock, `qualification_status = QUALIFIED` became reachable.

Architectural context (VS-02G): meaning is CONSTRUCTED only in the artifact plane; the
qualification plane does not read it; the certification plane does not re-derive it. Three of the
four criteria (`oos`, `robustness`, `replication`) have no semantic channel at the boundary, while
`multiplicity` has one through `MultiplicityGovernance` — an asymmetry of history, not of design.
R3 independent verification exists for robustness and multiplicity but has no consumer: it is
producer output only.

Consequently the adopted criterion semantics (what a criterion asserts) and the boundary's PASS
meaning (a file exists and is intact) diverged.
```

## 2. Decision

```text
D1  criterion PASS = SEMANTIC SATISFACTION. "Artifact exists and is intact" is a precondition,
    never the meaning of PASS.
D2  the producer CONSTRUCTS meaning; the qualification boundary VERIFIES it.
D3  the criterion verifier belongs to the CONSUMPTION PATH (a consumption requirement, not merely
    a production-time audit artefact).
D4  legacy run-defined artifacts remain COMPATIBILITY EVIDENCE and are NOT canonical qualification
    evidence; they may not silently become a canonical criterion PASS.
D5  the rule lives at the CONSUMER LAYER FIRST; there is NO immediate contract change.
D6  the criterion wiring policy IS A GOVERNANCE SEMANTIC.

frozen vocabulary (semantic terms, not new fields/statuses/artifacts/namespaces)
  ARTIFACT_VALID ......... exists · readable · hash matches · schema-legal · (where a verifier
                           exists) independently verified — NECESSARY, NEVER SUFFICIENT
  CRITERION_SATISFIED .... the artifact's declared verdict states the criterion's statistical
                           condition is met and survived independent recomputation
  QUALIFICATION_ELIGIBLE . claim CLAIMED AND all four criteria CRITERION_SATISFIED AND unit locked

status mapping (contract tokens unchanged)
  PASS     = CRITERION_SATISFIED
  FAIL     = artifact valid but the criterion is not satisfied, or an integrity/verification
             failure on a supplied artifact
  NOT_RUN  = no verdict possible (missing / unreadable / no declared verdict / missing required
             verification) — fail-closed
```

## 3. Consequences

```text
positive
  * a criterion PASS again asserts the criterion's statistical meaning, not file existence
  * the qualification boundary becomes fail-closed with respect to an absent declared verdict or an
    absent required verification
  * criterion verification becomes architecturally visible: producer -> verifier -> boundary

negative / costs
  * some existing wiring behaviour becomes non-conforming: the two call sites that wire criteria by
    hash (`claim_plane_adapter`, `research_foundation_run`) must be brought into line by the D6
    wiring policy
  * legacy run-defined artifacts (no declared verdict field) can yield at most NOT_RUN
  * criteria without a verifier (`oos` today; `replication` while R2 is blocked) need an explicit
    disposition in the wiring policy — otherwise STOP-10 in VS-02H §7 applies
  * the boundary must now read artifact content, which is implementation work that does not exist
    yet (and is not authorized by this ADR)
```

## 4. Alternatives Rejected

```text
O1  keep content-blind consumption as the permanent rule
      rejected: it cannot express the adopted criterion semantics; an artifact declaring FAIL is
      consumed as PASS; the qualification result cannot answer whether a criterion was satisfied

O3  keep the producer unchanged and accept only verified artifacts whose declared status is PASS
      at the wiring layer, as the boundary meaning
      rejected as the boundary meaning: it cannot express FAIL either — a tested-and-failed
      criterion would read NOT_RUN ("not tested") — and it moves the PASS condition into a policy
      that this ADR now classifies as governance-owned (D6), which requires the same clarity
```

## 5. Phase Applicability

```text
PHASE C (Research Qualification) — direct: the criterion-pass meaning is defined here
PHASE D (Candidate Formation)   — indirect: through the QUALIFICATION_ELIGIBLE precondition
PHASE G (Production Qualification) — not applicable; untouched
```

## 6. Review Trigger

```text
re-open this ADR if any of the following occurs
  * a criterion must be wired while no verifier exists for it
  * a legacy allowance is requested (compatibility for run-defined artifacts)
  * the consumer-layer rule cannot express D1 without a contract change (a NEW decision per STOP-9)
  * any STOP condition in VS-02H §7 fires
  * the status vocabulary or CriterionArtifactRef is proposed to change
```

---

## Explicit statements required by the materialization order

```text
no production code change ....... none in this ADR
no contract change .............. QualificationResult schema, CriterionArtifactRef and
                                  CRITERION_STATUSES are unchanged
no identity change .............. DatasetIdentity, ResearchRun, EvidenceIdentityV1 unchanged
no replay change ................ ReplayManifest authority and replay semantics unchanged
no threshold change ............. 22 bps · 17 bps · n >= 50 · net > 0 unchanged
no implementation authorization .. NONE; an implementation slice needs its own Human authorization
```

```text
Status: Accepted (2026-10-01), on the VS-02H-A acceptance review.
Implementation authorization: NONE.
```

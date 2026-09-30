# A2 — Directional Return Claim: Approval Record + Decision Matrix

> **Status:** `A2 = APPROVED` **at the governance/boundary level only.**
> **Implementation ready:** `NO`.
> **Date (UTC):** 2026-09-30. **Baseline:** `master` @
> `1c2b07bc8df15120452469f19beca3a50f01e157` (`1c2b07b`). Frozen Zone ZERO-DIFF.
> **Governance decision (materialized):** `HG-A1-DIRECTIONAL-CLAIM-2026-09-30`,
> `docs/governance/2026-09-30-directional-return-claim-a1-decision.md`,
> Change Ledger `CHG-2026-09-070` row → see §7.
> **Companion (non-normative):** `A2-DIRECTIONAL-CLAIM-CONTRACT.md` is the
> PROPOSED contract body; it is **not** adopted and remains a proposal.
>
> **Reading rule:** in this document `APPROVED` refers only to the five items in
> §2. Every `HUMAN` row in §4 is **not** approved. A "Current proposal" is a
> suggestion, never an approval.

---

## 1. Status

```text
A1 (scope decision, A1 = B)             = APPROVED / MATERIALIZED
Directional Claim type existence         = APPROVED
High-level integration boundary          = APPROVED
Identity-reuse principle                 = APPROVED
Plane separation                         = APPROVED

Statistical / criterion semantics        = UNRESOLVED (H1–H6 + §3)
Implementation readiness                 = NO
```

A2 is approved **only** for the governance-level existence and boundary of the
Directional Return Claim. It is **not** an approval of any statistical contract,
producer, adapter or field, and it authorises no code change.

---

## 2. Approved scope (exhaustive)

| # | Approved | Meaning |
|---|---|---|
| 1 | `A1 = B` | SigForge supports a Directional Return Claim as a Claim type **independent of** the existing IC Claim. |
| 2 | Type existence | The type exists at the governance level. Its statistics, criteria and thresholds are **not** defined by this approval. |
| 3 | Integration boundary | The type enters the **existing** Claim Plane → Claim Verdict → **existing** Qualification Producer. No second Claim Plane, no second Qualification producer, no parallel lifecycle. |
| 4 | Identity reuse | Existing canonical identities are reused (`ResearchRun` id, `EvidenceIdentityV1`, validation trace ids, verdict content fingerprint). **No new identity namespace; no `DirectionalClaimId`.** |
| 5 | Plane separation | `RESEARCH_OOS_EDGE` stays Research Evidence; Research ≠ Claim ≠ Qualification ≠ Certification ≠ ExecutionTruth ≠ EconomicSample. |

Required invariants carried by this approval:

```text
RESEARCH_OOS_EDGE  ≠ IC Claim
                   ≠ DIRECTIONAL_TRADE_EDGE
                   ≠ ExecutionTruth
                   ≠ EconomicSample
Directional Claim  ≠ IC Claim  (independent type, shared plane machinery)
17 bps             = research CONSERVATIVE_MODEL only, never realized cost
22 bps / n>=50     = Certification-plane only, never a Directional Claim criterion
```

---

## 3. NOT approved — unresolved Human decisions

```text
H1  Proposition / criterion              — UNRESOLVED
H2  Sample unit / meaning of n           — UNRESOLVED
H3  OOS boundary                         — UNRESOLVED
H4  Dependence / overlap treatment       — UNRESOLVED
H5  LONG / SHORT semantics               — UNRESOLVED
H6  Qualification semantic discriminator — UNRESOLVED

Additional unresolved items (A2 §19 H-A2-9/10/11/12/13/14/16):
    minimum n for a directional claim
    confidence level / interval method as claim semantics
    robustness criterion definition
    replication criterion definition
    multiplicity family + correction method
    falsification condition
    NOT_APPLICABLE verifier-drift handling
```

None of these may be defaulted, inferred, or implemented without a new Human
decision.

---

## 4. Decision Matrix

| Decision | Current proposal (suggestion only) | Status |
|---|---|---|
| Claim type | `DIRECTIONAL_RETURN` | **A1=B / APPROVED** |
| Proposition | direction-D OOS forward return satisfies the declared criterion | `HUMAN` |
| Criterion | `edge_bps > 0 AND ci_low_bps > 0` | `HUMAN` |
| Sample unit | raw observations | `HUMAN` |
| OOS boundary | explicit declared evaluation boundary | `HUMAN` |
| Dependence | unresolved until the statistical decision | `HUMAN` |
| Direction | one direction per claim | `HUMAN` |
| Cost | research modeled cost only | `FIXED` |
| 17 bps | model only, not realized cost | `FIXED` |
| 22 bps | Certification only | `FIXED` |
| min n | unresolved | `HUMAN` |
| CI level / method | current 95% normal approximation exists; role unresolved | `HUMAN` |
| Robustness | unresolved | `HUMAN` |
| Replication | unresolved | `HUMAN` |
| Multiplicity | unresolved | `HUMAN` |
| Falsification | unresolved | `HUMAN` |
| Qualification discriminator | `claim_type` / `claim_plane` (non-identity-bearing) | `HUMAN` |

`FIXED` = an existing adopted semantic that this round must not modify
(17 bps = research conservative model; 22 bps / n ≥ 50 / net > 0 = Certification;
research cost ≠ realized cost). `HUMAN` = no answer exists today; Codex must not
choose.

---

## 5. Consolidated Human Decisions (H1–H6)

### H1 — Proposition / Criterion
What the claim asserts. Candidates: `edge_bps > 0`; `edge_bps > 0 AND
ci_low_bps > 0`; another already-adopted semantic.
**Proposal (not approved):** `edge_bps > 0 AND ci_low_bps > 0`, because
`mean(return) > cost` is equivalent to `edge_bps > 0` and the interval lower
bound adds statistical support.
**Forbidden regardless of choice:** introducing 22 bps, 17 bps, 10 bps, 15 bps or
any other new threshold into the Directional Claim.
**Status:** `HUMAN DECISION REQUIRED`.

### H2 — Sample Unit
`sample_n` is today the **raw measurement count** (`len(window_returns)`). It must
not be read as "n independent samples". Independence / effective sample size is a
separate statistical question.
**Proposal (not approved):** keep `sample_n = raw observation count` and treat
independence as a separate, still-open decision.
**Status:** `HUMAN DECISION REQUIRED`. Inventing an `effective_n` is forbidden.

### H3 — OOS Boundary
What makes an observation "OOS" for a directional claim. A field or type named
"OOS" is not proof of a governed boundary.
Candidates: whole admitted research window; declared evaluation cutoff; purged
walk-forward OOS. This round does **not** redesign a full walk-forward system.
**Status:** `HUMAN DECISION REQUIRED`.

### H4 — Dependence / Overlap
`measure_event_direction_oos` (and the per-bar scan) can produce overlapping
forward returns, so `raw n ≠ independent n`, and the current 95% normal-approximation
interval cannot be treated as strictly independent-sample inference without
confirmation. Candidate treatments include effective-N, Newey-West, block
bootstrap and non-overlapping sampling.
**This round selects none of them.**
**Status:** `HUMAN DECISION REQUIRED`. `Directional Claim inference remains BLOCKED`
until decided.

### H5 — LONG / SHORT Semantics
Proposal: **one direction = one claim** (LONG and SHORT are two independent
claims); `BOTH` is not invented as a new claim semantic, and testing both
directions implies `m ≥ 2` for multiplicity.
**Status:** `HUMAN DECISION REQUIRED` (to formally adopt).

### H6 — Qualification Semantic Discriminator
`QualificationResult` cannot today distinguish an IC qualification from a
Directional one. Proposal: add a **non-identity-bearing** `claim_type` /
`claim_plane` discriminator (e.g. `IC` / `DIRECTIONAL_RETURN`) — no new identity
namespace, no `DirectionalClaimId`.
**Status:** `HUMAN DECISION REQUIRED` (contract-level). If an equivalent field
already existed it would be reused; it does not.

---

## 6. Implementation Readiness

```text
IMPLEMENTATION READY = NO
```

All four entry conditions must hold:

| Condition | State |
|---|---|
| A1 materialized | **YES** (§7) |
| Directional Claim contract approved | **PARTIAL** — boundary only (§2); statistical contract not approved |
| All required statistical semantics decided | **NO** (H1–H5) |
| Qualification semantic discriminator decided | **NO** (H6) |

Therefore no Directional Claim producer, adapter, loader, validator, contract
field, threshold or test may be implemented, and the Claim Plane /
`QualificationResult` must not be modified. `DO NOT IMPLEMENT`.

---

## 7. A1 Materialization Record

| Item | Value |
|---|---|
| Decision ID | `HG-A1-DIRECTIONAL-CLAIM-2026-09-30` |
| Decision document | `docs/governance/2026-09-30-directional-return-claim-a1-decision.md` |
| Change Ledger row | `CHG-2026-09-070` (append-only) |
| Status | `ADOPTED` (Human Decision `A1 = B`) |
| Approved by | `HUMAN_GOVERNANCE_DECISION` (no personal identity named → none inferred) |
| Scope | governance record only; no code, threshold, identity or Frozen Zone change |

---

## 8. Verification / non-changes

```text
source code changes        NONE
test code changes          NONE
C06 / C07 / C08 changes    NONE
D7 changes                 NONE
OMS / execution changes    NONE
identity namespace         NONE created
thresholds (22/17/50/0)    NONE changed
new Human Gate             NONE created
Frozen Zone                ZERO-DIFF
```

The only artifacts produced by this round are governance/documentation records:
this approval record, the A2 contract proposal it supersedes for *approval state*,
the A1 decision document, and one append-only Change Ledger row.

---

## 9. References

| Topic | Source |
|---|---|
| A1 decision (this materialization) | `docs/governance/2026-09-30-directional-return-claim-a1-decision.md` |
| Change Ledger | `docs/governance/CHANGE-LEDGER.md` |
| A2 PROPOSED contract body (not adopted) | `docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-CONTRACT.md` |
| Prior decision package | `docs/system-reconstruction/19-human-decision-package/DIRECTIONAL-CLAIM-H03-HUMAN-DECISION-PACKAGE.md` |
| Existing Claim Plane | `src/sigforge/layer7_evolution/alpha/{claim_evidence,claim_verdict}.py` |
| Qualification producer | `src/sigforge/application/qualification_result_producer.py`; `src/sigforge/contracts/qualification_result.py` |
| Directional measurement | `src/sigforge/application/canonical_research_measurement.py`; `src/sigforge/layer7_evolution/alpha/evidence_pipeline.py` |
| Certification thresholds (unchanged) | `src/sigforge/application/research_certification.py`; `config/governance.yaml` |

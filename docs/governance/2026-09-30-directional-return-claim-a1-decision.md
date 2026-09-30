# Directional Return Claim — A1 = B Governance Decision (Materialization)

> **Type:** Additive governance decision. It records an already-made Human
> decision and adds a scope; it deletes, relaxes or rewrites no existing rule.
> **Date (UTC):** 2026-09-30
> **Decision ID:** `HG-A1-DIRECTIONAL-CLAIM-2026-09-30`
> **Status:** `ADOPTED` — Human Decision `A1 = B`
> **Approved by:** Human governance decision. The decision text names no person;
> none is inferred (`approved_by = HUMAN_GOVERNANCE_DECISION`).
> **Source of the decision:** the Human A2 materialization command of 2026-09-30.
> **Baseline:** `master` @ `1c2b07bc8df15120452469f19beca3a50f01e157` (`1c2b07b`);
> Frozen Zone ZERO-DIFF.
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> `docs/governance/2026-09-research-unit-admission-contract-v1.md` >
> `docs/governance/2026-09-research-qualification-and-planes.md` > this document.
> **Companion (non-normative):** `docs/system-reconstruction/13-a2-directional-claim/A2-DIRECTIONAL-CLAIM-APPROVAL.md`
> (approved-scope summary and Decision Matrix) and
> `…/A2-DIRECTIONAL-CLAIM-CONTRACT.md` (PROPOSED contract body, not adopted).

## 1. Decision

```text
Decision:
    A1 = B

Decision:
    Directional Return Claim is a supported Claim type.

Boundary:
    RESEARCH_OOS_EDGE remains Research Evidence.

Non-equivalence:
    Directional Claim
      ≠ IC Claim
      ≠ ExecutionTruth
      ≠ EconomicSample

Integration:
    Directional Claim enters the existing Claim Plane
    and the existing Qualification Producer.

Identity:
    Reuse existing canonical identities.
    No new identity namespace.

Approval:
    Human decision.
```

## 2. What this decision approves

```text
APPROVED (and nothing else)
  · A1 = B: SigForge supports a Directional Return Claim as a Claim type
    independent of the existing IC Claim.
  · Existence of the type at the governance level (not its statistics).
  · The high-level integration boundary: the type enters the EXISTING Claim
    Plane and is consumed by the EXISTING Qualification Producer. No second
    Claim Plane and no second Qualification producer is authorised.
  · The identity-reuse principle: existing canonical identities are reused;
    no new identity namespace is created and no DirectionalClaimId is minted.
  · Plane separation: Research evidence, Claim, Qualification, Certification
    and execution/economic truth remain distinct owners.
```

## 3. What this decision does NOT approve

The following remain `UNRESOLVED / HUMAN DECISION REQUIRED` and must not be
implemented, defaulted, or inferred from this record:

```text
NOT APPROVED
  · the claim proposition / criterion (e.g. edge_bps > 0, with or without a
    ci_low_bps > 0 requirement, or any other criterion)
  · the primary statistic selection and the role of the confidence interval
    (criterion vs evidence metadata)
  · the sample unit and the meaning of n (raw observations vs independent
    observations) and any effective-sample-size concept
  · the dependence / overlap treatment (no method — Newey-West, block
    bootstrap, non-overlapping sampling or other — is selected here)
  · the OOS boundary definition
  · the LONG / SHORT aggregation semantics
  · the minimum n for a directional claim
  · the confidence level / interval method as claim semantics
  · the robustness criterion definition
  · the replication criterion definition
  · the multiplicity family and correction method
  · the falsification condition
  · the QualificationResult claim-type / claim-plane discriminator and the
    handling of the existing NOT_APPLICABLE verifier drift
```

Until those are decided, **no Directional Claim producer, adapter, loader,
validator, contract field or test** may be implemented.

## 4. Explicit non-equivalences and forbidden inferences

```text
RESEARCH_OOS_EDGE
    ≠ IC Claim
    ≠ DIRECTIONAL_TRADE_EDGE
    ≠ ExecutionTruth
    ≠ EconomicSample

Research modeled cost          ≠ realized execution cost
Research net edge              ≠ realized net return
AlphaEvidence.certified
  (ci_low >= 22 bps, a Certification-plane flag carried inside the research
   envelope)                    ≠ a Directional Claim criterion
Directional Claim              ≠ Certification
Directional Claim              ≠ production authority or trade permission
```

Forbidden transformations, unchanged by this decision:

```text
window_returns → ic_series
RESEARCH_OOS_EDGE → DIRECTIONAL_TRADE_EDGE
invented factor_id / fake panel / padded timestamps
copying 22 bps / 50 samples / 17 bps into a Directional Claim criterion
adopting the non-canonical EVQ policy constants or criterion mappings
```

## 5. Adopted status of surrounding components (unchanged)

| Component | Status after this decision |
|---|---|
| IC Claim plane (`ClaimSubmission` / `evaluate_claim` / `ClaimVerdict`) | unchanged; the only claim route with adopted statistics |
| Qualification producer / `QualificationResult` | unchanged; no claim-type discriminator added |
| `RESEARCH_OOS_EDGE` measurement envelope | unchanged; still Research Evidence |
| Certification (`22 bps` / `n >= 50` / `net > 0`) | unchanged; Certification-plane only |
| Research cost model (`17 bps`, `CONSERVATIVE_MODEL`) | unchanged; never realized cost |
| Measurement-only Qualification (Option A) | unchanged; still stops before Candidate |
| EVQ | unchanged; code exists at HEAD, governance adoption unresolved → not promoted |
| H03 canonical contract / identity / LOCK | unchanged; still `HOLD / CONFLICTED` and out of scope here |
| R8 measurement campaign | unchanged; authorization expired 2026-09-27T09:00:00Z |

## 6. Rollback

```text
Withdraw = delete this document and its CHANGE-LEDGER row. No code, contract,
identity, threshold, artifact, Frozen Zone path or runtime behaviour is
affected by this decision, so withdrawal restores the prior state exactly.
```

## 7. Change Ledger

Recorded as `CHG-2026-09-070` in `docs/governance/CHANGE-LEDGER.md`
(append-only; this row is additive and changes no earlier row).

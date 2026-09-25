# CORE-CONVERGENCE-01 — C02→C05 Foundation Implementation Plan

## Scope

Implement only C02 Candidate Registry, C03 Certification canonicalization /
lifecycle, C04 Production Strategy Authority registry and offline runtime
assembly, and C05 StrategyDecision canonicalization. Preserve existing
EvidencePackage fingerprint semantics and all C06-C08 / Frozen Zone boundaries.

## Tasks

1. Add candidate-free `EvidenceIdentityV1`, canonical Strategy Definition, and
   immutable Candidate contracts using existing HG-13 identity inputs.
2. Add Candidate formation, append-only Candidate Registry, and independent
   Candidate lifecycle records. Formation accepts only a persisted,
   verified `QualificationResult` and rejects ambiguous or unverifiable
   evidence/strategy bindings.
3. Canonicalize `CertificationDecision` and harden `DecisionStore` collision
   semantics. Add a read-only certified-candidate binding verifier without
   changing certification thresholds or creating a second authority.
4. Extend the existing Production Strategy Registry minimally with canonical
   strategy identity, append-only collision handling, explicit authority grant,
   and an offline authority resolver. Wire the registry into application
   assembly without touching TradeIntent or execution.
5. Add independent deterministic identity, canonical payload, reverse
   provenance, and append-only persistence for `StrategyDecision`. Keep
   timestamp metadata outside identity and do not expand TradeIntent wiring.
6. Add targeted tests for C02-C05, run affected regressions, inspect the final
   diff, and audit governance / Frozen Zone / C06-C08 / REAL_TRADING_ELIGIBLE.

## Constraints

- `EvidencePackage.evidence_fingerprint` remains candidate-bound sealed-package
  identity and is never reused as `EvidenceIdentityV1`.
- `strategy_identity` and `strategy_version` are resolved only through the new
  canonical Strategy Definition contract; no aliasing from hypothesis/model/
  feature fields.
- Candidate lifecycle is `FORMED / INVALID / RETIRED`.
- Authority lifecycle is `ACTIVE / SUPERSEDED / REVOKED`; `EXPIRED` is derived.
- Certification thresholds remain 22 bps, n >= 50, net > 0, claim plane 200 / 3.
- No C06 StrategyDecision → TradeIntent, C07 bypass closure, or C08 E2E proof.
- Preserve pre-existing dirty work; no reset/restore/checkout/clean/stash.

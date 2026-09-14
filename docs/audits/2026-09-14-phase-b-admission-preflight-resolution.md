# PHASE B Admission Preflight — Resolution (B1 / B2 / B3)

> **Type:** TYPE B governance preflight re-run (docs-only)
> **Date (UTC):** 2026-09-14
> **Baseline HEAD:** a879a24e254ac79c9b5c5a4fa902acbf2cda9ed9
> **Supersedes the verdict of:** `docs/audits/2026-09-14-phase-b-research-unit-admission-preflight.md`
> **Outcome:** `PHASE_B_ADMISSION_READY = YES`
> This document creates no Research Unit, no candidate and no certification.

## 1. What changed

The earlier preflight returned `NO` with three blockers. All three were
decision/documentation level and have now been landed as governance artifacts.

| Blocker | Decision | Artifact landed | Effect |
|---|---|---|---|
| B1 no canonical admission/lock artifact schema or template | APPROVED | `docs/governance/2026-09-research-unit-artifact-schema-v1.md` | layout, field classes, templates, serialization and hashing semantics are canonical; the contract remains the authority for *what*, the schema for *how* |
| B2 undefined role of the claim plane in Research Qualification | APPROVED | `docs/governance/2026-09-research-qualification-and-planes.md` | Research Qualification must reference the authoritative Claim Plane result but is not an alias for `ClaimVerdict`, and a verdict alone can never produce a Candidate or a Certification |
| B3 two undocumented sample thresholds (50 vs 200/cycle) | APPROVED | same document, section 4 | claim / research-qualification plane and certification plane declared independent, non-substitutive and unchanged; no combined threshold invented |

## 2. Preflight re-run

| Item | Verdict | Evidence |
|---|---|---|
| A. Identity | READY | contract sections 2.2 / 6 plus schema sections 3-5 define every mandatory, immutable, derived and human-supplied field |
| B. Preregistration | READY | schema section 3 lists the required preregistration sections (hypothesis, identity, timeframe, universe, dataset, evidence roles, OOS reference, evaluation contract, success criterion, failure condition, budget, lineage) |
| C. Dataset | READY | schema section 5.2 reuses the existing `dataset_fingerprint` helper; no second semantics introduced |
| D. Evidence role | READY | taxonomy unchanged; one role per dataset per unit; implicit upgrade forbidden |
| E. OOS | READY | AMB-001 closed; authoritative semantics (D4) and the D2 planning constraint recorded in the roadmap cross-phase section and contract section 11 |
| F. Claim | READY (definition) | B2 defines how qualification consumes the claim plane; the absence of runtime wiring is a known DEFERRED item, not an ambiguity |
| G. Candidate | READY | authority gate requirements unchanged; "no sufficient evidence, no promotion" holds via the authority gate; claim verdicts never auto-map to candidates (B2) |
| H. Certification | READY | certification plane unchanged (>= 50 requirement preserved); `CERTIFIED_CANDIDATE = NONE` untouched by any documentation action |
| I. Human Gates | READY | admission, lock, candidate formation, certification, Mainnet pilot, production qualification and live authorization all remain Human Gates |

## 3. Verdict

~~~text
PHASE_B_ADMISSION_READY = YES
~~~

Meaning of YES, and nothing more:

> Governance prerequisites for Human approval of the first concrete Research Unit
> are satisfied.

It explicitly does **not** mean:

~~~text
Research Unit created / admitted / locked     -> NO
Research Qualification completed              -> NO
Candidate formed                              -> NO
Certification completed                       -> NO
Trading permitted                             -> NO
Runtime enforcement exists                    -> NO (H8 still deferred)
~~~

## 4. Remaining deferred items (unchanged)

| Item | Status |
|---|---|
| H8 runtime enforcement (validation / claim / certification must reference an ADMITTED + LOCKED unit) | DEFERRED to Phase 2 (Human Gate) |
| D3 rename `ClaimVerdict.complete_windows`; dispose of the legacy 35-day calendar utility | DEFERRED |
| AMB-002 no runtime enforcement of CLOSED research lines | OPEN, mitigated procedurally by R1-R5 |
| AMB-003 `TradeIntent` has no timeframe | OPEN, MEDIUM, future architecture item |
| First Research Unit artifacts (`docs/research/<research_unit_id>/`) | NOT CREATED — requires a separate Human Gate |

## 5. Threshold and boundary statement

~~~text
thresholds changed        = none (35 / 200 / 3 / 1d / 50 all unchanged)
production code changed   = none
config changed            = none
tests changed             = none
Frozen Zone changed       = none
Research Unit created     = no
Candidate / Certification = unchanged (CERTIFIED_CANDIDATE = NONE)
~~~

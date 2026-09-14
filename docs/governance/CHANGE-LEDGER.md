# SigForge Governance Change Ledger

> **Type:** Append-only ledger of architecture / governance changes
> **Date (UTC):** 2026-09-14
> **Status:** ACTIVE

Purpose: let any future reader answer **"why is the system like this?"**.

Scope note: this ledger covers architecture and governance changes across the
repository. The older, narrower
`docs/hardening/Change_Log.md` remains the change log for the Production
Hardening track only; it is not superseded by this file.

## Entry format

| Field | Meaning |
|---|---|
| Date | UTC date of the change |
| Change ID | `CHG-YYYY-MM-NNN` |
| Decision | what was decided |
| Reason | why |
| Evidence | artifacts / file references that justify it |
| Affected boundary | architecture / governance / Frozen Zone / research / docs |
| Human approver | who authorized it (or `not required` for TYPE A/B) |
| Commit | commit SHA (or `not committed`) |
| Tests | verification performed |
| Rollback | how to undo |

## Ledger

| Date | Change ID | Decision | Reason | Evidence | Affected boundary | Human approver | Commit | Tests | Rollback |
|---|---|---|---|---|---|---|---|---|---|
| 2026-09-14 | CHG-2026-09-001 | Adopt the Development Constitution, Development Roadmap, AI Anti-Drift Protocol, Research Audit Protocol, Change Ledger, Known Ambiguities Register, Forbidden Shortcuts Register, and Research Unit Admission Contract v1 | A research-unit contract and a durable development governance skeleton were required before any new research could legally enter the existing chain; prior audits established that no `ResearchUnit` code contract exists | `docs/governance/2026-09-sigforge-development-constitution.md`; `docs/governance/2026-09-research-unit-admission-contract-v1.md`; audits of 2026-09-13/14 recorded in this session | governance / docs only (no production code, no Frozen Zone) | Human Gate 2026-09-14 (H1–H9) | `6c5fe7a` | docs-only; git diff reviewed; no production file touched | Revert this commit (docs-only) |
| 2026-09-14 | CHG-2026-09-002 | Register AMB-001 (OOS window / sample-count semantics) as an open Governance Blocker | Implementation (`oos_split` 35-day windows, `claim_policy_v1` sample_n_min=200, `measure.py` daily-only buckets) cannot satisfy all three simultaneously without an aggregation rule; resolving it by guessing would change governance semantics | `docs/governance/KNOWN-AMBIGUITIES.md` AMB-001; `src/sigforge/layer7_evolution/alpha/oos_split.py`; `alpha/claim_policy.py`; `alpha/measure.py` | governance (research evidence interpretation) | Human decision pending | `6c5fe7a` | docs-only | Revert this commit |
| 2026-09-14 | CHG-2026-09-003 | Close AMB-001 as FALSE ALARM (secondary: DOCUMENTATION CLARIFICATION); confirm OOS semantics (D4); record the D2 planning constraint; defer D3 cleanup; record the Phase B admission preflight | Audit showed the 35-day calendar utility is legacy with no production caller, that `sample_n`/`sample_counts` count daily IC points per run/cycle, and that cycle identity comes from CycleLedger; the original blocker was a misreading, not a runtime conflict | `docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md`; `docs/audits/2026-09-14-phase-b-research-unit-admission-preflight.md`; `docs/governance/KNOWN-AMBIGUITIES.md` (AMB-001 resolution); roadmap cross-phase OOS section; contract §11 | governance (research evidence interpretation) | Human Gate D1/D2/D3/D4 (2026-09-14) | (this row is introduced by the commit "docs(governance): close AMB-001 and preflight Research Unit admission") | `pytest tests/governance -q`; claim/OOS suites | Revert this commit (docs-only) |
| 2026-09-14 | CHG-2026-09-004 | Land B1/B2/B3: canonical Research Unit artifact schema (B1); Research Qualification to authoritative Claim Plane relationship (B2); claim plane vs certification plane separation (B3) | The Phase B preflight blockers B1-B3 prevented the first Research Unit: no canonical admission/lock artifact shape, an undefined role for the claim plane in qualification, and two undocumented sample thresholds (50 certification vs 200 per cycle claim) | `docs/governance/2026-09-research-unit-artifact-schema-v1.md`; `docs/governance/2026-09-research-qualification-and-planes.md`; `docs/audits/2026-09-14-phase-b-admission-preflight-resolution.md`; roadmap Phase B + cross-phase OOS section; contract sections 5 and 11.4 | governance / docs only (no production code, no Frozen Zone) | Human Decisions B1/B2/B3 (2026-09-14) | (this row is introduced by the commit "docs(governance): B1/B2/B3 Phase B admission governance decision") | `pytest tests/governance -q` 68 passed; claim/OOS suites; `git diff --check` clean | Revert this commit (docs-only) |
| 2026-09-14 | CHG-2026-09-005 | Materialize the H-BBO-CD contract rebinding as a new artifact (H-R1..H-R5): historical binding 5f0c43e preserved, canonical binding 369f906 recorded, 16 historical-hash references classified as immutable provenance, existing 3-day data classified CONTEXT / EXPLORATORY | Read-only Governance Recovery established that the recorded contract hash no longer matched the file because commit 369f906 added section 7A (+67/-0, backward compatible); history must be preserved rather than edited | `docs/audits/2026-09-14-h-bbo-cd-contract-rebinding/report.md` + `evidence.json` | governance / docs only (no production code, no Frozen Zone) | Human Decisions H-R1..H-R5 (2026-09-14) | `e43e78e` | docs-only; JSON validated; fences balanced; boundaries 0; 89 governance-related tests passed | Revert this commit (docs-only) |
| 2026-09-14 | CHG-2026-09-006 | Identity timing reconciliation (Human Decision A): Research Unit identity is declared in two tiers — admission records the Tier 1 governance boundary (`identity_state = BOUNDARY_ONLY`), LOCK declares and freezes the Tier 2 hypothesis identity triple, timeframes, dataset refs / evidence roles, dataset fingerprint and evaluation contract (`identity_state = FROZEN`); downstream artifacts may cite only the LOCK identity | H-BBO-CD could not be admitted without fabricating an identity triple, because its frozen contract forms the hypothesis after Discovery and freezes features/thresholds/signals at LOCK; the previous contract required the triple at admission | `docs/governance/2026-09-research-unit-admission-contract-v1.md` sections 2.2 / 2.3 / 5.1 / 6 / 7 / 8; `docs/governance/2026-09-research-unit-artifact-schema-v1.md` sections 2 / 3 / 4 / 4.1 / 5 / 5.5 / 6 / 7; `docs/governance/2026-09-research-qualification-and-planes.md` section 3.3; roadmap Phase B | governance / docs only (no production code, no Frozen Zone, no threshold change) | Human Decision A (2026-09-14) | (this row is introduced by the commit "docs(governance): reconcile research unit identity timing (Decision A)") | docs-only; `pytest tests/governance` + claim/OOS suites; fences balanced; boundaries 0 | Revert this commit (docs-only) |
| 2026-09-14 | CHG-2026-09-007 | Reconcile classification timing with tiered identity: add `classification_state` (`PENDING_IDENTITY` at admission, `FINAL` at LOCK); the R1-R5 classification is derived from the Tier 2 triple and declared at LOCK, never asserted at admission; split Human Gate A (Admission, Tier 1 boundary) from Human Gate B (Classification / LOCK) | RUAC section 3 derives R1-R5 from the Tier 2 identity triple, while the Artifact Schema required `classification` as REQUIRED and immutable at admission and the triple only exists at LOCK — the two rules could not be satisfied simultaneously without fabricating an identity | `docs/governance/2026-09-research-unit-admission-contract-v1.md` sections 2.2 / 2.3 / 3.0 / 3.1 / 5.1 / 6 / 7 / 8; `docs/governance/2026-09-research-unit-artifact-schema-v1.md` sections 2 / 3 / 4 / 4.1 / 5 / 6 / 7; `docs/governance/2026-09-sigforge-development-roadmap.md` Phase B/C/D; `tests/governance/test_research_unit_identity_timing.py` | governance / docs + governance test only (no production code, no Frozen Zone, no threshold change, no runtime enforcement) | Human instruction, continuous governance run (2026-09-14) | (this row is introduced by the commit "docs(governance): reconcile classification timing with tiered identity") | `pytest tests/governance`; claim/OOS suites; fences balanced; boundaries 0 | Revert this commit |
| 2026-09-14 | CHG-2026-09-008 | Instantiate the approved H-BBO-CD-BTCUSDT-H6 Research Unit Admission artifact: `docs/research/H-BBO-CD-BTCUSDT-H6/preregistration.md` + `admission.json` (Tier 1 boundary only; `identity_state = BOUNDARY_ONLY`, `classification_state = PENDING_IDENTITY`, `classification` absent, all Tier 2 keys absent, real `spec_sha256` / `admission_sha256` / `baseline_git_head`) | Human Gate A approved the Tier 1 admission boundary; the Artifact Schema requires the artifact to exist before any Discovery authorisation can be considered | `docs/research/H-BBO-CD-BTCUSDT-H6/preregistration.md`; `docs/research/H-BBO-CD-BTCUSDT-H6/admission.json`; roadmap Phase B | research / governance docs only (no production code, no Frozen Zone, no threshold change, no lock.json, no collector start, no data collection) | Human Gate A (2026-09-14) | (this row is introduced by the commit "docs(research): admit H-BBO-CD research unit boundary") | artifact validation: keys/hashes/boundaries verified; `pytest tests/governance` 79 passed; bbo-cd tests 21 passed; `git diff --check` clean | Revert this commit (docs-only) |

## Usage rules

* One row per material architecture or governance change; documentation-only
  changes that do not alter semantics may be aggregated.
* A change that touches the Frozen Zone requires its own row with the explicit
  approver identity.
* Rows are append-only. Corrections are made by adding a new row that references
  the earlier Change ID, never by editing history.

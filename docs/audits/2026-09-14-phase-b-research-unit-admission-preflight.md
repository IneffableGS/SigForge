# PHASE B — Research Unit Admission Preflight (read-only)

> **Type:** TYPE B governance preflight (FACT / GAP / RISK / DECISION / BLOCKER / DEFERRED)
> **Date (UTC):** 2026-09-14
> **Baseline HEAD:** 9f64e42e9db95a7dc76a96e5029e94c1483432eb
> **Question:** if a first real Research Unit were created today, are the identity,
> preregistration, dataset, evidence-role, OOS, claim, candidate/certification
> preconditions already unambiguous?
> **Outcome:** `PHASE_B_ADMISSION_READY = NO` (3 blockers, all documentation/decision level)
> This preflight creates no Research Unit, no candidate, no certification.

## A. Identity

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | mandatory identity set | `research_unit_id`, `prereg_spec_path`, `spec_sha256`, `hypothesis_family_id`, `factor_family_ids[]`, `strategy_logic_fingerprint`, `research_timeframe`, `strategy_timeframe`, `data_universe`, `dataset_fingerprint`, `evidence_roles`, `oos_contract_ref`, `evaluation_contract`, `failure_condition`, `budget`, `parent_unit_id`, `predecessor_ids[]`, `classification`, timestamps, `baseline_git_head`, `owner`, `approver`, `human_decision`, `lock_state`, `locked_at_utc` | `docs/governance/2026-09-research-unit-admission-contract-v1.md` §2.2, §6 |
| GAP | no machine schema or validator for `admission.json`; the first unit must author the artifact free-form | same file §5.1 (minimum content list only) |
| GAP | the H7 per-unit layout has no existing instance and no template | `docs/research/` contains flat preregistration files only; no `docs/research/<research_unit_id>/` directory exists |

## B. Preregistration

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | a precedent artifact shape exists | `docs/research/2026-09-06-h-bbo-cd-btcusdt-h6-preregistration.md` (explicitly a template/skeleton) carries `research_unit_id`, `universe`, `cost_model`, `evaluation_metric`, `validation_window_start`, `research_budget`, `multiplicity_state` | that file, lines 5-43 |
| FACT | hypothesis fields are defined in code | `AlphaHypothesis` carries `hypothesis_id`, `source`, `expected_direction`, `effective_regime`, `falsifiable_ic_range`, `invalidation_condition` | `src/sigforge/layer7_evolution/alpha/hypothesis_registry.py` |
| GAP | "success criterion" and "failure condition" have precedent prose but no canonical field names in an admission artifact | contract §5.1 lists `expected_evidence` and `failure_condition`; no existing prereg uses those exact keys |
| DEFERRED | machine validation of preregistrations is not implemented (H8) | contract §12 |

## C. Dataset

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | dataset fingerprint helper exists | `research/governance.py::dataset_fingerprint(manifest)` = sha256 of canonical manifest | `src/sigforge/layer7_evolution/research/governance.py` |
| FACT | a lock precedent records the required dataset facts | `dataset{root, name, fingerprint, window_start_utc, window_end_utc, timeframe, funding, symbols, common_bars}` | `docs/audits/2026-08-28-h-liqx-cryptohftdata-preregistration-lock.json` |
| RISK | no runtime check forces a run to verify the dataset fingerprint before producing evidence; verification is procedural | contract §8 requires it; no code enforces it (H8 deferred) |

## D. Evidence Role

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | taxonomy defined | `ALPHA_EVIDENCE | CONTEXT | EXECUTION_COST | TCA | EXPLORATORY`; BBO/Trade default `CONTEXT`; no implicit upgrade; one role per dataset per unit | contract §10 |
| FACT | venue-cost role requires provider-backed evidence | `venue_cost_verified_from_provider` returns False on any `None` spread | `alpha/research/governance.py` |
| GAP | nothing in code enforces the role taxonomy; a mislabelled dataset would not be detected automatically | contract §12 (enforcement is artifact-based) |
| RISK | implicit upgrade (BBO/Trade to alpha evidence) is therefore prevented only by review discipline | `docs/governance/FORBIDDEN-SHORTCUTS.md` items 3-5 |

## E. OOS

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | semantics settled (D4) | `sample_n` = daily IC points of one run; `sample_counts[i]` = IC-series length; 1 IC point = 1 daily bucket IC; `min_samples=200` per qualifying cycle; `min_oos_cycles=3` | `docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md`; `alpha/claim_policy.py:18,24`; `alpha/claim_verdict.py:145`; `alpha/cycle_boundary.py:392-393` |
| FACT | 35-day calendar utility is not the cycle identity and has no production caller | `alpha/oos_split.py:26,114-150`; `docs/implementation/EP1_Phase11_Implementation_Log.md:71` |
| FACT | thresholds unchanged | 35 / 200 / 3 / 1d untouched |
| DECISION | planning constraint recorded, explicitly not a threshold | `docs/governance/2026-09-sigforge-development-roadmap.md` (cross-phase OOS section) |

## F. Claim

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | the claim chain is traceable | `evaluate_claim` to `resolve_cycle_boundaries` to `partition_by_boundaries` to `ClaimVerdict` | `alpha/claim_verdict.py:92-330` |
| FACT | the claim plane is explicitly audit-only | `HR_C2_STATEMENT`: a verdict "does not automatically convert ... into Alpha Validity (HR-C2)" | `alpha/claim_verdict.py:53-57` |
| BLOCKER | **B2**: no production promotion path consumes a `ClaimVerdict` | its only non-test consumer is the CLI `sf alpha claim assess` | `src/sigforge/cli/alpha.py:1312,1343`; repository-wide search finds no other consumer |
| GAP | therefore "Research Qualification" has no code-enforced definition of "claim passed" as a prerequisite | requires a Human decision on whether a RU must cite a ClaimVerdict as qualification evidence |

## G. Candidate

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | authority gate requires measured evidence | `registry_state == "live"`, valid `expected_edge_bps` at or above min edge, `evidence_ok is True`, `sample_count >= min_samples`, `human_approved` handling; edge never derived from IC | `alpha/authority.py:184-248` |
| FACT | the CLI `sf-forge candidate` is a different concept | P0-C offline universe to ranking to candidate selection (read-only), profile-gated by `universe_to_candidate_v0` | `src/sigforge/cli/candidate.py:1-49`; `src/sigforge/application/opportunity_service.py:24-28,61-165` |
| FACT | an uncertified candidate cannot rank or recommend | `tests/test_candidate_lifecycle.py:37` |
| DECISION | "no sufficient evidence, no candidate promotion" holds via the authority gate; "no claim, no candidate" does **not** hold literally (see B2) |
| DEFERRED | candidate logic is not modified in this phase |

## H. Certification

| Label | Item | Content | Evidence |
|---|---|---|---|
| FACT | only certification artifact in the repo is NOT certified | `certified_candidate=False`, `final_state=NOT_CERTIFIED`, `real_trading_eligible=False`, `execution_blocked=True` | `docs/audits/2026-08-27-h-xsec-official-evidence/certification_decision.json` |
| FACT | the artifact carries a 16-item evidence-chain recheck | includes `1_dataset_fingerprint`, `2_preregistration_frozen`, `3_multiplicity_recorded`, `4_replication_pass`, `5_oos_sample_count_ge_50`, `6_positive_net_edge`, `7_ci_lower_ge_22`, `8_cost_semantics`, `9_evidence_provenance`, `15_no_gate_modification`, `16_no_frozen_zone_modification` | same file, `evidence_chain_recheck.items` |
| FACT | governance-as-code validates certification artifacts for internal consistency | `_validate_cert_artifacts` rejects CERTIFIED with any decision-tree FAIL, and `real_trading_eligible` without a certified candidate | `governance/checks/governance_state.py:196-235` |
| BLOCKER | **B3**: two differing sample thresholds coexist with no documented relationship | certification plane uses `certification_min_samples = 50`; claim plane uses `sample_n_min = 200` per cycle | `config/governance.yaml:55`; `alpha/claim_policy.py:18`; certification recheck item `5_oos_sample_count_ge_50` |
| FACT | `CERTIFIED_CANDIDATE = NONE` cannot be changed by documentation actions in this phase | no code path writes certification state from docs; the check only validates existing artifacts |

## I. Human Gates

| Label | Node | Content |
|---|---|---|
| FACT | Research Unit admission | `APPROVED | REJECTED | DEFERRED | SUPERSEDED`, recorded with approver and timestamp (contract §7; D1-H4) |
| FACT | Research Unit lock | four fingerprints verified before any run (contract §8) |
| FACT | Candidate formation | authority gate plus `human_approved` lifecycle promotion (`alpha/lifecycle_governance/registry.py`) |
| FACT | Certification | artifact decision plus governance consistency check |
| FACT | Mainnet pilot, production qualification, live authorization | roadmap PHASE F/G/J and Constitution section E |

## Preflight verdict

~~~text
PHASE_B_ADMISSION_READY = NO
~~~

Reason: the admission *contract* is complete, but three preconditions are not yet
unambiguous, and all three are decision/documentation level (no code change
required to resolve them).

### BLOCKERS

| BLOCKER_ID | Reason | Evidence | Required Human Gate |
|---|---|---|---|
| B1 | `admission.json` / `lock.json` have no canonical schema or template, and the H7 per-unit directory layout has no instance; the first unit would define its own artifact shape ad hoc | contract §5.1 (content list only); no `docs/research/<research_unit_id>/` exists | Human approval of an admission/lock artifact schema or template for the first unit |
| B2 | no production path consumes a `ClaimVerdict`; whether a Research Unit must cite a claim verdict as qualification evidence is undefined | `cli/alpha.py:1343` is the only non-test consumer; `HR_C2_STATEMENT` (`claim_verdict.py:53-57`) | Human decision on the role of the claim plane in Research Qualification |
| B3 | two sample thresholds coexist (certification 50 vs claim 200 per cycle) with no documented relationship or precedence | `config/governance.yaml:55`; `alpha/claim_policy.py:18`; certification recheck item `5_oos_sample_count_ge_50` | Human decision on which threshold governs "sufficient evidence" for candidate formation vs certification |

### DEFERRED (known, not blockers)

| Item | Content |
|---|---|
| H8 enforcement | no runtime check that validation/claim/certification reference an ADMITTED+LOCKED unit (contract §12) |
| D3 cleanup | rename `ClaimVerdict.complete_windows`; deprecate or remove the legacy 35-day calendar utility |
| Admission/lock templates | create canonical templates under `docs/research/<research_unit_id>/` when Phase B is authorized |

### If the blockers are resolved

~~~text
READY FOR HUMAN-APPROVED RU CREATION
  (still requires a Human Gate; a PASS does not create a Research Unit)
~~~

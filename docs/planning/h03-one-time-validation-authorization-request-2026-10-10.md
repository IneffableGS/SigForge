# H03 One-Time Directional OOS Validation — Authorization Request (NOT YET AUTHORIZED)

> Status: PREPARATION ONLY — human approval required before any execution.
> HEAD: `139eef6ea6acc46680540503c587b11ab99b99c9` · branch `master` · date 2026-10-10
> No measurement, claim, qualification, network fetch, trading, or run-root artifact was executed or created to prepare this request.

## 1. Purpose and non-goals

Purpose: request explicit human approval for ONE isolated H03 EVENT directional OOS validation
(`long` + `short`) over the existing canonical path, with honest verdict recording.

Non-goals: no full qualification claim (R1/R2 stay NOT_RUN); no certification; no production
authority; no order submission, live trading, or Binance execution; no new contracts, gates,
or architecture; no history rewrite; no WIP cleanup.

## 2. Proposed execution path (functions only, not executed)

1. Canonical run: `canonical_research_entry.canonical_research_entry(intent)` with
   requirement `req-h03-direct-v1` → `build_entry_run` → `produce_admission` →
   `build_canonical_research_run` (entry validation + binding write + `verify_run_binding`
   re-check + `save_run`/`find_run` round-trip).
2. Binding gate: `load_canonical_run(run_root, requirements_path, requirement_id)` must pass
   `CANONICAL_BOUND` + `verify_run_binding` (`src/sigforge/application/h03_measurement_pipeline.py`).
3. Locked contract gate: `locked_h03_parameters(run_root)` requires
   `statistical_contract/statistical_contract_v2.json` with `SEMANTICS == EVENT`, else
   `H03_EVENT_CLAIM_CONTRACT_MISSING` / `SEMANTICS_NOT_EVENT` (`h03_event_claim.py`).
4. Measurement: `measure_event_signed_returns` re-reads the run''s own `dataset/bars.jsonl`
   (offline), `detect_crossover_events` + `measure_event_direction_oos` per direction.
5. Claim: per direction `build_event_directional_measurement` → `build_directional_submission`
   → `evaluate_directional_claim`; persist `directional_claim/{long,short}/measurement|submission|verdict.json`.
6. Qualification (OOS only): `directional_claim_to_qualification` (oos entry only) →
   optional `QualificationResultStore.write` + `find_by_id` round-trip.

## 3. Input / parameter table

| Parameter | Proposed value / rule | Status |
|---|---|---|
| hypothesis_id | `H03` | CONFIRMED |
| requirement_id | `req-h03-direct-v1` (`config/research/requirements.jsonl`) | CONFIRMED |
| research_unit_ref | `H03-direct-no-unit` | CONFIRMED |
| directions | `long` + `short` | CONFIRMED |
| symbol | UNRESOLVED (e.g. caller must name one; default in code is `BTC/USDT` but not approved as hypothesis basis) | UNRESOLVED |
| timeframe / bars / window | UNRESOLVED (must come from approved intent + requirement match) | UNRESOLVED |
| requirements_path | UNRESOLVED (must point at the verified `requirements.jsonl`) | UNRESOLVED |
| run_root | UNRESOLVED (must be a new unique isolated path; never reuse) | UNRESOLVED |
| seed | UNRESOLVED (default `0` in code; needs explicit choice) | UNRESOLVED |
| research_evidence_ref | RULE PROPOSED, VALUE UNRESOLVED — must be the `evidence_identity_fingerprint` from the actual measurement of the same run/dataset (see section 4) | UNRESOLVED |
| research_inference_ref | UNRESOLVED — no confirmed legal source; must not substitute `contract_fingerprint`/run/dataset fingerprint/arbitrary string | UNRESOLVED BLOCKER |

## 4. Provenance rules

### research_evidence_ref

- Proposed source: `EvidenceIdentityV1.evidence_identity_fingerprint` from the actual measurement
  of the same canonical run and dataset (via `persist_measurement_artifacts` / `build_evidence` output).
- Must be taken from that measurement''s actual output, recorded with run, dataset identity,
  output location, and fingerprint. Guessing or copying from another run is forbidden.
- If this relationship cannot be established at execution time, STOP before claim.

### research_inference_ref

- A legal value requires a real inference-related artifact/reference with documented semantics
  and traceable provenance.
- Forbidden substitutes: `contract_fingerprint`, run fingerprint, dataset fingerprint, arbitrary string.
- Current findings establish NO confirmed source. Validation stays BLOCKED until a human decides
  the required contract/input handling. No silent bypass, no production-code change.

## 5. Isolation and preservation plan

- Worktree inspected via `git status --short` before writing this doc; existing modified/untracked
  files and WIP left untouched.
- Frozen Zone (`layer5_execution`, `core/*`, live/soak paths) untouched; no historical artifacts touched.
- This request creates exactly one new file (this document). No run_root, dataset, measurement,
  evidence, claim, verdict, or qualification artifact created in this task.
- Execution (after approval) must use a new unique run_root (e.g. under an isolated validation
  directory), verify it does not exist before starting, and write only beneath it.

## 6. Expected vs guaranteed artifacts

Expected (only if each gate passes): `dataset/bars.jsonl` + `dataset_manifest.json`,
`replay_manifest.json`, `research_runs/*.json`, `measurement/observations.json`,
`evidence/alpha_evidence.json`, `directional_claim/{long,short}/measurement|submission|verdict|qualification.json`,
`directional_claim/multiplicity.json`, optional `qualification_store/*`.

Guaranteed: NOTHING beyond this document. Every artifact depends on fail-closed gates
(`REQUIREMENT_*`, `ENTRY_ADMISSION_*`, `CANONICAL_ENTRY_*`, `MEASUREMENT_RUN_*`,
`H03_EVENT_CLAIM_*`, `CLAIM_*`); a missing criterion file raises uncaught `FileNotFoundError`;
R1/R2 stay NOT_RUN so full QUALIFIED is unreachable by design.

## 7. GO / STOP criteria

GO only if ALL hold: hypothesis/requirement/symbol/timeframe/bars/run_root explicit; canonical
binding + locked EVENT contract verified; both reference rules satisfied (including a legitimate
`research_inference_ref`); output path isolated and collision-free; human approval recorded below.

STOP if: either reference lacks a traceable source; run/dataset/manifest/contract unverifiable;
execution would need code change, contract bypass, fabricated artifact, or scope expansion;
destination conflicts with existing files/WIP; actual path differs materially from this plan.

Result interpretation: `INSUFFICIENT` / `NOT_QUALIFIED` / non-passing outcomes are valid and must
be preserved; pipeline success is not research PASS; OOS-only qualification is not complete
qualification; no result grants certification, authority, or trading permission.

## 8. Human approval (execution NOT authorized until signed here)

- [ ] Approved for ONE isolated execution under this exact boundary
- Approver: ______________  Date: __________  Approved run_root: ______________
- Explicit rejections / conditions: ______________

Without a signed approval above, no execution is authorized.

## 9. Decision record — 2026-10-10: NOT APPROVED — BLOCKED

- Decision: `NOT APPROVED — BLOCKED`.
- Reason: `research_inference_ref` has no confirmed legitimate, traceable source.
- The GO prerequisite requiring a valid inference reference remains unsatisfied.
- No measurement, Claim, Qualification, network fetch, or trading execution is authorized.
- Section 8 approval checkbox remains unchecked; no approver has signed.
- Reconsideration requires either (a) a genuine inference artifact reference with documented
  semantics and traceability to the same run/dataset, or (b) an explicit, documented human
  decision changing the field''s contract semantics following appropriate contract review.
- Option (b) is NOT approved and is NOT permission to bypass existing validation.

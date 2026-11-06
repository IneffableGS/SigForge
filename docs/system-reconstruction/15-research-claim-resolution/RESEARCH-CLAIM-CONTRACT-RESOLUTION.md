# Research Claim Contract Resolution

Status: `RESEARCH CLAIM CONTRACT = BLOCKED`

> Report labels follow the anti-drift protocol: **FACT** is directly evidenced
> in current source/artifact or a tracked governance decision; **INFERENCE**
> follows from those facts; **UNKNOWN** is not established by the audited
> checkout; **BLOCKER** prevents a canonical transition.

## 1. Executive Result

- **FACT** — The real Binance Spot BTC/USDT 1h run and its persisted
  `AlphaEvidence` / `EvidenceIdentityV1` exist and were reloaded and
  remeasured in the preceding Research Evidence slice. The evidence is
  `RESEARCH_OOS_EDGE`, `sample_count=468`, `net_edge_bps=-15.945`, and
  `CI=[-26.075,-5.814]` bps. See the run-specific artifact and the preceding
  slice report (`data/research_runs/research-evidence-v1/evidence/store/123b1a57877f0b13e9bef113d739b25ccc2f36c8587e35f42f2a0f2f02e27403.json`;
  `docs/system-reconstruction/14-research-evidence/RESEARCH-EVIDENCE-VERTICAL-SLICE.md`,
  “Real Binance Evidence”).
- **FACT** — The Claim Plane consumes measured `ValidationEvidence` / IC
  observations and its current loader requires a panel, universe provenance,
  a factor binding, at least 10 symbols, at least 210 distinct timestamps, and
  4h panel spacing. Its policy additionally requires IC-based gates and
  qualifying OOS cycles (`src/sigforge/layer7_evolution/alpha/claim_evidence.py:38-39,89-90,172-220,256-301`;
  `src/sigforge/layer7_evolution/alpha/claim_policy.py:15-25`).
- **FACT** — The run’s measured artifact contains returns and edge statistics,
  not `ic_series`, and identifies a single-symbol 1h dataset. Its explicit
  `no_unit_lock.json` says no Research Unit LOCK exists; the carried hash is
  mechanical identity completeness only.
- **FACT** — An approved M2 handoff exists for
  `ResearchResult → ResearchEvidence → QualificationResult`, but it requires
  an explicit canonical `research_result_id`; it delegates to the existing
  Qualification producer and does not mint criterion PASS results
  (`docs/superpowers/specs/2026-09-22-m2-evidence-boundary-design.md:141-167,216-228`;
  `src/sigforge/contracts/research_evidence.py:23-54,116-156`;
  `src/sigforge/application/research_evidence_qualification.py:14-26,72-89`).
- **INFERENCE / DECISION** — This artifact cannot enter the existing Claim
  Plane without changing statistical meaning, nor the M2 canonical
  ResearchEvidence route without an explicit ResearchResult anchor and a
  qualifying unit. No approved contract authorizes a new Research Claim
  adapter or Claim bypass. Therefore:

  ```text
  Research Evidence → Claim: NOT_SUPPORTED (for this AlphaEvidence artifact)
  Claim status: NOT_APPLICABLE (no ClaimVerdict is produced; not FAILED)
  Qualification: NOT_ENTERED — BLOCKED
  STOP-08: TRIGGERED
  ```

- **FACT** — No implementation, synthetic data, threshold change, Claim status
  change, H03 change, downstream artifact, real order, or push was performed.

## 2. Baseline

- **FACT** — Audited checkout: branch `codex/research-evidence`,
  HEAD `505b440c6df30100b92f7f25764a44780ddfa38b`; working tree was clean at
  baseline. The preceding admission/evidence commits are `1c2b07b`
  (`feat(research): close canonical research admission binding`) and
  `d2c849e` (`feat(research): add canonical evidence production`).
- **FACT** — The preceding verification report is commit `505b440`
  (`docs(research): record evidence vertical slice verification`).
- **FACT** — Frozen Zone paths were zero-diff at baseline. `git status` showed
  no changes in `src/sigforge/layer5_execution/`, `core/config`,
  `core/secrets`, `src/sigforge/application/live_preflight.py`,
  `config/small_live`, or `config/soak_demo`.
- **FACT** — `docs/system-knowledge/README.md` and affected knowledge pages
  declare `VERIFIED_AT_HEAD 6068a87`; this is stale versus the audited HEAD.
  They were used for navigation only; claims below were verified against the
  current checkout’s source and artifacts (`docs/system-knowledge/README.md:3-13`;
  `docs/system-knowledge/12-research-run-and-measurement.md:3`;
  `docs/system-knowledge/13-evidence-and-claim.md:3`;
  `docs/system-knowledge/14-qualification-candidate.md:3`).
- **FACT** — The separate original checkout `D:\SigForge` is
  `master@1c2b07b` with extensive existing modified and untracked work. It was
  inspected read-only and left untouched; this report is committed only from
  the clean `codex/research-evidence` worktree.
- **UNKNOWN** — `D:\SigForge\docs\governance\2026-09-29-h03-v1-contract-freeze.md`
  is untracked in that original checkout and is absent from this audited
  branch. The file claims operator approval and says earlier BTC/USDT Spot
  H03 artifacts are historical-only; no matching Change Ledger entry was
  found. Its adoption/authority is therefore **UNKNOWN**, not silently treated
  as either canonical or irrelevant. The file points to commit `49c0181`,
  but the freeze document itself is not present in that commit’s tree.
- **FACT** — Latest Research Admission commit at baseline: `1c2b07b`.
  Latest Research Evidence implementation commit: `d2c849e`.

## 3. Claim Plane Audit

### Q1 — `ValidationEvidence` contract

- **FACT** — `ValidationEvidence` is a structured validation record with raw
  and normalized IC mean/IR, `sample_n`, gate status/judgment, `factor_id`
  and/or signal specification, optional `ic_series`, and separately optional
  `window_returns`. It is built from the scorecard and verdict by
  `from_validation`; it is not an `AlphaEvidence` wrapper
  (`src/sigforge/layer7_evolution/alpha/memory.py:45-83,102-130`).
- **FACT** — The record is persisted in `EvaluationLedger` as kind
  `alpha_validation` and reloaded from that ledger
  (`src/sigforge/layer7_evolution/alpha/memory.py:163-201`;
  `src/sigforge/layer7_evolution/ledger.py:24,37,57`).

### Q2 — Why factor/panel requirements exist

- **FACT** — The current `load_claim_evidence` implementation applies the
  ≥10-symbol / ≥210-timestamp check and 4h cadence check to the panel it
  loads; it also verifies evidence-to-panel `factor_id` and sample plausibility
  (`claim_evidence.py:38-39,172-220,256-301`).
- **FACT** — The admission requirement `req-h03-direct-v1` declares required
  provider `ccxt_ohlcv`, byte identity, monotonic ordering, provenance,
  sealed data, replay semantics, and no tolerated gaps. It does not declare
  factor IC, `factor_id`, a multi-symbol panel, 4h timestamps,
  `ValidationEvidence`, or `RESEARCH_OOS_EDGE`
  (`config/research/requirements.jsonl:1`).
- **FACT** — ADR-0513 separately freezes ≥10 symbols, ≥210 valid timestamps,
  ≥200 valid IC points, and 4h factor measurement as its factor-panel
  measurement acceptance/data-readiness requirements
  (`docs/adr/0513-real-factor-panel-measurement-acceptance.md:25-39,54-73`).
- **INFERENCE** — Thus 10/210/4h/factor binding are requirements of the
  existing factor-panel Claim input path (and its related factor measurement
  acceptance), not requirements encoded by this H03 direct data-admission
  requirement. They must not be generalized into a new AlphaEvidence mapping.

### Q3 — `evaluate_claim` statistical semantics

- **FACT** — `ClaimPolicy` freezes IC-oriented thresholds: at least 200 valid
  observations, IC-IR ≥0.30, hit rate ≥0.52, stability ≥0.60, 95% CI lower
  bound >0, and at least three OOS cycles
  (`claim_policy.py:15-25`).
- **FACT** — `evaluate_claim` loads evidence, resolves cycle provenance,
  evaluates per-window/cycle gates, and returns one `ClaimVerdict`; the
  adopted B2/B3 governance explicitly keeps that existing path authoritative
  (`claim_verdict.py:92-105,149-180,254-316`;
  `docs/governance/2026-09-research-qualification-and-planes.md:32-68,89-101`).
- **INFERENCE** — Its object is measured IC claim validity across frozen OOS
  cycles, not net edge in basis points computed from directional forward
  returns.

### Q4 — `EvaluationLedger` purpose

- **FACT** — `EvaluationLedger` is the existing append/read store. In this
  Claim path it stores `alpha_validation` records, including the trace needed
  for Claim evidence loading and resolution; `load_claim_evidence` is
  read-only and filters to measured records
  (`memory.py:163-201`; `claim_evidence.py:1-4,89-110,236-242`).
- **INFERENCE** — The existence of that shared ledger does not turn every
  measurement row into compatible Claim evidence; the typed payload and
  statistical fields still govern.

### Q5 — Claim Measurement identity

- **FACT** — No standalone canonical `ClaimMeasurement` contract was found
  in the searched `src/` and test surfaces. The existing row uses the
  `EvaluationLedger` trace ID and `ValidationEvidence` payload.
- **FACT** — VS-02C’s `claim/measurement.json` is a run-local adapter sidecar
  containing a trace, ledger filename, row count, and production time; it is
  not a canonical `ClaimMeasurement` contract
  (`src/sigforge/application/claim_plane_adapter.py:50-88`;
  `tests/test_vs02c_claim_plane.py:90-96`).

### Q6 — Claim Submission identity/binding

- **FACT** — `ClaimSubmission` is a frozen dataclass containing hypothesis,
  claim type, cutoff/window, universe version and fingerprint, panel path,
  optional label/cycle references, window size, and seed. It defines no
  content-addressed identity/fingerprint. VS-02C writes ResearchRun and
  dataset references into its sidecar JSON, not into the dataclass
  (`claim_evidence.py:43-59`; `claim_plane_adapter.py:167-198`).

### Q7–Q8 — Claim Verdict and statuses

- **FACT** — `ClaimVerdict.status` is one of `CLAIMED`, `NOT_CLAIMED`,
  `INSUFFICIENT`, or `FALSIFIED`; `ClaimVerdict` is an audit result, not
  qualification or authority (`claim_verdict.py:52,62-90`).
- **FACT** — Loader/cycle insufficiency yields `INSUFFICIENT`; missing cycle
  provenance or failed positive gates yields `NOT_CLAIMED`; all-window
  falsification yields `FALSIFIED`; the AND gates passing with evidence yields
  `CLAIMED` (`claim_verdict.py:116-164,180-200,254-316`).
- **FACT** — There is no `NOT_APPLICABLE` status in `ClaimVerdict`.
  `NOT_APPLICABLE` below is a boundary disposition for this evidence, not a
  fifth Claim status or a failed claim.

### Q9–Q10 — Qualification consumer and direct route

- **FACT** — `QualificationResult` binds Research Unit identity/lock,
  hypothesis, evaluation contract, Claim verdict fingerprint/status,
  criterion artifacts/results, evidence references, and producer. The
  existing producer hash-verifies OOS, robustness, replication, and
  multiplicity artifacts; missing artifacts become `NOT_RUN`, mismatches
  `FAIL`; its `QUALIFIED` rule requires `CLAIMED`, all four PASS, and a lock
  (`qualification_result.py:58-76`;
  `qualification_result_producer.py:39-98`).
- **FACT** — B2 governance requires Research Qualification to reference the
  authoritative Claim Plane result when judging an alpha claim. It states
  Qualification is not an alias for ClaimVerdict and ClaimVerdict alone
  cannot make Candidate or Certification
  (`2026-09-research-qualification-and-planes.md:32-68`).
- **FACT** — M2 provides a ResearchEvidence provenance handoff to the
  existing qualification producer. It is not an alternate producer that
  manufactures criterion PASS or bypasses Claim for claim-bearing
  qualification (`research_evidence_qualification.py:72-89`;
  `2026-09-22-m2-evidence-boundary-design.md:141-167`).
- **FACT** — The schema permits `claim_status="NOT_APPLICABLE"`, but
  `build_qualification_result` currently accepts only the four ClaimVerdict
  statuses. The measurement-only plane instead has a separate contract and
  producer (`qualification_result.py:68`;
  `qualification_result_producer.py:88-98`;
  `measurement_qualification_result.py:1-20`).
- **UNKNOWN / GAP** — Whether the producer’s narrower accepted status list
  relative to the result model is intentional for non-claim cases is not
  stated in an adopted decision. No status or producer behavior was changed.

## 4. Research Evidence Audit

### Q11–Q12 — `AlphaEvidence` and `RESEARCH_OOS_EDGE`

- **FACT** — `AlphaEvidence` is a measured edge envelope: `edge_bps`,
  gross/net edge, TCA, CI bounds, sample count, evidence gate/type, and
  provenance (`src/sigforge/layer7_evolution/alpha/evidence_envelope.py:8-28`).
- **FACT** — The current canonical Research Evidence measurement declares
  `RESEARCH_OOS_EDGE` and runs the H03 moving-average rule on OOS bars before
  calling the existing measured-edge calculation and `validate_alpha_evidence`
  (`canonical_research_measurement.py:44,136-169`;
  `evidence_validation.py:47-79,119-149`).
- **FACT** — This is an OOS directional-return measurement type, not an IC
  series type.

### Q13–Q16 — Returns, net edge, CI, and sample count

- **FACT** — For this run, `record.window_returns` contains the 468 long-signal
  forward returns as fractional returns, and `sample_n=468`; `window_returns_source`
  is the exact dataset reference. The artifact declares horizon 6 bars.
- **FACT** — `compute_measured_edge` converts measured returns to bps, computes
  mean return minus cost, uses sample standard deviation divided by
  `sqrt(n)` for standard error, and bounds CI as edge ± `1.96 × SE`
  (`evidence_pipeline.py:298-320,323`;
  `canonical_research_measurement.py:136-169`).
- **FACT** — The persisted evidence records gross edge `1.055` bps, TCA
  `17.0` bps, net edge `-15.945` bps, CI `[-26.075,-5.814]` bps,
  `sample_count=468`, and `evidence_type=RESEARCH_OOS_EDGE`
  (the run-specific AlphaEvidence artifact cited in §1).
- **INFERENCE** — `sample_n` here counts selected directional forward-return
  samples; it is not a count of cross-sectional IC observations or panel
  timestamps.

### Q17–Q18 — Qualification purpose and criterion artifacts

- **FACT** — The stored `AlphaEvidence` is a measurement artifact persisted
  under `EvidenceIdentityV1`; it does not itself create Claim or
  Qualification results (`canonical_research_evidence.py:96-160`;
  `alpha_evidence_store.py:53-130`).
- **FACT** — M2’s distinct `ResearchEvidence` contract is a projection of a
  canonical `ResearchResult`; its mandatory fields include
  `research_result_id`/fingerprint, run/unit/hypothesis, dataset identity,
  validation provenance, returns and edge metrics
  (`research_evidence.py:23-54,116-156`).
- **FACT** — The exact AlphaEvidence artifact/run has no
  `research_result_id` anchor or canonical `ResearchEvidence` record.
  The lossless migration adapter requires an explicit result ID, resolves it
  in `ResearchResultStore`, and checks trace, hypothesis, source, sample
  count, and metrics (`legacy_alpha_evidence_adapter.py:13-67`;
  M2 design §10, lines 216-228).
- **FACT** — Qualification’s OOS / robustness / replication / multiplicity
  files are independently integrity-checked criterion artifacts. M2
  ResearchEvidence can supply provenance/input refs only; it cannot set these
  criteria to PASS or directly create `QUALIFIED`
  (`qualification_result_producer.py:55-98`;
  M2 design §6, lines 141-167).
- **INFERENCE** — For claim-bearing alpha qualification, the four criteria
  do not replace the authoritative Claim Verdict; raw `AlphaEvidence` is
  neither the Claim Verdict nor a substitute for these criterion artifacts.

## 5. Semantic Comparison and Responsibility Matrix

| Object | Plane / owner | Purpose and binding | This run |
|---|---|---|---|
| `AlphaEvidence` | **FACT** — Research measurement; `validate_alpha_evidence` / canonical evidence producer | **FACT** — OOS directional returns → edge/TCA/CI; persisted with `EvidenceIdentityV1` against run | **FACT** — Present; negative net edge |
| `ValidationEvidence` | **FACT** — Existing alpha validation / Claim input | **FACT** — IC summary and optional `ic_series`, `factor_id`, measured provenance; stored as `alpha_validation` in `EvaluationLedger` | **FACT** — Not present as IC evidence |
| `ClaimMeasurement` | **FACT** — No separate canonical owner found in searched source/tests | **FACT** — VS-02C has only a local `measurement.json` sidecar | **FACT** — No canonical object |
| `ClaimSubmission` | **FACT** — Claim audit request; `load_claim_evidence` / `evaluate_claim` | **FACT** — Frozen request over hypothesis, universe, panel, cutoff, and optional cycle/label inputs; not a ResearchRun identity | **FACT** — Not entered |
| `ClaimVerdict` | **FACT** — Claim Plane; `evaluate_claim` | **FACT** — IC/OOS-cycle statistical audit with four Claim statuses | **FACT** — Not entered; disposition N/A |
| `ResearchEvidence` | **FACT** — M2 Research Evidence; canonical ResearchResult projection | **FACT** — Explicit ResearchResult anchor plus run/unit/dataset/procedure/provenance | **FACT** — Absent for this run |
| `QualificationResult` | **FACT** — Qualification Plane; `build_qualification_result` | **FACT** — Joins Claim status/fingerprint, locked unit, four verified criteria, and evidence refs | **FACT** — Not entered; prerequisites missing |

- **INFERENCE** — The current Claim implementation is an IC/factor-panel
  validation subsystem for this route, not a generic “any Research measurement
  becomes Claim” layer. That conclusion follows from the input schema, loader
  checks, IC policy, and adopted B2 governance; it is not based on names alone.
- **FACT** — No mapping preserves the statistic while feeding this run’s
  `window_returns`/net-edge/CI into the Claim loader’s IC fields. Mapping those
  fields to `ic_series`, inventing a factor ID, or manufacturing a panel would
  violate the current contracts and the task’s explicit prohibitions.
- **FACT** — Existing VS-02C code does not establish a valid mapping: it stamps
  adapter constant `ma-crossover-h03` into an `alpha_validation` payload and
  its run-panel helper assembles a single-symbol panel; its Claim path also
  requires the universe artifact (`claim_plane_adapter.py:25,50-88,91-156,200-223`).
  This report does not adopt or extend that adapter.

## 6. Governance Evidence

- **FACT — B2/B3 adopted.** Research Qualification must reference the
  authoritative Claim result for alpha claim semantics; Claim thresholds and
  Certification sample requirements remain separate
  (`docs/governance/2026-09-research-qualification-and-planes.md:1-7,32-68,87-101`).
- **FACT — Existing Claim authority.** ADR-0514 defines Claim as an
  independent gross-IC validity gate, with frozen OOS/cycle and AND-gate
  requirements; ADR-0513 defines its factor-panel measurement acceptance
  constraints and prohibits synthetic/padded panel evidence
  (`docs/adr/0514-alpha-validity-claim-gate.md`, “Frozen Decisions” and
  “Decision Closure Record”; `docs/adr/0513-real-factor-panel-measurement-acceptance.md:54-73,93-108`).
- **FACT — M2 approved/closed.** Research-only `ResearchEvidence` may hand off
  to the existing `QualificationResult` producer, but requires explicit
  `research_result_id`; old AlphaEvidence cannot be renamed or inferred into
  that contract. Candidate-bound EvidencePackage and Certification stay
  separate (`docs/governance/2026-09-22-m2-evidence-boundary-decision.md:1-26`;
  `docs/governance/2026-09-23-m2-evidence-boundary-closure-human-gate.md:10-43`;
  `docs/superpowers/specs/2026-09-22-m2-evidence-boundary-design.md:216-228`).
- **FACT — Measurement-only decision is inapplicable.** It applies only to
  units whose immutable admission `claim_boundary` is measurement-only and
  explicitly excludes claim-bearing units. This H03 direct artifact has no
  Research Unit LOCK and no measurement-only boundary (`2026-09-26-measurement-only-qualification-decision.md:11-24,50-72`;
  `data/research_runs/research-evidence-v1/no_unit_lock.json`).
- **FACT — H03 direct admission scope.** The tracked H03 requirement is
  provider/replay/data-integrity admission, not an IC or panel contract
  (`config/research/requirements.jsonl:1`).
- **UNKNOWN — H03 v1 freeze authority.** The separate untracked freeze in
  `D:\SigForge` says H03 v1 is SOLUSDT Binance Futures, 1h, event LONG/SHORT,
  horizon 9, and bars prior BTC Spot / horizon-6 H03 artifacts as historical
  only (`D:\SigForge\docs\governance\2026-09-29-h03-v1-contract-freeze.md:15-30,67-82,112-160`).
  Because that file is untracked, absent from this audited branch, and has no
  Change Ledger entry, its approval/effective date for this artifact cannot be
  established here. If adopted, it is an additional direct exclusion; if not,
  it still must not be silently ignored in a later H03 migration.
- **FACT** — No tracked governance decision found in this audited checkout
  authorizes `RESEARCH_OOS_EDGE` / AlphaEvidence to become IC Claim evidence,
  authorizes new Research Claim semantics, or permits Qualification to bypass
  the adopted B2 Claim requirement.

## 7. Contract Decision

```text
Research Evidence → Claim = NOT_SUPPORTED (for the inspected AlphaEvidence)
ResearchEvidence → QualificationResult = EXISTS, but not eligible for this artifact as-is
Qualification via direct AlphaEvidence → Criterion → Qualification = NOT ESTABLISHED
Overall contract resolution = BLOCKED / STOP-08
```

- **FACT** — The M2 ResearchEvidence-to-Qualification handoff exists in code
  and governance, but the inspected AlphaEvidence has no explicit
  ResearchResult anchor, has no locked Research Unit, and the handoff still
  delegates status logic to the existing Qualification producer.
- **INFERENCE** — Option C is not established as a usable direct bypass for
  this exact artifact. A distinct ResearchEvidence-to-Qualification
  provenance route exists, but its current contract does not authorize
  turning this AlphaEvidence into qualifying criteria or removing the
  claim-bearing B2 requirement.
- **DECISION** — Do not create `ResearchClaim`,
  `ResearchClaimMeasurement`, `ResearchClaimVerdict`, a new identity
  namespace, a new Human Gate, or an AlphaEvidence-to-IC adapter. `Claim` is
  `NOT_APPLICABLE` to this measurement object; it is not a failed verdict.
- **BLOCKER** — Further routing requires governance to resolve whether the
  H03 v1 freeze in the original dirty checkout is effective, and to authorize
  the intended claim-bearing vs measurement-only boundary if a future unit is
  to differ. This task does not assume or create that authority.

## 8. Implementation

- **FACT** — No source, contract, test, threshold, config, identity, artifact,
  or governance file was changed.
- **FACT** — Phase C was not entered because Phase B hit STOP-08: no approved
  authority exists for a new Research Claim semantic or bypass, while the
  current artifact does not satisfy the existing IC Claim or M2 ResearchEvidence
  input contracts.
- **FACT** — No forbidden mappings, synthetic IC/panel, fake factor ID,
  padding, threshold changes, new Human Gate, Frozen Zone changes, Candidate,
  Certification, or Execution work were performed.

## 9. Tests

- **FACT — Existing-contract focused subset:** 99 passed, 0 failed, 2
  skipped. Command covered Research Admission, ResearchRun store,
  Research Evidence vertical slice, Claim policy/guards, QualificationResult,
  M2 ResearchEvidence/provenance/qualification, and M2 evidence boundary.
- **FACT — Combined audit/contract suite:** 119 passed, 37 failed, 2
  skipped across:
  `test_research_admission_contract.py`,
  `test_hg13_research_run_store.py`,
  `test_research_evidence_vertical_slice.py`,
  `test_claim_policy.py`,
  `test_phase12_claim_guards.py`,
  `test_vs02c_claim_plane.py`,
  `test_qualification_result.py`,
  `test_m2_research_evidence.py`,
  `test_m2_research_evidence_provenance.py`,
  `test_m2_research_evidence_qualification.py`,
  `test_m2_evidence_boundary.py`,
  `test_measurement_qualification.py`.
- **FACT** — Every failing case in `test_vs02c_claim_plane.py` stops at
  `CLAIM_UNIVERSE_MISSING` because `data/universe/binance_spot_v1.json` is
  absent in this checkout. The measurement-only failures include
  `DATASET_IDENTITY_BINDING_MISMATCH` in test-chain setup and two byte-for-byte
  CRLF/LF threshold/aggregate fixture comparisons. These failures are
  recorded, not repaired, because they are outside the authorized scope.
- **FACT** — Full `pytest`: **NOT RUN**. No new tests were added because no
  implementation path was justified.
- **INFERENCE** — Passing the 99-test subset verifies those existing code
  paths only; it does not establish governance authority or runtime
  qualification for this artifact.

## 10. Provenance

```text
Binance public historical OHLCV
  → DatasetIdentity
  → ReplayManifest
  → ResearchDataAdmission (ELIGIBLE; req-h03-direct-v1)
  → ResearchRun
  → AlphaEvidence (RESEARCH_OOS_EDGE)
  → EvidenceIdentityV1
  → append-only AlphaEvidence store / verified reload
  → [Claim: NOT_APPLICABLE; no ClaimVerdict]
  → [QualificationResult: NOT_ENTERED / BLOCKED]
  → Candidate / EvidencePackage / Certification / Production / Execution: NOT ENTERED
```

- **FACT** — Dataset reference:
  `binance-spot-btcusdt-1h-1787104800000-1790701200000`; dataset logical
  identity `aa16d5b5e9af193dc0892d6b108da88d9d11dde8a9b1ba9748cc5c151fa8388e`;
  provider `ccxt_ohlcv`; Binance Spot public; BTC/USDT; 1h; 1000 bars.
- **FACT** — Admission is `ELIGIBLE` for `req-h03-direct-v1`; the run is
  `9d00265bb5de9d6878c8f64cae0f518931b8a5a0556b571be824e2c1bda8c166`;
  EvidenceIdentity is
  `123b1a57877f0b13e9bef113d739b25ccc2f36c8587e35f42f2a0f2f02e27403`.
- **FACT** — `no_unit_lock.json` explicitly declares no Research Unit LOCK.
  Run `lock_sha256` / identity fields do not convert that declaration into a
  unit lock. Run sequence has zero economic samples.
- **FACT** — The AlphaEvidence artifact and identity are stored and verified;
  there is no run-specific ClaimVerdict, QualificationResult, criterion
  artifact set, Candidate, EvidencePackage, CertificationDecision, or
  execution truth in this slice.

## 11. Full Mainline Audit

**Scope:** static owner/contract/store/consumer inspection plus exact
run-specific artifact inspection. Only the path through Evidence was exercised
with real data in the prior slice. No downstream runtime was invoked here.

| Stage | Producer / contract / validator / store / consumer | Real evidence and status |
|---|---|---|
| ResearchIntent → ResearchRequirement | **FACT** — `canonical_research_entry` resolves the intent against the registered requirement (`canonical_research_entry.py:55,145`); requirement file is `config/research/requirements.jsonl`; intent validation is `_validate_intent` (`canonical_research_entry.py:107`) | **FACT** — PASS for `req-h03-direct-v1`; its rule is data/replay admission, not Claim statistics |
| DatasetIdentity → ReplayManifest → ResearchDataAdmission | **FACT** — Dataset identity builder/verifier (`dataset_manifest.py:50,83`), L1 `ReplayManifest` / `ResearchDataAdmission` contracts (`l1_replay_manifest.py:28`; `l1_eligibility.py:92`); explicit artifacts are persisted under the run root and checked by canonical run resolution | **FACT** — PASS; real Binance public OHLCV and explicit refs were inspected |
| ResearchRun | **FACT** — `ResearchRun` contract (`research_run.py:123`); `ResearchRunStore` plus `verify_run_binding` / save / reload (`research_run_store.py:41,200,265,335`); canonical evidence producer reloads it (`canonical_research_evidence.py:96`) | **FACT** — PASS; run ID and provenance match the stored artifact |
| AlphaEvidence → EvidenceIdentityV1 | **FACT** — `measure_admitted_run` + `validate_alpha_evidence`; `AlphaEvidenceStore` persists identity with evidence, revalidates it, and remeasures against bound local dataset (`canonical_research_evidence.py:96`; `alpha_evidence_store.py:53,116,159`; `evidence_identity.py:22`) | **FACT** — PASS; real measured evidence and identity are present; net edge is negative |
| Claim | **FACT** — `load_claim_evidence` / `evaluate_claim`; `EvaluationLedger` stores measured `ValidationEvidence`; universe/panel/trace/cycle gates validate inputs; Qualification is a downstream consumer (`claim_evidence.py:43,89,256`; `claim_verdict.py:92`; `ledger.py:24,37`) | **FACT** — NOT_ENTERED for this real artifact; its return series is not IC evidence. Existing VS-02C adapter tests also fail closed on missing universe data |
| QualificationResult | **FACT** — `build_qualification_result`; hashes the four criterion artifacts and binds Claim fingerprint/status + unit identity/lock; canonical contract/store/verifier are in `qualification_result.py`, `qualification_result_store.py`, and `qualification_result_verifier.py` (`qualification_result_producer.py:39`) | **FACT** — NOT_ENTERED / BLOCKED; this run has no unit LOCK, ClaimVerdict, or criterion artifact set |
| Candidate | **FACT** — `form_candidate` consumes a persisted, verified `QUALIFIED` QualificationResult plus matching EvidenceIdentity and strategy definition; Candidate contract is `candidate.py:19` (`candidate_formation.py:20`) | **FACT** — NOT_ENTERED; no qualifying result exists |
| EvidencePackage | **FACT** — Candidate-bound `EvidencePackage` contract/producer bind candidate/evidence/qualification references (`evidence_package.py:50,58`; `evidence_package_producer.py:16`); consumed by Certification | **FACT** — NOT_ENTERED; no Candidate or package exists |
| Certification | **FACT** — `CertificationDecision` contract / canonical certification path and governance checks consume the candidate-bound package and qualification references (`certification_decision.py:13`; `canonical_certification_path.py:125`); Production Strategy Authority is downstream | **FACT** — NOT_ENTERED; not runtime-tested in this slice |
| ProductionStrategyAuthority → StrategyDecision → D7 → TradeIntent | **FACT** — Existing authority/decision/intent producers and contracts own these stages (`production_strategy_authority.py:30,86`; `production_strategy_decision.py:33`; `intent.py:54`); intent enters the C06/C07/C08/OMS execution chain only through the canonical production path | **FACT** — NOT_ENTERED; no downstream identity or decision artifact was created or consumed |
| C06 → C07 → C08 → OMS → Binance | **FACT** — Existing execution contracts/validators and OMS own intent validation, governance, and venue submission (`c08_execution_classification.py`; `oms.py:556`); Frozen Zone remained untouched | **FACT** — Execution ZERO; no order or venue call occurred |
| ExecutionTruth → EconomicSample → Evaluation → Evolution | **FACT** — Post-trade closure and economic-sample contract are implemented in `post_trade_closure.py:36` and `economic_sample.py:38`; EvaluationLedger/evolution consumers require actual execution outcomes (`ledger.py:24,37`) | **FACT** — NOT_ENTERED / ZERO; no fill, execution truth, or economic sample exists for this run |

- **FACT** — This is not a claim that all downstream runtime paths were
  exercised. Candidate and later stages above are marked NOT_ENTERED; their
  current implementation/ownership was reviewed statically only.
- **FACT** — No legacy Claim bypass or synthetic artifact was created by this
  task.
- **UNKNOWN** — No live runtime query was performed to establish whether
  unrelated downstream artifacts exist outside this ResearchRun’s artifact
  root.

## 12. Git Commits

- `1c2b07b` — `feat(research): close canonical research admission binding`
- `d2c849e` — `feat(research): add canonical evidence production`
- `505b440` — `docs(research): record evidence vertical slice verification`
- This report is the only file in the resolution checkpoint and is committed
  as `docs(research): record claim contract resolution`.
- **FACT** — No implementation or separate test commit was created; no push
  was performed.

## 13. Remaining Blocker

- **BLOCKER** — No approved governance decision authorizes this
  `RESEARCH_OOS_EDGE` AlphaEvidence to enter the IC Claim Plane or establishes
  a direct AlphaEvidence-to-Qualification criterion contract.
- **BLOCKER** — The exact run has no canonical ResearchResult anchor, no
  Research Unit LOCK, and no run-bound OOS/robustness/replication/multiplicity
  criterion artifacts.
- **UNKNOWN** — The H03 v1 freeze/amendment in the original checkout has
  unverified adoption/Change Ledger provenance. If effective, the freeze
  explicitly makes this BTC Spot / horizon-6 evidence historical-only.
- **NEXT AUTHORITY NEEDED** — A governance owner must resolve the H03 freeze’s
  effective status and, if the intended route differs from the adopted B2/M2
  contracts, authorize the specific claim-bearing or measurement-only
  qualification boundary. Until then, do not implement an adapter or enter
  Qualification.

## 14. Final Verdict

```text
RESEARCH CLAIM CONTRACT = BLOCKED

Research Evidence: PASS
Claim: NOT_SUPPORTED for this AlphaEvidence; status NOT_APPLICABLE (no verdict)
Qualification: NOT_ENTERED / BLOCKED
Candidate: NOT_ENTERED
Certification: NOT_ENTERED
Execution: ZERO
Frozen Zone: ZERO-DIFF
Implementation: NONE
Full pytest: NOT RUN
Push: NOT DONE
```

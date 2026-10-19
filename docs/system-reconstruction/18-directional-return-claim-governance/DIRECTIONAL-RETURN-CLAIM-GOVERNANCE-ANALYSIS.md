# Directional Return Claim Governance Analysis

> Read-only governance and architecture analysis against repository HEAD
> `1c2b07bc8df15120452469f19beca3a50f01e157` (branch `master`).
> This report is the only deliverable created for this task. It does not adopt
> worktree-only material, change policy, or authorize implementation.

Evidence-status convention: **FACT / HEAD** means verified in the committed
tree; **WORKTREE-ONLY / DRAFT** means present locally but not adopted;
**UNKNOWN** means the repository does not establish the claim; **CONFLICTED**
means current code and adopted governance do not align; **INFERENCE /
PROPOSAL** is analysis or recommendation, not a Human decision.

## 1. Executive Summary

`RESEARCH_OOS_EDGE` is a Research-plane measurement type. Its directional
forward-return samples, cost-adjusted edge, and confidence interval are not the
IC series consumed by the current Claim Plane and do not become a Claim Verdict
merely because the values can be wrapped in a shared qualification contract.
The existing IC route is specifically bound to measured `alpha_validation`
rows, `ValidationEvidence.ic_series`, panel/factor provenance, and cycle-based
IC evaluation (`claim_evidence.py:89-95, 172-221`;
`claim_verdict.py:92-103, 143-175, 272-328`).

The repository also contains Event Qualification (EVQ) code that computes
directional return statistics and constructs a `QualificationResult` with
`claim_status="NOT_APPLICABLE"`. That proves a code path exists, not that it
has governance authority. The code accepts raw return arrays and caller-supplied
identity strings; it does not resolve canonical ResearchEvidence, verify a
Research Unit Admission/LOCK, or establish an OOS boundary. Its criterion labels
also overstate their current semantics: SHORT is called replication, evaluation
of both directions is called multiplicity PASS, and recording a stability
diagnostic becomes robustness PASS.

Adopted governance does not authorize this route. B2 requires Research
Qualification to reference the authoritative Claim Plane when judging an
alpha-claim proposition; B3 keeps Claim’s `200 IC observations × 3 cycles`
separate from Certification’s `n >= 50`. Adopted measurement-only OPTION A
applies only to units admitted with an immutable measurement-only
`claim_boundary`; it expressly excludes claim-bearing units and does not
authorize an alpha/directional claim.

Recommendation: architect for a minimal typed Claim Plane containing the
existing IC type and, only after Human approval, a Directional Return type with
its own statistical contract. Do not implement it yet. Today the only
governance-authorized path for an alpha claim is the existing IC route; the
H03-like directional result must remain a research measurement pending decisions
on the claim modality, its statistical contract, and H03’s identity/lineage.
This is an **INFERENCE / PROPOSAL**, not approval.

## 2. Current System Truth

| Stage | Current owner / contract | What it establishes | Boundary relevant here |
|---|---|---|---|
| Dataset and replay | `DatasetIdentity`, L1 admission, `ReplayManifest`; canonical entry and ResearchRun binding | Dataset bytes/metadata and replay/admission provenance | An eligible data admission does not freeze a strategy’s claim semantics. H03’s committed requirement references `H03-direct-no-unit`, not an admitted Research Unit (`config/research/requirements.jsonl:1`). |
| ResearchRun | `ResearchRun` contract and `ResearchRunStore` | Run/data/hypothesis/unit references and sequence identity | A run ID is not a Research Unit LOCK or a decision approving a research claim. |
| Research measurement | `canonical_research_measurement.py` and `evidence_pipeline.py` | Measured OOS return/edge statistics under the supplied measurement protocol | The result is measurement evidence, not automatically a Claim or Qualification. |
| Research evidence | `AlphaEvidence` / `EvidenceIdentityV1`; separately, `ResearchEvidence` is an immutable projection of `ResearchResult` (`contracts/research_evidence.py:23-56, 122-159`) | Evidence type, measured values, provenance and identity bindings | Neither contract converts directional returns into IC. |
| IC Claim | `ValidationEvidence` loaded from measured `EvaluationLedger` `alpha_validation` rows; `ClaimSubmission`; `evaluate_claim` | Cycle-based IC Claim Verdict | Existing submission types and loader require the IC/panel/factor path; no directional-return claim type exists. |
| Qualification | `QualificationResult` and `build_qualification_result` | Unit-level aggregate over Claim status and four criterion results | The normal producer requires `CLAIMED` for `QUALIFIED`; EVQ directly constructs a result with `NOT_APPLICABLE`, exposing contract drift. |
| Candidate | `form_candidate` plus persisted qualification and evidence identity | Candidate formation with unit, hypothesis, strategy-definition, and evidence-identity binding | `QUALIFIED` alone is insufficient; the current contract has no qualification-plane/type discriminator. |
| EvidencePackage / Certification | `EvidencePackage`, `evaluate_certification`, `EvidencePackage` binding | Mechanically checked package and CertificationDecision | Certification’s economic threshold and type check are not a Research Claim contract. |
| Production authority and execution | Production Strategy Authority and the downstream StrategyDecision/TradeIntent/Policy/Risk/HITL/OMS/venue path | Separately governed production permission and execution truth | No research return, Claim, Qualification, or Candidate alone authorizes execution. |

The high-level separation is consistent with the adopted B2/B3 governance
(`docs/governance/2026-09-research-qualification-and-planes.md`, §§2–4), the
Research Unit Admission Contract v1 (§§1–2, 8, 11), the development roadmap
(PHASE C–F), and the system-knowledge plane boundary (`docs/system-knowledge/41-research-to-production-boundary.md`).
Knowledge documents identify themselves as verified at an older HEAD
(`6068a87`); their architecture statements were treated as navigation and
checked against current HEAD sources where relevant.

### Canonical chain trace (FACT / HEAD)

The system has related but non-identical evidence routes: run-root
`RESEARCH_OOS_EDGE` / `AlphaEvidence`, ledger-backed `alpha_validation` /
`ValidationEvidence` used by the IC Claim loader, and the
`ResearchResult` / `ResearchEvidence` projection. HEAD does not establish a
canonical bridge from the run-root `RESEARCH_OOS_EDGE` artifact into the
EvaluationLedger rows consumed by the IC Claim loader.

| Layer | Producer and contract | Validation and persistence | Consumer, identity, and provenance |
|---|---|---|---|
| Dataset | `canonical_research_entry`; `DatasetIdentity` (`canonical_research_entry.py:295-449`; `dataset_identity.py:83-165`) | `verify_dataset_identity`; dataset files and manifest under the run root | Replay/run builders; byte-manifest `dataset_sha256` plus logical `dataset_identity_fingerprint`, dataset ref and declared window |
| ReplayManifest | `build_entry_run`; `ReplayManifest` (`canonical_research_entry.py:320-338`; `l1_replay_manifest.py:28`) | Contract validation when reloaded; `replay_manifest.json` | Canonical ResearchRun builder; replay ref binds dataset ref, byte/logical dataset identities, provider, normalization, clock and local source |
| ResearchRun | `build_canonical_research_run` / `build_research_run`; `ResearchRun` (`hg13_research_run_builder.py:111-239`; `research_run.py:123-261`) | `verify_run_binding`; `ResearchRunStore` | Measurement and result adapters; content-derived ID binds run kind, unit ref/lock hash, dataset identity, hypothesis mapping, economic unit version and execution model; run fingerprint additionally binds sequence fingerprint. L1 data admission is distinct from RU Admission/LOCK |
| ResearchResult | `research_result_from_validation_run` or `research_result_from_economic_measurement`; `ResearchResult` (`research_result_adapter.py:51-199, 247-326`; `research_result.py:22-170`) | `ResearchResultStore` (`research_result_store.py:20-132`) validates schema/content ID and can cross-check its ResearchRun | ResearchEvidence builder and qualification adapters; identity includes run, unit, hypothesis, dataset, traces, contract, measurement status and metrics |
| ResearchEvidence | `ResearchEvidence.from_research_result`; `ResearchEvidence` (`research_evidence.py:23-159`) | `ResearchEvidenceStore` (`research_evidence_store.py:19-105`); the companion `verify_research_evidence_for_qualification` checks provenance when explicitly invoked (`research_evidence_qualification.py:15-69`) | `build_qualification_from_research_evidence` only attaches ResearchEvidence/ResearchResult refs and delegates all Claim/Qualification semantics to `build_qualification_result` with caller-supplied `qualification_kwargs` (`research_evidence_qualification.py:72-89`); the builder does not itself invoke the verifier or provide a standalone ResearchEvidence-to-Claim route |
| AlphaEvidence (`RESEARCH_OOS_EDGE`) | `canonical_research_measurement.build_evidence` validates a run-owned measured record and builds `EvidenceIdentityV1` (`canonical_research_measurement.py:133-177`) | `measure_admitted_run` writes `evidence/alpha_evidence.json` and `evidence_identity.json` under the run root (`canonical_research_measurement.py:352-384`); this path does not append the record to `EvaluationLedger` | The run orchestrator receives `MeasurementResult`; the report found no canonical bridge from this run-root artifact into the IC Claim loader. Its identity binds run, sequence, unit/lock, dataset, hypothesis, evidence type, horizon, sample count, and trace |
| ValidationEvidence | `_evidence_from_payload`; `ValidationEvidence` (`memory.py:184-234`) | Independently read from measured `alpha_validation` rows in `EvaluationLedger`; `load_claim_evidence` checks those rows and trace resolvability (`claim_evidence.py:89-233`) | `evaluate_claim`; `ic_series`, hypothesis, factor, timestamps, trace and panel/universe provenance—not directional `window_returns` as IC. The VS-02B orchestrator explicitly records `claim_insufficiency.json` with `claim_plane_not_integrated` rather than evaluating Claim against its run-owned evidence (`research_foundation_run.py:185-216`) |
| Claim | `ClaimSubmission` → `evaluate_claim` → `ClaimVerdict` (`claim_evidence.py:42-60`; `claim_verdict.py:61-103`) | `load_claim_evidence`, cycle resolution/partition and claim guards; optional frozen submission/report artifacts | Qualification adapter; verdict has cycle/window summaries and a provenance fingerprint. Current Claim type vocabulary and evidence loader are IC/panel-oriented |
| Qualification | `build_qualification_result`; `QualificationResult` (`qualification_result_producer.py:39-115`; `qualification_result.py:58-133`) | `verify_qualification_result` / reference verifier; append-only `QualificationResultStore` | Candidate formation and certification package; result ID binds RU identity/LOCK, hypothesis, evaluation contract, Claim status/fingerprint, criterion results/artifacts and evidence refs |
| Candidate | `form_candidate`; `Candidate` (`candidate_formation.py:20-72`) | Verifies the persisted Qualified result and bindings supplied by the caller | Candidate lifecycle / package producer; carries RU/LOCK, hypothesis, strategy version and `EvidenceIdentityV1` identity |
| EvidencePackage | `EvidencePackageProducer` / canonical package builder; `EvidencePackage` (`evidence_package_producer.py`; `evidence_package.py:50-239`) | Model-derived mechanical checks and canonical binding verifier; package can be saved as an artifact | `evaluate_evidence_package`; package fingerprint binds measured returns, traces, dataset, qualification ref, candidate and research identities |
| Certification | `evaluate_evidence_package` → `evaluate_certification`; `CertificationDecision` (`research_certification.py:58-395`; `certification_decision.py:13-75`) | `DecisionStore` checks canonical schema and fingerprints; `verify_canonical_economic_binding` establishes the economic-binding precondition | Production Strategy Authority; decision ID/fingerprint binds candidate, run, hypothesis, package fingerprint, decision and criteria |
| Production Authority | `ProductionStrategyAuthority.grant` / `.resolve`; registry record (`production_strategy_authority.py:30-126`) | Validates certified decision, identity and explicit human grant actor; registry resolves active authority | StrategyDecision → TradeIntent and execution chain; authority is separate from research qualification and Certification |

These symbols identify contracts and implemented routes; their existence alone
does not prove every route is live or that every local artifact entered it. For
H03 specifically, the ignored local runs do not have a verified RU
Admission/LOCK.

Baseline:

- Branch: `master`
- HEAD: `1c2b07bc8df15120452469f19beca3a50f01e157`
- Latest HEAD commit: `feat(research): close canonical research admission binding`
- Last five HEAD commits: `1c2b07b` canonical research admission binding;
  `da74a1f` EVQ downstream compatibility test; `513d738` EVQ producer;
  `599bb34` EVQ verdict aggregation; `660f12e` EVQ directional statistics.
- The worktree was already dirty before this report: 12 tracked files modified,
  numerous untracked reconstruction/governance/H03 files, and ignored local
  `data/` run artifacts. Existing changes are not adopted by this analysis.
- No code or governance tests were run; this is a read-only analysis. No commit
  or push was made.

## 3. `RESEARCH_OOS_EDGE` Semantics

### Evidence type and producer

`canonical_research_measurement.py:43-44` declares
`EVIDENCE_TYPE_DECLARED = "RESEARCH_OOS_EDGE"`. The standard builder at
`canonical_research_measurement.py:133-177` calculates measured edge and
creates an `AlphaEvidence` record labeled `RESEARCH_OOS_EDGE`, with
`window_returns`, source, horizon, `sample_n`, and a trace fingerprint bound to
run/dataset/hypothesis/protocol. It then constructs `EvidenceIdentityV1` bound
to run, sequence, unit/lock, dataset, hypothesis, evidence type, horizon,
sample count, and trace IDs. This is the run-owned artifact path described in
§2, not an `EvaluationLedger` row of kind `alpha_validation`.

The directional event helper (`canonical_research_measurement.py:180-229`)
selects events by direction, enters on the first bar after the signal, and
measures the configured forward horizon from that entry. The directional
evidence builder (`:260-339`) signs Short returns, keeps one direction per
evidence call, and binds direction and horizon in the validation trace used by
the EvidenceIdentity. This is still a directional-return measurement, not an
IC series.

### `n`, statistic, CI, cost, and OOS boundary

- In the `AlphaEvidence` record, `sample_n` is the number of included
  `window_returns` (`canonical_research_measurement.py:147-156`; directional
  variant `:308-319`). This is a count of return observations/events. It is not
  established by this code to be the number of independent samples. In
  particular, the producer does not remove all overlapping forward horizons.
- `compute_measured_edge` uses the direction-adjusted empirical mean return in
  basis points minus the supplied `cost_bps`
  (`evidence_pipeline.py:294-348`). The standard research cost constant is
  `17.0 bps` (`production_contract.py:3-10`); the value is a conservative
  modeled cost, not realized execution cost.
- `_edge_stats` computes a normal-approximation interval around net edge:
  `edge ± 1.96 × sample standard deviation / sqrt(n)`; it uses the return-list
  length for `n` (`evidence_pipeline.py:294-320`). This is not the Claim Plane’s
  circular-bootstrap IC statistic. The formula alone does not prove
  independence when forward windows overlap.
- The event-measurement helper consumes the bars/events passed to it and does
  not itself resolve a Claim cycle or impose a multi-cycle OOS boundary
  (`canonical_research_measurement.py:180-229`). The boundary/provenance must
  come from the surrounding research run and its declared protocol; a helper
  or field name containing “OOS” is not proof of Claim-compatible OOS cycles.

### Proposition

The measured object can describe a directional forward-return edge for a
specified measurement population. By itself, it does not settle the Human-owned
proposition “this frozen strategy has statistically valid, reproducible OOS
predictive performance”: statistic, independent sample unit, cycle structure,
cost authority, multiplicity, and replication remain contract choices. It is
not `ExecutionTruth`, `EconomicSample`, or Certification evidence merely because
each may contain a return, `n`, CI, or basis-point value.

## 4. Existing IC Claim Boundary

`ClaimSubmission` supports `per_regime`, `all`, `cross_regime`, and `falsified`;
the current claim input is not typed for directional forward-return samples
(`claim_evidence.py:36-39, 42-60`). `load_claim_evidence` reads measured
`alpha_validation` rows from `EvaluationLedger`, requires resolvable unique
trace IDs, binds a real universe fingerprint, and checks the panel, factor,
sample count, and timeframe (`claim_evidence.py:89-128, 155-222`).
The loader’s current panel requirements are at least 10 symbols, 210
timestamps, a 4h panel, and a `factor_id` present in that panel (`:172-220`).

`ValidationEvidence` contains `ic_series`; `evaluate_claim` derives per-run
sample counts from `len(ic_series)`, resolves actual cycle boundaries, partitions
the evidence, checks cross-cycle measurement-window independence, calculates
IC window statistics, and returns a Claim status
(`claim_verdict.py:143-175, 208-224, 252-328`). The adopted B2/B3 and D-1
records define the authoritative threshold semantics as at least 200 valid IC
observations per qualifying OOS cycle and at least 3 cycles; factor IC points
and signal IC points have their respective D-1 definitions
(`2026-09-research-qualification-and-planes.md` §§3–4;
`KNOWN-AMBIGUITIES.md`, “Canonical IC Point Semantics”).

Therefore:

- **Current direct compatibility:** no.
- **Theoretical compatibility by changing the input/statistic contract:** only
  after a Human-approved contract change, not under the existing IC contract.
- **Required forbidden transformations:** `window_returns → ic_series`,
  invented `factor_id`, fake panel/universe, synthetic IC, or padded timestamps
  are not acceptable.

Claim Verdict outcomes are Claim-plane results, not automatic Alpha Validity or
promotion (`claim_verdict.py:52-58, 299-328`). B2 requires Qualification to
reference the authoritative Claim Plane when judging alpha-claim semantics;
Qualification may not invent a second sample/cycle rule or bypass Candidate and
Certification governance (`2026-09-research-qualification-and-planes.md`
§§3, 6).

## 5. EVQ Audit

### What the current code does

`produce_event_qualification` takes an explicit caller policy snapshot, unit
reference, unit identity and lock hashes, hypothesis and dataset strings, a
nonempty `evidence_fingerprint`, cost inputs, and raw Long/Short return arrays
(`event_qualification_producer.py:86-103`). The producer validates that
snapshot against frozen code constants and requires the unit hashes to be
64-character hex, but it does not load or independently resolve a canonical
ResearchEvidence, ResearchRun, DatasetIdentity, or LOCK artifact
(`event_qualification_producer.py:105-131`).

The code policy snapshot specifies `min_n_per_direction=50`, `min_net_bps=0`,
95% CI, bootstrap minimum 2,000, `aggregation="AND"`, diagnostic-only
stability/regime, and `conservative_tca` cost basis
(`event_qualification_policy.py:26-49`). These are **code constants**, not
verified governance decisions. In particular, the policy points at
`event-qualification-human-policy-decision-2026-09-29`, but a matching adopted
decision artifact or Change Ledger entry is absent at HEAD.

### Statistic, samples, cost, and aggregation

- `n` is `len(gross_returns_bps)` per direction (`event_qualification_statistics.py:155-182`).
  The input API has no timestamps or sample-identity list and does not prove
  these are independent events, non-overlapping outcomes, or one sample per
  OOS cycle. Bootstrap resampling is used for the CI, but it does not supply
  missing canonical source/provenance.
- Net edge is the directional gross mean minus cost. CI is a two-sided 95%
  circular block bootstrap interval over the supplied list, with cost
  subtracted from its quantiles (`event_qualification_statistics.py:125-182`).
- The cost is generated by `conservative_tca` from notional, optional funding
  input, and conservative assumptions; its result and components are recorded
  (`event_qualification_producer.py:135-155`;
  `evidence_pipeline.py:351-405`). This is modeled TCA, not observed
  `EconomicSample` cost and not Certification’s `22 bps` CI threshold.
- Each direction is qualified when its count clears the configured minimum,
  net edge is positive, and CI lower bound is positive. Overall aggregation is
  Long **AND** Short (`event_qualification_verdict.py:60-101`).
- EVQ accepts already-formed arrays. It does not define training/validation/OOS
  cuts or multiple OOS cycles, nor does it verify the arrays’ interval against
  the submitted dataset/run identity (`event_qualification_producer.py:86-117`).

### Four criterion mappings are not proof of the named properties

The criterion mapper currently assigns:

- `oos` ← Long verdict;
- `replication` ← Short verdict, described as an independent directional
  replication;
- `robustness` ← stability diagnostic was recorded;
- `multiplicity` ← neither direction was `NOT_RUN`
  (`event_qualification_verdict.py:21-33, 112-135`).

This is not independent time/symbol/dataset replication: Long and Short are two
directions, and no independent population or second OOS cycle is verified.
“Multiplicity PASS” means both directional evaluations ran; it does not
enumerate all attempted strategies/parameters/horizons/directions or apply a
multiple-testing correction. “Robustness PASS” means a diagnostic was recorded;
stability/regime checks are explicitly non-blocking diagnostics
(`event_qualification_statistics.py:15-18, 94-122`). These mappings must not be
read as satisfying the existing Qualification criterion semantics without a
Human decision.

### Authority, Claim status, and consumers

EVQ directly constructs a `QualificationResult` with
`claim_status="NOT_APPLICABLE"` and an empty Claim Verdict fingerprint
(`event_qualification_producer.py:264-286`). A search of HEAD source shows
`produce_event_qualification` called by tests only; tests establish code
behavior, not policy authority.

There is contract drift: the `QualificationResult` docstring says `QUALIFIED`
requires Claim `CLAIMED`, while its schema admits `NOT_APPLICABLE`
(`contracts/qualification_result.py:1-19, 58-75`). The normal
`build_qualification_result` producer accepts only `CLAIMED`,
`NOT_CLAIMED`, `INSUFFICIENT`, or `FALSIFIED` (`qualification_result_producer.py:88-99`),
but the generic verifier accepts `NOT_APPLICABLE` for a `QUALIFIED` result if
the unit is locked and all four criteria pass (`qualification_result_verifier.py:59-69`).
EVQ therefore bypasses the normal producer’s Claim-state restriction, and the
generic verifier’s tolerance does not resolve B2 governance.

**NOT_APPLICABLE semantics:** the adopted measurement-only decision defines
`NOT_APPLICABLE` as a per-criterion applicability state, never a PASS; that
meaning is scoped to its separate `MeasurementQualificationResult` contract.
The repository does not show an adopted interpretation for
`QualificationResult.claim_status="NOT_APPLICABLE"` on a claim-bearing unit.
Treat that use as **UNKNOWN / CONTRACT DRIFT**, not as a general waiver of B2.

**EVQ authority status — CONFLICTED:** the committed EVQ policy calls its
constants frozen Human policy and points to
`event-qualification-human-policy-decision-2026-09-29`; no matching decision
artifact or Change Ledger entry exists in HEAD governance. The local
`docs/superpowers/analysis/2026-09-29-generic-event-qualification-contract-v0.md`
is **WORKTREE-ONLY / DRAFT**, explicitly unapproved, and says its HD values are
unset. Neither code comments nor that draft proves the referenced Human
authorization.

Candidate formation still requires a persisted and verified Qualified result,
matching unit/hypothesis and a matching EvidenceIdentity fingerprint in the
result’s evidence references (`candidate_formation.py:20-59`). EVQ’s current
references include its evidence fingerprint and direction blobs, not a verified
EvidenceIdentityV1 reference (`event_qualification_producer.py:234-262`).
Consequently, EVQ’s result shape alone does not establish Candidate
compatibility. No implementation fact here grants promotion authority.

## 6. Option A / B / C

| Option | Meaning | Advantages | Costs / unresolved issues |
|---|---|---|---|
| **A — current IC-only route** | Keep `RESEARCH_OOS_EDGE` as Research evidence; a claim-bearing Qualification continues to reference the authoritative IC Claim Plane. | No new claim semantics; consistent with adopted B2/B3 and roadmap PHASE C. | H03-style single-symbol directional evidence cannot become an alpha Qualification by this route. It stays measurement/research evidence or is explicitly held. |
| **B — separate Directional Return Claim** | Add one Human-authorized directional proposition and route it to Qualification separately from IC. | Narrow scope for the immediate real non-IC need; can define directional statistics without changing IC. | Risks a second parallel Claim/Qualification lifecycle and duplicated identity, status, and downstream rules unless it reuses shared plane machinery. |
| **C — minimal typed Claim Plane** | Share submission/verdict lifecycle and provenance infrastructure, with exactly two type-owned statistical contracts for current IC and proposed Directional Return; do not add speculative types. | Best fit for one Research → Qualification → Candidate chain across factor and directional strategies; preserves type-specific statistics while avoiding per-strategy pipelines. | Requires an explicit Human decision extending B2’s scope and a careful type-aware Qualification/Certification boundary. No such approval exists at HEAD. |

Option A is the only route already authorized for claim-bearing alpha
Qualification. C is the recommended architecture **if** Human governance wants
directional claim support; it must not be treated as approved. B can be a
temporary implementation decision only if a Human intentionally chooses a
single modality and explicitly accepts the duplication trade-off.

## 7. Directional Claim Contract Candidate

This section presents choices for Human review; it does not select or freeze a
contract.

### Proposition candidates

1. **Gross mean return > 0.** Directly expresses a price-return prediction but
   ignores transaction-cost assumptions; it cannot establish economic
   attractiveness.
2. **Cost-adjusted mean return > 0.** Closer to an economic edge but depends on
   which model/owner supplies cost and may confuse modeled and realized cost.
3. **Cost-adjusted CI lower bound > 0** (possibly also requiring net mean > 0).
   More conservative, but depends on CI method, sample semantics, and cost
   uncertainty.

EVQ currently combines positive net mean and positive CI lower bound with
`n >= 50`, but those constants are not adopted governance. Human must decide the
proposition and whether cost belongs to the measurement, Claim, or another
governed plane.

### Sample semantics

The possible unit of `n` includes return observations, event occurrences,
trades, non-overlapping outcomes, or independent samples. These are not
interchangeable. Both the current edge producer and EVQ use the input-list
length. If horizon windows overlap, outcomes may be dependent; the observed
count is not automatically an effective independent sample size. Human policy
must determine the admissible sample unit, overlap treatment, and inferential
method.

### OOS semantics

Candidates include one held-out window, multiple disjoint OOS cycles,
walk-forward evaluation, or rolling OOS. The Claim Plane already has actual
cycle identity and independence checks for IC; EVQ receives arrays without
cycle boundaries. A Directional Claim needs a declared boundary/identity
contract and cannot inherit IC cycles by field renaming.

### Direction aggregation

Long and Short may be separately claimed, combined under AND, combined under
OR, or treated as independent hypotheses/Research Units. EVQ currently uses
AND, while the H03 worktree freeze draft says the directions are independent.
Those statements are not reconciled by code. Human must choose whether failure
or insufficiency in one direction affects the other and what each result
claims.

### Cost semantics

Keep these distinct:

- **17 bps Research cost constant:** conservative research model in
  `production_contract.py:3-10`; not a realized fill.
- **EVQ `conservative_tca`:** modeled cost assembled from conservative
  components and provenance (`evidence_pipeline.py:351-405`).
- **22 bps Certification threshold:** applies to Certification’s `net_ci_low_bps`
  gate, not an authorized Directional Claim threshold
  (`research_certification.py:114-131`).
- **Realized cost / `EconomicSample`:** execution/economic truth, unavailable
  before execution and not a substitute for research cost.

The Directional Claim’s cost basis and owner remain a Human decision. Applying
Certification’s 22 bps threshold to research would conflate planes.

### Robustness, replication, and multiplicity

- Robustness candidates include parameter, regime, time, cost-sensitivity, and
  direction stability. EVQ’s split-half and regime-tag summaries are
  diagnostics only, not blocking robustness evidence.
- Replication requires a genuinely independent dimension such as time,
  symbol/market, dataset, or independent OOS cycle. Treating Short as
  replication of Long is not sufficient evidence of such independence.
- Multiplicity must account for the actually tested family (strategies,
  parameters, horizons, symbols, directions, hypotheses). Existing
  `multiplicity_governance.py` treats more than one test as requiring declared
  correction; EVQ’s two-direction “both evaluated” flag is not a correction.
  The applicable enumeration and method require Human approval.

## 8. Qualification Boundary

Qualification is a unit-level aggregate; it should not become a second Claim
statistical evaluator. If typed Claims are authorized, Qualification should
consume a verified, typed Claim result (or a normalized qualification input
that preserves Claim type, verdict fingerprint, and provenance) alongside
unit-level criterion artifacts. A type-specific Claim evaluator owns its own
statistical semantics; Qualification should aggregate rather than recalculate
them.

The current `QualificationResult.claim_status` is not enough to encode Claim
type or plane: it has status and a single fingerprint, but no Claim type
discriminator (`contracts/qualification_result.py:61-76`). The existing schema
allows `NOT_APPLICABLE`, while producer/docstring/verifier behavior differs
(see §5). A typed modality field or external immutable Claim reference would
require Human contract approval; none is proposed as implementation here.

## 9. Candidate / Certification Boundary

Candidate formation is downstream of a persisted Qualified result, verified
EvidenceIdentityV1, matching Research Unit/hypothesis, and a StrategyDefinition
bound to that hypothesis (`candidate_formation.py:20-72`). It does not say that
every object merely labeled `QUALIFIED` is universally promotable. However,
Candidate and QualificationResult currently lack an explicit Claim modality /
Qualification plane discriminator. This is a governance and contract gap to
resolve before a new modality is allowed to form Candidates.

Certification has separate requirements: qualification-backed criteria and
reference, mechanical evidence/provenance checks, `n >= 50`, `net > 0`, and
`net_ci_low_bps >= 22` (`research_certification.py:33-42, 83-131`). It also
requires verified economic evidence type `DIRECTIONAL_TRADE_EDGE` as an
additional type identity check. That is a Certification-stage type constraint,
not approval to treat Research `RESEARCH_OOS_EDGE` as either a Claim or
`DIRECTIONAL_TRADE_EDGE`.

Adopted `HG-MQ-OPTION-A-2026-09-26` is narrower still: it is only for units with
an immutable measurement-only `claim_boundary`; it explicitly excludes
claim-bearing units, does not prove alpha/IC/OOS robustness/replication, and
does not authorize measurement Qualification → Candidate. It cannot be reused
to qualify H03 directional alpha or to bypass Claim governance
(`2026-09-26-measurement-only-qualification-decision.md`, §§1–7).

## 10. H03 Governance

### HEAD-adopted facts

- The committed H03 requirement is `req-h03-direct-v1`; it requires
  `ccxt_ohlcv`, replay semantics, provenance, ordering, seal, byte identity,
  and no gaps. It sets `research_unit_ref` to `H03-direct-no-unit`
  (`config/research/requirements.jsonl:1`). This is a data-admission
  requirement, not an H03 strategy/claim contract or a Research Unit LOCK.
- The H03 hypothesis registry definition in the **HEAD blob** remains
  `Trend Following MA Crossover`, `ma_crossover`, Long, `trending`, with an IC
  falsifiable range (`HEAD:src/sigforge/layer7_evolution/alpha/hypothesis_registry.py:79-86`).
  The checkout’s corresponding source file is dirty; the citation above is to
  HEAD, not the WIP version.
- The committed generic crossover primitive implements SMA event crossover
  semantics (`layer2_factor/ma_crossover.py:47-88`), while the committed
  directional measurement helper labels itself an H03 v1 contract
  (`canonical_research_measurement.py:180-195`). These code facts do not
  constitute a Human-approved H03 research contract.
- No H03 Admission/LOCK artifact or H03-specific adopted contract is present
  among tracked HEAD documents. The required RU contract says qualification,
  Candidate, and Certification may reference only post-LOCK frozen identity
  (`2026-09-research-unit-admission-contract-v1.md`, §§2, 8).

### Local ignored artifacts and worktree-only material (not adopted)

The following local runtime files exist under ignored `data/` and are not
tracked by HEAD (`git check-ignore` identifies `.gitignore:9:data/`):

- `data/foundation_runs/h03-v1/run_manifest.json` describes `H03-v1`.
- `data/foundation_runs/h03-v1b/run_manifest.json` describes
  `H03-v1-amended-25bar` and a PIT-momentum trending condition.
- Both manifests carry the same ResearchRun ID:
  `204d74ee23ed4a89a748874ded39c2f515e1510c74b9458a2d2c49f9179a398b`,
  despite the changed measurement/regime definition.
- The corresponding `data/foundation_runs/h03-v1b/research_runs/204d74ee…json`
  has `research_unit_ref="H03-direct-no-unit"` and `sequence.samples=[]`.
  `data/foundation_runs/h03-v1b/no_unit_lock.json` explicitly says no
  Research Unit LOCK exists and that the carried document hash must not be
  interpreted as one.
- Local `h03-v1b` directional evidence files report `RESEARCH_OOS_EDGE`,
  Long `n=42`, net edge `9.001 bps`, CI `[-52.742, 70.745]`; Short `n=49`,
  net edge `18.389 bps`, CI `[-50.133, 86.911]`; both record modeled
  `tca_bps=17.0`. These are local ignored artifacts, not tracked or
  governance-adopted facts.

The worktree-only
`docs/governance/2026-09-29-h03-v1-contract-freeze.md` describes a freeze and
later amendment, but is untracked and has no matching adopted HEAD governance
record. Worktree-only tests and prior reconstruction reports are also not
authority. The run manifests cannot establish that v1 and v1b are the same
Research Unit: both say `H03-direct-no-unit`; no valid unit identity/LOCK is
present. Nor may one shared ResearchRun ID be treated as sufficient identity
for two changed measurement contracts.

**H03 conclusion:** current canonical H03 contract/version and authoritative
lineage are unresolved. Do not select v1/v1b, promote either run, or interpret
the no-unit-lock hash as a LOCK. A Human must identify the canonical definition
and decide whether a new/admitted Research Unit and LOCK are required before a
future governed run. The precise route (new unit vs governed amendment) cannot
be inferred from the current artifacts.

## 11. Human Decision Inventory

“Recommended default” below is advice for review, not an implicit approval.

| ID | Decision | Why Human | Current evidence | Recommended default | Blocking stage |
|---|---|---|---|---|---|
| D1 | Evidence / Claim taxonomy | Determines which statistical object may support which proposition. | `RESEARCH_OOS_EDGE` and IC `ValidationEvidence` have distinct source contracts; B2 defines IC Claim authority. | Keep Research evidence distinct; authorize no inference across types. | Claim admission |
| D2 | Directional Claim allowed? | Adds a new alpha-claim proposition and scope. | No adopted Directional Claim decision at HEAD; EVQ code is not authority. | Hold until explicit approval; do not route H03 through IC. | Claim / Qualification |
| D3 | Typed Claim Plane? | Chooses shared vs separate claim lifecycle and compatibility rules. | Existing Claim is IC-specific; directional strategy need is real, but no typed-plane decision is adopted. | If approved, minimal IC + Directional Return types only. | Architecture / contract |
| D4 | Statistic / proposition | Chooses gross vs net mean vs lower confidence bound and decision rule. | Research edge and EVQ use different CI/statistic semantics; B2 prohibits redefining IC thresholds. | Human freezes proposition, statistic, interval, and status conditions before code. | Claim verdict |
| D5 | Sample semantics | Determines whether observations/events/trades count and how dependence affects inference. | Current producers use list length; event horizon can overlap; list length is not proof of independent `n`. | Define event identity, overlap, admissible `n`, and inferential treatment. | Evidence validation |
| D6 | OOS semantics | Determines one window vs multiple cycles / walk-forward / rolling OOS. | Claim uses lifecycle/cycle boundaries; EVQ takes raw lists without OOS boundaries. | Reuse explicit cycle provenance only if semantically valid; otherwise approve a distinct type-owned boundary. | Claim verdict |
| D7 | Direction aggregation | Determines Long/Short separate claims, OR, AND, or separate units. | EVQ code uses AND; worktree draft calls directions independent. | Treat directions separately until Human resolves aggregation and failure semantics. | Claim / Qualification |
| D8 | Cost semantics / owner | Determines modeled vs realized cost and which plane controls the basis. | 17 bps research model, EVQ conservative TCA, 22 bps Certification threshold, and realized EconomicSample differ. | Keep planes distinct; specify research cost owner and uncertainty. | Claim threshold |
| D9 | Robustness | Defines parameter/regime/time/cost/direction stability and what blocks. | EVQ currently records non-blocking split-half/regime diagnostics as criterion availability. | Require named tests and thresholds; diagnostics alone must not PASS. | Qualification criteria |
| D10 | Replication | Defines what counts as independent replication. | EVQ maps Short to replication without independent population/cycle proof. | Require independent time/population/dataset/cycle evidence; do not count the other direction automatically. | Qualification criteria |
| D11 | Multiplicity | Defines test family, attempt enumeration, correction and verification. | Existing governance requires accounting beyond one test; EVQ’s two-direction execution flag does not correct multiplicity. | Reconcile attempts with the governed enumeration and an approved correction method. | Qualification criteria |
| D12 | Qualification compatibility | Chooses how typed Claim Verdicts enter one unit-level aggregate. | QualificationResult lacks type field; producer/docstring/verifier disagree on `NOT_APPLICABLE`. | Keep Qualification as aggregate; consume a verified typed verdict and its fingerprint. | Qualification contract |
| D13 | Candidate boundary | Determines which qualification modality may form a Candidate and what provenance must bind. | Candidate needs persisted Qualified result and EvidenceIdentity, but no modality discriminator. | Require explicit authorized qualification plane/type and identity binding before promotion. | Candidate formation |
| D14 | Certification compatibility | Determines whether and how new claim types may satisfy Certification-backed criteria. | Certification independently checks `22 bps`, `n>=50`, `net>0`, verified type and Qualification references. | No inference from research Claim to Certification; decide compatibility separately. | Certification |
| D15 | H03 canonical definition | Resolves conflict between HEAD registry semantics, code helper, and local v1/v1b variants. | HEAD registry is Long/trending/IC; ignored v1/v1b artifacts differ and share one run ID; freeze is untracked. | Hold H03 qualification; Human names canonical version and effective semantic amendment. | H03 research contract |
| D16 | H03 RU / LOCK / lineage | Determines whether artifacts belong to a valid unit and whether a new run is required. | `H03-direct-no-unit`; local no-unit-lock declaration; no tracked H03 RU Admission/LOCK. | Require real Admission and LOCK before qualification; do not reinterpret hash or reuse the run ID. | Admission / LOCK / provenance |

## 12. Decision Tree

```text
Q1 — Is a directional return validity proposition wanted?
  NO  -> Option A: keep RESEARCH_OOS_EDGE as Research measurement;
         H03 directional result does not enter alpha Qualification.
  YES -> Q2 — Separate one-off route or shared typed Claim Plane?
           B -> approve a single Directional Return Claim contract and accept
                the cost of a separate route.
           C -> approve the minimal Claim type abstraction (IC + Directional
                Return only), with separate statistical owners.

         Q3 — Human freezes proposition, statistic, n/dependence, OOS/cycles,
              direction aggregation, cost, robustness, replication, multiplicity.

         Q4 — Human resolves H03 canonical version and artifact lineage;
              separately authorizes valid RU Admission + LOCK / new run as needed.

         Q5 — Human approves how a typed Claim Verdict enters QualificationResult
              without duplicating Claim evaluation.

         Q6 — Human approves Candidate and Certification compatibility,
              preserving each plane's own identity, provenance, and thresholds.

         Only after all applicable decisions are recorded:
              implementation proposal -> minimal tests -> independent verification.
```

An absent decision at any step is a hold, not a default PASS. A code reference
to a Human Decision ID is not a substitute for the decision artifact.

## 13. Architecture Recommendation

Architecturally, prefer Option C only as a minimal extension: one shared typed
Claim lifecycle/provenance envelope for the current IC type and one proposed
Directional Return type, with each type retaining its own input contract,
statistic, OOS semantics, and verdict criteria. Qualification should consume
the typed Claim result and aggregate unit criteria; it should not recalculate
the directional statistic. Candidate and Certification consumers must retain
type/plane provenance rather than treating every `QUALIFIED` result as
interchangeable.

This recommendation is conditional and is not a governance decision. If Human
chooses no directional Claim, keep Option A. Do not create H03Claim or one
pipeline per strategy, and do not add Forecast/Volatility/Regime/Execution
types without a real approved need.

## 14. Implementation Readiness

**Not ready.** Before code:

1. Human must decide whether Directional Return is an allowed Claim type and
   approve the applicable B2 relationship.
2. Human must freeze its proposition, sample/dependence rule, OOS boundary,
   cost basis, directional aggregation, robustness, replication, and
   multiplicity semantics.
3. Resolve EVQ’s dangling policy decision reference and criterion mapping;
   confirm whether EVQ is intended as the producer or only a prototype.
4. Resolve QualificationResult `NOT_APPLICABLE` contract drift and the typed
   provenance required at Candidate/Certification boundaries.
5. Resolve H03 canonical version and valid RU/LOCK/lineage before binding any
   measured artifact to a Qualification.

No implementation, new tests, thresholds, identities, Human Gates, artifacts,
or governance changes are authorized by this analysis.

## 15. Explicit Blockers

1. **No adopted directional-claim authority:** EVQ source refers to a
   `2026-09-29` Human Decision, but the referenced decision is not present in
   tracked HEAD governance/ledger.
2. **Statistical contract gaps:** EVQ’s raw-list API cannot prove canonical
   provenance, OOS cycle membership, independent `n`, replication, or
   multiplicity correction.
3. **Qualification contract drift:** `NOT_APPLICABLE` is accepted by one schema
   and verifier path while the Qualification docstring and normal producer
   require `CLAIMED` for `QUALIFIED`.
4. **H03 canonical version/identity conflict:** local ignored v1/v1b manifests
   share one ResearchRun ID despite changed semantics; both use
   `H03-direct-no-unit`; the local lock declaration says no Research Unit LOCK.
   The purported H03 freeze/amendment is untracked and not adopted.
5. **Downstream type boundary not defined:** QualificationResult, Candidate, and
   Certification do not currently encode a Human-approved Directional Claim
   modality/plane contract.

These blockers preclude implementation and qualification of the current H03
directional evidence. They do not imply that Claim, Certification, production
authority, or execution must be modified.

## 16. Final Recommendation

- **Current `RESEARCH_OOS_EDGE`:** keep it as Research measurement evidence;
  do not treat it as IC Claim evidence, an authorized Directional Claim, or
  realized economic truth.
- **Future Directional Return Claim:** architecturally justified if SigForge
  intends directional/time-series/event research to qualify through the same
  governed mainline, but it requires explicit Human approval and a distinct
  statistic/provenance contract.
- **Preferred target:** Option C, minimally typed for IC and Directional
  Return only. Option A remains the only currently authorized Claim route.
- **EVQ:** useful prototype evidence, not an adopted governance path. Its
  policy reference and criterion mappings need Human resolution before
  production use.
- **H03:** unresolved and on hold; neither worktree freeze text nor the ignored
  run artifacts supply an adopted canonical definition or true RU LOCK.
- **Implementation readiness:** BLOCKED pending the Human decisions in §11.

This is an architecture recommendation, not a PASS/FAIL governance approval.
Research, Claim, Qualification, Candidate, Certification, Production Authority,
and Execution remain distinct owners and must keep their own contracts,
identities, and provenance.

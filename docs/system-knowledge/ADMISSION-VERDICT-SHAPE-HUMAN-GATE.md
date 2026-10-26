# ADMISSION VERDICT SHAPE — HUMAN GATE PROPOSAL

> Status: PROPOSAL (NOT APPROVED, NOT IMPLEMENTED) · READ-ONLY audit output.
> HEAD `83b2a7b` · 2026-09-28 · No src/tests/contracts/data/config/Frozen changes.

## 1. Current Facts

- `ResearchDataAdmission` contract: `contracts/research_eligibility.py:77` (dataset_ref,
  requirement_id, verdict, dataset_truth, replay_manifest_ref?, evidence_refs,
  produced_at, producer_identity; cross-consistency validators).
- Machine producer EXISTS: `application/research_eligibility.py`
  (`evaluate_eligibility` + `produce_admission`; pure, fail-closed, side-effect free).
- Canonical consumer EXISTS: `validate_canonical_entry` (called only by
  `build_canonical_research_run`); checks admitted + requirement match + unit ref.
- No production callers of the producer (callers = tests only). VS-02B/Slice A
  use the non-canonical builder (labeled TEMPORARY).
- Requirement owner: Research Unit at LOCK (`research_data_requirement.py`;
  no global rule; Q-03: LOCK without requirement → INELIGIBLE, never default).
- Admission has NO human-approver/expiry/scope fields (by contract).

## 2. Existing Semantics

- Eligibility = Dataset Truth × Research Requirement (contract docstring).
- Three statuses: ELIGIBLE / CONDITIONALLY_ELIGIBLE (constraints) / INELIGIBLE
  (reasons required). admitted = not INELIGIBLE.
- Q5 split: A.Dataset Truth (references only, mints nothing) / B.Eligibility
  (machine verdict) / C.Human Governance (requirement declared at LOCK) /
  D.Run Binding (admission refs carried on ResearchRun).
- Q6: admission = machine verdict + binding object (E-ish combination);
  NOT a data-quality proof alone, NOT a human approval, NOT an execution authorization.
- Q7: implicit human semantics EXISTS — requirement frozen at LOCK (unit
  governance process); no per-run human vote exists (UNKNOWN/NOT DECIDED whether needed).
- Q10: admission is a PRE-BINDING for ResearchRun (canonical entry requires it),
  not a mere artifact (validator enforces).

## 3. Semantic Gap (exactly one)

Who declares `ResearchRequirement` (and its requirement_id) for research WITHOUT
a unit LOCK — e.g. H03-direct registry-hypothesis runs? Options: unit admission
process (slow, governed), registry-level default requirement (needs approval),
or canonical entry stays non-canonical for such runs (status quo). THIS and only
this needs a Human Decision. No threshold/namespace/gate invention required.

## 4. Options

- Option A: H03-style runs go through unit admission (Tier-1 boundary) first.
  Pros: zero new semantics; uses existing Gate A. Risks: slow; unit-per-hypothesis
  overhead. Impact: none on code. No new fields/identity. Boundary untouched.
- Option B: approve a registry-level requirement shape for LOCK-less runs
  (requirement_id owned by registry, constraints explicit).
  Pros: unblocks direct runs. Risks: second requirement source (document, don'"'"'t duplicate).
  Impact: producer unchanged (it already accepts any requirement object).
  No new identity; requirement_id namespace already exists.
- Option C: keep non-canonical entry for LOCK-less runs (status quo, labeled).
  Pros: zero change. Risks: two entries permanently (document the boundary).
  Impact: none.

No ranking given (per spec).

## 5. Proposed Verdict Shape (candidate for approval)

Admission means: machine verdict that THIS dataset truth satisfies THAT unit
requirement, bound as one object for research-unit (L2) consumption.
Admission does NOT mean: data is profitable, claimable, certifiable, authorized
for execution, or human-approved per run.
Admission may be produced only when: DatasetTruth references exist + a declared
requirement exists + evaluation completes (any status, including INELIGIBLE).
Admission binds: dataset_ref, requirement_id, verdict, dataset truth,
replay ref, evidence refs, producer identity, timestamp.
Admission does not authorize: research validity, qualification, production, execution.

## 6. Explicit Non-Decisions

210 / 10 symbols / Claim / Qualification / Candidate / Certification /
Production Authority / production execution authorization (D7) / REAL_TRADING_ELIGIBLE: UNDECIDED here (no evidence
they belong in admission; escalation audit items 5-9 PASS).

## 7. Human Decision Questions (max 5, closable)

1. For LOCK-less registry-hypothesis runs: Option A / B / C? (APPROVE one)
2. If B: who owns the registry-level requirement text (existing unit owners?)?
3. Does admission need an expiry/scope field (currently absent — APPROVE/REJECT addition)?
4. May the existing machine producer serve Slice B unchanged (APPROVE/REJECT)?
5. Is per-run human approval required anywhere in admission (APPROVE/REJECT; default NO)?

# VS-02D — Research Qualification Boundary Resolution

**Decision:** `C = GOVERNANCE GAP`
**Scope:** Read-only governance and contract audit. This report is the only artifact created by VS-02D.

## 1. Baseline

- **FACT — checkout:** branch `master`, `HEAD = 1c2b07bc8df15120452469f19beca3a50f01e157`; `origin/master = 193e68318a72a4c8d6a6defd270b8815894f471a`. The checkout already had unrelated tracked and untracked changes; they were preserved.
- **USER-SUPPLIED, NOT INDEPENDENTLY VERIFIED — requested evidence:** the task supplies ResearchRun `9d00265…`, EvidenceIdentity `123b1a…`, `sample_n=468`, `net_edge_bps=-15.945`, and CI `[-26.075, -5.814]`. Neither exact ID was found in the searched `docs/` and `data/` artifact roots. Thus those values are not treated here as repository-verified facts.
- **FACT — similar local artifact, not the requested artifact:** `data/foundation_runs/e2e-real-1/run_manifest.json` identifies ResearchRun `96876b6f…`, dataset `binance-spot-btcusdt-1h-1788814800000-1790611200000`, and `sample_n=214`. Its `no_unit_lock.json` explicitly says no Research Unit LOCK exists and its `evidence_identity.json` has an empty `economic_sample_ids` list. It is not interchangeable with the IDs or values supplied in the task.
- **FACT — reconstruction docs:** `docs/system-reconstruction/13-research-admission/RESEARCH-RUN-BINDING-CONTRACT.md` exists; the requested `14-research-evidence` and `15-research-claim-resolution` directories were absent from this checkout.
- **FACT — blocker label:** no governance record was found for `STOP-08` as a Claim-contract blocker. The repository's `STOP-08` reference is the unrelated VS-01D demo-authorization blocker in `docs/system-reconstruction/09-roadmap/05-vs01d-demo-blocked.md`.

The task's `Research Admission = PASS` and `Research Evidence = PASS` are accepted as the stated baseline only; the exact supplied artifact chain could not be verified from this checkout. The distinction follows the evidence rules in the [Development Constitution](../../governance/2026-09-sigforge-development-constitution.md) and [AI Anti-Drift Protocol](../../governance/2026-09-ai-development-anti-drift-protocol.md).

**Tests:** existing focused suites only — `test_claim_evidence`, `test_claim_verdict`, `test_vs02c_claim_plane`, `test_m2_alpha_evidence_migration`, `test_m2_research_evidence_qualification`, and `test_measurement_qualification`: **87 passed, 0 failed, 3 skipped**. No tests were added or changed. Passing tests are code evidence, not governance authorization.

## 2. H03 Freeze Authority

| Question | Finding |
|---|---|
| Is the freeze in the current canonical branch? | **No.** The freeze file is untracked in the working tree, and absent from the trees of both current `HEAD` and `origin/master`. |
| Is there a Change Ledger entry? | **No H03/H03-v1 entry found** in the current `CHANGE-LEDGER.md`. The ledger itself has pre-existing local edits, which were preserved. |
| Is approval/effective date explicit? | The file self-identifies as operator-authorized, dated 2026-09-29, and calls its amendment “HUMAN APPROVED”; however, it has no named approver, decision/gate ID, or exact effective timestamp. These are claims inside an untracked artifact, not independent approval evidence. |
| Is there a commit/governance reference? | The file declares `FROZEN AT HEAD = 49c0181`. That commit resolves, but `git show 49c0181:docs/governance/2026-09-29-h03-v1-contract-freeze.md` confirms the freeze file was not in that commit. No corresponding ledger entry binds the declaration to an adopted decision. |
| Did it supersede prior H03 definitions? | **UNKNOWN.** The untracked document says it does and labels prior artifacts historical-only, but its authority is not established by the current canonical branch and ledger. |
| Can it govern this slice? | **Not as proven authority.** Preserve it as a local, unadopted governance claim; do not silently apply it or treat it as a canonical H03 amendment. |
| Is the exact BTC/USDT artifact canonical H03? | **UNKNOWN** for the exact task-supplied artifact because it was not found. The similar `96876b6f…` artifact can remain as provenance/history, but the local record explicitly lacks a Research Unit LOCK; it is therefore not evidence of a qualification-eligible locked H03 unit. |

If the freeze is later independently authorized, its stated scope classifies `96876b6f…` and earlier artifacts as historical-only; that classification is not applied here as an established governance fact. Sources: [freeze text](../../governance/2026-09-29-h03-v1-contract-freeze.md), [Change Ledger](../../governance/CHANGE-LEDGER.md), and the repository artifacts named above.

## 3. Claim Route

**FACT — governing contract:** B2 requires Research Qualification to reference the authoritative Claim Plane result when judging an alpha claim; qualification is not an alias for `ClaimVerdict`. B3 keeps claim and certification thresholds separate. The adopted [B2/B3 contract](../../governance/2026-09-research-qualification-and-planes.md#L32) and [Research Audit Protocol](../../governance/2026-09-research-audit-protocol.md#L73) require the existing claim plane, not an ad-hoc verdict.

**FACT — statistical semantics differ.** `RESEARCH_OOS_EDGE` is produced from directional forward returns (`window_returns`) and edge statistics; `AlphaEvidence` carries edge, CI bounds, and sample count ([measurement producer](../../../src/sigforge/application/canonical_research_measurement.py#L133), [AlphaEvidence](../../../src/sigforge/layer7_evolution/alpha/evidence_envelope.py#L7)). The Claim Plane consumes `ValidationEvidence` with IC fields/`ic_series` and evaluates cycle sample counts from the IC-series lengths ([ValidationEvidence](../../../src/sigforge/layer7_evolution/alpha/memory.py#L44), [evaluate_claim](../../../src/sigforge/layer7_evolution/alpha/claim_verdict.py#L143)). D-1 defines an IC point as a valid measurement-path IC observation; `sample_n` is `len(ic_series)`, not a count of returns ([D-1](../../governance/KNOWN-AMBIGUITIES.md#L53)). Therefore no semantics-preserving conversion from edge returns or edge bps to IC was evidenced.

The existing Claim loader also verifies measured ledger rows, trace resolution, universe and panel provenance, at least 10 symbols, 210 timestamps, a 4h timeframe, factor binding, and sample plausibility ([load_claim_evidence](../../../src/sigforge/layer7_evolution/alpha/claim_evidence.py#L38), [panel checks](../../../src/sigforge/layer7_evolution/alpha/claim_evidence.py#L172)). The VS-02C adapter is only a partial wiring seam: it hardcodes `factor_id = "ma-crossover-h03"` and `symbol = "BTC/USDT"` while writing `window_returns` into a run ledger ([adapter](../../../src/sigforge/application/claim_plane_adapter.py#L23)). Its own test describes the exercised route as “honest INSUFFICIENT” and asserts `INSUFFICIENT(panel_unavailable|real_provenance_missing)`; the verdict-to-qualification test then asserts `QualificationResult = INSUFFICIENT` ([VS-02C tests](../../../tests/test_vs02c_claim_plane.py#L120)). That is not a semantics-preserving `RESEARCH_OOS_EDGE → CLAIMED` route.

`ClaimStatus` is limited to `CLAIMED`, `NOT_CLAIMED`, `INSUFFICIENT`, and `FALSIFIED`; `NOT_APPLICABLE` is not a ClaimVerdict status ([claim contract](../../../src/sigforge/layer7_evolution/alpha/claim_verdict.py#L52)). An honest `INSUFFICIENT` can record an actual claim evaluation's insufficiency, but cannot disguise missing legal admission or establish an unperformed Claim admission.

**Finding:** no existing authorized Claim route was shown that accepts this `AlphaEvidence` without changing its statistical meaning, identity, or governance.

## 4. M2 Route

**FACT — canonical producer and identity.** The existing M2 `ResearchResult` producers are `research_result_from_validation_run` and `research_result_from_economic_measurement` ([adapter](../../../src/sigforge/application/research_result_adapter.py#L51), [validation-run producer](../../../src/sigforge/application/research_result_adapter.py#L247)). The economic-measurement producer requires a resolved LOCKED unit and real completed economic samples; it does not consume `AlphaEvidence`. `research_result_id` is the fingerprint of the result's canonical payload ([contract](../../../src/sigforge/contracts/research_result.py#L22)). `ResearchEvidence.from_research_result` projects that result, including `edge_metrics`, run/unit/hypothesis/dataset fingerprints and provenance references ([contract](../../../src/sigforge/contracts/research_evidence.py#L23)).

`ResearchResult` can carry generic `edge_metrics`, counts, run/hypothesis/dataset identity, and references, but has no dedicated CI-bound fields. The explicit legacy migration adapter requires a caller-supplied `research_result_id` and store resolution, then checks hypothesis, validation trace, window source, sample count, and selected edge metrics **only when those metric keys are present**; it does not compare CI bounds ([legacy adapter](../../../src/sigforge/application/legacy_alpha_evidence_adapter.py#L14)). It returns a projection of the located `ResearchResult`, not a `ResearchResult` deterministically derived from the `AlphaEvidence`. No such exact result was found for the task-supplied IDs.

**FACT — authorization boundary.** M2 approved a candidate-free `ResearchEvidence` contract and the existing `ResearchEvidence → QualificationResult` producer seam, while preserving the existing qualification producer ([M2 decision](../../governance/2026-09-22-m2-evidence-boundary-decision.md#L8), [closure gate](../../governance/2026-09-23-m2-evidence-boundary-closure-human-gate.md#L30)). The wrapper `build_qualification_from_research_evidence` only adds provenance references and delegates; it does not itself resolve or verify a ClaimVerdict ([helper](../../../src/sigforge/application/research_evidence_qualification.py#L72)). A repository search found no application caller of that helper (it is exercised by its focused test). The underlying qualification producer yields `QUALIFIED` only for `claim_status=CLAIMED`, all four criteria passing, and a non-empty unit lock; `INSUFFICIENT` preserves that Claim status rather than upgrading it ([producer](../../../src/sigforge/application/qualification_result_producer.py#L39)).

Thus M2 authorizes a ResearchEvidence provenance/qualification seam, **not** a direct AlphaEvidence-to-Qualification bypass of B2. `ResearchEvidence` is a projection, not proof that the edge, CI, and sample semantics were carried over unchanged. Any qualifying claim-bearing result must still reference a real authoritative Claim result and locked Research Unit under B2.

## 5. Measurement-only Route

**FACT — narrow applicability:** the adopted measurement-only decision applies to a unit whose immutable admission `claim_boundary` begins with `measurement-only`; it explicitly excludes claim-bearing Research Units ([decision](../../governance/2026-09-26-measurement-only-qualification-decision.md#L14)). The producer enforces that boundary and raises `CLAIM_BEARING_UNIT_NOT_MEASUREMENT_ONLY` otherwise; it then binds ResearchEvidence to ResearchResult, ResearchRun/sequence, resolved locked unit, and dataset identity, and requires complete real-exchange-fill measurement provenance ([producer](../../../src/sigforge/application/measurement_qualification_producer.py#L121), [boundary check](../../../src/sigforge/application/measurement_qualification_producer.py#L145), [fill checks](../../../src/sigforge/application/measurement_qualification_producer.py#L221)).

H03 in this request is claim-bearing, and the similar local H03 run expressly has no unit LOCK. The measurement-only route therefore does not apply and cannot be used to relabel this evidence. Its separate result also does not authorize Candidate formation: the decision states `Candidate = NOT FORMED` for measurement-only units absent another Human Gate ([decision](../../governance/2026-09-26-measurement-only-qualification-decision.md#L92)).

## 6. Semantic Matrix

| Object | Statistical meaning | Existing consumer | Compatible with this H03 edge artifact? |
|---|---|---|---|
| `AlphaEvidence` | Directional forward returns, net edge, CI, and sample count | Evidence / evidence identity stores | **YES as research evidence/provenance only**; not itself a Claim or Qualification input. |
| `ValidationEvidence` | IC summary/series, IC `sample_n`, and factor/signal validation provenance | Claim Plane | **NO**; edge returns and bps are not IC observations. |
| `ResearchEvidence` | Immutable projection of a canonical `ResearchResult` | M2 qualification handoff | **NO direct route proven**; no exact bound `ResearchResult` for the supplied evidence, no dedicated CI bounds, and B2 still applies. |
| `MeasurementQualificationResult` | Measurement-only integrity and real-fill qualification; Claim Plane criteria are N/A only for that scope | Measurement-only qualification consumer | **NO**; H03 is claim-bearing and lacks a verified LOCK. |
| `ClaimVerdict` | Existing IC/OOS claim validity status | Research Qualification | **NO** from the supplied edge evidence without a compatible Claim input and real Claim evaluation. |
| `QualificationResult` | Unit-level aggregation of Claim status, criteria, provenance, and lock | Candidate formation | **NO** for this artifact; current legal Claim result, four passing criteria, and locked-unit binding have not been evidenced. |

## 7. Decision Tree

```text
RESEARCH_OOS_EDGE
├─ Existing authorized Claim route preserving edge/CI/sample semantics?  NO
├─ Existing measurement-only route applicable to claim-bearing H03?      NO
└─ C = GOVERNANCE GAP
   └─ RESEARCH QUALIFICATION BOUNDARY = BLOCKED
```

The VS-02C `INSUFFICIENT` path is an honest failed evaluation, not route A. The M2 projection does not remove B2; the measurement-only route is not applicable to H03.

## 8. Governance Gap

**BLOCKER:** the current repository does not define an authorized `RESEARCH_OOS_EDGE → Qualification` route that preserves directional-return statistics, CI, sample-count meaning, identity, and B2's Claim authority. B2/B3, D-1, the research audit rules, M2, and the measurement-only decision do not authorize converting returns to IC, inventing panel evidence, or skipping the Claim result.

The task-supplied `STOP-08` label is **unverified** as a Claim-contract decision. The H03 freeze's own wording cannot close this gap because its authority is **UNKNOWN** in this checkout.

## 9. Recommended Next Decision

Keep this boundary blocked pending a separately authorized Human governance decision. That decision should either:

1. reaffirm B2 and record that `RESEARCH_OOS_EDGE` remains research evidence/provenance only unless a real compatible Claim result exists; or
2. authorize a separately scoped contract decision for how a directional-return claim could be judged without reusing IC semantics, specifying its statistical meaning, identity/provenance binding, relationship to B2, and qualification consequences.

Do not retroactively change an immutable `claim_boundary` to measurement-only. Any measurement-only research requires a properly admitted unit with that boundary fixed before its run. No adapter, producer, schema, threshold, or runtime change is authorized by this report.

## 10. Boundary

VS-02D made no source, test, configuration, governance-ledger, research-data, or runtime changes. Existing unrelated dirty files were preserved. No commit or push was made.

```text
Research Admission       = UNCHANGED
Research Evidence        = UNCHANGED
Claim                    = UNCHANGED
Qualification            = UNCHANGED
Candidate                = NOT ENTERED
Certification            = NOT ENTERED
Authority                = NOT ENTERED
StrategyDecision         = NOT ENTERED
D7                       = NOT ENTERED
TradeIntent              = NOT ENTERED
Execution                = ZERO
```

| Report item | Result |
|---|---|
| Evidence | Repository sources are cited inline; exact task-supplied artifact IDs remain unverified. |
| Changes | One documentation report only; no code, test, contract, threshold, identity, or runtime change. |
| Governance impact | No governance decision or ledger entry created. The H03 freeze authority and route decision remain unresolved. |
| Architecture / Frozen Zone impact | No architecture or Frozen Zone files were changed by this VS-02D turn; pre-existing checkout changes were left untouched. |
| Remaining gaps / Human Gate | A formal Human governance decision is needed before any future route or semantic change. |
| Commit / Push | **No commit made. Push not performed.** |

## 11. Final Verdict

The audited route is `C = GOVERNANCE GAP`: no existing authorized path qualifies this `RESEARCH_OOS_EDGE` for H03 while preserving its statistical meaning and the existing Claim/Qualification contracts.

**RESEARCH QUALIFICATION BOUNDARY = BLOCKED**

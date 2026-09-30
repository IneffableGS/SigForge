# Known Ambiguities Register

> **Type:** Register of unresolved governance / contract ambiguities
> **Date (UTC):** 2026-09-14
> **Status:** ACTIVE

Rule: an ambiguity is never resolved silently by an agent. On discovery:

~~~text
REGISTER -> STOP -> REQUEST HUMAN DECISION
~~~

## AMB-001 — OOS window vs sample-count semantics

| Field | Content |
|---|---|
| Status | **CLOSED (2026-09-14)** — classification: **FALSE ALARM**; secondary: **DOCUMENTATION CLARIFICATION** |
| Discovered | 2026-09-14 (research unit admission audit session) |
| Closed by | Human Decision D1 (2026-09-14), on evidence of `docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md` |
| Statement | Three frozen rules cannot all hold under the current implementation: (a) OOS windows are 35 calendar days (`alpha/oos_split.py`, `OOS_WINDOW_DAYS = 35`); (b) each complete window must contain `>= 200` samples (`alpha/claim_policy.py`, `sample_n_min = 200`, and `validation_runner.min_oos_samples = 200`); (c) IC points are produced with `bucket_width="1d"` only (`alpha/measure.py`). At most one IC point per calendar day exists, so a 35-day window cannot contain 200 daily IC points unless `sample_counts` aggregates multi-day runs into one window. |
| Why it *appeared* unresolved | The original statement conflated the legacy calendar partition utility with the authoritative claim path, and read `sample_n` as "IC points falling inside a 35-day window". |
| Forbidden resolutions | changing 35 / 200 / 3; creating a second OOS policy; reinterpreting `sample_n` without a decision; using a Research Unit to bypass the claim plane |
| Consequence while open | (no longer in force) previously: no Claim Qualification / Candidate / Certification could be declared complete |
| Owner | Human Gate |
| Required decision | resolved by D1 |
| Evidence | `src/sigforge/layer7_evolution/alpha/oos_split.py`; `alpha/claim_policy.py`; `alpha/measure.py`; `alpha/validation_runner.py` |

### AMB-001 resolution (D1 / D4, 2026-09-14)

> **Partially superseded by D-1 (2026-09-27).** The D4 block below is retained
> verbatim as the historical record of what was decided on 2026-09-14. It
> described **only the signal path** (`alpha/measure.py::_signal_buckets`); the
> single "1 IC point = one daily bucket" reading was never valid for the factor
> path (`alpha/measure.py::factor_ic_series_with_returns`). See
> **Canonical IC Point Semantics (D-1)** below for the current normative wording.

~~~text
Authority      = the cycle-based claim path
                 claim_verdict.evaluate_claim
                   -> resolve_cycle_boundaries
                   -> partition_by_boundaries
                   -> ClaimVerdict
35d            = legacy oos_split calendar partition utility; NO production
                 caller (tests only); it is NOT the OOS cycle identity
sample_n       = number of daily IC points of one evidence run      (D4, signal path only)
sample_counts  = IC-series length of one evidence run               (D4)
1 IC point     = one daily bucket IC                                (D4, signal path only)
min_samples=200= minimum daily IC-point count per qualifying cycle  (D4, signal path only)
min_oos_cycles = minimum number of qualifying cycles = 3            (D4)
Thresholds     = UNCHANGED (35 / 200 / 3 / 1d)
~~~

### Canonical IC Point Semantics (D-1, 2026-09-27) — **CANONICAL**

> Human Decision **D-1 = APPROVED**. This is the single canonical statement of
> how an IC point is counted; it closes the ambiguity left open by D4.

~~~text
An IC point is one valid IC observation produced by the applicable
measurement path.

For factor IC:   1 IC point = 1 valid panel timestamp
For signal IC:   1 IC point = 1 valid daily bucket

sample_n MUST equal the number of valid IC observations in the evaluated
IC series (= len(ic_series) of the evidence run).

Therefore sample_n_min = 200 means:  >= 200 valid IC observations.
It does NOT intrinsically mean:      >= 200 calendar days.

For a 4h factor panel, 200 IC points therefore correspond to approximately
200 valid 4h panel timestamps, subject to the missing-data / validity rules
(a factor ts contributes only when len(forward) >= 3; a daily bucket
contributes only when it has >= 2 valid observations).

Thresholds      = UNCHANGED (35d legacy/non-authoritative / 200 / 3 / 1d)
Cycle semantics = UNCHANGED (min_oos_cycles = 3; exactly one run per cycle;
                  cross-cycle measurement windows disjoint; ADVANCED
                  CycleLedger first, terminal fallback = exactly one cycle)
~~~

### Planning constraint recorded under D2 (not a threshold)

~~~text
>= 200 qualifying daily IC points per OOS cycle
AND >= 3 qualifying OOS cycles
1 IC point = 1 qualifying daily bucket  =>  >= ~200 qualifying calendar days
per cycle, and >= ~600 days in total when cycles do not overlap.
CAUTION: "~600 days" is a planning estimate, NOT a hard dataset threshold.
~~~

D-1 note on the D2 estimate: "~600 days" is the arithmetic consequence of the
**signal-path** daily-bucket reading only. It is not, and never was, a
requirement of the factor claim path. Under D-1 the factor path counts one IC
point per valid 4h panel timestamp, so the same 200 x 3 = 600 IC observations
correspond to ~630 distinct 4h panel timestamps, i.e. ~105 calendar days at
6 timestamps/day. **~105 days is a coverage estimate under the current data
shape, NOT a new governance threshold.**

Phase 2 deferral (D3): renaming `ClaimVerdict.complete_windows` and
deprecating/removing the legacy `oos_split` calendar utility are deferred.

Audit provenance: `docs/audits/2026-09-14-amb-001-oos-contract-semantics-audit.md`.

## AMB-002 — No runtime enforcement of CLOSED research lines

| Field | Content |
|---|---|
| Status | **OPEN — governance gap (mitigated by artifact rule)** |
| Statement | `1H RULE-BASED ALPHA LINE = CLOSED` exists only as a document-level decision record (`docs/research/2026-09-08-1h-rule-based-alpha-line-closure.md`). No governance check, registry or runtime path enforces it. |
| Mitigation | Research Unit Admission Contract v1 rules R1–R5 require an explicit Human classification for any unit sharing the hypothesis/factor/logic triple with a CLOSED line. Enforcement is therefore procedural, not automatic. |
| Consequence while open | a future unit could be admitted without machine detection of overlap; the mitigation depends on the classification step being performed and recorded. |
| Owner | Human Gate (Phase 2 may propose a governance check — see H8) |
| Evidence | `config/governance.yaml` (`checks_enabled` contains no research-line check); repository-wide search for a research-unit registry returns no implementation |

## AMB-003 — TradeIntent carries no timeframe

| Field | Content |
|---|---|
| Status | **OPEN — future architecture item (H9)** |
| Statement | `TradeIntent` has no `timeframe` field (`src/sigforge/contracts/intent.py`). Timeframe information lives in `strategy_source` / decision provenance / the analysis report only, so cross-timeframe attribution in replay and audit is ambiguous. |
| Severity | MEDIUM (no functional blocker for research; would rise if exit/sizing logic became timeframe-dependent) |
| Forbidden resolution in this phase | modifying `TradeIntent` / Policy / OMS / Layer 5 / execution spine |
| Owner | Human Gate (future architecture item) |
| Evidence | `src/sigforge/contracts/intent.py`; `src/sigforge/layer4_decision/reports/schema.py`; `docs/governance/2026-09-research-unit-admission-contract-v1.md` §14 |

## AMB-004 — Historical directional evaluation-contract identity drift (H03)

| Field | Content |
|---|---|
| Status | **REGISTERED — historical artifacts preserved; superseded for statistical-design purposes only** |
| Discovered | 2026-09-30 (H03 HD-2…HD-7 candidate legality review) |
| Statement | `data/foundation_runs/vs02b-h03/directional_claim/evaluation_contract.json` is produced once per direction by `build_directional_evaluation_contract` (`src/sigforge/application/directional_claim.py:356-392`) at ONE shared path, and each write embeds a fresh `_utc_now()`. The current file content hashes to `1fe65b3dba8f9fbce931ce13fc8c940cdebebfdae42b6f48710b7fe30fd1cc87`; the SHORT closure result references that value and resolves, while the LONG closure result references `749d85ddcd0e248e2e1c30bd2cf22c6e6327658be63fbeccf77e9c7458835f1d`, which **no artifact in the run hashes to**. Both references are recorded with `"verified": true` in `closure/qualification_store_refs.json`, so a verification pass did not detect the mismatch. |
| Why it matters | a content-addressed reference that cannot be resolved breaks "same identity ⇒ same artifact" for the LONG directional qualification result. The cause is a shared mutable path plus a wall-clock field, not a measurement error and not a data-integrity failure of the measurement itself. |
| Forbidden resolutions | editing, rewriting or re-verifying the historical LONG result; fabricating a file that hashes to `749d85dd…`; overwriting either contract file; replacing the LONG reference with `1fe65b3d…`; deleting either artifact |
| Mitigation recorded | the H03 statistical contract records this as `REGISTERED` / `SUPERSEDED_FOR_STATISTICAL_DESIGN_ONLY` (`data/foundation_runs/vs02b-h03/statistical_contract/statistical_contract.json`, `historical_directional_contract_drift`); historical artifacts are unchanged |
| Owner | Human Gate |
| Required decision | whether the per-run contract path rule (one write per direction at a shared path, with a wall-clock field in the fingerprinted content) must be changed. Not resolved here: only the fact is registered. |
| Evidence | `data/foundation_runs/vs02b-h03/directional_claim/evaluation_contract.json`; `data/foundation_runs/vs02b-h03/closure/qualification/{long,short}/qualification_result.json`; `data/foundation_runs/vs02b-h03/closure/qualification_store_refs.json`; `src/sigforge/application/directional_claim.py:356-392` |

## AMB-005 — Run evaluation contract is referenced by a label hash, not by content

| Field | Content |
|---|---|
| Status | **REGISTERED — existing carrier has no mutation protection** |
| Discovered | 2026-09-30 (H03 HD-2…HD-7 candidate legality review) |
| Statement | `data/foundation_runs/vs02b-h03/claim/qualification.json` records `evaluation_contract_ref = 1f53846cb38db3d94d06ddd6db16f8a9dd5982a4003ca9015b774cd25c040a52`, which is exactly `sha256("vs02b-run-evaluation-contract")` — a constant label produced by `_sha256_text` at `src/sigforge/application/claim_plane_adapter.py:254`. The referenced file's own content hash is `ce18f8113b21b190ad4274181d7d2849e57faf3581eedd602c1ec351367e8764`. Editing that file therefore does **not** change the recorded reference, so no mechanism detects a post-lock edit of the run's evaluation contract. The same value is recorded in `data/foundation_runs/e2e-real-1/{claim,qstore}/qualification.json`. |
| Why it matters | the run's evaluation contract carries the threshold rules (`cert_bar_bps` / `cost_bps` / `horizon_bars` / `min_samples`) and is consumed as provenance by `ResearchUnit` / `ResearchAttempt` / `QualificationResult` / `EvidencePackage`. Without content binding, "locked" parameters are not verifiable and cannot be distinguished from post-hoc edits. |
| Forbidden resolutions | rewriting the historical contract file; changing the recorded reference to a content hash inside existing artifacts; treating the label hash as a content hash |
| Mitigation recorded | new statistical-contract artifacts use a **content-derived** fingerprint (`sigforge.contracts.canonical_serialization.fingerprint` over canonical JSON) plus overwrite protection; they are non-identity artifacts and do not replace or modify the existing run contract |
| Owner | Human Gate |
| Required decision | whether the existing per-run evaluation contract should gain content binding, and how (new artifact vs. versioned sibling). Not resolved here. |
| Evidence | `data/foundation_runs/vs02b-h03/claim/qualification.json`; `data/foundation_runs/vs02b-h03/evaluation_contract.json`; `src/sigforge/application/claim_plane_adapter.py:254`; `src/sigforge/contracts/canonical_serialization.py` |

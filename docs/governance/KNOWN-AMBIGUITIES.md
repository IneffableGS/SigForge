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

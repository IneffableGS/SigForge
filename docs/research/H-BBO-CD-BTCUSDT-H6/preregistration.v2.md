# H-BBO-CD-BTCUSDT-H6 — Pre-Registration (Admission Stage, Spec v2)

> **Type:** Research Unit pre-registration (Admission stage, Tier 1)
> **Research Unit:** H-BBO-CD-BTCUSDT-H6
> **Admission status:** APPROVED — Human Gate A, 2026-09-14 (Tier 1 boundary only)
> **identity_state:** `BOUNDARY_ONLY` ｜ **classification_state:** `PENDING_IDENTITY`
> **Schema:** `docs/governance/2026-09-research-unit-artifact-schema-v1.md`
> **Contract:** `docs/governance/2026-09-research-unit-admission-contract-v1.md`
> **Bound by:** `docs/research/2026-09-05-btc-only-current-data-contract-draft.md`
> **Spec revision:** v2 — supersedes `preregistration.md` (spec_sha256 = 663fd730c4799c48ead5de5e37f602ea631b71d5694d2faeb6a7865519556854)
> **Amendment:** `amendments/001-discovery-window.json` (PDA-001) — `discovery_window_days` 60 → 30, Human-approved
> **Unchanged by this revision:** research_unit_id, data universe, horizon, claim boundary, failure condition, budget, OOS/claim contract, Validation window

Tier 2 fields — hypothesis identity triple, research/strategy timeframe, dataset
refs and evidence roles, dataset fingerprint, evaluation contract and the R1-R5
classification — are **not declared here**. They are declared and frozen at LOCK.
`[LOCK:<field>]` markers below are **declaration-timing markers, not values**.

## 1. Unit identity (Tier 1)

~~~text
research_unit_id : H-BBO-CD-BTCUSDT-H6
parent_unit_id   : null
predecessor_ids  : []
identity_state   : BOUNDARY_ONLY
classification_state : PENDING_IDENTITY
classification   : ABSENT (derived from the Tier 2 triple at LOCK; section 3.0)
~~~

## 2. Data universe (Tier 1)

~~~text
market  : usdt-m-futures
venue   : binance
symbols : [BTCUSDT]        (single symbol; the unit contract permits no other)
source  : Binance Official USD-M Futures bookTicker (WebSocket, keyless)
~~~

## 3. Intended research boundary

~~~text
scope            : per-symbol temporal BBO research on BTCUSDT only
holding horizon  : h6 (contract section 17 GATE 3, candidate horizon)
claim_boundary   : current-validation-only (contract section 4)
planned Discovery : 30 clean UTC days  (contract section 7; unit-local window)
                    amended from 60 by PDA-001 (Human-approved, pre-Discovery);
                    the contract treats D as a Human-selectable parameter before
                    START, and D is not part of the Research Unit identity
planned Validation: 60 clean UTC days post-LOCK (contract section 10)
~~~

Important: the 60-day windows, `n_gate >= 50` and the C9-R interval are the unit
contract's **local** discovery/validation design. They are **not** the alpha
statistical authority. The authoritative claim plane (section 7 below) governs any
alpha claim; the local design may serve only as diagnostic, exploratory or
supplemental material.

~~~text
research_timeframe : [LOCK:research_timeframe]
strategy_timeframe : [LOCK:strategy_timeframe]
~~~

`h6` is a holding horizon. It is explicitly **not** used as, or substituted for,
`research_timeframe` or `strategy_timeframe`.

## 4. Evidence context (not an evidence-role declaration)

~~~text
data context      : BBO / bookTicker (quote-side microstructure)
historical 3 UTC days (2026-09-05 partial, 09-06, 09-07) already collected under
the earlier discovery attempt remain classified as CONTEXT / EXPLORATORY
provenance and are NOT ALPHA_EVIDENCE.
provenance record : docs/audits/2026-09-14-h-bbo-cd-contract-rebinding/report.md
~~~

Evidence roles and dataset references are Tier 2 and are declared at LOCK:

~~~text
dataset_refs    : [LOCK:dataset_refs]
evidence_roles  : [LOCK:evidence_roles]
dataset_fingerprint : [LOCK:dataset_fingerprint]
~~~

## 5. Failure condition (faithfully from the unit contract, section 19)

~~~text
Discovery budget exhausted      -> STOP
LOCK conflict                   -> INVALID
Validation evidence invalid     -> INVALID
n < 50                          -> INCONCLUSIVE (no automatic extension)
net <= 0                        -> FAIL
CI-low < 22 bps                 -> FAIL
WORM / checksum / tamper        -> INVALID
leakage                         -> INVALID
repeated testing                -> INVALID
storage exhaustion              -> PAUSED (no automatic deletion)
~~~

No additional failure semantics are introduced here.

## 6. Budget (from the unit contract, section 14)

~~~text
H_max = 20 (hypotheses) · C_max = 9 · P_max = 50 · U_max = 3
validation attempts                = 1
discovery reruns per unit          = 0
tests_conducted_max                = 20   (H_max, disclosed to multiplicity)
~~~

## 7. OOS / claim contract reference (Tier 1)

~~~text
name    : claim_plane
version : claim_policy_v1
hash    : <computed from the canonical claim_policy_v1 thresholds; recorded in admission.json>
components : alpha/claim_policy.py, alpha/measure.py, alpha/cycle_boundary.py,
             alpha/claim_verdict.py
legacy     : alpha/oos_split.py (35-day calendar utility; NOT cycle identity)
~~~

Thresholds are **referenced, never restated or redefined** here:

~~~text
sample_n      = daily IC points of one evidence run
min_samples   = 200  per qualifying OOS cycle
min_oos_cycles= 3
bucket_width  = 1d
cycle identity= CycleLedger ADVANCED (fallback: hypothesis terminal event)
~~~

## 8. Expected evidence

~~~text
1. governed Discovery observations from intended, LOCK-bounded collection
2. a real Tier 2 hypothesis identity formed after Discovery
3. an R1-R5 classification derived from that triple and confirmed at the LOCK gate
4. alpha evidence only through the authoritative claim plane (200/cycle x 3 cycles),
   with the certification plane's separate >= 50 evidence-chain requirement intact
~~~

## 9. Lineage and historical provenance

~~~text
M2   : CLOSED / BLOCKED / FAIL-CLOSED (never reopened)   - contract section 24
M2'  : UNAPPROVED HISTORICAL OPTION (state unchanged)    - contract section 24
this unit : NEW CURRENT-ONLY RESEARCH UNIT CONTRACT, declared separate from M2/M2'
contract rebinding : docs/audits/2026-09-14-h-bbo-cd-contract-rebinding/
                     (historical hash 8C219E03...B00C8 preserved as provenance;
                      canonical hash 06381AE2...F9630E)
pre-comparison context (NOT a classification): the evidence-available fields
  (data source, universe, research objective, contract identity) differ from M2.
  This context is recorded for the future R1-R5 comparison only.
~~~

## 10. LOCK-time declarations

~~~text
hypothesis_family_id       : [LOCK:hypothesis_family_id]
factor_family_ids          : [LOCK:factor_family_ids]
strategy_logic_fingerprint : [LOCK:strategy_logic_fingerprint]
evaluation_contract        : [LOCK:evaluation_contract]
classification             : [LOCK:classification]   (R1 / R2 / R3 / R4 / R5 result)
identity_sha256            : [LOCK:identity_sha256]
lock_sha256                : [LOCK:lock_sha256]
~~~

## 11. What this admission does NOT authorize

~~~text
no collector start            no data collection          no Discovery start
no Hypothesis Formation       no Classification          no LOCK
no Qualification              no Candidate                no Certification
no trading                    no push
The historical 3-day dataset may not be re-sealed, upgraded to ALPHA_EVIDENCE,
or rewritten.
~~~

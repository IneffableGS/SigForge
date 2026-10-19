# H03 — H1–H5 Technical Recommendation

> **Status:** `RECOMMENDATION ONLY — NOT APPROVAL`. Nothing here is adopted, and
> nothing was implemented.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Inputs:** `22BPS-STATISTICAL-DECISION-AUDIT.md`,
> `22BPS-STATISTICAL-CONTRACT-DECISION.md`,
> `H03-SIGNAL-SEMANTICS-OBSERVATION-AUDIT.md` (all unchanged) plus a fresh trace
> of registry / primitive / measurement / contract / governance.

---

## 1. Scope and Method

```text
CODE / CONTRACT / GOVERNANCE / EXISTING EVIDENCE
        ↓
TECHNICAL RECOMMENDATION (this document)
        ↓
HUMAN DECISION  (H1-H5)
        ↓
SEMANTIC CONTRACT DRAFT -> STATISTICAL DESIGN -> IMPLEMENTATION
```

Per-item criteria (no scoring, no totals, no winner):

```text
evidence strength · semantic alignment · new assumptions required ·
governance impact · contract impact · reproducibility · auditability
```

Explicitly excluded as selection criteria: which option makes H03 pass
(EVENT net +38.7 vs STATE net −15.1), which yields the narrower interval, which
preserves the larger `n`, and any preference implied by `n >= 50`.

## 2. H1 — H03 Canonical Signal Semantics

**RECOMMENDATION: `EVENT`** — confidence MEDIUM-HIGH.

| Evidence | Points to |
|---|---|
| `layer2_factor/ma_crossover.py` module docstring: *"Frozen-contract mapping (H03 v1): SMA20/SMA50 + **EVENT** edge semantics (prev_fast <= prev_slow and fast > slow for LONG, mirrored for SHORT)"* | EVENT — this is the **only committed artefact that names H03 v1 and states a semantics** |
| `detect_crossover_events` docstring: *"Detect discrete MA crossover events (**edge semantics, not state**). … A sustained state above/below fires once (re-cross required)"* | EVENT — explicit, and explicitly *not* state |
| H03 registry: `name = "Trend Following MA Crossover"`, `source = "ma_crossover"` | the hypothesis is defined **by the crossover primitive**, i.e. by the crossing |
| H03 registry: no entry/exit/observation fields; `alpha/spec.py SourceSpec` has only `ic_method/factor_id/signal_spec/horizon` | registry is silent → cannot rebut EVENT, and cannot establish STATE either |
| `measure_oos` docstring: *"H03 MA-crossover rule on closes → OOS points (deterministic)"*; it re-implements SMA locally instead of calling `ma_crossover.sma` / `detect_crossover_events` | STATE — but this is an **implementation shortcut**, and implementation sits *below* HEAD contracts and canonical contracts in the project's own precedence |
| worktree-only draft `2026-09-29-h03-v1-contract-freeze.md`: *"semantics = EVENT (STATE historically only, not reusable)"* | EVENT — but the file is **untracked (not git-tracked), no ledger row ⇒ not authority** |

Answers to the required questions:

```text
1 stronger canonical evidence      : EVENT (the only H03-naming artefact with a stated
                                     semantics; the primitive is HEAD-committed and the
                                     registry points at it). STATE has execution history,
                                     not contract authority.
2 matches existing H03 v1 intent   : EVENT, in both the committed docstring and the
                                     (non-authoritative) v1 draft.
3 fewer historical accidents       : EVENT — STATE's per-bar construction exists in one
                                     measurement function that duplicates the primitive
                                     rather than expressing the contract.
4 less new governance/contract     : EVENT — no new governance needed; the semantics is
                                     already written in the primitive's docstring and is
                                     the natural reading of "MA Crossover".
5 preserves Research/Execution     : both do; neither touches position, capital or
                                     realized economics.
```

Counter-evidence, stated for completeness: the canonical historical run used
STATE, so EVENT is not what the recorded evidence reflects (see section 9).

## 3. H2 — Observation Unit

**RECOMMENDATION: `EVENT_OPPORTUNITY`** (conditional on H1 = EVENT) —
confidence MEDIUM-HIGH.

| Question | Answer |
|---|---|
| Does the code define an observation for one crossover event? | **Yes** — `measure_event_direction_oos`: one event → entry at `index + 1`, forward return over `horizon`, one observation per event |
| Does that make it an *independent* opportunity? | **No** — nothing in the code or governance asserts independence (the prior audit measured event spacing vs horizon, not independence) |
| Does "opportunity" in the label assert economics? | No — the label is the observation-unit identifier; H3 governs whether an *economic* opportunity exists |
| New semantics required? | none for the observation mapping itself (the producer already exists) |

```text
Caveat that must travel with this recommendation: adopting EVENT_OPPORTUNITY does
NOT grant independence, does not create a position model, and does not by itself
justify E2. The word "opportunity" here means "a declared, repeatable observation
event of the strategy's own signal definition".
```

## 4. H3 — Economic Opportunity Semantics

**RECOMMENDATION: `UNDEFINED`** — confidence HIGH.

| Question (§4 of the command) | Finding |
|---|---|
| Does the code define an economic opportunity? | **No** — no `opportunity` concept outside the EVQ prototype's "event population" wording (non-canonical) |
| position? | **No** |
| capital? | **No** — the only `maximum_capital`/`maximum_notional` fields belong to the BM-EDGE *measurement authorization scope*, not to the research measurement |
| exposure? | **No** |
| holding? | **No** — `horizon_bars` is a measurement window; the untracked draft itself says the horizon is *"NOT a production holding period"* |
| Is there a real `EconomicUnit` contract? | **No** — only a version *string* (`economic_unit_version`) bound into run identity |
| Is `economic_unit_version` metadata or economics? | **identity metadata only** — it is a version label; no document defines the unit, and two different values are in use (`hg09-economic-unit-v1` for H03, `hg09-n-v1` for the BM-EDGE units) |
| Would E2 require new semantics? | **Yes** — a declared opportunity/position/exposure model |

```text
Option A (H3 = UNDEFINED) is the factually supported reading.
Option B looked for existing semantics and found none (searched the measurement
layer, the run builder, the contracts and the governance registers).
Option C would require creating position/capital/exposure/holding semantics =>
STOP / HUMAN DECISION REQUIRED, and it is explicitly out of scope here.

Consequence: while H3 = UNDEFINED, no "independent opportunity" claim may be
made, and E2 may not be adopted.
```

## 5. H4 — Overlap Policy

**RECOMMENDATION: `ALLOW`** — confidence MEDIUM (depends on H1/H2 and on the
horizon value).

| Option | Analysis |
|---|---|
| **ALLOW** | the observation set is the strategy's own declared signal events; overlap (if any) is a property of `spacing vs horizon`, not a modelling choice. Keeping the declared population intact introduces **no new semantics**, and the dependence treatment is then an *inference* obligation — which is exactly the scope of the next phase. |
| REMOVE | requires an observation-selection rule that does not exist anywhere (remove-by-event vs remove-by-fixed-horizon-spacing). Any such rule changes the declared population and would need a Human decision → STOP-4 without one. It would also discard real signal events. |
| MODEL | requires a dependence model with a stated theory and tuning rule; the project has **no precedent** that is canonical (the claim plane's block bootstrap is unjustified; h-xsec is research-only with `AUTHORITY=NONE`). Deciding "MODEL" would immediately force statistical-design choices into this phase, which the command excludes. |
| UNDECIDED | would leave the observation population ambiguous, which blocks H5 and the contract draft. |

```text
Mandatory fact, whichever way this is decided: EVENT is NOT automatically
overlap-free. Measured on the real H03 data: at horizon 6 the minimum gap between
events is 8 bars (no overlap, 0%); at horizon 9 that same 8-bar gap IS an overlap
(1 pair, 8%). The horizon value therefore belongs to the semantic contract and
must be fixed together with (or before) the overlap policy.

ALLOW means: keep the declared observations and make the *inference* carry the
dependence. It does NOT mean "assume independence", and it does not select HAC /
MBB / bootstrap.
```

## 6. H5 — Certification Estimand

**RECOMMENDATION: `E1`** — confidence MEDIUM-HIGH.

| Option | Analysis |
|---|---|
| **E1** measurement-population mean | **is exactly what the pipeline computes today** (`_edge_stats`: `mean(returns) − cost`), needs **no new semantics**, and matches Certification's own wording ("Certification of the defined Research Statistical Evidence"; STOP-7 FINDING-1 states Certification is *not* a statement about historical realized net performance). Compatible with H3 = UNDEFINED because it claims nothing about opportunities. |
| E2 declared opportunity-level mean | **blocked by H3 = UNDEFINED** — there is no opportunity semantics to estimate. Not blocked by `n` or by the choice of EVENT; blocked by a missing contract. |
| E3 long-run strategy-cell mean | needs stationarity and a dependence model that the project does not have; the H03 hypothesis is explicitly regime-conditioned (`trending`), which weakens a long-run reading. No current code supports it. |
| OTHER | nothing in the trace suggests a fourth candidate. |

```text
E1 carries an obligation to state what is NOT claimed:
  it is the mean of the DECLARED OBSERVATION POPULATION (event-based, if H1=EVENT),
  net of the modelled 17 bps research cost;
  it is NOT realized trading performance, NOT a predictive interval,
  NOT an independent-opportunity mean, and NOT a long-run expectation.
Research Evidence != ExecutionTruth remains intact.
```

## 7. Mainline and Plane-Boundary Impact

| Choice | Effect on the Research → … → Execution spine |
|---|---|
| H1 = EVENT | changes only *which* historical observations the research records; no downstream contract is touched |
| H2 = EVENT_OPPORTUNITY | renames the observation unit; explicitly does **not** assert independence |
| H3 = UNDEFINED | keeps the Research plane from claiming economics it cannot define; execution economics stay where they belong (`ExecutionTruth` / `EconomicSample`) |
| H4 = ALLOW | keeps the declared population; pushes dependence into inference design (still Research plane) |
| H5 = E1 | states the claim in research-statistics terms — the only form that cannot be confused with realized economics |

```text
None of the recommended items touches Certification thresholds, Claim
semantics, Qualification, Candidate, Authority, D7, C06-C08, OMS, ExecutionTruth
or EconomicSample. Research observation != realized economic sample is preserved
by construction, because H3 = UNDEFINED removes any temptation to read research
observations as economic events.
```

## 8. Existing Evidence Impact (run `50ce0726…`)

```text
with the recommended set  ->  REINTERPRETATION_REQUIRED
```

| Item | Status |
|---|---|
| run `50ce072688d4a9319e01de7fb09e058b35a03136d56d695d3918d33dc6202736` | unchanged, retained as a historical record of what was measured |
| its STATE observation set (944 obs, horizon 6) | **not** evidence for an EVENT-based contract; the two observation sets differ (944 vs 26 usable observations) |
| its ClaimVerdict (LONG NOT_CLAIMED / SHORT FALSIFIED) and QualificationResult | remain valid for the STATE reading; they do not transfer to the EVENT reading |
| deletion / overwrite | **none** — no canonical artifact is modified; a version marker is the applicable remedy |

## 9. Minimal-New-Semantics Check

| Item | Existing support? | If not, what would be required |
|---|---|---|
| H1 = EVENT | **yes** — `detect_crossover_events` + `measure_event_direction_oos` exist in HEAD | — |
| H2 = EVENT_OPPORTUNITY | **yes** — the producer exists | — |
| H3 = UNDEFINED | **yes** — it *is* the current state | — (choosing DEFINED would require new position/capital/exposure/holding semantics → STOP/Human) |
| H4 = ALLOW | **yes** — no mechanism needs to change; it is a policy statement | — |
| H5 = E1 | **yes** — exactly what the pipeline already estimates | — |

```text
The recommended set requires ZERO new governance, ZERO new identity, ZERO new
Human Gate, ZERO new economic semantics and ZERO threshold change. The only
inputs it must still receive are the horizon value and (later) the inference
design.
```

## 10. Recommendation Matrix

| Decision | Recommended | Evidence | New semantics required | Governance impact | Confidence |
|---|---|---|---|---|---|
| **H1** | `EVENT` | primitive docstring names H03 v1 → EVENT; `detect_crossover_events` "edge semantics, not state"; registry `source = ma_crossover`; `measure_oos` is an implementation shortcut below contract level | none | none | **MEDIUM-HIGH** |
| **H2** | `EVENT_OPPORTUNITY` | producer exists; independence not asserted by any artefact | none | none | **MEDIUM-HIGH** |
| **H3** | `UNDEFINED` | no opportunity/position/capital/exposure/holding semantics anywhere; `economic_unit_version` is identity metadata only | none (DEFINED would need new economic semantics) | none | **HIGH** |
| **H4** | `ALLOW` | overlap is a function of spacing vs horizon, not of the word "event" (measured 0% at h=6, 8% at h=9); REMOVE needs an undefined selection rule; MODEL needs an unprecedent canonical model | none | none | **MEDIUM** |
| **H5** | `E1` | it is what the pipeline estimates today; Certification's wording is research-statistics-scoped; E2 blocked by H3, E3 unsupported | none | none | **MEDIUM-HIGH** |

```text
Consistency of the recommended set:
  H1=EVENT -> H2=EVENT_OPPORTUNITY      : consistent
  H2 + H3=UNDEFINED                     : consistent (no independence claim)
  H3=UNDEFINED + H5=E1                  : consistent (E2/E3 not selected)
  H4=ALLOW + H5=E1                      : consistent (population kept, dependence
                                          delegated to inference design)
  No conflict; no STOP condition triggered by the recommendation itself.
```

## 11. Boundary

```text
Code changes        : NONE      Contract changes    : NONE
Governance changes  : NONE      Research changes    : NONE
CI changes          : NONE      Identity created    : NONE
EconomicSample / Claim / Candidate / Certification created : NONE
Orders              : ZERO (real / demo / testnet / mainnet)
Frozen Zone         : ZERO-DIFF
Commit              : NOT DONE  Push                : NOT DONE

Prior audits left unchanged: 22BPS-STATISTICAL-DECISION-AUDIT.md,
22BPS-STATISTICAL-CONTRACT-DECISION.md, H03-SIGNAL-SEMANTICS-OBSERVATION-AUDIT.md
Artefact added: H03-H1-H5-TECHNICAL-RECOMMENDATION.md (this document)
```

## 12. Final Status

```text
TECHNICAL RECOMMENDATION COMPLETE

H1 = RECOMMENDATION: EVENT
H2 = RECOMMENDATION: EVENT_OPPORTUNITY
H3 = RECOMMENDATION: UNDEFINED
H4 = RECOMMENDATION: ALLOW
H5 = RECOMMENDATION: E1

STATUS   = RECOMMENDATION ONLY
APPROVAL = NONE
STATUS   = WAITING_FOR_HUMAN_APPROVAL
```

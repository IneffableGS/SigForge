# Post-A2 Human Decision Options

> **Type:** read-only options / decision-support document. It analyses, compares
> and (in one clearly-labelled section) recommends. It decides nothing and
> changes nothing.
> **Baseline:** `master` @ `26130fa`, 2026-09-30. Frozen Zone ZERO-DIFF.
> **Companion:** `POST-A2-HUMAN-DECISION-PACK.md` (the problem statement; this
> document is the option set the Human can pick A / B / C / DEFER from).

---

## 1. Executive Summary

```text
Engineering Slice = NONE
Human Decision    = REQUIRED
Mainline          = PHASE C → PHASE D GATE
```

1. Every open item is now expressed as at most three selectable options grounded
   in **existing** contracts and statistical primitives. No new statistical
   system is proposed anywhere.
2. Two findings materially change the option space and are new in this document:
   - **The four qualification criteria are per-unit LOCK-time artefacts.** RUAC v1
     makes `evaluation_contract` REQUIRED / immutable **at LOCK**, and the
     qualification producer describes the criteria as "unit-level frozen
     evaluation contract" items. So `S1`/`S2` cannot be defined independently of
     `S3`.
   - **The only LOCKed Research Units in the repository are measurement-only.**
     `BM-EDGE-ROUNDTRIP-1` and `BM-EDGE-FUTURES-ROUNDTRIP-1` are
     `FROZEN`/`FINAL` with `claim_boundary = measurement-only`, which adopted
     HG-MQ-OPTION-A excludes from Candidate formation. The only LOCKed
     **claim-bearing** unit is `H-OI-CASCADE-8H-SOL-BTC-ETH` (rcs-11), and the
     only Tier-1-admitted unit that could be LOCKed next is
     `H-BBO-CD-BTCUSDT-H6`.
3. `22 bps` is preserved untouched and is **not** an option anywhere.
4. `RECOMMENDED ≠ APPROVED`: section 12 offers a recommended package purely as
   decision support.

## 2. Current Mainline

```text
Research → Evidence → Claim → Qualification → [PHASE C → D GATE] → Candidate → …
PHASE C exit  = met (real verdict + real qualification result, store-resident)
PHASE D entry = not met (LOCKed unit + FINAL classification; R1/R2; 22 bps cell)
```

## 3. Decision Principles

```text
no option may create an identity, LOCK, gate, threshold or namespace
no option may reinterpret 22 bps / 17 bps / n>=50 / 200x3
no option may reuse a run-defined artefact as canonical semantics
every option must name its LOCK-time contract placement
options are described, not approved
the Human chooses; Codex implements only after a decision exists
```

## 4. S1 — R1 Robustness Options

**What R1 must prove.** That the claimed alpha edge is not an artefact of one
specific slice of the measurement population — i.e. it survives a declared,
pre-registered partition of the same evidence under the same evaluation contract.

Available primitives an option may reuse: `_edge_stats` (net edge + CI),
`claim_stats.circular_block_bootstrap_means` / `_bootstrap_ci`,
`canonical_research_measurement.filter_events_by_regime` (PIT regime slicing with
a lookback window), `research/evaluator.bootstrap_mean_ci`, `research/wave2a`
cell machinery, `purged_cv.walkforward_oos_indices`.

| Field | Option S1-A: regime-slice | Option S1-B: temporal sub-period | Option S1-C: parameter perturbation |
|---|---|---|---|
| Definition | the edge holds across pre-declared PIT regime partitions | the edge holds across pre-declared disjoint sub-periods of the evaluation window | the edge holds under small pre-declared parameter perturbations |
| Input population | the claim's raw observation population, partitioned by PIT regime label | the claim's population, partitioned by time | sibling cells (parameters varied) |
| Partition / subgroup | regimes (`trending` / `ranging` …) via `filter_events_by_regime` | k disjoint contiguous blocks (k and boundaries pre-declared at LOCK) | declared parameter neighbourhood |
| Statistic | per-partition net edge + CI (the same statistic as the claim) | per-block net edge + CI | per-parameter net edge + CI |
| Acceptance condition | to be defined (e.g. every partition clears the criterion, or a declared minimum fraction) | to be defined | to be defined |
| Minimum evidence | to be defined (per-partition n) | to be defined | to be defined |
| Independence requirement | partitions must be label-disjoint and PIT-causal | blocks must be time-disjoint | perturbations are NOT independent samples and must be declared as such |
| Provenance | regime-label version + lookback + coverage | block boundaries + window refs | parameter grid + cell list |
| LOCK-time placement | extend the unit's `evaluation_contract` with the robustness clause | same | same |
| Why it may fit | the only existing per-regime primitive is already PIT-causal | closest to the existing `_window_bounds` thirds | matches wave2a's cell-sweep shape |

```text
regime-sliced-edge-v1 (run-defined) — why it is NOT directly canonical R1:
  LONG-only · same dataset · 22 bps internal · verified by existence + sha256
  only · not declared in any LOCK-time evaluation contract · no acceptance
  condition · no independence statement.
If the Human wants Option S1-A, the decision must supply: object, population,
subgroups, statistic, acceptance condition, minimum evidence, independence and
provenance, and place it in the unit's LOCK-time evaluation contract.
```

## 5. S2 — R2 Replication Options

**What R2 must prove.** That the claimed edge reproduces outside the population
that produced it — under an **independent** data/time/symbol scope with the same
statistic and acceptance rule.

| Field | Option S2-A: independent time segment | Option S2-B: independent symbol / market | Option S2-C: independent dataset instance |
|---|---|---|---|
| Definition of independent | a disjoint, later (or held-out) evaluation window produced from a distinct acquisition | the same strategy measured on a different symbol/market with its own data | a second dataset instance/provider for the same scope |
| Data isolation | new `DatasetIdentity` + `ReplayManifest` for the replication window | new `DatasetIdentity` per symbol | new `DatasetIdentity` + new provider |
| Time isolation | required (non-overlapping with the primary window) | not required by construction | not required |
| Same dataset allowed? | yes for the *unit*; no for the *evidence* (the replication needs its own run/evidence) | no (different symbol) | no |
| Second dataset required? | yes (a second acquisition window) | yes (per-symbol data) | yes |
| Replication identity | reuse the replication run's `ResearchRun` + `EvidenceIdentityV1`; the link is a declared replication clause, not a new identity | same | same |
| Statistic | the same claim statistic on the replication population | same | same |
| Acceptance condition | to be defined (e.g. the replication edge also clears the criterion) | to be defined | to be defined |
| Minimum replications | to be defined (1? 2? one per direction?) | to be defined | to be defined |
| Provenance | replication run ref + dataset ref + window + seed | same + symbol | same + provider |
| LOCK-time placement | unit `evaluation_contract` replication clause | same | same |

```text
cycle-agreement-v1 (same dataset split into thirds) — NOT canonical R2:
  within one dataset there is no new information; it measures stability, not
  replication, and calling it "independent replication" is forbidden.
scripts/h_xsec_4h_replication.py — NOT canonical R2:
  it is the only genuine independent-replication pattern in the repo (own
  loader/grid/ranking), but CHG-2026-09-016 reclassified h-xsec as research-only
  with AUTHORITY=NONE. Canonicalising it needs a Human decision.
```

## 6. S3 — Research Unit / LOCK Options

**What the current state means.**

```text
H03-direct-no-unit  = an explicit marker meaning "H03 was measured as a direct
                      registry hypothesis with NO admitted Research Unit".
no_unit_lock.json   = a local run-root declaration that no LOCK exists and that
                      the sha256 it carries is for mechanical identity
                      completeness ONLY and must never be read as a LOCK.
```

So today H03 has a registry hypothesis, a data-admission requirement
(`req-h03-direct-v1`), real measurement evidence — and **no** unit identity, LOCK
or FINAL classification.

**Repository inventory (verified this phase).**

| Unit | admission | LOCK | boundary / classification |
|---|---|---|---|
| `BM-EDGE-ROUNDTRIP-1` | yes | yes, `lock.json` `FROZEN`/`FINAL` (`classification = R2`) | **measurement-only** |
| `BM-EDGE-FUTURES-ROUNDTRIP-1` | yes | yes, `lock.json` `FROZEN`/`FINAL` (`classification = R2`) | **measurement-only** |
| `H-OI-CASCADE-8H-SOL-BTC-ETH` (rcs-11) | yes, `ru-admission-v1`, `PASS_WITH_RECORDED_GAP` | yes, `research_unit_lock.json` | claim-bearing; `outcome_computed = NO` |
| `H-BBO-CD-BTCUSDT-H6` | yes, Tier 1 (`BOUNDARY_ONLY` / `PENDING_IDENTITY`) plus PDA amendment | **missing** | `claim_boundary = current-validation-only` |
| h-xsec / h-volx / h-liqx / h-fundrev / h-oflow / basis-carry / microstructure / experiment-1(b) / oi-only / rg-05 | preregistration only | none | not admitted as units in this form |

| Field | Option S3-A: admit H03 as a Research Unit | Option S3-B: keep H03 as historical research evidence only | Option S3-C: other (see note) |
|---|---|---|---|
| Required governance acts | Tier 1 admission boundary → Tier 2 LOCK (hypothesis identity triple, timeframes, dataset refs + fingerprint, `evaluation_contract`, human-confirmed classification) → `FINAL` | none | to be specified |
| Effect on ResearchRun | a new/admitted run bound to the unit's LOCK identity would be required for any candidate path | the current run stays research-only | — |
| Effect on Evidence | existing evidence remains valid research evidence; a candidate path would need post-LOCK evidence | unchanged | — |
| Effect on Claim | claim binding unchanged (the claim plane is independent of RU LOCK) | unchanged | — |
| Effect on Qualification | `research_unit_lock_sha256` would become a real LOCK rather than a no-unit declaration | stays as-is (honest NOT_QUALIFIED) | — |
| Effect on Candidate | becomes eligible, subject to S1/S2/S4 and the 22 bps cell | permanently ineligible | — |
| Risk | H03's v1/v1b semantics conflict must be resolved first | none | — |

```text
S3-C note (recording only, nothing chosen here): the repository shows two
different LOCK artefact shapes — `lock.json` (Artifact Schema v1) for the BM-EDGE
units and `research_unit_lock.json` (with `schema_version`, `lock_state`,
`qualification`, `status`) for rcs-11. Whether both are canonical, or whether one
must be reconciled to the other, is itself a Human question; Codex must not
merge them.
```

## 7. S4 — Production Counterpart / StrategyDefinition Options

**Why `"no-production-counterpart"` exists.** The hypothesis identity record
declares the production-side counterpart (if any) of a research hypothesis. For
H03 the declared value is the explicit none-sentinel — a designed default, not a
placeholder to be filled in casually.

```text
Research Hypothesis        ≠        Production StrategyDefinition
  (H03, a falsifiable IC/return claim)   (lineage id, version, decision
                                          definition, feature-dependency
                                          identity, source_hypothesis_ref)
```

`form_candidate` binds evidence to hypothesis
(`evidence_identity.production_hypothesis_id` must equal
`qualification.hypothesis_ref`) and requires a `CanonicalStrategyDefinition` whose
`source_hypothesis_ref` equals the same hypothesis. Mechanically writing
`H03 → StrategyDefinition` would fabricate a production identity, which the STOP
rules forbid.

| Field | Option S4-A: every unit must have a production counterpart | Option S4-B: counterpart optional; require the definition only at Candidate time | Option S4-C: other |
|---|---|---|---|
| Meaning | the hypothesis identity record must name a production counterpart before any candidate path | research units may legitimately have none; the binding is created only when a unit actually enters Candidate formation | to be specified |
| Who owns the identity | Human governance (hypothesis/strategy identity) | Human governance, exercised later | — |
| Who creates the StrategyDefinition | Human-owned definition; engineering only persists it | same, but at Candidate time | — |
| When created / LOCKed | at unit LOCK | at Candidate entry (its own freeze point) | — |
| Effect on Candidate | `EVIDENCE_HYPOTHESIS_MISMATCH` would be satisfiable for any unit | the current mismatch stays until a definition is intentionally created | — |
| Risk | forces a production identity onto units that were never meant to have one | defers the identity work, but Candidate still cannot form without it | — |

## 8. S5 — Multiplicity `VERIFIED` Options

```text
CLOSED : Holm method · correction_required · family definition · p-value source
OPEN   : what fact makes a family's multiplicity "VERIFIED"
```

| Question | S5-A: independent recomputation | S5-B: independent artefact / ledger reconciliation | S5-C: other |
|---|---|---|---|
| What is verified? | the corrected statistics for the family | the executed-attempt ledger against the declared enumeration | to be specified |
| Who verifies? | an independent verifier, separate from the producer | an existing reconciliation step | — |
| What is independent? | the code path / actor performing the recomputation | the artefact source (ledger vs declaration) | — |
| Artefact proving verification | a verification record bound to the corrected-statistics ref | the reconciliation verdict (`reconcile_attempts` semantics: unregistered / executed>declared / duplicates) | — |
| May the same producer self-verify? | no | no | — |
| Binding to the claim family | via the family's declared enumeration + corrected-statistics reference | via the enumeration-to-ledger binding | — |
| How status becomes `VERIFIED` | only from the independent verifier's record | only from a passing reconciliation record | — |

```text
Why DECLARED → VERIFIED cannot be implemented directly:
  "VERIFIED" is a claim about an independent act. If the same producer recomputes
  and sets VERIFIED, the status becomes self-attestation and loses its meaning;
  and no governance text defines what independence requires. Note also that even
  a correct VERIFIED producer unlocks nothing while R1/R2 are NOT_RUN, so it is
  not on the critical path.
```

## 9. D-OWNER — Research Cell Options

```text
Current truth : H03 LONG = -3.9335 bps · SHORT = FALSIFIED
Consequence   : H03 cannot satisfy the existing 22 bps PHASE D prerequisite.
```

| Field | Option A: continue H03 | Option B: existing closer-to-LOCK unit | Option C: new formally admitted unit |
|---|---|---|---|
| Unit | H03 (still requires S3 admission + LOCK) | `H-BBO-CD-BTCUSDT-H6` (Tier 1 admitted, needs LOCK) or `H-OI-CASCADE-8H-SOL-BTC-ETH` (already LOCKed) | a new unit, admission → LOCK from scratch |
| Strategy / hypothesis | the same MA-crossover family (already shown negative) | the unit's own preregistered hypothesis | a new hypothesis under the unit contract |
| Dataset / symbol / timeframe | would need a new scope to change the outcome | per that unit's frozen contract | chosen at admission |
| Direction | LONG (SHORT falsified) | per contract | per contract |
| Evaluation window / OOS protocol | per the A2 directional contract | per that unit's `evaluation_contract` | declared at LOCK |
| LOCK work | full admission + LOCK | LOCK only (BBO-CD) / already done (OI-CASCADE) | full admission + LOCK |
| Remaining steps to PHASE D | LOCK + 22 bps + Candidate | LOCK (or none) + 22 bps + Candidate | admission + LOCK + 22 bps + Candidate |
| Identity risk | HIGH (H03 v1/v1b semantics conflict unresolved) | low (BBO-CD has Tier 1 + amendment); medium (OI-CASCADE lock artefact shape differs) | low |
| Governance risk | medium (the unit identity was deliberately never created) | low | medium (new classification incl. the closed-line overlap check per the AMB-002 mitigation) |

```text
Repository candidates (verified): only the four rows in section 6 exist as
admission/lock artefacts. The two LOCKed BM-EDGE units are measurement-only and
are therefore excluded from Candidate formation by adopted HG-MQ-OPTION-A. That
leaves H-BBO-CD-BTCUSDT-H6 (admitted, not LOCKed) and
H-OI-CASCADE-8H-SOL-BTC-ETH (LOCKed) as the real Option-B candidates.
No target is selected here.
```

## 10. Cross-Decision Dependency Graph

```text
S1 (R1 definition) ─┐
S2 (R2 definition) ─┼→ the unit's LOCK-time evaluation_contract → S3 (unit admission/LOCK)
                    │
S3 (unit identity) ─┼→ Qualification (real lock_sha256) → QUALIFIED eligibility
S4 (production counterpart / StrategyDefinition) ─→ Candidate eligibility
S5 (multiplicity VERIFIED) ─────────→ multiplicity criterion PASS
D-OWNER (passing cell) ──→ 22 bps PHASE D prerequisite

PHASE D = S1 AND S2 AND S3 AND S4 AND (S5 if m >= 2) AND passing cell AND QUALIFIED
```

```text
Ordering consequence: S1/S2 cannot be written down before S3 decides which unit
they belong to; and no engineering work can start before S1/S2/S5 have semantics.
```

## 11. Minimal-Mainline Comparison

```text
Path 1 — continue H03
  Human decisions : S3 + S4 + S1 + S2 (+ S5 if both directions)   = 4-5
  Engineering     : robustness/replication producers + candidate wiring (after decisions)
  Research        : a new scope for H03 that must clear 22 bps (unknown outcome)
  Identity risk   : HIGH (H03 v1/v1b semantics conflict unresolved)
  Governance risk : MEDIUM (the unit identity was deliberately never created)
  Steps to PHASE D: LOCK → 22 bps cell → Candidate

Path 2 — an existing unit
  Human decisions : S1 + S2 + S5 + (S4) + a LOCK decision for the chosen unit = 3-4
  Engineering     : the same producers; candidate wiring reuses that unit's identity
  Research        : per that unit's frozen contract (BBO-CD) or already locked (OI-CASCADE)
  Identity risk   : LOW-MEDIUM (OI-CASCADE's lock artefact shape question)
  Governance risk : LOW
  Steps to PHASE D: LOCK (BBO-CD) or none (OI-CASCADE) → 22 bps cell → Candidate

Path 3 — a new unit
  Human decisions : S1 + S2 + S5 + admission/LOCK/classification + S4 = 5-6
  Engineering     : the same producers + the full admission/LOCK tooling path
  Research        : a new hypothesis from scratch
  Identity risk   : LOW
  Governance risk : MEDIUM (new classification, closed-line overlap check)
  Steps to PHASE D: admission → LOCK → 22 bps cell → Candidate

All three paths keep 22 bps unchanged and all end at the same PHASE D gate.
"Fastest" therefore means "fewest Human decisions", not "lowest bar".
```

## 12. Recommended Decision Package

```text
RECOMMENDED ≠ APPROVED. This is decision support only.
```

| Item | Recommended (advisory) | Why | Depends on | Unlocks | Does NOT change |
|---|---|---|---|---|---|
| S3 | **Option A or B, decided before S1/S2** — pick the unit first | R1/R2 are per-unit LOCK-time artefacts, so choosing the unit first avoids defining the criteria twice | Human identity decision | the LOCK-time `evaluation_contract` that S1/S2 must populate | thresholds, the claim plane, existing evidence |
| S1 | **Option S1-A or S1-B**, placed in that unit's `evaluation_contract` | both reuse existing primitives (PIT regime slicing / disjoint sub-periods); S1-C needs a declared parameter grid that does not exist yet | S3 | the `robustness` criterion can become reachable | `regime-sliced-edge-v1` stays non-canonical |
| S2 | **Option S2-A** (independent time segment) as the minimum genuinely-independent form | it is the cheapest form that satisfies "independent", and the h_xsec pattern already exists as an engineering precedent | S3 | the `replication` criterion can become reachable | same-dataset thirds stay non-canonical |
| S4 | **Option S4-B** (counterpart optional; definition required at Candidate time) | avoids forcing a production identity onto research-only units | S3 + the S4 owner | Candidate can form for units that intentionally acquire a definition | no identity is minted by the choice |
| S5 | **define it, or explicitly record it as DEFERRED** | it is not on the critical path while R1/R2 are unmet, and leaving it undefined is a legitimate decision | Human | multiplicity PASS for multi-direction units | no producer says `VERIFIED` today |
| OWNER | **Path 2** if fewest Human decisions is the priority; **Path 3** if a clean identity is prioritised | Path 2 has the fewest steps to PHASE D; Path 3 has the lowest identity risk | S3 | a route to the 22 bps prerequisite | 22 bps unchanged in every path |

```text
What this recommendation explicitly does NOT do:
  it does not choose the unit, does not define the criteria values, does not
  approve anything, does not authorise engineering, and does not touch 22 bps.
```

## 13. Final Decision Sheet

| ID | Decision | Option A | Option B | Option C | Recommended |
|---|---|---|---|---|---|
| S1 | R1 robustness | regime-slice | temporal sub-period | parameter perturbation | A or B, inside the unit's LOCK contract |
| S2 | R2 replication | independent time segment | independent symbol/market | independent dataset instance | A |
| S3 | Unit / H03 | admit H03 (admission → LOCK → FINAL) | keep H03 as historical evidence only; choose another unit | other (finish BBO-CD's LOCK, or use the locked OI-CASCADE) | decide before S1/S2 |
| S4 | production counterpart | required for every unit | optional; required only at Candidate | other | B |
| S5 | multiplicity `VERIFIED` | independent recomputation | ledger/artefact reconciliation | other | define it, or record DEFERRED |
| OWNER | next cell | continue H03 with a new scope | an existing unit (BBO-CD to LOCK, or the locked OI-CASCADE) | a new formally admitted unit | Path 2 if fewest decisions |

```text
Human Approval Required = YES
Engineering Authorized  = NO
```

## 14. Final Boundary

```text
Code Changes       = NONE
Test Changes       = NONE
Governance Changes = NONE
Contract Changes   = NONE
Threshold Changes  = NONE
Identity Created   = NONE
Frozen Zone        = ZERO-DIFF
Commit             = NOT DONE
Push               = NOT DONE
Real Orders        = ZERO
```

# VS-02D Phase B.3 — Parameter Calibration / Decision Support

> **Type:** calibration-only decision support. **No Human decision is taken here**,
> **no governance is materialized**, **no implementation** was performed, and no
> canonical artifact was produced or modified.
> **Everything produced by this phase is labelled `CALIBRATION ONLY — NOT CANONICAL
> EVIDENCE — NOT QUALIFICATION INPUT`.**
> **Baseline:** `master` @ `33b8066`, 2026-10-01. Frozen Zone ZERO-DIFF.

---

## 1. Executive Summary

```text
VS-02D B.3 = COMPLETE

H03 real evidence used : data/foundation_runs/vs02c-h03-foundation (read-only)
local calibration data : data/experiment1b_research/raw/{BTC,ETH}USDT-1h.csv (52,000 bars each)
new code               : scripts/research_calibration/ (calibration-only, no src/ change)
```

Five findings materially change the decision picture:

1. **The current H03 event population is PIT-regime-homogeneous.** All 14 LONG and all
   14 SHORT events carry the same regime label (`ranging`) over the 1,000-bar window.
   The adopted D-R1 semantic (PIT regime partition) therefore yields **exactly one
   partition** — the criterion degenerates into the claim's own statistic and adds no
   cross-partition information for *this* run.
2. **Any N-of-M pass condition with M >= 2 is inapplicable to H03** (one partition);
   a design that admits N-of-M must define the single-partition case explicitly.
3. **The minimum-sample choice is decisive, not cosmetic.** With per-partition n = 14:
   a floor of 10 keeps the partition eligible; a floor of 15 makes it under-populated and
   leaves the outcome entirely to the under-populated rule.
4. **Real BTC/ETH 1h data calibrate the D-R2 parameters.** Across 52 non-overlapping
   1,000-bar windows: temporal replication (k vs k+2) shows median |delta| = 30.0 bps,
   p90 = 97.7 bps, same-sign rate 0.78; cross-market shows median |delta| = 44.4 bps,
   p90 = 102.1 bps, same-sign 0.80. **Interval overlap accepts ~98-100% — it is nearly
   vacuous at n ~ 20 per window**, while tight absolute tolerances (<= 5 / <= 10 bps)
   accept 2-21%.
5. **Per-window event counts in that data are 16-31.** A replication minimum sample of
   20 would leave **0 of 52** windows eligible; 15 leaves 3-4; 10 leaves 38-41; 5 leaves
   all 52.

No candidate is recommended and no parameter is adopted. Section 9 gives the candidate
matrix with evidence strength; section 12 lists the exact inputs the Human needs.

---

## 2. Baseline

```text
HEAD              33b8066   branch master
tracked WIP       20 files modified, +882 / -38 (pre-existing; untouched)
staged WIP        0
untracked WIP     114 entries (before this phase) + the files listed in section 14
Frozen Zone       ZERO-DIFF
14 parameters     all still OPEN (R1-1..R1-3, R2-1..R2-8, R3-1..R3-3)
D-R4              OPEN / separate
Governance        OUTSTANDING · Implementation authorization NOT GRANTED
```

Read-only inputs consulted: the B.2 package and both drafts, the A.1/A.3 records, the
Phase B/B.1 reconciliation documents, `docs/governance/*` (constitution, anti-drift,
audit protocol, KNOWN-AMBIGUITIES, FORBIDDEN-SHORTCUTS, CHANGE-LEDGER), ADR-0514 /
0509 / 0510, the qualification and multiplicity contracts, and the real H03 run.
No network access; no Binance; no new dataset.

---

## 3. Current 14-Parameter Gap

| # | Parameter | Status | Empirically calibratable in this phase? |
|---|---|---|---|
| R1-1 | robustness pass condition | OPEN | **yes** (real H03 partitions + null models) |
| R1-2 | robustness minimum sample | OPEN | **yes** (real H03 partition sizes) |
| R1-3 | under-populated handling | OPEN | **yes** (real H03 has an under-populated case at floor >= 15) |
| R2-1 | acquisition scope | OPEN | partly — no acquisition is permitted; existing local data only |
| R2-2 | comparison metrics | OPEN | **yes** (existing local data) |
| R2-3 | acceptance condition | OPEN | **yes** (existing local data) |
| R2-4 | minimum sample | OPEN | **yes** (existing local data) |
| R2-5 | under-populated handling | OPEN | partly (structure only; no canonical rule exists) |
| R2-6 | symbol compatibility | OPEN | partly (BTC vs ETH only; other rules unidentifiable) |
| R2-7 | provider rule | OPEN | **no** (single local provider; unidentifiable) |
| R2-8 | one-vs-both composition | OPEN | **no** — governance/design choice, not statistical |
| R3-1 | verifier ownership | OPEN | architectural analysis only |
| R3-2 | verification schema | OPEN | architectural analysis only |
| R3-3 | failure representation | OPEN | vocabulary analysis only |

---

## 4. Calibration Methodology

```text
code      scripts/research_calibration/h03_parameter_calibration.py   (new, calibration-only)
results   scripts/research_calibration/h03_parameter_calibration_results.json
no src/ · no tests/ · no contracts/ · no governance/ · no data/ write · no network
```

```text
A. H03 real-run branch (R1)
   bars      data/foundation_runs/vs02c-h03-foundation/dataset/bars.jsonl (1,000 closed 1h bars)
   events    directional_claim/<long|short>/submission.json : point_timestamps (14 each)
             directional_claim/<long|short>/measurement.json : signed_returns_bps (14 each)
   alignment asserted: point count == return count, and first/last observation timestamps equal
   labels    PIT regime label per event via the existing pure primitive
             `label_regime_from_bars` over the 60-bar window ENDING at the signal bar
             (bars[signal-59 : signal+1]) — the same window convention as
             `filter_events_by_regime(lookback=60)`
   stats     the existing `_edge_stats(returns, cost_bps=17, min_samples, min_edge_bps)`
   conditions A every eligible partition edge > 0 · B every eligible partition CI-low > 0 ·
              C sign consistency (identical to A for a directional claim) ·
              D N-of-M over eligible partitions, N/M in {1/2, 2/3, 3/4, 4/5}
   nulls     1000 replications of (i) partition-permutation (returns shuffled across the
              observed partition sizes) and (ii) sign-permutation (each return's sign flipped
              with p = 0.5) — both preserve the observed magnitudes

B. local-data branch (R2)
   data      data/experiment1b_research/raw/{BTC,ETH}USDT-1h.csv (52,000 hourly bars each)
   windows   52 non-overlapping 1,000-bar windows per symbol (~41 days, matching H03's scale)
   rule      calibration-only H03-style EVENT approximation: MA(20/50) crossover,
             entry = next bar close, exit = entry + 9 bars, cost 17 bps applied once
   temporal  window k (primary) vs window k+2 (held-out later window), per direction
   cross     window k, BTC vs ETH, per direction
```

```text
HONEST LIMITATIONS (all results are descriptive, not inferential)
  * the R2 rule is a calibration approximation of the H03 EVENT rule, not the canonical pipeline
  * the k vs k+2 pairing is pre-declared but arbitrary; windows recur across pairs, so the pairs
    are NOT independent and no p-value is reported from them
  * no provider/market-structure variation exists locally, so R2-6 / R2-7 are unidentifiable
  * the registry regime engine labels 1000-bar windows of this symbol as a single regime, so the
    regime-partition dimension is under-identified for H03 itself
```

---

## 5. R1 Calibration

### 5.1 The H03 partition structure (fact)

```text
LONG   14 events  ->  PIT regime labels: ranging x14   => 1 partition
SHORT  14 events  ->  PIT regime labels: ranging x14   => 1 partition
```

```text
CONSEQUENCE  with one partition, a "partition robustness" criterion is not an independent
test — it restates the claim's own statistic. This is a property of THIS run's window
(1,000 bars, ~41 days), not a general claim about the H03 hypothesis.
```

### 5.2 Minimum-sample sweep (R1-2)

| per-partition floor | eligible partitions | under-populated | LONG A (edge>0) | LONG B (CI-low>0) | SHORT A | SHORT B |
|---|---|---|---|---|---|---|
| 5 | 1 | 0 | PASS | FAIL | FAIL | FAIL |
| 10 | 1 | 0 | PASS | FAIL | FAIL | FAIL |
| 15 | 0 | 1 | (inapplicable) | (inapplicable) | (inapplicable) | (inapplicable) |
| 20 | 0 | 1 | (inapplicable) | (inapplicable) | (inapplicable) | (inapplicable) |
| 25 / 30 / 40 / 50 | 0 | 1 | (inapplicable) | (inapplicable) | (inapplicable) | (inapplicable) |

```text
single-partition statistic (cost 17 bps, 1.96 x SE)
  LONG   edge 88.741 bps · std 195.057 · n 14 · SE 52.13 -> CI low ≈ -13.4  -> B fails
  SHORT  edge  -7.251 bps · std  70.654 · n 14 · SE 18.88 -> CI low ≈ -44.3  -> B fails
therefore the two candidate families separate sharply on this run:
  A-family (edge > 0):        LONG PASS / SHORT FAIL
  B-family (CI-low > 0):      LONG FAIL / SHORT FAIL
  floor >= 15:                outcome decided entirely by R1-3
```

### 5.3 N-of-M sweep (R1-1 option D)

```text
eligible partitions = 1 for every floor <= 14  =>  every M >= 2 rule reports
`rule_applicable = false` at 1/2, 2/3, 3/4 and 4/5.

=> an N-of-M pass condition is NOT USABLE on the current H03 run unless the rule itself
   defines what happens when fewer than M partitions are eligible.
   (An N-of-M rule is therefore a design choice that must carry an explicit single-partition clause.)
```

### 5.4 Null-model behaviour (calibration only)

```text
floor 5 and 10 (the only floors where a partition is eligible)

                       partition-permutation FPR      sign-permutation FPR
  condition A (edge>0)    1.00  (LONG)  0.00 (SHORT)    0.34 / 0.37   (LONG)
                                                    0.18 / 0.20   (SHORT)
  condition B (CI>0)      0.00  (both)                  0.007-0.011  (LONG)
                                                        0.002-0.004  (SHORT)

reading
  * with ONE partition the partition-permutation null cannot change anything, so FPR_A = 1.0
    for LONG — i.e. condition A is not a test on this run at all (it is the claim statistic).
  * condition B is much more conservative under sign permutation (FPR ~ 0.002-0.011) than
    condition A (FPR ~ 0.18-0.37) — an expected ordering (a CI-lower-bound rule tests at a
    stricter effective level than a sign rule), and the first empirical anchor for the
    A vs B trade-off.
  * these numbers describe a degenerate single-partition case; they are NOT a general FPR
    for the criterion and must not be quoted as such.
```

### 5.5 R1-3 candidates (structure only)

| Rule | Effect when every partition is under-populated (floor >= 15 on H03) | Auditability | Risk |
|---|---|---|---|
| `NOT_RUN` | criterion unresolved; qualification cannot reach QUALIFIED | high (explicit "not tested") | none statistical; leaves the claim untested |
| `FAIL` | criterion fails; the run reads as "robustness disproved" | high | states a negative result that was never measured (over-claiming the opposite direction) |
| `EXCLUSION_WITH_RECORD` | under-populated partitions are reported and dropped; remaining partitions decide | medium — depends entirely on the record | **selection-bias risk**: dropping the partitions that are hard to populate can accept a rule that only ever sees easy slices |

```text
NOTE  on the current H03 run, floor >= 15 leaves ZERO usable partitions, so
EXCLUSION_WITH_RECORD would leave an empty evidence set. A rule that then reads "vacuously PASS"
would be a fabrication; the candidate must state what an empty remaining set means.
Any exclusion design that requires new governance semantics (for example a declared exclusion
policy object) is a STOP condition rather than something to implement here.
```

---

## 6. R2 Calibration (existing local BTC/ETH 1h data)

### 6.1 Data and window structure

```text
BTCUSDT-1h.csv : 52,000 hourly bars -> 52 non-overlapping 1,000-bar windows
ETHUSDT-1h.csv : 52,000 hourly bars -> 52 non-overlapping 1,000-bar windows
per-window event counts (BTC, both directions): 16, 24, 24, 16, 19 ... range 16-31, median ~21
```

### 6.2 Minimum-sample sensitivity (R2-4)

| floor | BTC windows with >= floor (long side) | ETH windows with >= floor |
|---|---|---|
| 5 | 52 / 52 | 52 / 52 |
| 10 | 38 / 52 | 41 / 52 |
| 15 | 4 / 52 | 3 / 52 |
| 20 | **0 / 52** | **0 / 52** |
| 30 / 50 | 0 / 52 | 0 / 52 |

```text
=> a replication minimum sample of 20 or more makes replication IMPOSSIBLE at H03's window
   scale on this data; 15 nearly so (3-4 usable windows out of 52); 10 keeps ~73-79%; 5 keeps all.
Temporal and Cross-Market must each state their floor — the two columns above are the same
underlying population, so they cannot be assumed equal by construction.
```

### 6.3 Acceptance-condition behaviour (R2-3)

```text
temporal replication: window k (primary) vs window k+2 (held-out)   n = 100 pairs
  median |delta| = 30.0 bps     p90 |delta| = 97.7 bps
  same sign ............... 0.78      |delta| <= 5 bps ..... 0.08
  CI overlap .............. 0.98      |delta| <= 10 bps .... 0.21
  rel <= 25% .............. 0.23      |delta| <= 20 bps .... 0.40
  rel <= 50% .............. 0.39      |delta| <= 50 bps .... 0.66
  rel <= 100% ............. 0.60      |delta| <= 100 bps ... 0.90

cross-market replication: same window, BTC vs ETH                n = 104 pairs
  median |delta| = 44.4 bps     p90 |delta| = 102.1 bps
  same sign ............... 0.80      |delta| <= 5 bps ..... 0.02
  CI overlap .............. 1.00      |delta| <= 10 bps .... 0.09
  rel <= 25% .............. 0.09      |delta| <= 20 bps .... 0.25
  rel <= 50% .............. 0.28      |delta| <= 50 bps .... 0.54
  rel <= 100% ............. 0.54      |delta| <= 100 bps ... 0.88
```

```text
reading (descriptive, not inferential)
  * CI overlap is nearly vacuous at this sample size (0.98-1.00): per-window intervals are wide
    (n ~ 21), so overlap accepts almost everything and discriminates little.
  * tight absolute deltas are the opposite extreme: <= 5 bps accepts 2-8% and <= 10 bps 9-21%.
  * same-sign acceptance (0.78-0.80) sits between the extremes and is the most interpretable
    "direction preserved" statement — but a sign rule says nothing about magnitude.
  * cross-market deltas are systematically larger than temporal deltas (median 44.4 vs 30.0 bps;
    <= 10 bps acceptance 0.09 vs 0.21), i.e. the two dimensions are NOT interchangeable, which is
    directly relevant to R2-8.
  * the h-xsec `1e-6` tolerance would accept 0 of these pairs (it is an equality check, not a
    research replication rule) — recorded here only as a determinism reference.
```

### 6.4 Comparison metrics (R2-2)

```text
measurable from the existing local data
  same directional edge statistic (net bps after 17 bps cost)  -> yes
  sign agreement                                               -> yes
  dispersion (per-window std of event returns)                 -> yes
  CI width / overlap                                           -> yes (see the vacuity caveat)
  relative deviation against the primary edge                  -> yes
NOT measurable / would require a NEW metric
  any distribution-shape statistic that the project does not already compute
  => creating a new canonical metric is a STOP condition; none was created.
```

### 6.5 R2-6 / R2-7 / R2-8 (identification limits)

```text
R2-6 symbol compatibility : only BTC and ETH exist locally, both spot USDT-quoted, one provider.
    Therefore the candidate rules (spot<->spot, same quote asset, same venue, same market type,
    same liquidity class) are NOT distinguishable from the available data. The question
    "does the rule prove strategy portability or market-specific replication?" is
    UNKNOWN from local evidence.
R2-7 provider rule : a single local provider exists; "same provider required?" cannot be
    empirically tested. Binance was NOT promoted to a mandatory provider.
R2-8 one-vs-both : governance/design, not statistics. The only empirical input this phase can
    supply is that cross-market deltas are larger and acceptance is stricter than temporal ones
    (section 6.3), i.e. AND is materially harder than OR. No composition is adopted.
```

---

## 7. R3A Architecture Analysis (no statistics)

| Candidate owner | Responsibility today | Inputs | Outputs | Plane | Risk of ownership expansion |
|---|---|---|---|---|---|
| `application/certification_provenance.py` (`verify_certification_provenance`) | single trust root for CertificationDecision provenance | decision artifact, store, ledger | verdict (ok / reasons) | Certification | high: it is the Certification trust root; adding a claim-plane verifier here mixes planes |
| `application/candidate_provenance.py` (`verify_candidate_provenance_binding`) | candidate ↔ provenance binding | candidate, entity refs | verdict | Candidate | high: sits above Qualification |
| `application/qualification_result_verifier.py` (`verify_qualification_result`, `..._reference`) | existence / schema / fingerprint / unit & hypothesis & contract binding / criterion resolution | QualificationResult, store | verdict | Qualification | **medium-low**: same plane as the criterion, already the verifier of the artifact that consumes the criterion |
| `application/measurement_qualification_verifier.py` | measurement-only qualification verification | measurement qualification result | verdict | measurement-only Qualification | medium: different qualification subtype, different admission boundary |
| `application/production_execution_authorization_verifier.py` | production execution authorization | authorization artifact, intent | verdict | Execution/Production | very high: execution plane, forbidden here |

```text
ARCHITECTURE OBSERVATION (not a selection)
  the closest plane match is the qualification verifier, because the multiplicity family record
  is consumed by the same QualificationResult that verifier already checks. The certification and
  production-execution verifiers are plane-mismatched; the candidate and measurement-only
  verifiers sit above/diagonal to the criterion.

No owner was selected. Phase B.1 measured that none of the five is commissioned for multiplicity,
so R3-1 remains HUMAN-DECISION-REQUIRED. A NEW owner remains a STOP condition.
```

### 7.1 R3-3 failure-behaviour scenarios against the existing vocabulary

```text
vocabulary (unchanged): NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED

scenario                                   existing legal expression
  recomputation MATCHES the declared values -> only `VERIFIED` conveys success; nothing produces it
  recomputation DIFFERS                      -> no legal state (BLOCKED means "method missing")
  verifier unavailable                       -> no legal state; the criterion simply stays NOT_RUN
  input artifact missing                     -> NOT_RUN (matches the producer's existing rule)
  input artifact tampered                    -> for a *supplied* criterion artifact the qualification
                                                producer yields FAIL on sha256 mismatch
                                                (`qualification_result_producer.py:63-73`);
                                                for multiplicity under a governance object the
                                                status mapping dominates (:75-86) and FAIL is
                                                not reachable that way

=> a genuine GOVERNANCE GAP exists for "verification failed": the vocabulary has no failure
   state, `BLOCKED` is taken, and no new status may be invented. Three analysis options
   (A: stay NOT_RUN · B: artifact-level outcome · C: other) were recorded in B.2 and remain
   HUMAN-DECISION-REQUIRED. No vocabulary change was made.
```

---

## 8. H03 Current-Run Impact (the five questions)

```text
run        data/foundation_runs/vs02c-h03-foundation
ResearchRun b50a4cbc…   EvidenceIdentity bc69f60d…   contract v2 c3dbf40d…
LONG  n 14 · edge 88.741 bps · std 195.057 · claim CLAIMED
SHORT n 14 · edge -7.251 bps · std  70.654 · claim NOT_CLAIMED
MBB   LONG CI [15.484, 166.233] · SHORT CI [-30.977, 33.923] (inference artifact, unchanged)
```

**Q1 — effect of different R1 minimum samples.**
```text
floor <= 14  -> the single partition stays eligible; the criterion is evaluable
floor >= 15  -> 0 partitions eligible, 1 under-populated; the outcome is decided by R1-3 alone
```

**Q2 — how different pass conditions classify the current H03.**
```text
A (every partition edge > 0)   : LONG PASS · SHORT FAIL
B (every partition CI-low > 0) : LONG FAIL · SHORT FAIL   (LONG CI-low ≈ -13.4)
C (sign consistency)           : identical to A for a directional claim
D (N-of-M, M >= 2)             : inapplicable — only one partition exists
```

**Q3 — does H03 have regime-partition under-population?**
```text
YES at any floor > 14, and more fundamentally the run has exactly ONE regime partition, so the
regime dimension carries no within-run variation (all 14 events per direction label `ranging`).
```

**Q4 — can the current data support Temporal Replication calibration?**
```text
NOT for this run: H03 holds a single 1,000-bar window and no second non-overlapping window was
authorized. The calibration in section 6 shows the method on existing local BTC data, but it is
CALIBRATION ONLY and is not H03 replication evidence.
```

**Q5 — can the current data support Cross-Market Replication calibration?**
```text
DATA INSUFFICIENT for H03: no second symbol exists in the canonical foundation. The local
BTC/ETH pair calibrates the method (section 6), but it is not the H03 hypothesis on a second
market and must never be presented as replication evidence. No data was acquired.
```

---

## 9. Candidate Parameter Matrix

```text
evidence labels
  EMPIRICALLY SUPPORTED      = measured on real data in this phase
  ARCHITECTURALLY SUPPORTED  = follows from existing code/contract structure
  DESIGN CHOICE              = a values/scope decision no data can settle
  UNKNOWN                    = not identifiable from available data
Evidence strength: HIGH / MEDIUM / LOW / NONE     Basis: REAL DATA / EXISTING CODE / EXISTING CONTRACT /
  CALIBRATION EXPERIMENT / ARCHITECTURE ANALYSIS / DESIGN JUDGMENT
```

| Parameter | Candidate A | Candidate B | Candidate C | Evidence | Risk | Hypothetical H03 impact |
|---|---|---|---|---|---|---|
| R1-1 | edge > 0 per partition (EMPIRICALLY SUPPORTED, MEDIUM, REAL DATA) | CI-low > 0 per partition (EMPIRICALLY SUPPORTED, MEDIUM, REAL DATA) | N-of-M with an explicit single-partition clause (DESIGN CHOICE, LOW) | §5.2-§5.4 | A has FPR ~0.18-0.37 under sign permutation; B is conservative but FAILs H03 LONG; C is inapplicable today | A → LONG PASS/SHORT FAIL · B → both FAIL · C → n/a |
| R1-2 | floor 5 (EMPIRICALLY SUPPORTED, LOW — no test power) | floor 10 (EMPIRICALLY SUPPORTED, MEDIUM — matches current code default; must be Human-adopted, not inherited) | floor 15 (EMPIRICALLY SUPPORTED, MEDIUM — makes H03 under-populated) | §5.2 | lower floors admit noise; higher floors make the criterion unusable at H03's scale | 5/10 → evaluable · >= 15 → decided by R1-3 |
| R1-3 | `NOT_RUN` (ARCHITECTURALLY SUPPORTED, MEDIUM, EXISTING CODE) | `FAIL` (DESIGN CHOICE, LOW) | `EXCLUSION_WITH_RECORD` (DESIGN CHOICE, LOW + selection-bias risk) | §5.5 | FAIL asserts an unmeasured negative; exclusion can silently drop the hard slices (on H03 it would empty the set) | NOT_RUN → honest unresolved · FAIL → negative claim · exclusion → empty set today |
| R2-1 | temporal scope on the existing BTC symbol (DESIGN CHOICE, LOW — requires an approved window) | cross-market BTC→ETH (DESIGN CHOICE, LOW — requires an approved symbol) | `NO ACQUISITION` (DESIGN CHOICE, NONE) | §6 | any choice needs an acquisition authorization that does not exist | no acquisition → R2 NOT_RUN |
| R2-2 | same directional edge statistic (EMPIRICALLY SUPPORTED, HIGH, REAL DATA) | edge + sign agreement (EMPIRICALLY SUPPORTED, MEDIUM) | edge + dispersion/CI (EMPIRICALLY SUPPORTED, LOW — CI overlap is nearly vacuous) | §6.4 | new metrics would require new semantics (STOP) | n/a (metric set only) |
| R2-3 | same sign (EMPIRICALLY SUPPORTED, MEDIUM: 0.78 temporal / 0.80 cross) | absolute delta <= 10 bps (EMPIRICALLY SUPPORTED, MEDIUM: 0.21 / 0.09) | CI overlap (EMPIRICALLY SUPPORTED, LOW: 0.98 / 1.00 — nearly vacuous) | §6.3 | tight deltas reject almost everything cross-market; overlap accepts nearly everything | n/a today (no replication data) |
| R2-4 | 5 (EMPIRICALLY SUPPORTED, LOW) | 10 (EMPIRICALLY SUPPORTED, MEDIUM: 38-41 of 52 windows) | 15-20 (EMPIRICALLY SUPPORTED — 20 leaves 0 of 52) | §6.2 | a floor >= 20 makes replication unattainable at this window scale | n/a today |
| R2-5 | `NOT_RUN` (ARCHITECTURALLY SUPPORTED) | `FAIL` (DESIGN CHOICE) | `EXCLUSION_WITH_RECORD` + record requirement (DESIGN CHOICE, LOW — selection-bias risk) | §6.2 | dropping under-populated windows can drop precisely the hardest dimension | n/a today |
| R2-6 | spot↔spot + same quote asset (UNKNOWN, NONE — untestable locally) | same venue + market type (UNKNOWN) | liquidity class (UNKNOWN) | §6.5 | choice determines whether the claim proves portability or market-specificity | n/a today |
| R2-7 | same provider required (UNKNOWN, NONE) | provider-agnostic (UNKNOWN) | provider identity binding (UNKNOWN) | §6.5 | single-provider data cannot distinguish these | n/a today |
| R2-8 | Temporal only (DESIGN CHOICE) | Cross-Market only (DESIGN CHOICE) | AND (harder: cross deltas exceed temporal) / OR (easier) | §6.3, §6.5 | composition changes the meaning of replication PASS and the difficulty materially | n/a today |
| R3-1 | qualification verifier owner (ARCHITECTURALLY SUPPORTED, MEDIUM — same plane) | certification/candidate provenance (ARCHITECTURALLY SUPPORTED, LOW — plane mismatch) | measurement-qualification verifier (ARCHITECTURALLY SUPPORTED, LOW) | §7 | plane mixing; a NEW owner is a STOP condition | no verifier → multiplicity NOT_RUN |
| R3-2 | reuse the existing provenance/binding payload shape (ARCHITECTURALLY SUPPORTED, MEDIUM) | extend the multiplicity record with an outcome field (ARCHITECTURALLY SUPPORTED, LOW — new schema) | — | §7, §7.1 | a new canonical identity is a STOP condition | n/a |
| R3-3 | A: unverified ⇒ criterion stays NOT_RUN (ARCHITECTURALLY SUPPORTED, MEDIUM) | B: audit trail needed → artifact-level outcome (ARCHITECTURALLY SUPPORTED, MEDIUM) | C: other (UNKNOWN) | §7.1 | B without a canonical schema leaves the failure un-auditable; A loses the failure reason | multiplicity stays NOT_RUN |

```text
ALL CANDIDATES TESTED are recorded above; none is selected, ranked or recommended.
CALIBRATION MULTIPLE-COMPARISON RISK: many candidate rules were evaluated on the same local data,
so the acceptance rates are descriptive and must not be treated as inferential p-values.
No calibration multiplicity was written into any canonical research multiplicity.
```

---

## 10. Hypothetical Qualification Impact (offline, NOT ADOPTED)

```text
IF a candidate set were adopted, the current H03 run would produce:

  R1 = PASS   if floor <= 14 and the condition family is A/C (LONG); FAIL for SHORT
  R1 = FAIL   if the condition family is B (both directions fail the CI-lower test)
  R1 = NOT_RUN if the floor is >= 15 (the single partition is under-populated)
  R2 = NOT_RUN (no second dataset exists; DATA INSUFFICIENT, section 8 Q4/Q5)
  R3 = NOT_RUN (no verifier exists; no path can produce VERIFIED)

  Qualification = NOT_QUALIFIED in every combination, because R2 and R3 cannot PASS today.

HYPOTHETICAL · NOT ADOPTED · nothing was written to any QualificationResult, claim artifact or
research artifact.
```

---

## 11. Risks / Limitations

```text
1  the regime dimension is degenerate for the current H03 window (one partition), so R1 cannot
   be validated as a partition test on H03 itself
2  the R2 experiment uses a calibration approximation of the H03 rule and a single provider /
   single market pair; results are descriptive only
3  window pairs overlap across pairings, so no significance is claimed
4  conditions A and C coincide for a directional claim (a finding, not an oversight)
5  CI-overlap acceptance is nearly vacuous at the observed sample sizes
6  R2-6 / R2-7 are unidentifiable from local data; any value chosen there is a governance choice
7  multiple-comparison risk applies to this calibration (many rules on one dataset)
8  no calibration result may be promoted into canonical evidence, an EvidenceIdentity, a
   ResearchRun, a claim, a qualification result or a certification
```

---

## 12. Human Decision Inputs

```text
D-R1
  R1-1  evidence supports choosing between an edge>0 family and a CI-lower family;
        the choice is a strictness decision (FPR ~0.18-0.37 vs ~0.002-0.011 under the sign null)
  R1-2  the run's single partition holds n = 14: floor <= 14 keeps it, floor >= 15 does not
  R1-3  with one partition, NOT_RUN is the only option that does not state an unmeasured result,
        unless the Human prefers FAIL for "insufficient evidence" or an explicit exclusion policy

D-R2
  R2-1  needs an approved scope (or an explicit NO ACQUISITION)
  R2-2  same-direction edge + sign agreement are the only metrics that are both measurable and
        discriminating; CI overlap is measurable but nearly vacuous
  R2-3  acceptance rates measured: same sign 0.78-0.80 · |delta|<=10 bps 0.09-0.21 ·
        |delta|<=20 bps 0.25-0.40 · CI overlap 0.98-1.00 (temporal vs cross-market respectively)
  R2-4  floor 10 keeps 38-41 of 52 windows; 15 keeps 3-4; 20 keeps 0
  R2-5  as R1-3, with an explicit selection-bias warning for exclusion
  R2-6 / R2-7  UNKNOWN from local data — governance choices
  R2-8  AND is materially harder than OR (cross-market deltas exceed temporal deltas)

D-R3A
  R3-1  the qualification verifier is the only plane-matched existing owner; none is commissioned
  R3-2  a schema can likely be expressed with existing provenance/binding shapes, but the
        canonical-vs-metadata split must be stated; a new canonical identity is a STOP
  R3-3  no legal failure state exists — the vocabulary gap is confirmed, not resolved
```

---

## 13. Governance Boundary

```text
governance materialization ..... NOT performed (still OUTSTANDING)
CHANGE-LEDGER .................. NOT touched
new governance artifact ........ NONE
new Human Gate ................. NONE
thresholds (22/17/50/net>0) .... UNCHANGED
H03 statistical contract v2 .... READ-ONLY INPUT (not modified, regenerated or rebound)
H03 EVENT semantics / horizon / MBB parameters ... UNCHANGED
identity / binding namespaces .. NONE created
none of the calibration results is adopted semantics
```

---

## 14. Implementation Boundary

```text
files created by this phase
  docs/system-reconstruction/12-vs02d/VS-02D-PHASE-B3-PARAMETER-CALIBRATION.md   (this report)
  scripts/research_calibration/h03_parameter_calibration.py                     (calibration-only)
  scripts/research_calibration/h03_parameter_calibration_results.json           (calibration output)

new directory justification: the order's §2 names `scripts/research_calibration/` as the preferred
calibration-only path; it did not exist and was created for this purpose only. No file under
src/ · tests/ · contracts/ · docs/governance/ · ADR/ · config/ · data/ was created or modified.

Source canonical semantics = ZERO-DIFF      Tests = ZERO-DIFF      Contracts = ZERO-DIFF
Governance = ZERO-DIFF                      CHANGE-LEDGER = ZERO-DIFF
Frozen Zone = ZERO-DIFF                     H03 LOCK = ZERO-DIFF
Data acquisition = ZERO NEW                 Orders = ZERO
Commit = NOT DONE                           Push = NOT DONE
```

```text
verification run: git diff --check (clean) + the calibration script itself (exit 0)
NOT run: full pytest · Binance · real replication · qualification production · certification · orders
```

---

## 15. Final Verdict

```text
VS-02D B.3 = COMPLETE

1  14 parameters current status ..... all still OPEN (no decision taken here)
2  candidate parameter sets ......... section 9 (every candidate, no ranking, no recommendation)
3  calibration evidence ............. sections 5-7 (H03 real run + BTC/ETH local data)
4  H03 impact ....................... section 8 (Q1-Q5) and section 10 (hypothetical qualification)
5  unknowns ......................... R2-6 symbol compatibility · R2-7 provider rule ·
                                      R2-8 composition · R3-2 schema detail ·
                                      and the regime-partition power of any R1 rule
6  Human decisions still required ... all 14 (B.2 §9) + governance materialization +
                                      implementation authorization
7  governance boundary .............. unchanged; nothing materialized
8  implementation boundary .......... unchanged; nothing implemented

NO GOVERNANCE CHANGE · NO CONTRACT CHANGE · NO QUALIFICATION CHANGE · NO CLAIM CHANGE ·
NO NEW DATA ACQUISITION · NO ORDER · NO COMMIT · NO PUSH
```

```text
STOP.
```

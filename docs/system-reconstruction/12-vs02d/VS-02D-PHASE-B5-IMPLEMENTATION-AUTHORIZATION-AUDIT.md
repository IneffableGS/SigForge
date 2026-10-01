# VS-02D — Implementation Authorization Audit (post Human Decision Closure)

> **Type:** read-only authorization audit. **No code was written, no artifact created,
> no data acquired, no qualification/certification run, no commit.**
> **Baseline:** `master` @ `093ae44`, 2026-10-01. Frozen Zone ZERO-DIFF.
> **Purpose:** decide which of R1 / R3 may be implemented under the existing contracts,
> and keep R2 blocked.

---

## 1. Reconciliation

```text
HEAD ...................... 093ae44  (docs-only commit: governance artifact + VS-02D decision docs)
branch .................... master
tracked WIP ............... 20 files modified (pre-existing; untouched)
untracked WIP ............. 114 entries
Frozen Zone ............... ZERO-DIFF
H03 run artifacts ......... untouched (git status on data/foundation_runs/vs02c-h03-foundation = empty)
H03 Statistical Contract v2  ZERO-DIFF (read-only input)
governance artifact ....... docs/governance/2026-10-01-vs02d-qualification-criteria-decision.md  EXISTS
CHANGE-LEDGER row ......... CHG-2026-09-071  present on disk
```

```text
governance consistency check: the artifact's 14 recorded values match the Decision Closure
report exactly (R1-1 edge>0 AND CI-low>0 · R1-2 n>=10 · R1-3 NOT_RUN · R2-1 Temporal only +
no acquisition · R2-2 edge+sign · R2-3 same sign · R2-4 Temporal 10 / Cross-Market N/A ·
R2-5 NOT_RUN · R2-6 spot<->spot + same quote · R2-7 binding YES / same provider NO / same venue NO ·
R2-8 Temporal only · R3-1 qualification_result_verifier.py · R3-2 existing shape · R3-3 artifact
outcome). No discrepancy -> no STOP.
```

---

## 2. R1 Implementation Readiness (10 required answers)

**Q1 — canonical PIT regime label producer.**
```text
alpha/regime_label.py :: label_regime_from_bars(bars, *, symbol, fear_greed_index) — PURE, PIT
  (HR-3: the caller supplies bars ENDING at the label timestamp; implemented by RegimeEngineV3)
alpha/regime_label.py :: annotate_regime_labels / RegimeLabelStore — the persisted label store
  (ADR-0509 / ADR-0510); the CLI path `alpha regime-label` writes it.
application/canonical_research_measurement.py :: filter_events_by_regime(bars, events, *,
  label_fn, regimes, lookback=60, symbol) — the existing partition/filter primitive; it calls
  `label_fn(bars[signal-59 : signal+1], symbol=...)`, so it never sees future bars.
```

**Q2 — canonical source of the EVENT observation population.**
```text
per direction, in the canonical run:
  directional_claim/<dir>/measurement.json : signed_returns_bps · sample_n · returns_std_bps ·
                                             first/last_observation_ts · cost_bps 17 · cost_applied_count 1
  directional_claim/<dir>/submission.json  : point_timestamps (14)  — the SIGNAL bar timestamps
  dataset/bars.jsonl                       : 1,000 closed 1h bars (timestamp in ms)
KEY FACT: the regime is NOT carried in the observation — the builder sets `regime=""`
(canonical_research_measurement.py:227) and the canonical measurement artifact has no regime
field. R1 must therefore RE-DERIVE PIT labels from bars + timestamps (which is exactly what the
existing primitive does); this is reuse, not a new method.
```

**Q3 — how the direction + PIT regime partition is formed.**
```text
for each direction: map every point_timestamp to its signal-bar index in bars.jsonl,
take the 60-bar window ending at that bar, label it with `label_regime_from_bars`,
then group that direction's signed_returns_bps by label.
(equivalently: call `filter_events_by_regime(..., regimes=(label,))` once per declared label)
```

**Q4 — how the existing edge statistic is called.**
```text
alpha/evidence_pipeline.py :: _edge_stats(returns_bps, cost_bps, min_samples, min_edge_bps)
  returns {edge_bps, sample_count, mean_return_bps, confidence_interval{low,high}, certified}
cost basis: the same one the claim measurement used — `DIRECTIONAL_RESEARCH_COST_BPS`
  (= PRODUCTION_CONSERVATIVE_TCA_BPS, the 17 bps research CONSERVATIVE_MODEL, applied once),
  because the adopted decision says to reuse the existing canonical robustness edge statistic.
```

**Q5 — which existing CI contract is used.**
```text
the CI that already travels WITH that statistic: `_edge_stats`'s interval
(lower = edge − 1.96·SE, two-sided central 95% lower endpoint).
The claim-plane bootstrap CI and the H03 contract-v2 percentile inference interval belong to
other planes and are NOT the robustness statistic's CI.
```

**Q6 — how `n >= 10` is enforced.**
```text
the partition size is counted explicitly and passed as `min_samples=10` to `_edge_stats`
(the argument is mandatory and positional, so the adopted floor is an explicit input, never a
silent default).
```

**Q7 — how `n < 10` produces `NOT_RUN`.**
```text
such a partition is recorded as under-populated and cannot carry a verdict; per the adopted
wording the robustness CRITERION remains NOT_RUN (never FAIL, never excluded). The criterion
status vocabulary already contains NOT_RUN, so the criterion's downstream mapping is unchanged.
```

**Q8 — can the current criterion artifact contract express the content?**
```text
YES. `contracts/qualification_result.py :: CriterionArtifactRef(ref, sha256)` carries only a
reference + hash; the artifact FILE is free-form JSON (precedent: the VS-02B
`criterion/robustness.json` carried a `method` + `stats` payload). Partitions, per-partition
edge, CI, sample size and provenance can therefore be expressed as artifact content with NO
contract change.
```

**Q9 — does the qualification producer PASS merely because an artifact exists?**
```text
YES — `application/qualification_result_producer.py:58-73` maps a supplied criterion artifact to
PASS on existence + sha256 alone (only `multiplicity` is governed by a separate object, :75-86).
Today only `oos` is wired (`application/directional_claim.py:278-280`).
```

**Q10 — what must exist before an R1 artifact may be wired?**
```text
an independent integrity/verification step that recomputes R1 from the same canonical inputs —
i.e. the R3 verifier. Without it, wiring would manufacture PASS on artifact presence alone.
=> wiring is NOT part of the authorized R1 slice; it stays behind R3.
```

### 2.1 R1 — interpretations recorded (literal readings, not new semantics)

```text
1  cost basis = the claim's own research cost basis (17 bps CONSERVATIVE_MODEL, applied once),
   because the decision says "reuse the existing canonical robustness edge statistic".
2  CI = the interval produced by that same statistic (`_edge_stats`), not the claim-plane
   bootstrap interval and not the contract-v2 percentile inference interval.
3  "partition n < 10 -> robustness criterion remains NOT_RUN" is read literally: an
   under-populated declared partition prevents a positive robustness verdict; the partition is
   reported, never dropped.
```

```text
consequence on the current run (already recorded in the governance decision)
  H03 has ONE partition (all 14 LONG and 14 SHORT events = `ranging`); R1 therefore yields
  NOT_RUN (at floor 15+) or FAIL under the CI-lower rule (floor 10) — never PASS.
  R1 must not be reported as proving robustness.

if the Human intended a different cost basis or CI construction, R1 must be re-scoped before
implementation; nothing above was invented, but these three readings are the ones implementation
would apply.
```

---

## 3. R3 Implementation Readiness (7 required answers)

**Q1 — can `qualification_result_verifier.py` carry R3 today?**
```text
it exists and owns verification of the artifact that consumes the criterion, but it performs no
statistical recomputation today:
  verify_qualification_result(result, store)          -> schema / fingerprint / status consistency
                                                          (+ store tamper comparison)
  verify_qualification_result_reference(ref, ...)     -> existence / schema / fingerprint / binding
The RECOMPUTATION act would be an additive function in the same module — no change to the module's
existing behaviour or to any contract.
```

**Q2 — is there an existing verification-artifact shape to reuse?**
```text
YES. The project's artifact convention is `{...content..., content_fingerprint: sha256(canonical
content), producer, created_at_utc}` (see `h03_statistical_inference.build_multiplicity_calculation`
and the `statistical_contract` artifacts, whose validators recompute the fingerprint), plus the
existing ref+sha256 binding used by `CriterionArtifactRef`. R3-2 = reuse that shape.
```

**Q3 — can `comparison outcome` live in existing artifact metadata?**
```text
YES — as an artifact-level field in the new verification record. No canonical contract, identity,
binding or namespace is modified.
```

**Q4 — can the verifier be independent of the producer?**
```text
YES — a distinct module-level callable that only READS the produced artifact and recomputes from
the canonical inputs; no shared state, no shared object construction. The adopted
producer != verifier rule is satisfiable with the existing architecture.
```

**Q5 — how does the verifier recompute the criteria?**
```text
R1  : repeat Q2-Q5 of section 2 from the canonical inputs (bars.jsonl · point_timestamps ·
      signed_returns_bps) with `label_regime_from_bars` + `_edge_stats`.
R3A : repeat the multiplicity arithmetic with the existing `one_sided_p_value` + `holm_step_down`
      over the declared family/p-values.
```

**Q6 — how is `producer == recomputed` judged?**
```text
by recomputing the artifact's canonical content and comparing the recomputed
`content_fingerprint` / canonicalised values with the declared ones — the same comparison pattern
the existing validators use for fingerprints. Any mismatch is a verification failure.
```

**Q7 — how is a failure recorded without touching `MULTIPLICITY_STATUSES`?**
```text
inside the verification artifact's outcome (R3-3 = Candidate B). The status vocabulary stays
exactly NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED; on failure no VERIFIED
governance object is produced, so the criterion stays NOT_RUN (fail-closed); `BLOCKED` keeps its
existing meaning and is not reused.
```

### 3.1 R3 — one implementation element to settle in the verifier slice

```text
`evaluate_multiplicity` can only produce NOT_REQUIRED / BLOCKED / DECLARED / COMPUTED; no code
path can set VERIFIED. The verifier slice must therefore add the constructor that turns a
successful independent verification into a VERIFIED `MultiplicityGovernance` — a code addition
whose vocabulary and definition already exist in the module docstring, with existing callers'
behaviour unchanged. This is a design element for that slice, not a semantic change, and it must
not alter `qualification_result_producer`'s mapping.
```

---

## 4. R2 must remain blocked

```text
R2 = BLOCKED
```

```text
R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision
```

```text
no local CSV, no old BTC window, no ETH window and no SOL window may be promoted into a canonical
replication scope; no download / fetch / acquisition / measurement / replication of any new R2
data is permitted. Cross-Market stays NOT_RUN and no ETH artifact may be created.
```

---

## 5. Authorization result

```text
VS-02D IMPLEMENTATION AUTHORIZATION = PASS

R1 = AUTHORIZED   (implementable with existing contracts; no contract/semantics change)
R2 = BLOCKED      (human data-scope decision required)
R3 = AUTHORIZED   (implementable additively; no contract/semantics change)
```

```text
R1 blocker: none — with the three recorded interpretations in section 2.1
R3 blocker: none — with the one constructor element to settle in the verifier slice (section 3.1)
R2 blocker: R2-1 temporal acquisition scope cannot be materialized without a new human
            data-scope decision
```

```text
Next authorized slice: R1 Robustness Producer + R3 Independent Verification
  (wiring the R1 artifact into `criterion_artifacts` stays gated on the R3 verifier existing)
R2 remains BLOCKED pending a Human Data-Scope Decision.
```

```text
this audit itself: NO CODE CHANGED · no artifact created · no data acquired
```

---

## 6. Verification

```text
git diff --check ................ clean
Frozen Zone ..................... ZERO-DIFF
H03 Statistical Contract v2 ..... ZERO-DIFF
H03 run artifacts ............... ZERO-DIFF
source .......................... ZERO-DIFF
tests ........................... ZERO-DIFF
governance ...................... ZERO-DIFF (artifact + CHG-2026-09-071 present, unmodified)
orders .......................... ZERO
commit .......................... NOT REQUIRED (authorization audit only)
push ............................ NOT DONE

tests run (existing, read-only): tests/test_qualification_result.py ·
tests/test_rg05_attempt_governance.py · tests/governance  ->  188 passed
```

```text
STOP.
```

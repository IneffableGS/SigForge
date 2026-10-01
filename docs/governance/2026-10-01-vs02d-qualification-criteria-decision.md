# VS-02D Qualification Criteria Decision (Materialization)

> **Type:** additive governance materialization. It records a Human decision that has
> already been made; it deletes, relaxes or rewrites no existing rule.
> **Decision ID:** `DEC-VS02D-QUAL-CRITERIA-2026-10-01`
> **Status:** `ADOPTED — Human decision recorded`
> **Date (UTC):** 2026-10-01
> **Approved by:** `HUMAN_GOVERNANCE_DECISION` (the decision text names no person; none inferred)
> **Baseline:** `master` @ `33b8066`. Frozen Zone ZERO-DIFF.
> **Change Ledger:** `CHG-2026-09-071` (append-only)
> **Precedence:** unchanged — Accepted ADR > `docs/architecture/constitution.md` >
> `docs/governance/2026-09-sigforge-development-constitution.md` >
> research-unit admission / qualification-and-planes > this document.
> **Not a new Human Gate:** this document records an already-taken Human decision; it
> creates no Gate, authority, identity, binding or namespace.

---

## 1. Decision

The Human Owner adopted the following values for the VS-02D qualification criteria.
They are recorded exactly as decided; no value was re-optimised, inferred or defaulted.

### 1.1 D-R1 — Robustness

```text
R1-1 pass condition          net edge > 0 AND CI lower bound > 0, for every sufficiently
                             populated PIT regime partition of one directional EVENT claim
                             (uses the existing canonical robustness edge statistic / CI
                              contract; NO new statistical method)
R1-2 minimum sample          per partition n >= 10
                             (the Certification plane's n >= 50 is NOT inherited)
R1-3 under-populated         partition n < 10 -> the partition cannot carry a robustness
                             verdict -> the robustness criterion remains NOT_RUN
                             (never FAIL; never silently excluded)
```

### 1.2 D-R2 — Replication

```text
R2-1 acquisition scope       Temporal Replication only: same canonical strategy, same symbol,
                             same interval, plus a separately declared NON-OVERLAPPING temporal
                             window that must already be a legitimate pre-declared, non
                             result-driven research scope in the repository.
                             No window may be invented. NO DATA ACQUISITION.
R2-2 comparison metrics      the canonical directional edge statistic + sign agreement
                             (same canonical edge statistic AND same sign;
                              no new distribution / bespoke / execution metric)
R2-3 acceptance condition    same sign (primary edge > 0 AND replication edge > 0), using the
                             existing direction semantics; no absolute delta, no relative
                             deviation, no CI-overlap rule
R2-4 minimum sample          Temporal = 10 ; Cross-Market = NOT APPLICABLE
R2-5 under-populated         Temporal: n < 10 -> replication criterion remains NOT_RUN
                             Cross-Market: NOT_RUN / NOT_APPLICABLE
                             (never FAIL; no silent exclusion; no vacuous PASS)
R2-6 symbol compatibility    spot <-> spot AND same quote asset only
                             (no same-venue rule, no liquidity class, no liquidity threshold —
                              this introduces no new canonical liquidity semantics)
R2-7 provider rule           provider identity binding = YES ; same provider = NO ; same venue = NO
                             (replication evidence must record and be auditable against its
                              provider identity, reusing the existing
                              `ReplayManifest.provider_id` / canonical provider identity;
                              no new provider namespace)
R2-8 composition             Temporal only
                             (the `replication` criterion = Temporal Replication;
                              Cross-Market does NOT enter the canonical criterion. The fact that
                              Cross-Market is currently unmeasured must NOT be read as
                              "Temporal AND Cross-Market")
```

### 1.3 D-R3A — Independent Multiplicity / Criterion Verification

```text
R3-1 verifier ownership      `application/qualification_result_verifier.py` is the independent
                             multiplicity / criterion verification owner.
                             The producer != verifier boundary is binding: the verifier must not
                             re-produce the criterion.
R3-2 verification schema     Candidate A — reuse the existing provenance / binding shape:
                             source artifact reference + sha256 + recomputed values +
                             comparison outcome + verifier identity + timestamp.
                             No new canonical identity, no new binding identity, no new namespace.
                             If the existing contract cannot carry a required field -> STOP.
R3-3 failure representation  Candidate B — a verification failure is recorded inside the
                             verification artifact's outcome.
                             `MULTIPLICITY_STATUSES` stays byte-for-byte unchanged
                             (NOT_REQUIRED · DECLARED · BLOCKED · COMPUTED · VERIFIED):
                             no FAILED / REJECTED / NOT_VERIFIED is added, and `BLOCKED` is not
                             reinterpreted.
```

### 1.4 D-R3B — unchanged

```text
D-R3B = ADOPTED / NO NEW DECISION
multiplicity PASS keeps its existing accounting semantics
(the correction was applied and independently verified). Nothing in this document changes it.
```

---

## 2. H03 structural consequence (recorded, binding on any later reporting)

```text
current H03 run (data/foundation_runs/vs02c-h03-foundation)
  LONG  = 14 events
  SHORT = 14 events
  PIT regime label = ranging for every event (both directions)
  regime partition count = 1
```

```text
therefore:
  * the current H03 run CANNOT independently demonstrate cross-regime robustness
  * adopting R1-1 / R1-2 / R1-3 does NOT mark current H03 as ROBUSTNESS PROVEN
  * the honest current reading is  H03 Robustness = NOT_RUN / NOT_PROVEN
  * this reading may change only when >= 2 meaningful regime partitions exist and every
    eligible partition satisfies the adopted criterion semantics
```

---

## 3. R2 structural consequence (recorded)

```text
because R2-1 = Temporal only and R2-8 = Temporal only:
  * Cross-Market Replication = NOT_RUN
  * no ETH (or other) replication artifact may be created
  * no cross-market acquisition may be performed
  * market portability must NOT be claimed anywhere
```

---

## 4. R2-1 acquisition scope — recorded gap

```text
the repository was searched for an existing, legitimate, pre-declared, non-overlapping temporal
research scope for the same symbol / interval (BTCUSDT spot 1h):

  canonical run      binance-spot-btcusdt-1h-1787176800000-1790773200000   (1,000 bars)
  vs02b-h03          binance-spot-btcusdt-1h-1787000400000-1790596800000   -> OVERLAPS the canonical window
  e2e-real-1         binance-spot-btcusdt-1h-1788814800000-1790611200000   -> inside the canonical window
  slice-b-verify     binance-spot-btcusdt-1h-1790179200000-1790607600000   -> inside the canonical window
  vs02c-h03-closed-candle / -measurement                                   -> inside the canonical window
  h03-v1 / h03-v1b   binance-futures-solusdt-1h-...                        -> different symbol and market

=> no existing scope qualifies.
```

```text
R2-1 temporal acquisition scope cannot be materialized without a new human data-scope decision
```

```text
consequence: the temporal replication criterion remains NOT_RUN, and this decision does NOT
authorize any acquisition. A later explicit Human data-scope decision is required before any
temporal replication can be measured.
```

---

## 5. Adversarial check before materialization

```text
question                                                             answer
  does this change existing governance semantics? ................. NO
  does this change Claim semantics? .............................. NO
  does this change Qualification semantics? ...................... NO
    (the four-criterion contract, the producer mapping and the verifier are untouched; the
     adopted values are criterion semantics for a criterion that currently has none)
  does this change Certification semantics? ...................... NO (22 bps / n >= 50 / net > 0 untouched)
  does this create a new identity? ................................ NO
  does this create a new Human Gate? .............................. NO
  does this change the multiplicity status vocabulary? ............ NO (R3-3 explicitly preserves it)
  does this change the H03 statistical contract v2? ............... NO (read-only input)
  does this authorize implementation? ............................. NO
```

---

## 6. Explicit non-changes

```text
thresholds 22 bps · 17 bps · n >= 50 · net > 0 ......... UNCHANGED
H03 EVENT semantics · horizon 9 · MBB L=3 · R=5000 ...... UNCHANGED
H03 statistical contract v1 (immutable) / v2 (locked) ... UNCHANGED
DatasetIdentity · ReplayManifest · ResearchRun · EvidenceIdentityV1 ... UNCHANGED
ClaimVerdict · QualificationResult contract + producer + verifier ....... UNCHANGED
Certification / Authority / D7 / C06 / C07 / C08 / OMS ... UNCHANGED
ExecutionTruth · EconomicSample · REAL_TRADING_ELIGIBLE ... UNCHANGED
Frozen Zone ............................................. ZERO-DIFF
D-R4 (H03 Research Unit admission / LOCK / classification) ... remains OPEN
```

```text
Artifacts: no criterion artifact, no replication artifact, no claim, no qualification result,
no candidate, no evidence package, no certification decision, no order was produced.
```

---

## 7. Implementation authorization

```text
IMPLEMENTATION = NOT AUTHORIZED

this decision closes the Human-decision and governance-materialization steps only.
It authorizes no producer (R1 / R2), no verifier (R3A), no criterion artifact assembly and no
qualification wiring. Those require a separate, explicit implementation authorization.
```

---

## 8. Change Ledger

```text
recorded as  CHG-2026-09-071  in docs/governance/CHANGE-LEDGER.md (append-only; additive row)
```

---

## 9. Rollback

```text
withdraw = delete this document and its Change Ledger row.
No code, contract, identity, threshold, artifact, Frozen Zone path or runtime behaviour is
affected by this decision, so withdrawal restores the prior state exactly.
```

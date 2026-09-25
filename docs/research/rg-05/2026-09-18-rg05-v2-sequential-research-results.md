# RG-05 v2 — Sequential Direction Research Execution Results

> **Type:** TYPE D research execution evidence
> **Gate:** `DEC-RESEARCH-ALPHA-2026-09-17` — RG-05 v2 RESEARCH START = AUTHORIZED
> **Date (UTC):** 2026-09-18
> **Baseline HEAD:** `e3bf715a25bba1b21e29080193a45e7120312fbc` / master (untouched)
> **Preregistration:** `docs/research/rg-05/preregistration_v2.json`
> **Preregistration fingerprint:** `81f0f9dda88235582e7a47732d0c224721fa5e65cef566258e08945f5e05704c`
> **Research Unit LOCK:** `docs/research/rg-05/research_unit_lock.json`
> **Results artifact:** `data/rg05_v2_research/research_results.json`
> **Attempt ledger:** `data/rg05_v2_research/attempt_ledger.json`

## 0. Headline

```text
18 / 18 preregistered cells executed.

QUALIFICATION   = NO CELL QUALIFIED (0 of 18)
CERTIFICATION   = NOT RUN (no claim, no qualification, no EvidencePackage)
CERTIFIED_CANDIDATE = NONE
REAL_TRADING_ELIGIBLE = FALSE (repository truth unchanged)
```

Sequential Direction — the one primitive that survived the v2 semantic audit —
produced **no qualifying cell** at the frozen contract
(`ci_low_bps >= 22.0` AND `n >= 50` AND `net > 0`, Holm step-down / unit-wise /
α=0.05, 14 bps round-trip + realized funding).

## 1. Pre-execution verification (recovered from the repository, not assumed)

| Check | Requirement | Actual | Verdict |
|---|---|---|---|
| HEAD / branch | recorded | `e3bf715a25bb` / master | recorded |
| Preregistration kind | `rg05_preregistration_v2` | same | PASS |
| Preregistration version | `rg05-prereg-v2` | same | PASS |
| Preregistration status | `FROZEN` | same | PASS |
| Fingerprint recomputed from canonical `cells` | `81f0f9dd…` | `81f0f9dd…` (byte-exact) | PASS |
| Cell count | 18 | 18 (unique ids RG05V2-001…018) | PASS |
| Family | B / Sequential Direction only | B only; Range Position absent | PASS |
| Assets | SOL / BTC / ETH | SOL×6, BTC×6, ETH×6 | PASS |
| Sequential N | 3 / 5 | 9 + 9 cells | PASS |
| Horizons | 6 / 12 / 24 | 6 + 6 + 6 cells | PASS |
| Zero-return semantics | `direction = 0` breaks both runs | implemented exactly; 234/12/26 zero-return bars present in SOL/BTC/ETH | PASS |

If any of the above had mismatched, execution would have been stopped without
repair. None mismatched.

## 2. Research Unit LOCK

The LOCK was created **after** the frozen preregistration and **before** any cell
was evaluated, and it binds the three identities the authorization requires.

```text
research_unit_id            = RG-05-SEQDIR-SOL-BTC-ETH
prereg_version              = rg05-prereg-v2
preregistration_fingerprint = 81f0f9dd…e05704c
identity_sha256             = b09fba7ec7d755d6325dba6f1a141fe2cd5ede18339ce3a6485539f5bc3dfb78
lock_sha256                 = 0a3c18a60619797b4e7b0380c23205a7d04160718e030448b3fe9ee028b643d9
grid                        = N{3,5} × {SOL,BTC,ETH} × H{6,12,24} = 18 cells
```

`identity_sha256` and `lock_sha256` are derived with the canonical serialization
and hashing rules of `docs/governance/2026-09-research-unit-artifact-schema-v1.md`
(sorted keys, tight separators, UTF-8, SHA-256, self-excluding for `lock_sha256`),
and the runner re-verifies both before producing evidence. Creator:
`scripts/research/rg05_v2_lock.py`.

**Disclosed discrepancy.** A pre-authorization placeholder LOCK existed in the
working tree (created 2026-09-17T15:49:58Z) whose `identity_sha256` /
`lock_sha256` were **not derivable from any canonical payload** — the declared
`lock_sha256` did not even match the canonical hash of the file's own content —
and which carried **no preregistration fingerprint binding**. It was replaced by
the canonical LOCK above; the previous values are preserved verbatim under
`supersedes` inside the LOCK artifact. See §9.1.

## 3. Dataset audit (frozen identity, verified — no substitution)

| Asset | Rows | Window (UTC) | Missing bars | Duplicate ts | Max gap | Zero-return bars | Funding rows | Funding coverage |
|---|---|---|---|---|---|---|---|---|
| SOL | 51,892 | 2020-09-14 07:00 → 2026-08-16 10:00 | 0 | 0 | 1 h | 234 | 6,564 | OK (last funding 2 h before data end) |
| BTC | 52,000 | 2020-09-14 07:00 → 2026-08-20 22:00 | 0 | 0 | 1 h | 12 | 6,557 | OK |
| ETH | 52,000 | 2020-09-14 07:00 → 2026-08-20 22:00 | 0 | 0 | 1 h | 26 | 6,557 | OK |

No NaN closes, no non-positive closes, no duplicate timestamps, no missing bars,
no funding gaps, no NaN funding rates. No data was downloaded, replaced, trimmed
or repaired by this round.

## 4. Exact 18-cell grid — full results

Cost model: 14 bps round-trip + realized funding. OOS: 2026-01-01T00:00Z →
data_end. Sampling: non-overlap, every H-th bar. CI: mean ± 1.96×SE.
`gross`/`funding`/`net`/`CI` are per-trade basis points.

| cell_id | asset | N | H | n | gross | funding | net | CI-low | CI-high | n≥50 | net>0 | CI-low>0 | CI-low≥22 | Holm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RG05V2-001 | SOL | 3 | 6 | 197 | 0.81 | 0.20 | -13.39 | **-37.36** | 10.59 | PASS | FAIL | FAIL | FAIL | FALSE |
| RG05V2-002 | SOL | 3 | 12 | 95 | 33.61 | 0.25 | 19.36 | -32.80 | 71.51 | PASS | PASS | FAIL | FAIL | FALSE |
| RG05V2-003 | SOL | 3 | 24 | 52 | 31.61 | 0.15 | 17.46 | -53.68 | 88.60 | PASS | PASS | FAIL | FAIL | FALSE |
| RG05V2-004 | BTC | 3 | 6 | 191 | 0.02 | 0.03 | -14.02 | -30.28 | 2.25 | PASS | FAIL | FAIL | FAIL | FALSE |
| RG05V2-005 | BTC | 3 | 12 | 84 | 19.51 | -0.04 | 5.55 | -32.35 | 43.45 | PASS | PASS | FAIL | FAIL | FALSE |
| RG05V2-006 | BTC | 3 | 24 | 40 | 49.62 | -0.22 | 35.84 | **-25.80** | 97.48 | FAIL | PASS | FAIL | FAIL | FALSE |
| RG05V2-007 | ETH | 3 | 6 | 201 | 1.81 | 0.13 | -12.31 | -36.01 | 11.38 | PASS | FAIL | FAIL | FAIL | FALSE |
| RG05V2-008 | ETH | 3 | 12 | 85 | 23.86 | 0.13 | 9.73 | -47.41 | 66.86 | PASS | PASS | FAIL | FAIL | FALSE |
| RG05V2-009 | ETH | 3 | 24 | 42 | -4.08 | 0.04 | -18.12 | -84.64 | 48.41 | FAIL | FAIL | FAIL | FAIL | FALSE |
| RG05V2-010 | SOL | 5 | 6 | 32 | 33.18 | 0.67 | 18.51 | -45.93 | 82.95 | FAIL | PASS | FAIL | FAIL | FALSE |
| RG05V2-011 | SOL | 5 | 12 | 16 | 75.20 | 0.78 | 60.42 | -49.65 | 170.49 | FAIL | PASS | FAIL | FAIL | FALSE |
| RG05V2-012 | SOL | 5 | 24 | 9 | 51.26 | 0.25 | 37.01 | -121.80 | 195.82 | FAIL | PASS | FAIL | FAIL | FALSE |
| RG05V2-013 | BTC | 5 | 6 | 31 | 12.93 | 0.04 | -1.11 | -48.40 | 46.18 | FAIL | FAIL | FAIL | FAIL | FALSE |
| RG05V2-014 | BTC | 5 | 12 | 13 | 57.37 | 0.45 | 42.92 | -77.81 | 163.65 | FAIL | PASS | FAIL | FAIL | FALSE |
| RG05V2-015 | BTC | 5 | 24 | 6 | -11.85 | -0.10 | -25.76 | -137.61 | 86.09 | FAIL | FAIL | FAIL | FAIL | FALSE |
| RG05V2-016 | ETH | 5 | 6 | 39 | 11.72 | 0.23 | -2.51 | -64.96 | 59.94 | FAIL | FAIL | FAIL | FAIL | FALSE |
| RG05V2-017 | ETH | 5 | 12 | 13 | 31.83 | 0.43 | 17.40 | -95.51 | 130.30 | FAIL | PASS | FAIL | FAIL | FALSE |
| RG05V2-018 | ETH | 5 | 24 | 5 | -17.17 | 0.58 | -31.76 | **-227.64** | 164.12 | FAIL | FAIL | FAIL | FAIL | FALSE |

## 5. Aggregate

| Metric | Value |
|---|---|
| Total cells | 18 |
| Valid cells (n ≥ 2) | 18 |
| Invalid cells | 0 |
| n ≥ 50 | 7 |
| n < 50 (recorded as-is, never fixed by changing sampling) | 11 |
| net > 0 | 10 |
| CI-low > 0 | **0** |
| CI-low ≥ 22 bps | **0** |
| Holm-significant | **0** |
| Qualified cells | **0** |

## 6. Best / worst (full range reported, not only the best)

| Metric | Cell | Value |
|---|---|---|
| Best CI-low | RG05V2-006 (BTC, N=3, H=24) | -25.80 bps |
| Worst CI-low | RG05V2-018 (ETH, N=5, H=24) | -227.64 bps |
| Best net | RG05V2-011 (SOL, N=5, H=12) | +60.42 bps |
| Worst net | RG05V2-018 (ETH, N=5, H=24) | -31.76 bps |

The best net cells all sit in the **N=5 / small-n** corner (n = 5…32) where the
confidence interval spans ±100 bps or more. They are not evidence of alpha, and
the 22 bps rule is not reachable from any of them. The widest-sample cells
(n = 191…201) all have net ≤ 0 and CI-low below -30 bps.

## 7. Multiplicity

```text
method              = Holm step-down
scope               = Research-Unit-wise (all 18 cells = one correction family)
alpha               = 0.05
tests_conducted     = 18
enumerated_attempts = 18
correction_required = TRUE
status              = COMPUTED
significant cells   = 0
```

Implementation reused (not reimplemented):
`application.multiplicity_governance.holm_step_down` and
`one_sided_p_value` (p-value from the same normal approximation as the CI).
Because no cell produced a positive CI-low, the correction is moot for
qualification, but it was still computed and recorded.

## 8. Governance chain — what was and was not produced

| Artifact | Produced? | Reason |
|---|---|---|
| Attempt ledger (18 entries) | **YES** | canonical `AttemptLedger` bound to the canonical `enumerate_attempts` enumeration (`COMPLETE`, 18 attempts), `data/rg05_v2_research/attempt_ledger.json` |
| Research results | **YES** | `data/rg05_v2_research/research_results.json` |
| Alpha validation record | NO | no cell passed the evidence gate, so no `AlphaEvidence` envelope exists to validate |
| ClaimVerdict | NO | the claim plane is read-only over the production evaluation ledger (ClaimPolicy 200/3, cycle-ledger OOS); RG-05 v2 has no production ledger rows and no claim was submitted |
| QualificationResult | NO | `build_qualification_result` requires a `claim_status` verdict; there is none, and fabricating one is forbidden |
| EvidencePackage | NO | `build_evidence_package_from_alpha_evidence` returns `None` unless `evidence_gate_passed` is true — it is false for all 18 cells |
| CertificationDecision | **NOT RUN** | the unique authority `application.research_certification.evaluate_certification` consumes a sealed EvidencePackage; none exists. No decision artifact was manufactured |
| CertifiedCandidate | **NONE** | nothing qualified |

`REAL_TRADING_ELIGIBLE` remains **FALSE**; it is derived from the production
gate and is never set by research.

Attempt ledger statuses are a mechanical function of the frozen contract:
`EXECUTED` where `n >= 50` (7 cells), `BLOCKED` where `n < 50` (11 cells —
the `n >= 50` criterion can never be met, so those cells are not executable
claims). Status is lifecycle-only and is excluded from the attempt identity.

```text
enumeration_fingerprint = 65cb9c9efd1d24212d5cc52fc51fc62b7fbaa55c741ee7cc01f6faaf8f87298d
attempts                = 18
```

The enumeration needed two declared identity substitutions because the RG-05
lineage has no formal admission record (the `H-BBO-CD-BTCUSDT-H6` unit does):
`spec_sha256` = preregistration v2 fingerprint, and `admission_sha256` =
preregistration v2 fingerprint as a documented stand-in. Both are recorded in
`scripts/research/rg05_v2_ledger.py`. This is bookkeeping, not an invented
admission.

## 9. Implementation notes (contract-preserving, disclosed in full)

### 9.1 Two defects in the pre-existing execution script were corrected

The pre-existing `scripts/research/rg05_v2_execute.py` (working-tree artifact
from the pre-authorization round, never executed) could not be used as-is:

1. **The frozen cost contract was not implemented.** Both the preregistration
   and the authorization require `14 bps RT + realized funding`, but the script
   applied a flat 14 bps and never read funding data. This is a contract
   deviation, not an implementation detail. The corrected runner applies
   realized funding using the repository's existing semantics (see §9.2).
2. **Sampling deviated from the frozen contract.** The script sampled *all* OOS
   bars first (`returns[oos].dropna().iloc[::horizon]`) and only then dropped
   flat bars, which measures the non-overlap rate over 100 % of bars instead of
   over the bars where the signal was actually active. That inflates `n` by up
   to ~5× (e.g. BTC H6: 927 vs 191) and tightens every CI accordingly. The
   frozen contract's sampling semantics — as applied in the registered RG-05 v1
   and RG-06 rounds — are *active bars first, then every H-th active bar*.
3. **A latent `NameError`.** The script referenced `close_index`, a variable it
   never defined, so it would have raised on its first cell. It was therefore
   never executed; no result artifact predating this round exists.

`scripts/research/rg05_v2_research.py` was written as the corrected runner.
Two integrity properties were verified against the registered lineage
implementation before execution:

* with funding switched off, the runner reproduces the **registered lineage
  implementation** (`scripts/research/rg05_execute.py`, the algorithm that
  produced the RG-05 v1 and RG-06 results) exactly on **all 18 cells** — same
  `n`, same net, same CI-lower and CI-upper to 1e-6. The `net_14bps_only_bps` /
  `ci_low_14bps_only_bps` columns in the results artifact carry this comparison,
  so the only numerical difference between the two columns is the funding term;
* the runner does **not** reproduce the abandoned pre-authorization script
  (`rg05_v2_execute.py`), because that script's sampling rule was inconsistent
  with the frozen contract (§9.1 item 2). This is disclosed rather than
  silently inherited — its `n` values are strictly larger and its CI-lower
  bounds correspondingly tighter, but no result artifact from it exists.

### 9.2 Funding semantics used (existing repository semantics, not invented)

```text
funding charged = sum of the funding rates settled at the funding timestamps
                  strictly inside (entry bar close, exit bar close]
long pays a positive funding rate; short receives it (sign flip)
bar close := bar open time + 1 hour (Binance stamps closeTime - 1 ms)
```

This is the alignment already used by
`scripts/research/experiment1b_multisymbol.py` (`(times > entry_close) &
(times <= exit_close)`), and the long-pays / short-receives sign convention of
`application.canonical_cost.funding_cost_bps`. Funding is an 8-hour UTC grid in
all three funding files (verified: zero duplicates, zero NaN rates).

### 9.3 Impact of including funding

Funding is economically negligible for this sample: the largest per-observation
magnitude is 0.78 bps and most cells move by less than 1 bps when funding is
included (`funding` column in §4). **The negative conclusion does not depend on
funding**; the `net_14bps_only_bps` column is provided so this can be audited
without re-running.

### 9.4 What was deliberately not done

No parameter, threshold, horizon, asset, signal definition, zero-return rule,
label, OOS boundary, sampling rule, CI method, multiplicity rule or qualification
threshold was changed. No cell was added, removed or reordered. No early
stopping on negative cells. No data substitution. No production code, Frozen
Zone, execution spine, governance contract or configuration was modified; the
only new/changed files are research-side scripts and research evidence artifacts
(and the LOCK, which is a governance artifact created inside the authorized
scope).

## 10. Post-execution integrity audit

```text
HEAD                      = e3bf715a25bba1b21e29080193a45e7120312fbc (unchanged)
branch                    = master (unchanged)
staged changes            = none (this round created no commit; NO COMMIT / NO PUSH / NO PR)
preregistration v2 fp     = 81f0f9dd…e05704c (unchanged)
LOCK identity             = bound to the fingerprint above (verified by the runner)
Research Unit             = SOL + BTC + ETH, single unit (asset = attempt dimension)
18-cell grid              = exact, preregistered order, all cells executed
Frozen Zone diff          = 0
Execution spine diff      = 0
governance contract diff  = 0
threshold change          = NONE (22 bps / n≥50 / net>0 / Holm / α=0.05 untouched)
production config diff    = 0
proxy/system diff         = 0
```

`python -m sigforge.governance check` → `architecture_boundary`,
`config_invariant`, `coverage_enforcement`, `dead_code_report`,
`frozen_zone_integrity` (144 findings = pre-existing ceiling),
`security_boundary`, `trend_report` all **PASS**; `governance_state` remains
**PENDING** for the pre-existing P5 continuity reason documented in
CHG-2026-09-011/018/020 — not caused by this round.

## 11. Honest interpretation and negative-evidence statement

```text
NO CERTIFIED CANDIDATE.
```

Sequential direction continuation — buying after N consecutive up-bars and
selling after N consecutive down-bars — does not clear the 22 bps net-edge bar
on SOL/BTC/ETH 1H OOS 2026-01→08. All 18 cells have a negative CI-lower bound;
the best is -25.80 bps. The cells that look attractive on point estimates
(+17 to +60 bps net) are exactly the N=5 cells with 5 to 32 observations, where
the interval is wider than the effect.

No local winner is promoted, no threshold is relaxed, and no partial-cell
selection is presented as alpha. The finding is reported as negative evidence
that constrains the Sequential Direction family, in the same way RG-06 D1 closed
Range Position.

## 12. Final governance state

```text
RG-05 v2 RESEARCH EXECUTION     = COMPLETED
PREREGISTRATION                 = 81f0f9dda88235582e7a47732d0c224721fa5e65cef566258e08945f5e05704c
CELLS                           = 18 / 18
RANGE POSITION                  = CLOSED / EXCLUDED (not reopened; RG-06 D1 best CI-low -27.85 bps reconfirmed in-repo)
SEQUENTIAL                      = RESEARCHED (18 cells, complete grid)
QUALIFICATION                   = NO CELL QUALIFIED (0 / 18)
CERTIFICATION                   = NOT RUN (no claim / no qualification / no EvidencePackage)
CERTIFIED_CANDIDATE             = NONE
REAL_TRADING_ELIGIBLE           = FALSE (repository truth)

GOVERNANCE CONTRACT CHANGE      = NONE
EXECUTION SPINE CHANGE          = NONE
THRESHOLD CHANGE                = NONE
```

**STOP.** No new research round, strategy change, candidate, Mainnet access or
discovery was started. Any further action requires a new Human Gate.

## 13. Reproduce

```bash
python scripts/research/rg05_v2_lock.py       # verify preregistration + create LOCK (pre-execution)
python scripts/research/rg05_v2_research.py   # execute the 18-cell grid
python scripts/research/rg05_v2_ledger.py     # canonical 18-attempt ledger
```

## 14. Files

```text
docs/research/rg-05/research_unit_lock.json                     (rewritten: canonical, fingerprint-bound)
docs/research/rg-05/2026-09-18-rg05-v2-sequential-research-results.md  (this evidence report)
scripts/research/rg05_v2_lock.py                                (new)
scripts/research/rg05_v2_research.py                            (new)
scripts/research/rg05_v2_ledger.py                              (new)
data/rg05_v2_research/research_results.json                     (new, results artifact)
data/rg05_v2_research/attempt_ledger.json                       (new, 18 attempts)
```

# VS-02N — Stage 0 Regression Baseline Capture

> **Type:** pre-implementation baseline capture (read-only). No source, test, contract, config,
> data or Frozen Zone change; no implementation; no commit; no push; no reset/stash/clean of
> existing WIP. This document is the only file created.
> **Purpose:** record the state and test baseline that the authorised M1–M3 implementation
> (VS-02L / VS-02M) must be measured against, and enumerate the existing assertions that encode the
> OLD criterion semantics.

---

## A. Baseline commit

```text
HEAD        416dfe5  docs(vs02d): repair corrupted report and record wiring-gate finding
branch      master
date (UTC)  2026-10-01
authorisation in force: DEC-VS02L-IMPLEMENTATION-AUTHORIZATION-2026-10-01 (M1-M3, consumer layer only)
design of record:      12-vs02i/VS-02M-implementation-design-plan.md
```

## B. Repository state

```text
git status --short         123 entries
git diff --stat (tracked)  20 files changed, +886 / -38  — all PRE-EXISTING user WIP, untouched
git diff --check           clean
Frozen Zone diff           EMPTY (layer5_execution · core/config/binance_env.py · core/secrets ·
                           application/live_preflight.py · config/small_live · config/soak_demo)
untracked (this chain)     12-vs02e / 12-vs02f / 12-vs02g / 12-vs02h / 12-vs02i documents, the
                           VS-02H/VS-02I governance artifacts and ADR-0517
implementation             NOT STARTED
```

## C. Test baseline result table

```text
collected == passed for every suite (nothing deselected, no skips, no failures).
```

| suite | collected | passed | failed | skipped | duration |
|---|---|---|---|---|---|
| `tests/test_qualification_result.py` | 20 | **20** | 0 | 0 | 3.01 s |
| `tests/test_qualification_runtime_chain.py` | 6 | **6** | 0 | 0 | 2.61 s |
| `tests/test_vs02d_r1_r3.py` | 29 | **29** | 0 | 0 | 1.91 s |
| `tests/test_rg05_attempt_governance.py` | 31 | **31** | 0 | 0 | 2.31 s |
| `tests/governance` | 137 | **137** | 0 | 0 | 24.62 s |
| `tests/test_certification_runtime_chain.py` | 2 | **2** | 0 | 0 | 1.41 s |
| `tests/test_a2_closure.py` | 12 | **12** | 0 | 0 | 1.44 s |
| `tests/test_me_certification_path.py` | 4 | **4** | 0 | 0 | 2.40 s |
| **total** | **241** | **241** | **0** | **0** | **≈39.7 s** |

```text
command form: .venv\Scripts\python.exe -m pytest <suite> -q --tb=no
full pytest was NOT run in this stage (not required by the Stage 0 order)
```

## D. Old-semantic assertion inventory

```text
the inventory lists tests whose EXPECTATIONS encode the pre-VS-02M behaviour. They are test
expectations, not contracts: the implementation slice may revise them. Nothing was changed here.
```

### D.A — old hash-only PASS (`artifact exists + hash valid => PASS`)

| # | location | what it does | effect under M3 |
|---|---|---|---|
| A1 | `tests/test_qualification_result.py:94` `test_qr_01_schema_constructible` | `_produce(tmp_path)` with four artifacts whose **content is the literal text `"artifact"`** (`_artifact(...)`, `:34`) — no declared verdict anywhere — then asserts `qualification_status == "QUALIFIED"` and `set(criterion_results.values()) == {"PASS"}` | **FAILS**: `robustness`/`replication` have no declared verdict and no verifier record; `multiplicity` has no governance object; only `oos` survives (CLAIMED) → criteria become NOT_RUN → NOT_QUALIFIED |
| A2 | `tests/test_qualification_runtime_chain.py:191` `test_full_qualified_chain_reaches_trade_intent` (+ `:203` `CERTIFIED`) | `_qualification` writes artifacts whose content is `{"unit":…, "criterion":…, "verdict": "PASS"}` (a **`verdict` key, not the canonical `criterion_status`**) and asserts QUALIFIED | **FAILS**: G2 is not satisfied by a `verdict` key (the canonical declared-verdict field is `criterion_status`), and no verification records exist → NOT_RUN chain; the downstream CERTIFIED assertion also changes |
| A3 | `tests/test_certification_runtime_chain.py:127` (+ `:160` CERTIFIED) | same `verdict: PASS` artifact pattern, asserts QUALIFIED then CERTIFIED | **FAILS** for the same reason as A2 |
| A4 | `tests/test_me_certification_path.py:191` | rebuilds `criterion_artifacts` from an existing `base` result and asserts QUALIFIED | **LIKELY FAILS** — the fixture artifact content was not inspected in this audit; the implementation slice must confirm it in its Stage 0 follow-up |

### D.B — old multiplicity shortcut (`MultiplicityGovernance VERIFIED => PASS`)

| # | location | what it does | effect under M3 |
|---|---|---|---|
| B1 | `tests/test_rg05_attempt_governance.py:370` (`…multiplicity_blocked_fails`) | governance `BLOCKED` → asserts `criterion_results["multiplicity"] == "FAIL"` | **UNAFFECTED** — BLOCKED → FAIL is preserved by the reconciliation |
| B2 | `tests/test_rg05_attempt_governance.py:414` (`test_qualification_multiplicity_verified_passes` — misleading name) | governance `COMPUTED` → asserts `multiplicity == "NOT_RUN"` | **UNAFFECTED** — COMPUTED is not in (VERIFIED, NOT_REQUIRED) |
| B3 | — | **no test in the repository asserts `VERIFIED => PASS`** (a repo-wide search for `VERIFIED` in `tests/` finds no such assertion) | the shortcut is therefore not *encoded* by any test, but M3 will additionally require a positive verification record for any future VERIFIED path |

### D.C — other assertions that the VS-02M behaviour change can touch

| # | location | why it is exposed | effect under M3 |
|---|---|---|---|
| C1 | `tests/test_a2_closure.py:90,91,120,148,150,154,169` | wires only `oos`, with `claim_status` NOT_CLAIMED / FALSIFIED, and asserts NOT_QUALIFIED / NOT_RUN throughout | **UNAFFECTED** — M3 turns that `oos` from PASS to NOT_RUN, but the asserted outcomes are already NOT_QUALIFIED/NOT_RUN |
| C2 | `tests/test_qualification_result.py:172,186-191,194-200` | missing-artifact (NOT_RUN) and tampered-artifact (FAIL) cases | **UNAFFECTED** — preserved: missing → NOT_RUN, hash mismatch → FAIL |
| C3 | `tests/test_qualification_result.py:203-214` | claim NOT_CLAIMED / INSUFFICIENT mapping | **UNAFFECTED** — the claim-status branch is unchanged |
| C4 | `tests/test_qualification_result.py` `_package(... qualification_criteria_claims={4×"PASS"})` and the QR-11..14 certification assertions | EvidencePackage claims + certification criteria (a different plane) | **INDIRECT** — unaffected as long as the qualification result they reference is produced by the same fixtures; only the suites listed in D.A change outcome |
| C5 | `tests/test_qualification_runtime_chain.py:255,257,296,297,310,316,322,338,339` | NOT_CERTIFIED / NOT_RUN negative paths | **UNAFFECTED** |
| C6 | `tests/governance`, `tests/test_vs02d_r1_r3.py` | governance checks; R1 producer + R3 verifier behaviour | **UNAFFECTED** — the design touches neither the R1 producer nor the R3 verifier implementations |

## E. Expected VS-02M behaviour delta

```text
1  `oos` for a NOT_CLAIMED / FALSIFIED direction: PASS -> NOT_RUN
     (the claim verdict does not assert PASS; the ownership clause forbids a PASS from the artifact
      alone). Today this is exercised by tests/test_a2_closure.py, which asserts only NOT_QUALIFIED
      and therefore does not break.
2  `robustness` / `replication` supplied without a declared verdict (`criterion_status`) or without
     a positive, bound verification record: PASS -> NOT_RUN
     (affects D.A A1-A4; both legacy call sites behave the same way, matching the F5 decision)
3  `multiplicity` without a positive verification record: PASS -> NOT_RUN
     (today reachable only at VERIFIED/NOT_REQUIRED; no existing test asserts that path)
4  artifacts whose content declares FAIL still yield FAIL; hash mismatch still yields FAIL;
     missing/unreadable still yields NOT_RUN
5  QUALIFIED's rule, every contract surface, all fingerprints/identities and all thresholds:
     UNCHANGED — so any change in a suite's outcome is attributable to the criterion-status mapping
     alone
```

```text
design refinement surfaced by this baseline (to carry into the implementation)
  the canonical DECLARED VERDICT field for `robustness` is `criterion_status` (the field the VS-02D
  artifact emits). Test fixtures that use a generic `verdict` key do NOT satisfy G2 and must be
  updated to the canonical field — that is a test-fixture change, not a contract change.
```

## F. Confirmation

```text
Source diff:    ZERO   (this document is the only file created; no src / tests / contracts /
                        config / data change)
Frozen Zone:    ZERO-DIFF
Implementation: NOT STARTED   (no M1 / M2 / M3 work performed; no wiring)
Commit:         NOT DONE
Push:           NOT DONE
```

```text
VS-02N = COMPLETE

next step (suggestion, not an authorisation)
  proceed to the authorised implementation stages of VS-02M, in order:
    Stage 1 verifier registry -> Stage 2 verification record -> Stage 3 qualification consumer ->
    Stage 4 focused tests + this baseline re-run
  and, inside Stage 4, update the D.A expectations (A1-A4) to the new semantics while keeping every
  D.B / D.C expectation green.
```

```text
STOP.
```

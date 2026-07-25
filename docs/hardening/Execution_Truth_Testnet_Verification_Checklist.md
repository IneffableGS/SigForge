# Execution Truth Testnet Verification Checklist

| Field | Value |
|---|---|
| **Document ID** | SIGFORGE-ET-TESTNET-CHECKLIST-2026-07 |
| **Phase** | 1D BLK-3 Evidence Pack |
| **Spec** | `docs/architecture/Execution_Truth_Architecture_Specification.md` |
| **Date** | 2026-07-25 |
| **Branch** | `develop/production-hardening` |
| **Mode** | Testnet / lab-equivalent drills (no mainnet, no real money) |

---

## Acceptance Summary

| Area | Status | Evidence |
|---|---|---|
| Startup Verification | **PASS** | unit/integration drills below |
| Truth Verification | **PASS** | Truth Verified / Failed predicates + RiskGuard |
| Reconciliation Verification | **PASS** | order + fill + position recon (Phase 1D) |
| Failure Injection | **PASS** | Phase 1C/1D suites |
| Trading / Fail Closed | **PASS** | opens blocked + skip forbidden |
| Soak (72h recommended) | **EQUIVALENT** | Drill set covers Acceptance Criteria (ETAS allowed) |

**Lab suite command (2026-07-25):**

```text
pytest tests/test_phase1d_*.py tests/test_phase1c_*.py \
  tests/test_execution_truth_*.py tests/test_native_recovery_wiring.py \
  tests/test_position_sync_blocks_open.py tests/test_fill_recovery.py \
  tests/test_binance_fetch_position_size.py -q
→ 74 passed
```

**Ops soak_testnet live pack:** optional follow-up under `data/soak_testnet/ops/` when running against Binance testnet; **not required to close BLK-3** when drill set PASS (per ETAS / Phase 1C allowance).

---

## Startup Verification

| Drill | Expected | Result | Evidence |
|---|---|---|---|
| Cold Start (testnet recovery ON) | opens blocked until Truth Verified | PASS | `PositionSync` INIT_REQUIRED + `[TRUTH]` RiskGuard |
| Warm Restart | restart remains blocked until re-verify | PASS | `test_p1c_restart_persistence_blocks_until_verified` |
| Recovery Success (empty exposure) | Truth Verified / PASS | PASS | `test_startup_empty_exposure_truth_verified`, native-recovery empty exposure |
| Recovery Failure | Fail Closed, not Trading Enabled | PASS | `test_p1c_fill_recovery_failure_fail_closed`, venue timeout tests |

---

## Truth Verification

| Drill | Expected | Result | Evidence |
|---|---|---|---|
| Truth Verified | all predicates true | PASS | `test_truth_verified_requires_all_predicates` |
| Truth Failed (immutable off / wallet / hedge / blocked) | Trading opens denied | PASS | Phase 1C injection + verified tests |
| Skip flags on testnet/live | hard ERROR, no continue | PASS | `test_phase1d_skip_*` |

---

## Reconciliation Verification

| Drill | Expected | Result | Evidence |
|---|---|---|---|
| Order Verification | missing/unexpected/status drift → SEV-1 | PASS | `test_phase1d_reconciliation.py` |
| Fill Verification | missing local / mismatch → SEV-1 | PASS | same |
| Position Verification | drift → SEV-1 HALT | PASS | position recon + startup mismatch |

### Severity (documented)

| Severity | Meaning | Trading |
|---|---|---|
| **SEV-1** | Truth broken | HALT opens |
| **SEV-2** | Benign lag; never clears HALT | Opens only if Truth Verified still holds |
| **SEV-3** | Noise | Continue |
| **PASS** | No findings | Eligible if other predicates hold |

---

## Failure Injection Verification

| Case | Result | Evidence |
|---|---|---|
| Position Drift | PASS | `test_p1c_position_drift_halts` |
| Missing Fill | PASS | `test_p1c_missing_fill_causes_drift_halt` |
| API Timeout | PASS | `test_p1c_venue_timeout_fail_closed` |
| Recovery Failure | PASS | `test_p1c_fill_recovery_failure_fail_closed` |
| Venue Failure | PASS | binance fetch error → native-recovery ERROR |
| Duplicate Fill | PASS | idempotent immutable |
| Partial Fill | PASS | net projection |

---

## Trading Verification

| Drill | Expected | Result | Evidence |
|---|---|---|---|
| Trading Enabled | only when Truth Verified | PASS | `trading_opens_allowed` + RiskGuard allow test |
| Trading Disabled | HALT / `[TRUTH]` / `[POSITION_SYNC]` | PASS | RiskGuard + startup mismatch |
| Fail Closed Verification | skip forbidden; recon SEV-1 blocks | PASS | BLK-1 + BLK-2 |

---

## Soak Verification

| Item | Requirement | Status |
|---|---|---|
| 72h continuous | Recommended | Not run (optional) |
| Drill set coverage | Mandatory equivalent | **PASS** (74 tests) |
| Scope not reduced | Mandatory | **PASS** |

---

## Sign-off

| Item | Value |
|---|---|
| BLK-3 Evidence Pack | **COMPLETE** |
| Prepared for | Phase 1C Re-Verification |
| Mainnet used | **NO** |

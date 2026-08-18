# Soak Execution Boundary

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `c7eab3b`

## Status

```text
SOAK = NOT_READY
READY_AFTER_EXTERNAL_DEPENDENCIES = YES_ONLY_WHEN_PROVIDED
```

## Support Matrix

| Item | Code/config support | External provider required |
| --- | --- | --- |
| Demo/Testnet credentials | yes | user |
| isolated runtime host | yes | user |
| data/soak_demo | yes | user creates runtime |
| data/small_live | yes | later stage |
| heartbeat | code present | runtime |
| ledger/provenance | code present | runtime |
| reconciliation | code present | runtime |
| watchdog | code present | runtime |
| recovery | code present | runtime |
| venue connectivity | adapter present | credentials/network |
| clock | code present | host clock |
| risk/safety/kill/flatten | code present | runtime |
| service lifecycle | runbook only | host |

## Minimum Execution Order

```text
1. environment
   - Demo credentials + isolated host + data/soak_demo

2. preflight
   - recovery/position sync, ops-gate phase 1

3. Demo/Testnet runtime
   - build_demo_app / --env demo, not mainnet

4. heartbeat
   - confirm fresh heartbeat file

5. controlled execution
   - testnet controlled orders only; no mainnet first-order

6. evidence
   - real fills, ledgers, reconciliation

7. time accumulation
   - 14 days and 50 valid samples, no backfill

8. OpsGate
   - phase 2 go only after real soak
```

## Result

```text
SOAK_STARTED = NO
SOAK_DAYS = 0
VALID_SAMPLES = 0
REQUIRED_DAYS = 14
REQUIRED_SAMPLES = 50
```

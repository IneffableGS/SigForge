# Operational Soak Start Readiness

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `8c20008`

## Status

```text
SOAK_STATUS = WAITING_FOR_ENVIRONMENT
SOAK_STARTED = NO
VALID_SAMPLES = 0
SOAK_DAYS = 0
REQUIRED_SAMPLES = 50
REQUIRED_DAYS = 14
```

## Required External Conditions

The following are not satisfied in this worktree and cannot be fabricated:

```text
isolated data/small_live directory
runtime credentials for Demo/Testnet (not mainnet)
runtime heartbeat process
runtime evaluation ledger
venue/market data connectivity
Windows/NSSM or equivalent service lifecycle
```

## Canonical Bring-Up Boundary

Do not use mainnet or real orders for soak. The intended order is:

```text
Paper -> Native Dry Run -> Demo/Testnet -> Soak -> Small Live (human approval)
```

Demo/Testnet evidence is operational soak evidence only; it is not Small-Live
evidence and is not Alpha certification evidence.

## Soak Start Record

When the environment is available, record the real values:

```text
SOAK_STARTED_AT = <UTC ISO timestamp>
VALID_SAMPLE_COUNT = <real fill/valid sample count>
SOAK_DAYS = <real elapsed days>
```

No fake heartbeat, fill, ledger, or sample is permitted.

## Config Consistency

Already verified:

```text
alpha.min_edge_bps = 22
alpha.min_live_samples = 50
alpha.soak_days_target = 14
alpha.ops_gate.force_open = false
execution.auto_confirm_modes = []
forecast.prediction.feature_set = ohlcv
```

No production code or gate was changed in this workstream.

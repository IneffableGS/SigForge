# Final Mainline Checkpoint

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `f595e98`

## Final Status

```text
FIRST_ORDER_AUTHORIZATION = BLOCKED
FIRST_ORDER_READY = NOT_READY
READY_FOR_HUMAN_APPROVAL = NO
```

## Edge / Certification

```text
EDGE_CALCULATION_STATUS = CONSISTENT
GROSS_EDGE_DEFINITION = mean(strategy_signed_forward_return_bps)
NET_EDGE_DEFINITION = gross_edge_bps - cost_bps
CI_METHOD = normal approximation 1.96 * std/sqrt(n)
CI_LOWER_DEFINITION = lower 95% bound of mean net edge
THRESHOLD_SEMANTICS = 22 bps = 17 TCA + 5 statistical buffer, applied to net CI lower
CURRENT_EDGE_RECALCULATION = long 32.495 net / CI low 1.844; short -19.099 net / CI low -24.738
OPEN_DECISIONS = autocorrelation/heteroskedasticity adjustment only
```

## Alpha Data / Research

```text
ALPHA_DATA_READINESS = PARTIAL
ALPHA_RESEARCH_READY = NO_FOR_NEW_DATA_BLOCKED_HYPOTHESES
ALPHA_STATUS = NO_CERTIFIED_CANDIDATE
```

## Operational Soak

```text
ENVIRONMENT_READY = NO
READY_TO_START_SOAK = NO
SOAK_STARTED = NO
SOAK_DAYS = 0
VALID_SAMPLES = 0
```

## Blockers

```text
Alpha Evidence       = BLOCKED
Calibration          = BLOCKED
Alpha Authority      = NOT_REACHED
AlphaGate            = BLOCKED
OpsGate              = BLOCKED
Soak                 = WAITING_FOR_ENVIRONMENT
Runtime heartbeat    = UNKNOWN
Ledger/provenance    = NOT_REACHED
Feature contract     = PASS
```

## Next Minimal Action

```text
1. Obtain long-history OI/taker/liquidation/orderflow data,
   or formally accept the SOL/USDT 6h negative result.
2. Supply Demo/Testnet credentials and isolated runtime host,
   then start a real controlled soak.
3. Keep First-Order BLOCKED until both Alpha and Soak are truly satisfied.
```

## Safety

```text
FROZEN_ZONE = ZERO_DIFF
WORKTREE = ONLY_OLD_UNTRACKED_AUDIT
PUSH = NO
PR = NO
REAL_TRADING = NO
```

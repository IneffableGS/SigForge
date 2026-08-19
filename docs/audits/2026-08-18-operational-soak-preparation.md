# Operational Soak Preparation

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `f9300c1`
- Mode: read-only preparation checklist

## Status

```text
READY_TO_START_SOAK = NO
SOAK_STATUS = WAITING_FOR_ENVIRONMENT
```

## Required Isolated Runtime

```text
config_dir = config/small_live
data_dir   = data/small_live
```

Current worktree observation:

```text
data/small_live = absent
heartbeat       = absent
runtime ledger  = absent
```

Soak cannot be started truthfully until the isolated runtime is created in the
correct environment and its heartbeat/ledgers begin accumulating real time.

## Config Gate Check

From `config/small_live/sigforge.yaml`:

```text
alpha.min_edge_bps = 22
alpha.min_live_samples = 50
alpha.soak_days_target = 14
alpha.ops_gate.force_open = false
execution.auto_confirm_modes = []
forecast.prediction.feature_set = ohlcv
```

These are consistent with the frozen contract and with B7 remediation.

## Promotion Ladder

```text
Paper
  -> Native Dry Run
  -> Demo/Testnet
  -> Operational Soak (>= 14 days, >= 50 valid samples)
  -> Small Capital Live (human approval only)
```

No stage may be skipped. Demo/Testnet evidence is not Small-Live evidence.

## Runtime / Safety Readiness Checklist

The following must be verified in the target environment, not in this worktree:

```text
startup / shutdown
heartbeat freshness
clock validation
market data flow
decision flow
Alpha Gate flow
order-intent generation (paper/demo only)
ledger append
reconciliation
restart / recovery
sleep/wake recovery
watchdog
kill switch
emergency flatten
venue readiness
risk / safety state
HITL boundary
```

## Next Action

Create the isolated `data/small_live` runtime in the correct environment,
validate credentials/market data without live orders, and record the soak start
time. Until then:

```text
SOAK_STARTED = NO
VALID_SAMPLE_COUNT = 0
SOAK_DAYS = 0
REQUIRED_SAMPLE_COUNT = 50
REQUIRED_SOAK_DAYS = 14
```

No production code or gate was changed in this phase.

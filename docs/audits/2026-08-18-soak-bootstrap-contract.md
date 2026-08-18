# Operational Soak Bootstrap Contract

- Date: 2026-08-18
- Branch: `codex/production-alpha-first-order`
- Baseline HEAD: `2488b78`

## Verdict

```text
SOAK_BOOTSTRAP_READY = NO
READY_TO_START_CONTROLLED_SOAK = NO
```

## Required Environment Variables

```text
BINANCE_DEMO_API_KEY
BINANCE_DEMO_API_SECRET
```

Do not use mainnet credentials for soak.

## Required Directories

```text
config/soak_demo   = present
data/soak_demo     = absent
data/small_live    = absent (later stage only)
```

This worktree has `config/soak_demo` but no runtime data directory.

## Required Services / Process

```text
runtime heartbeat
runtime evaluation ledger
decision ledger
OMS fill ledger
truth / reconciliation state
risk / safety state
watchdog
```

None are currently running or present in this worktree.

## Required Permissions

```text
read/write to data/soak_demo
Demo API access (not mainnet)
network access to demo venue
service/process lifecycle permission
```

## Preflight Commands

After environment setup and before the first controlled order:

```powershell
# Native recovery / position sync (mandatory after restart)
sig-forge admin native-recovery --config-dir config/soak_demo --data-dir data/soak_demo --all-symbols

# Operational gate checks
sig-forge admin ops-gate --phase 1
sig-forge admin ops-gate --phase 2
```

Expected recovery gate:

```text
exit code 0
opens_blocked = false
```

## Startup / Shutdown / Restart

Use the existing Demo app factory / `--env demo` path. The exact startup
command must be selected from the runbook
`docs/ops/native-shadow-testnet-live-runbook.md`; do not use mainnet.

Shutdown/restart must preserve ledgers and require explicit recovery before
the next OPEN class intent.

## Required Evidence Artifacts

```text
heartbeat file
recovery report json
ops-gate json
fill events with fill_id/fee_usdt/oms_fill
decision ledger gate records
reconciliation records
```

No fake heartbeat, fill, ledger, or sample is permitted.

## Result

```text
SOAK_STARTED = NO
SOAK_DAYS = 0
VALID_SAMPLES = 0
REQUIRED_DAYS = 14
REQUIRED_SAMPLES = 50
```

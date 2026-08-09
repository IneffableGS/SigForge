# Production Observability Runbook (Sprint 5)

> Read-only operational runbook for SigForge observability / reliability
> diagnostics. Nothing here writes state or executes trades.

## 1. Unified read-only status

```powershell
sig-forge admin observability-status --config-dir config/small_live --data-dir data/small_live --json
```

Aggregates (never re-implements) the existing truth sources:

- `runtime_health`: heartbeat payload at `data/small_live/health/sigforge_heartbeat.json`
  (written by the serve-trading runtime).
- `watchdog`: state at `data/small_live/health/watchdog_state.json` (written by
  `run_watchdog_once` / the scheduled watchdog task).
- `recovery`: `data/small_live/ops/recovery-report-*.json` (startup recovery
  evidence: phase / exit_code / recovered).
- `incidents`: open incidents from the repository (`IncidentLog.list_open`).
- `alerts_channel`: configured push channel + Feishu configured flag.

Each section degrades independently (`available=false` + reason) when its
source is missing; the command is read-only (no writes).

## 2. Related commands (responsibilities)

| Command | Type | Role |
| --- | --- | --- |
| `admin observability-status` | read-only | unified diagnostics view |
| `admin ops-health-tick` | writes | one ops-reliability tick (audit/health score) |
| `admin watchdog` (scripts/ops/watchdog.py) | writes state | detection + dedup + Feishu alerts |
| `admin hitl-gate` | read-only | pre-first-order READY/BLOCKED |
| `admin first-order-evidence` | read-only | post-order real-fill evidence |

## 3. Failure / recovery flow

1. Heartbeat stale / process dead -> watchdog SEV1 alert (Feishu + state file).
2. serve-trading startup recovery writes `ops/recovery-report-*.json`; truth
   reconciliation and risk halting run periodically (frozen baseline).
3. Open incidents surface in `observability-status` (`incidents.open`).
4. After a real first order, `first-order-evidence` reports
   `HAS_REAL_FILLS` + TCA/PnL; before that, honest `NO_LIVE_FILLS_YET`.

## 4. Safety

- The frozen P0-E3 safety semantics (approval / kill / flatten / risk) are
  never modified by this runbook; observability only observes.

# Experiment 0 Continuous Closed-Candle Watcher — Windows 11 Runbook

## Command

```powershell
python -m sigforge.cli.experiment_operator watch `
  --config-dir config/research/experiment0 `
  --data-dir data/experiment0 `
  --interval 30
```

`--once` runs one detection pass and exits (useful for verification).

> **Deployment modes are not interchangeable.** Production observation = a
> long-running 30s daemon supervised by Task Scheduler or NSSM. `--once` is a
> verification / diagnostic mode only and is NOT a production deployment mode.

## Evidence

- Ledger: `data/experiment0/experiments/candle_evidence.jsonl` (append-only, source of truth)
- Heartbeat: `data/experiment0/health/sigforge_heartbeat.json`
- Market payloads: `sigforge_market_cache.db` + `sigforge_events.db`

## Task Scheduler (preferred)

Register a task at logon (or boot) that starts the long-running 30s daemon:

```powershell
python -m sigforge.cli.experiment_operator watch `
  --config-dir config/research/experiment0 `
  --data-dir data/experiment0 `
  --interval 30
```

Task settings: `StartWhenAvailable`, restart-on-failure, `MultipleInstances IgnoreNew`. The single-instance lock prevents two writers on the same data dir.

`--once` is reserved for smoke/verification runs only; do not register production tasks that repeatedly invoke `--once`.

## NSSM

Follow the existing BookTicker NSSM pattern: NSSM wraps `python -m sigforge.cli.experiment_operator watch ...`, auto-start at boot, restart delay 10s.

## Machine reboot recovery

1. Service/task starts watcher automatically.
2. Watcher reads `candle_evidence.jsonl`.
3. Already-processed candles are skipped by `candle_id`.
4. Only fresh closed candles are evaluated; offline gaps are not backfilled.

## Zero-order guarantee

The watcher never imports Layer 5 and never calls propose/confirm/order. LONG/SHORT writes evidence, sends `WATCHER STOPPED — HUMAN ACTION REQUIRED`, and exits. A Human then decides whether to run the sanctioned `experiment0 propose` flow.

## Notification

Feishu is used when `FEISHU_APP_ID/SECRET/CHAT_ID` or `LARK_WEBHOOK_URL` is configured. Otherwise output/log-only. Notification failure never changes evidence.

# BookTicker Forward Self-Collection — Long-Term Mainline Ops

- Date: 2026-08-22 (UTC); HEAD `ee1be89`
- Status: **RUNNING** (background process, this machine); LIVE evidence below.
- Purpose: long-term keyless Binance USDS-M `bookTicker` forward collection
  (the R2 long-term route). Forward data is engineering evidence only and can
  never be passed off as the frozen historical window
  (`L1_STATUS=DATA_INSUFFICIENT` until real contract-valid data exists).

## 1. Current run (LIVE VERIFIED 2026-08-22)

- Root: `S:/sigforge/l1_forward` (fresh root; no partial/WORM day was reused)
- PID: `20124` (see `logs/forward-mainline-20260822T221600Z.pid`)
- Symbols: 19 (full panel); bound: CLI default `--days 7` (graceful stop +
  summary after 7 days; rollover seals completed UTC days)
- Liveness (heartbeat, process-side truth):

```text
14:17:06Z  running=true messages_seen=109,885 reconnect_attempts=0 active_day=2026-08-22
14:18:10Z  running=true messages_seen=256,456 reconnect_attempts=0 active_day=2026-08-22
           (+146,571 messages in ~64s; raw bytes on disk 2,815,009)
```

- This is the first run that proves the heartbeat-based liveness check: a
  collector is considered healthy only when `heartbeat.json` shows
  `running=true` with a fresh `ts` AND `messages_seen` is growing across
  samples. Raw file sizes are NOT a liveness signal.

## 2. Daily checks (read-only)

```powershell
# Liveness (must show running=true, fresh ts, growing messages_seen)
Get-Content S:/sigforge/l1_forward/heartbeat.json | ConvertFrom-Json |
  Select-Object running,ts,messages_seen,reconnect_attempts,active_day

# Root status (sealed / partial days, heartbeat state)
python -m sigforge.layer1_data.sources.bookticker status --root S:/sigforge/l1_forward

# Failure criteria (any -> investigate; do NOT blindly restart the same day):
#  - heartbeat stale (>30s age) while running=true, or messages_seen frozen
#  - reconnect_attempts climbing toward MAX_RECONNECT_ATTEMPTS (5)
#  - err log non-empty; process dead before day-7 bound
#  - status shows a partial day that is NOT the current UTC day
```

## 3. Stop / restart semantics

- Graceful stop on a real console: Ctrl+C now maps to the collector's stop
  event (writers closed, data flushed, final `running=false` heartbeat,
  summary printed). **EXTERNAL/NOT VERIFIED in this environment**: the exec
  session's Ctrl+C hard-kills the process instead of delivering a console
  signal; the SIGINT path is TEST VERIFIED (stop_event unit test) and must be
  re-verified once on a real console / service host.
- Hard kill: loses at most the unflushed gzip buffer window (<5s of events at
  current flush cadence); the day becomes partial/unsealed and cannot resume
  (WORM). A new day may start on the same root after UTC midnight (the old
  day's files are then "yesterday" and the collector starts the new day), but
  restarting the SAME day requires a fresh root or human-approved cleanup.
- Bounded runs: `--days N` stops gracefully after N*24h; `--days 0` runs
  unbounded. Default `--days 7`.

## 4. Long-term hosting (EXTERNAL / MANUAL condition)

For uninterrupted multi-cycle collection (no exec-session hard-kill exposure,
survives reboots, real console signals), host the collector under NSSM / a
Windows service / a VPS. Suggested service command:

```powershell
python -m sigforge.layer1_data.sources.bookticker run --root S:/sigforge/l1_forward `
  --symbols BTCUSDT ETHUSDT SOLUSDT XRPUSDT DOGEUSDT ADAUSDT SUIUSDT BCHUSDT `
  LINKUSDT LTCUSDT NEARUSDT UNIUSDT AVAXUSDT BNBUSDT ATOMUSDT DOTUSDT OPUSDT `
  ARBUSDT APTUSDT --days 0
```

Service hosting is NOT LIVE VERIFIED; the current background process is the
LIVE evidence for this wave. No certification claim is made from forward data.

## 5. Incident — first sealed day 2026-08-22 (audit FAIL)

- 2026-08-23 00:00 UTC rollover sealed `2026-08-22` (manifest created, 19
  symbols, ~13.0M raw rows). The collector rolled over cleanly to
  `2026-08-23` and kept running (heartbeat-verified).
- `bookticker audit 2026-08-22` verdict: **FAIL** —
  `COVERAGE_FAIL`, `VENUE_VERIFICATION_FAIL`, `ALIGNMENT_FAIL:13/57`.
- Root cause: a **~3h venue-stream silence 2026-08-22T20:00 -> 22:50Z** (all
  19 symbols; per-hour message histogram shows zero events in hours 20-21).
  The window coincided with heavy local R2 network/disk load; the proxy
  stopped forwarding the long-lived WS while the TCP connection stayed up.
  The collector survived (bounded reconnect kept it alive; it resumed at
  22:50Z and rolled over) but the day's coverage has a 3h gap.
- Fail-closed verification: the audit correctly refused a PASS; the sealed
  day is a FAIL day for the spike acceptance matrix. The manifest remains as
  evidence; the day cannot be resumed (WORM).
- Mitigation: heartbeat/status monitors remain the liveness source; a future
  long-term host (NSSM/VPS) plus separate network capacity is recommended so
  data-collection load cannot starve the collector stream.

## 5b. Incident — collector process died 2026-08-23T16:00:14Z

- The background collector process died silently around 2026-08-23T16:00:14Z
  (heartbeat last write; err log empty -> external kill / session teardown /
  machine event, not a Python exception). `2026-08-23` remains a partial,
  unsealed day (FAIL per WORM/runbook; data stops at ~16:00Z). The
  pre-existing `2026-08-22` sealed-day FAIL evidence is untouched.
- Restarted 2026-08-24T04:32Z on the same root (fresh UTC day has no WORM
  files): PID 24500, active_day 2026-08-24, heartbeat fresh. The long-term
  mitigation remains NSSM/VPS service hosting (EXTERNAL).

## 6. Disk budget / retention policy (2026-08-23)

- Forward collection root `S:/sigforge/l1_forward` has an independent disk
  budget: keep >= 15 GB free on `S:` for the R2 store and runtime data; if
  free space drops below 10 GB, stop new historical acquisitions and review
  retention.
- The collector runs bounded (`--days 7`, default), so each cycle ends with a
  graceful stop + summary; the next cycle restarts on the same root (new UTC
  day files are created after rollover; a fresh day never collides with the
  previous cycle's sealed days).
- WORM retention: sealed days (raw + normalized CSV + manifest) are immutable
  evidence and are kept; partial/unsealed days are FAIL evidence and are also
  kept (never rewritten). Archive of older sealed days to offline storage is
  an EXTERNAL/manual action when `S:` free space approaches the threshold.
- Historical supplemental acquisition (`data/r2_supplemental`, D:) uses a
  separate budget (hard cap 25 GB, effective = min(cap, free - safety)) with
  automatic stop; zips are deleted after checksum-verified ingestion, so only
  the supplemental store + manifest are retained.
- The 3h-gap incident mitigation is operational (isolated host/network), not a
  data rewrite: the FAIL day remains as-is.

## 7. Ops monitor + long-term hosting (2026-08-24)

- `python -m sigforge.layer1_data.sources.bookticker monitor --root
  S:/sigforge/l1_forward` emits a structured verdict: liveness (heartbeat),
  process aliveness (newest pid file), current-day WORM state,
  restart-safety (HEALTHY / ALERT / RESTART_SAFE / RESTART_BLOCKED), and disk
  headroom. Exit 0 = healthy; exit 1 = alert. It never blind-restarts.
- Windows Service (NSSM) hosting runbook:
  `docs/ops/bookticker-nssm-service-runbook.md` (EXTERNAL verification).

## 8. Task Scheduler automation (2026-08-24)

- Scheduled action: `scripts/forward_collector_monitor_alert.ps1` runs the
  ops monitor; exit 0 (HEALTHY) -> no action; non-zero (ALERT) -> append a
  timestamped line to `{root}/logs/monitor-alerts.log` (append-only, via
  `ops_alert` module). Never blind-restarts.
- Registration: `scripts/register_forward_collector_monitor_task.ps1`
  creates a Task Scheduler task every 5 minutes. Requires admin rights and a
  real host to verify -> EXTERNAL / MANUAL VERIFICATION (not executed by the
  agent). Manual verify: run the action once (exit 0 = HEALTHY) and
  `schtasks /Query /TN SigForgeForwardCollectorMonitor`.

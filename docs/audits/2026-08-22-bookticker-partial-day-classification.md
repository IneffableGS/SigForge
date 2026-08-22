# BookTicker Collection Roots — Partial-Day Classification (read-only audit)

- Date: 2026-08-22 (UTC)
- Method: read-only `status` classification (`bookticker status --root <r>`),
  byte accounting, and file timestamp inspection. **Nothing was deleted.**
- Verdict: **all existing collection roots contain only partial (unsealed)
  UTC days; there is no sealed day anywhere; per WORM semantics none of them
  can be resumed in place — a new root or a human-approved cleanup is required
  for each.**

## 1. Why "partial day cannot resume" is a hard fact

- `DayWriter` refuses to open a (symbol, day) whose raw or CSV file already
  exists (`FileExistsError`); `run_collector` refuses to start the current day
  if any of its WORM files exist, before any connection is made (unit-tested:
  `test_collector_fails_fast_when_today_files_exist`).
- A day is sealed only by `build_day_manifest` (atomic temp + `os.replace`),
  which the collector invokes at UTC rollover for the completed previous day.
  A partial/current day is never sealed on exit (`partial_day` is recorded
  instead; `test_run_collector_writes_files_but_never_seals_partial_day`).
- Therefore any root containing day files without a `manifests/<day>.json` is
  a partial day: coverage for that UTC day is incomplete and the day FAILs the
  7-day spike acceptance matrix.

## 2. Classification table

| Root | Day | Files (raw) | Bytes (raw) | CSV files | CSV bytes | Sealed | Heartbeat | Class |
|------|-----|-------------|-------------|-----------|-----------|--------|-----------|-------|
| `S:/sigforge/l1_spike` | 2026-08-21 | 19 | 69,851,186 | 19 | 29,007,693 | NO | none | partial (prior-wave run, died ~50 min in on watchdog) |
| `S:/sigforge/l1_spike` | 2026-08-22 | 19 | 7,190,029 | 19 | 3,172,714 | NO | none | partial (2026-08-22 background attempt, hard-killed) |
| `S:/sigforge/l1_self` | 2026-08-22 | 19 | 25,465,229 | 19 | 11,838,549 | NO | none | partial (unbounded probe; process outlived kill attempt, flushed at exit ~12:56Z) |
| `S:/sigforge/l1_self2` | 2026-08-22 | 19 | 542,195 | 19 | 260,637 | NO | none | partial (bounded 30s probe) |
| `data/l1_spike_v2` | 2026-08-21 | 19 | 1,617,120 | 19 | 666,176 | NO | none | partial (engineering copy of spike day) |
| `data/l1_live_soak` | 2026-08-22 | 6 | 484,099 | 6 | 212,867 | NO | final running=false | partial (this wave live soak; graceful-exit evidence) |
| `data/l1_live_soak2` | 2026-08-22 | 6 | 410,652 | 6 | 169,913 | NO | final running=false | partial (this wave bounded live soak; heartbeat + status verified) |

Machine-readable classification (reproducible):

```text
$ python -m sigforge.layer1_data.sources.bookticker status --root <root>
-> verdict PARTIAL_DAY_PRESENT; heartbeat NOT_RUNNING/STOPPED
```

## 3. Operational root cause (why partial days keep appearing)

1. **2026-08-21 (S:/sigforge/l1_spike):** the previous collector died ~50
   minutes in from `_WatchdogTimeout: no message for 10.0s` — a single silent
   window was fatal (fixed this wave and the last: bounded reconnect).
2. **2026-08-22 (S:/sigforge/l1_spike):** a background-launched collector
   delivered an initial burst, then its stream stalled; combined with a lagging
   external file-stat view (see below), the process was misjudged as stalled
   and hard-killed, leaving a partial day.
3. **2026-08-22 (S:/sigforge/l1_self):** the unbounded probe collector
   *outlived* the kill attempt, kept collecting, and only exited at ~12:56Z
   when it flushed its buffered WORM files (25.5 MB). Its data is real but the
   day is partial/unsealed.
4. **Filesystem-stat lag:** in this environment, external `Get-ChildItem` /
   `stat` can report 0 bytes for files the collector has already flushed
   (observed repeatedly). This caused the "0-byte = stalled" misdiagnosis.
   **Fix (this wave): collector heartbeat** (`{root}/heartbeat.json`) carries
   process-side counters and per-symbol file sizes, written atomically every 5s
   and finalized on exit — external monitors must read the heartbeat, never
   raw file sizes.

## 4. Data integrity statement

- No file was modified, deleted, moved, or archived during this audit; all raw
  JSONL.gz / normalized CSV.gz / logs remain in place as original evidence.
- Every day above is a **FAIL day for the 7-day spike** (unsealed partial).
- Recovery options per day (all require human decision):
  1. continue forward collection in a **fresh root** (recommended; preserves
     all evidence);
  2. human-approved deletion of the partial day's files to allow an in-place
     restart (destructive; breaks WORM evidence);
  3. archive the partial root and start a new root under the same drive.
- The 2026-08-21 partial day on `S:/sigforge/l1_spike` is the only day with a
  possible engineering salvage value (cross-validation sample only; it can
  never be certification data because coverage is incomplete and the day is
  unsealed).

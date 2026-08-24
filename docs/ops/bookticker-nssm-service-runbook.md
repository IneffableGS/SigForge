# BookTicker Collector — Windows Service (NSSM) Long-Term Hosting Runbook

- Status: **EXTERNAL / MANUAL VERIFICATION** — the current environment cannot
  truly verify a Windows service (service creation requires admin + session
  0 hosting). This runbook is the implementation path; verification happens on
  a real service host.
- Rationale: the collector previously died silently (2026-08-23T16:00:14Z)
  when its desktop-session background process was terminated. A Windows
  service decouples the process from the interactive session lifecycle.

## 1. Install NSSM

```powershell
# Download/install NSSM (e.g. C:\Tools\nssm-2.24\win64\nssm.exe)
```

## 2. Create the service (run as admin)

```powershell
$nssm = "C:\Tools\nssm-2.24\win64\nssm.exe"
$root = "S:\sigforge\l1_forward"
$python = "C:\Users\LBW_R\AppData\Local\Programs\Python\Python311\python.exe"

& $nssm install SigForgeBookTicker $python `
  -m sigforge.layer1_data.sources.bookticker run --root $root `
  --symbols BTCUSDT ETHUSDT SOLUSDT XRPUSDT DOGEUSDT ADAUSDT SUIUSDT BCHUSDT `
  LINKUSDT LTCUSDT NEARUSDT UNIUSDT AVAXUSDT BNBUSDT ATOMUSDT DOTUSDT OPUSDT `
  ARBUSDT APTUSDT --days 0

& $nssm set SigForgeBookTicker AppDirectory D:\SigForge
& $nssm set SigForgeBookTicker AppStdout $root\logs\service.out.log
& $nssm set SigForgeBookTicker AppStderr $root\logs\service.err.log
& $nssm set SigForgeBookTicker AppRotateFiles 1
& $nssm set SigForgeBookTicker AppRotateBytes 10485760
& $nssm set SigForgeBookTicker Start SERVICE_AUTO_START
& $nssm set SigForgeBookTicker AppExitAction Restart
& $nssm set SigForgeBookTicker AppRestartDelay 10000
```

Notes:
- `--days 0` = unbounded (graceful stop via service control).
- Service restart policy should be conservative: rely on the monitor
  (stale-heartbeat ALERT) rather than unconditional service restarts.

## 3. Start and verify (MANUAL / EXTERNAL)

```powershell
& $nssm start SigForgeBookTicker
sc.exe query SigForgeBookTicker
Get-Content $root\heartbeat.json   # running=true, fresh ts, growing messages
```

## 4. Recovery semantics

- If the process dies mid-day: the day is partial/FAIL (WORM); the service
  restart will REFUSE to start the same day (fail-closed). Wait for the next
  UTC day or use a fresh root.
- The collector's own bounded reconnect keeps it alive through transient
  stream silence; the monitor detects stale heartbeats.

## 5. Monitoring (local, automatable now)

```powershell
python -m sigforge.layer1_data.sources.bookticker monitor --root S:\sigforge\l1_forward
```

Exit 0 = HEALTHY; exit 1 = ALERT (stale heartbeat / blocked restart / low
disk). Schedule it (Task Scheduler, e.g. every 5 minutes) and alert on
non-zero. The monitor never restarts blindly — it classifies
RESTART_SAFE / RESTART_BLOCKED / ALERT.

## 6. Verification checklist (on the real host — EXTERNAL)

- [ ] service starts at boot and collector heartbeat is fresh
- [ ] stop service -> process stops gracefully (final heartbeat running=false)
- [ ] service restart after a killed process -> correct recovery semantics
- [ ] UTC rollover seals the completed day under the service account
- [ ] monitor returns HEALTHY on the live root

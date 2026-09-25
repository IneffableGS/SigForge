# H-BBO-CD-BTCUSDT-H6 — Gate 1 Execution: Formal Discovery Evidence Root Initialization

> **Type:** TYPE C governance/artifact execution record (authorized change)
> **Date (UTC):** 2026-09-15 (root created 2026-09-15T04:45:46Z)
> **Baseline HEAD:** `d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
> **Authority:** Human Authorization — **GATE 1 ONLY** (2026-09-15)
> **Scope executed:** create/initialize the separate Discovery evidence root,
> repoint the collector config, repoint the watchdog task target, re-run the
> full unit preflight. Nothing else.
> **NOT executed (not authorized):** collector start, Discovery Start, any data
> capture, LOCK, classification, production code, clock-check change, deletion,
> retention change, trading, commit, push, PR.

Statement classes: `FACT` (verified, with evidence), `INFERENCE` (derived),
`BLOCKER` (needs Human action/decision).

---

## 1. Authorization received

~~~text
Gate 1 (approved)  : create / initialize a separate Discovery evidence root
                     for H-BBO-CD-BTCUSDT-H6 at
                     D:\sigforge_research\h-bbo-cd-btcusdt-h6-discovery-20260915
                     (or the actual UTC date of initialization if it changed)
also approved      : preserve the historical root; never delete / resume /
                     re-seal / overwrite it; historical 3 days stay
                     CONTEXT / EXPLORATORY
                     update config/research/bbo_cd_collector.json root
                     update the SigForge-HBboCD-Watchdog root target
                     re-run the full preflight-unit after the updates
                     all existing thresholds / WORM / Retention / Claim Plane /
                     22 bps / n>=50 / 200-3 / 1d unchanged
explicitly NOT      : collector start, Discovery Start, any data acquisition,
authorized           LOCK, classification change, production code change,
                     clock-check implementation / threshold / measurement
                     change, deletion of any historical data, retention-semantics
                     change, real trading, commit, push, PR
~~~

FACT — the authorized suffix date was still current at execution time:
`[DateTime]::UtcNow = 2026-09-15T04:45:41Z`, so the authorized path
`...-discovery-20260915` was used unchanged (no stale date, no substitution).

---

## 2. Actions performed

| # | Action | Command / mechanism | Result |
|---|---|---|---|
| 1 | Verify the target did not already exist | `Test-Path -LiteralPath <new root>` | `False` |
| 2 | Create the root (single directory, empty) | `New-Item -ItemType Directory -Path <new root>` | created `D:\sigforge_research\h-bbo-cd-btcusdt-h6-discovery-20260915` |
| 3 | Verify the root is empty | `Get-ChildItem -Force -Recurse` | 0 items |
| 4 | Repoint the collector config | `apply_patch` on `config/research/bbo_cd_collector.json` (root + provenance notes) | applied; JSON re-parsed as valid |
| 5 | Repoint the watchdog root target | `Set-ScheduledTask` with the replaced `-Root` argument | **BLOCKED — access denied (task unchanged; see section 4.2)** |
| 6 | Re-run the full unit preflight on the new root | `bookticker preflight-unit --root <new root> --symbols BTCUSDT --budget-gb 22 --ws-seconds 20` | **verdict PASS, exit 0** (7/7 checks) |
| 7 | Re-verify preservation + negative conditions | file listing, process scan, `lock.json`, admission scan | see sections 5 and 7 |

Nothing else was executed. No collector was started at any point. The only
network activity in this execution was the preflight's in-memory WS coverage
probe, which writes nothing.

---

## 3. New root state

~~~text
path      : D:\sigforge_research\h-bbo-cd-btcusdt-h6-discovery-20260915
created   : 2026-09-15T04:45:46Z (local 12:45:46 +08:00)
contents  : EMPTY (0 items) — verified after creation and again after preflight
purpose   : formal Discovery evidence namespace for H-BBO-CD-BTCUSDT-H6
state     : DISCOVERY_RAW_ACTIVE not yet entered (no collector, no capture)
~~~

No marker, README or metadata file was placed inside the root: the evidence
namespace stays clean, and this root's provenance lives in the repository
(this record + `CHG-2026-09-012`), not in the evidence tree.

---

## 4. Config change (applied) and watchdog repoint (4.2 initial attempt blocked; 4.3 completion verified)

### 4.1 `config/research/bbo_cd_collector.json` — applied

~~~text
field      before                                            after
root       D:/sigforge_research/h-bbo-cd-btcusdt-h6           D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915
notes[0]   "isolated research root for unit H-BBO-CD-..."     "formal Discovery evidence root for unit H-BBO-CD-BTCUSDT-H6
                                                               (Gate 1 Human Authorization, 2026-09-15 UTC); collector start
                                                               and Discovery Start remain UNAUTHORIZED"
notes[1]   (new)                                              "historical root D:/sigforge_research/h-bbo-cd-btcusdt-h6 is
                                                               PRESERVED unchanged as CONTEXT / EXPLORATORY provenance
                                                               (never delete, resume, re-seal or overwrite)"
notes[2]   "collector NEVER auto-deletes evidence"            unchanged
notes[3]   "launch requires explicit -Start switch; ..."      unchanged
~~~

Unchanged in that file: `status` (`CONFIGURED / NOT STARTED`), `symbols`,
`source`, the watermark block, `system_disk_watermark`, `utc_drift_threshold_s`,
`retention_mode`, `claim_boundary`, `allocatable_capacity_gb`, and
`contract_sha256` (still the historical provenance hash `8C219E03...`, preserved
per H-R2 and not edited).

### 4.2 `SigForge-HBboCD-Watchdog` root target — BLOCKER

~~~text
attempted : Set-ScheduledTask -TaskName 'SigForge-HBboCD-Watchdog' with an
            action whose argument string had exactly one -Root occurrence
            replaced:
              -Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6"
           -> -Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915"
result    : FAILED - access denied (拒绝访问)
cause     : this process is NOT elevated (user LYN\LBW_R,
            IsInRole(Administrator) = False); the task was registered from an
            elevated context, so modifying it requires elevation
state now : task UNCHANGED and atomic - arguments still contain
            -Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6";
            Execute / WorkingDirectory / Principal (S4U, Limited) /
            Trigger (PT5M) / Settings (Enabled, StartWhenAvailable)
            all re-read and verified unchanged
~~~

This step therefore remains **PENDING** and needs an elevated shell. Exact
remedy (run as Administrator):

~~~powershell
$a  = (Get-ScheduledTask -TaskName 'SigForge-HBboCD-Watchdog').Actions[0]
$na = $a.Arguments.Replace('-Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6"',
                           '-Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915"')
Set-ScheduledTask -TaskName 'SigForge-HBboCD-Watchdog' `
  -Action (New-ScheduledTaskAction -Execute $a.Execute -Argument $na `
                                   -WorkingDirectory $a.WorkingDirectory)
~~~

Interim consequence (FACT, expected, not a violation): while the task still
targets the historical root, the watchdog keeps appending its alert lines to
`D:\sigforge_research\h-bbo-cd-btcusdt-h6\logs\monitor-alerts.log`
(`43` lines / `27,864` bytes as of this record). That file is operational
observability, append-only, and is not part of the sealed manifest evidence
(`manifests/`, `raw/` and `binance-futures/` are untouched). No evidence file in
the historical root was written, moved, re-sealed or deleted.

### 4.3 Post-authorization completion — verified (2026-09-15T05:2xZ)

The Human ran the elevated step; this section records the read-only
re-verification performed afterwards. Section 4.2 is kept as the historical
record of the blocked first attempt.

~~~text
watchdog task          : SigForge-HBboCD-Watchdog, State = Ready
  -Root argument       : D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915
                         (the NEW root; old-root pattern absent; exactly one -Root)
  otherwise unchanged  : Execute (pwsh.exe), WorkingDirectory = D:\SigForge,
                         Principal = LBW_R / S4U / Limited, Trigger = PT5M,
                         Enabled = True, StartWhenAvailable = True
  first run on new root: 2026-09-15T05:18:30Z (LastTaskResult = 1; ALERT expected
                         while no collector runs)
scheduled tasks referencing either research root : exactly one (this watchdog)
config                 : root = NEW root ; status = CONFIGURED / NOT STARTED
new root contents      : logs/monitor-alerts.log only (663 B, watchdog
                         operational alert: liveness NOT_RUNNING, days {},
                         restart RESTART_SAFE, disk OK)
                         NO manifests/ , raw/ , binance-futures/ , spike.db or
                         snapshot/  -> no evidence; root still admissible
historical root        : evidence files unchanged (sizes + mtimes); its
                         monitor-alerts.log stopped growing at 2026-09-15T05:13:29Z
collector processes    : 0        (no collector; no `bookticker run` process)
LOCK                   : absent
classification_state   : PENDING_IDENTITY (classification key absent)
identity_state / lock  : BOUNDARY_ONLY / NOT_LOCKED
certification artifacts: only the pre-existing NOT_CERTIFIED h-xsec artifact
~~~

Note on the one Gate 1 checklist item whose observation changed after the
repoint: the root was verified empty at creation (section 3), and it now holds
only the watchdog's own operational log directory, created by the
Human-approved watchdog repoint. It contains no evidence and none of the
preflight-relevant structures, so the root remains usable as the formal
Discovery evidence root. This session created no marker, README, metadata or
lock file inside it.

---

## 5. Preservation verification — historical root untouched

All historical files verified with identical size **and** mtime, unchanged from
the pre-execution snapshot in the decision package:

~~~text
raw\2026-09-05\BTCUSDT.jsonl.gz                                6,863,078 B  2026/9/6 11:18:11
raw\2026-09-06\BTCUSDT.jsonl.gz                                6,125,521 B  2026/9/6 12:29:12
raw\2026-09-07\BTCUSDT.jsonl.gz                               17,952,805 B  2026/9/7 15:40:15
binance-futures\book_ticker\BTCUSDT\BTCUSDT-2026-09-05.csv.gz  2,173,745 B  2026/9/6 11:18:11
binance-futures\book_ticker\BTCUSDT\BTCUSDT-2026-09-06.csv.gz  2,490,897 B  2026/9/6 12:29:12
binance-futures\book_ticker\BTCUSDT\BTCUSDT-2026-09-07.csv.gz  5,602,289 B  2026/9/7 15:40:11
manifests\2026-09-05.json                                          907 B  2026/9/6 11:18:11
heartbeat.json                                                     544 B  2026/9/7 15:40:15
logs\bbo-cd-2026*.{out,err}.log + .pid                    unchanged (mtimes 2026/9/6-9/7)
only change inside the root : logs\monitor-alerts.log (watchdog append-only, above)
~~~

Historical semantics unchanged: CONTEXT / EXPLORATORY provenance only; no
`ALPHA_EVIDENCE` marker; no re-seal; no resume; no deletion.

---

## 6. Preflight result on the new root (required re-run)

~~~text
$ bookticker preflight-unit \
    --root D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915 \
    --symbols BTCUSDT --budget-gb 22 --ws-seconds 20
protocol_version : research-unit-preflight-v1
verdict          : PASS
exit code        : 0

ROOT_WORM_SAFETY      PASS   "no conflicts"
SYMBOLS               PASS   symbols=['BTCUSDT']
SYSTEM_DISK_WATERMARK PASS   state=WARNING fraction=0.724097 (scope=system_disk)
RESEARCH_BUDGET       PASS   state=SAFE fraction=0.0 budget_gb=22.0
WEBSOCKETS_VERSION    PASS   websockets 16.0
KEYLESS_COLLECTOR     PASS   collector has no credential parameter
WS_COVERAGE           PASS   connected=True, messages=3929, missing=[],
                             extra_symbols=[]

ws.symbols_with_events    = ["BTCUSDT"]   research_budget.used_gb = 0.0
system_disk.write_allowed = true          auto_delete = false (both scopes)
~~~

Contrast (unchanged by this execution): the historical root still returns
`verdict = FAIL (exit 1)` with
`ROOT_WORM_SAFETY FAIL: "sealed manifest present: ...\manifests\2026-09-05.json"`.

The root remained **empty** after the preflight (re-verified), so the probe
produced no artifact and no evidence.

---

## 7. Post-state verification

~~~text
new root exists, empty                  : YES  (0 items)
config root points to the new root      : YES  (JSON re-parsed as valid)
watchdog task root target               : NO   (BLOCKED - still historical root)
collector processes (bookticker)        : 0
LOCK                                    : ABSENT
classification_state                    : PENDING_IDENTITY (classification key absent)
identity_state / lock_state             : BOUNDARY_ONLY / NOT_LOCKED
thresholds (22 bps / 50 / 200 / 3 / 1d) : unchanged
WORM / retention semantics              : unchanged
Claim Plane                             : unchanged
clock-check implementation / threshold  : UNCHANGED (still a Gate 2 blocker)
production code / Frozen Zone           : unchanged
historical data                         : unchanged (sizes + mtimes)
commit / push / PR                      : none
~~~

---

## 8. Non-actions (explicit)

~~~text
no collector started              no Discovery Start        no data captured
no LOCK created                   no classification change  no candidate
no certification / handoff        no StrategyDecision / TradeIntent / trading
no production code change         no Frozen Zone change
no threshold change               no retention-semantics change
no clock-check implementation / threshold / measurement change
no NTP modification
no deletion of historical data    no re-seal / resume of history
no commit / push / PR
no marker or metadata written inside the evidence root
~~~

Authorized writes in this execution, complete list:

~~~text
1. D:\sigforge_research\h-bbo-cd-btcusdt-h6-discovery-20260915       (new empty dir)
2. config/research/bbo_cd_collector.json                             (root + notes)
3. docs/audits/2026-09-15-h-bbo-cd-gate1-root-initialization/report.md (this record)
4. docs/governance/CHANGE-LEDGER.md                                  (row CHG-2026-09-012)
~~~

---

## 9. Next step

~~~text
GATE 1 STATUS : PARTIALLY COMPLETE
  root initialized .......... DONE
  config repointed .......... DONE
  watchdog repointed ........ BLOCKED (needs elevation; remedy in section 4.2)
  preflight re-run .......... DONE (PASS)

NEXT : [HUMAN GATE 2] — Discovery Start / collector start. NOT authorized.
       Gate 2 remains additionally blocked by the governed UTC clock check
       (observed -1.766 s vs the 1.0 s threshold over the current network path;
       true offset around +0.43 s by independent NTP measurement). That blocker
       must be resolved by Human decision or a better network path - NOT by
       editing the check, relaxing the threshold, or changing the measurement
       method.

STOP.
~~~

---

## 10. Closure (verified 2026-09-15, read-only)

~~~text
GATE 1 STATUS : COMPLETE

  [PASS] new root exists (D:\sigforge_research\h-bbo-cd-btcusdt-h6-discovery-20260915)
  [PASS] new root holds no evidence (only the watchdog's operational log)
  [PASS] config points to the new root
  [PASS] watchdog points to the new root
  [PASS] watchdog task otherwise unchanged
  [PASS] historical root preserved (sizes + mtimes unchanged)
  [PASS] collector = 0
  [PASS] LOCK absent
  [PASS] classification unchanged (PENDING_IDENTITY; classification key absent)
  [PASS] identity / lock state unchanged (BOUNDARY_ONLY / NOT_LOCKED)
  [PASS] production code unchanged
  [PASS] Frozen Zone unchanged (empty diff)
  [PASS] thresholds unchanged (22 bps / 50 / 200 / 3 / 1d / 22 GB / 1.0 s)
  [PASS] WORM / retention / Claim Plane unchanged
  [PASS] no commit    [PASS] no push    [PASS] no PR

GATE 2 STATUS  : NOT AUTHORIZED / NOT STARTED
DISCOVERY START: NOT EXECUTED
COLLECTOR      : NOT STARTED
DATA CAPTURE   : NONE

CURRENT BLOCKER FOR GATE 2 : the governed UTC clock check
  observed governed measurement : -1.766 s
  threshold                      : 1.0 s
  independent NTP estimate       : approximately +0.43 s
  not resolved by relaxing the threshold, changing the measurement method,
  substituting the independent NTP estimate, or modifying the implementation.

STOP.
~~~

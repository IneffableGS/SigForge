# H-BBO-CD-BTCUSDT-H6 — PHASE B Discovery Start Decision Package

> **Type:** TYPE B read-only governance decision package (no code, no config,
> no root creation, no collector start)
> **Date (UTC):** 2026-09-15
> **Baseline HEAD:** `d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
> **Research Unit:** `H-BBO-CD-BTCUSDT-H6`
> **Mode:** READ-ONLY / STOP. This record adds one docs-only audit; it creates no
> directory, authorizes no Discovery, and asserts no authorization.

Statement classes (AI Development Anti-Drift Protocol section 1): `FACT`
(verified, with evidence), `INFERENCE` (derived), `PROPOSAL` (not approved),
`UNKNOWN`, `BLOCKER` (needs a Human decision).

---

## 1. CURRENT STAGE

~~~text
Phase      : PHASE B — Research Admission / Lock
Sub-stage  : PRE-DISCOVERY
Unit       : H-BBO-CD-BTCUSDT-H6
Baseline   : d1ebdc9482c696021076e60de2b8e6e0dedbbd60
~~~

| # | Question | Answer | Evidence (FACT) |
|---|---|---|---|
| 1 | Is Admission still valid? | **YES** | `docs/research/H-BBO-CD-BTCUSDT-H6/admission.json`: `human_decision=APPROVED`, `schema_version=ru-admission-v1`, `identity_state=BOUNDARY_ONLY`, `lock_state=NOT_LOCKED`; `admission_sha256` recomputes (self-excluded canonical hash) |
| 2 | Is PDA-001 still valid? | **YES** | `amendments/001-discovery-window.json`: `human_decision=APPROVED`, `field=discovery_window_days`, `old_value=60`, `new_value=30`; `amendment_sha256` recomputes; `spec_transition.active_spec_path=preregistration.v2.md` and its sha256 matches the file |
| 3 | Classification still `PENDING_IDENTITY`? | **YES** | `admission.json`: `classification_state=PENDING_IDENTITY`; the `classification` key is absent (RUAC v1 §3.0 requires derivation from the Tier 2 triple at LOCK) |
| 4 | Does LOCK exist? | **NO** | unit directory contains only `preregistration.md`, `preregistration.v2.md`, `admission.json`, `amendments/`; no `lock.json` |
| 5 | Has Discovery formally started? | **NO** | no Discovery-Start authorization artifact exists anywhere (governance or audit); `clean_day.count_discovery_clean_days(..., window_start_day=None)` counts nothing by construction (`NO_DISCOVERY_START_BOUNDARY`) |
| 6 | Any current code gap? | **NONE** | `pytest tests/governance -q` → 125 passed; the Phase B pre-Start helpers exist (`clean_day.py`, `discovery_observation.py`, `exploration_accounting.py`) |
| 7 | Should production code be modified now? | **NO** | Phase B pre-Start exit is a Human Gate, not an implementation task (roadmap Phase B; RUAC §4.1 non-goals) |

Why formal alpha classification cannot be entered before Discovery: RUAC v1
§2.3/§3.0 derive R1–R5 from the Tier 2 triple
(`hypothesis_family_id`, `factor_family_ids`, `strategy_logic_fingerprint`),
which does not exist until LOCK; LOCK in turn follows Discovery and Hypothesis
Formation (roadmap Phase B; unit contract §8/§9). Asserting a classification
now would fabricate an identity — forbidden by the Artifact Schema §6 (I6/I8)
and the Forbidden Shortcuts Register.

Why LOCK absence is the *correct* state: `lock.json` freezes the Tier 2 identity
formed after Discovery (RUAC §2.3, §8). A LOCK now would have no hypothesis
identity to freeze and would violate the same rule.

---

## 2. GOVERNING DOCUMENTS

Read in this session: `docs/architecture/constitution.md`; the six
`docs/governance/2026-09-*` process documents (constitution, roadmap, anti-drift,
research audit, qualification planes, artifact schema, RUAC v1) plus
`FORBIDDEN-SHORTCUTS.md`, `KNOWN-AMBIGUITIES.md`, `CHANGE-LEDGER.md`; the unit
contract `docs/research/2026-09-05-btc-only-current-data-contract-draft.md`
(§4, §7, §7A, §9, §10, §14, §16, §17, §18, §19); the unit artifacts; and audits
`docs/audits/2026-09-14-*`, `docs/audits/2026-09-15-*`,
`docs/audits/2026-09-06-*`, `docs/audits/2026-09-05-btc-only-current-data-feasibility/`.

The relevant storage/semantics authority for this package:

~~~text
contract §16  Evidence Retention State Machine (Mode B) + Evidence Boundary
contract §17  Human Gates GATE 1..8 + GATE-DISCOVERY-RAW-DELETE
contract §18  storage contract (22 GB budget, SAFE/WARNING/THROTTLE/PAUSED)
RUAC   §4.1   Discovery clean-UTC-day accounting (rule 4: authorized boundary)
RUAC   §6.1   PDA is the only pre-Discovery change; active-spec resolution
roadmap Phase B  Admission -> [PDA] -> Discovery Start Human Gate -> Discovery
~~~

No governance document defines the evidence-root **path lifecycle** (i.e. what a
root becomes when an attempt ends and a new one starts), and none defines a
naming rule for a second root. That absence is recorded in section 4 and
section 12 rather than filled in by this audit.

---

## 3. OLD ROOT STATUS

Root: `D:\sigforge_research\h-bbo-cd-btcusdt-h6` (read-only inspection; nothing
was opened for writing, moved, re-sealed or deleted).

~~~text
binance-futures\book_ticker\BTCUSDT\BTCUSDT-2026-09-05.csv.gz   2,173,745 B
binance-futures\book_ticker\BTCUSDT\BTCUSDT-2026-09-06.csv.gz   2,490,897 B
binance-futures\book_ticker\BTCUSDT\BTCUSDT-2026-09-07.csv.gz   5,602,289 B
heartbeat.json                                                       544 B
logs\bbo-cd-20260906T004335Z.{out,err}.log + .pid       (run 1, pid 5212)
logs\bbo-cd-20260907T133325Z.{out,err}.log + .pid       (run 2, pid 5452)
logs\bbo-cd-20260907T212452Z.{out,err}.log + .pid       (run 3, pid 16900)
logs\monitor-alerts.log                                        (watchdog, active)
manifests\2026-09-05.json                                            907 B
raw\2026-09-05\BTCUSDT.jsonl.gz                                 6,863,078 B
raw\2026-09-06\BTCUSDT.jsonl.gz                                 6,125,521 B
raw\2026-09-07\BTCUSDT.jsonl.gz                                17,952,805 B
total root bytes = 0.0384 GB   (collected by research_budget_bytes_gb)
~~~

Historical dates and their governance semantics:

| Item | Observed state | Governance semantics |
|---|---|---|
| `raw/2026-09-05` + matching CSV | present | partial start day (collector first data `2026-09-05T16:43:36Z`); sealed manifest exists. Historical record only |
| `raw/2026-09-06` + matching CSV | present | **partial day, unsealed** — `resume_in_place=false`, note `partial day (WORM: cannot resume in place; new root or human-approved cleanup required)` |
| `raw/2026-09-07` + matching CSV | present | **partial day, unsealed** — same note (run stopped, `heartbeat.ts=2026-09-07T07:40:15Z`) |
| `manifests/2026-09-05.json` | sealed, `manifest_id=591658cb0df5af054616324d`, `run_id=run-26985`, `secret_material_present=false` | one sealed day; day files referenced by sha256 |
| `heartbeat.json` | `running=true`, `active_day=2026-09-07`, `ts=2026-09-07T07:40:15Z` | **stale snapshot**, not a live process; `liveness_state` = `STALE` |

Run termination evidence (from the run error logs):

~~~text
run 1 (pid 5212): RuntimeError: collector reconnect failed after 5 attempts
run 2 (pid 5452): err log empty -> termination reason UNKNOWN (not claimed)
run 3 (pid 16900): RuntimeError: today's WORM files already exist for
                   ['BTCUSDT'] (refusing start before any connection)
~~~

Other confirmations:

~~~text
LOCK present in root          : NO
Discovery Start artifact      : NONE
formal Discovery evidence     : NONE (no coverage audit, no discovery ledger,
                                no clean-day record, no observation records)
ALPHA_EVIDENCE marking        : NONE (no alpha/candidate/certification/
                                hypothesis/net_edge/ci_low token in any
                                non-compressed file in the root)
current-date writing          : NONE (today 2026-09-15 has no directory)
collector process             : NONE running (no bookTicker collector process)
~~~

Classification of the historical content (unchanged from H-R4): the three days
remain **CONTEXT / EXPLORATORY provenance only** — not `ALPHA_EVIDENCE`, not
formal Discovery evidence, not re-sealed, not deleted
(`docs/audits/2026-09-14-h-bbo-cd-contract-rebinding/report.md` §6).

---

## 4. WORM CONFLICT

FACT — the conflict is reproduced deterministically, not inferred:

~~~text
$ bookticker preflight-unit --root D:/sigforge_research/h-bbo-cd-btcusdt-h6 \
                            --symbols BTCUSDT --budget-gb 22 --skip-ws
verdict = FAIL   (exit 1)
  ROOT_WORM_SAFETY : FAIL
      "sealed manifest present:
       D:\sigforge_research\h-bbo-cd-btcusdt-h6\manifests\2026-09-05.json"
  SYMBOLS / SYSTEM_DISK_WATERMARK / RESEARCH_BUDGET / WEBSOCKETS_VERSION /
  KEYLESS_COLLECTOR : PASS
~~~

Mechanism (two independent code paths, both fail-closed):

~~~text
1. preflight ROOT_WORM_SAFETY   any manifest under {root}/manifests/*.json
   preflight.py:43-51,139-140   -> blocks the whole root as a fresh run root
2. collector day writer         existing raw/CSV for a UTC day, or a sealed
   worm.py:DayWriter,           manifest for that day
   collector.py:100-117         -> refuses start / refuses to resume in place
~~~

Nuance the Human Gate must know (INFERENCE, from the two code paths above):

> The ops watchdog's `restart_safety` verdict is `RESTART_SAFE` because **today's**
> UTC day (2026-09-15) has no files. The preflight's `ROOT_WORM_SAFETY` verdict is
> `FAIL` because the **root as a whole** carries a sealed manifest. Both are
> correct; they answer different questions. `RESTART_SAFE` therefore does **not**
> mean this root is admissible as the formal Discovery evidence root.

Consequence: `TECHNICAL_PREFLIGHT = PASS` (recorded 2026-09-06) is **not** the
current verdict for this root. The root is:

~~~text
WORM = BLOCKED FOR RESUME / BLOCKED AS A FRESH FORMAL RUN ROOT
~~~

---

## 5. OPTION A — NEW EVIDENCE ROOT

PROPOSAL (not approved; the directory was **not** created and the collector
config was **not** modified):

~~~text
proposed evidence root : D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915
status                 : PROPOSED — requires Human authorization
~~~

Derivation of the name (no invented convention):

* FACT — the only root naming rule in the repository is the one already used for
  this unit: `D:/sigforge_research/<research_unit_id lowercased>`
  (`config/research/bbo_cd_collector.json` line 8; audit evidence files).
* FACT — sibling repeat-run roots under the same parent use
  `<slug>[_<label>]_<YYYYMMDD>[_<HHMMSS>]`:
  `exp0_preflight_20260907`, `exp0_probe_20260908_001330`,
  `exp0_probe20_20260908_001823`, `exp0_probe21a_20260908_002127`,
  `exp0_probe21a2_20260908_002238`.
* INFERENCE — no governance document defines a rule for a second root of one
  Research Unit, so the proposal combines the two observed conventions (unit
  slug + attempt label + UTC date). If the Human prefers another path or the
  label/date form, that supersedes this proposal; nothing outside this document
  depends on the literal string.
* NOTE — the date component must be the **authorized** Discovery start date. If
  authorization lands on a different UTC day, the suffix should be updated at
  creation time.

Read-only feasibility proof for Option A (this session, live; the directory does
not exist and was not created — verified with `Test-Path` = `False` before and
after):

~~~text
$ bookticker preflight-unit --root D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915 \
                            --symbols BTCUSDT --budget-gb 22 --ws-seconds 12
verdict = PASS   (exit 0)
  ROOT_WORM_SAFETY      PASS  "no conflicts"
  SYMBOLS               PASS  symbols=['BTCUSDT']
  SYSTEM_DISK_WATERMARK PASS  state=WARNING fraction=0.724097
  RESEARCH_BUDGET       PASS  state=SAFE fraction=0.0 budget_gb=22.0
  WEBSOCKETS_VERSION    PASS  websockets 16.0
  KEYLESS_COLLECTOR     PASS  collector has no credential parameter
  WS_COVERAGE           PASS  connected=True, messages=6806, missing=[],
                              extra_symbols=[]
~~~

| Aspect | Option A |
|---|---|
| Path | `D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-<authorized UTC date>` (PROPOSED) |
| Provenance | old root stays as CONTEXT/EXPLORATORY history; new root is a clean `DISCOVERY_RAW_ACTIVE` start |
| Old data preserved | untouched: no delete, no re-seal, no resume, no in-place modification |
| How new data becomes formal Discovery evidence | normal governed path: raw → daily seal → manifest → coverage audit → clean-day count (clean-day-v1) → Discovery evidence |
| WORM boundary | new root begins empty, so WORM can be initialized after Human authorization |
| Config change needed | YES — `config/research/bbo_cd_collector.json` `root` (and its `status` note). NOT done this round |
| Scheduler change needed | YES — the watchdog task passes `-Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6"`; targetting the new root is a separate, later change. NOT done this round |
| Collector restart needed | YES — but only at Gate 2, after the root exists and the clock precondition is resolved |
| Human Gate needed | YES — Gate 1 (root initialization), then Gate 2 (Discovery Start) |
| Risk | low: no historical artifact is reinterpreted; the only cost is a new namespace and the two config/scheduler edits above |
| Recommendation | **RECOMMENDED** |

---

## 6. OPTION B — CLEANUP / REUSE OLD ROOT

Described only. **Not executed, and not proposed for execution.**

What it would require (stopped at description by design):

* delete or move `raw/2026-09-06` and `raw/2026-09-07` (+ matching
  `binance-futures/book_ticker/BTCUSDT/*.csv.gz`), because those days are
  unsealed partial days that the day writer refuses to resume;
* handle `manifests/2026-09-05.json` (sealed, sha256-recorded day files) — it
  cannot simply be removed without destroying the only sealed-day provenance;
* consequently also handle `raw/2026-09-05` + its CSV, which the manifest
  pins by sha256.

Governance constraints that make this expensive:

~~~text
contract §16  retention state machine: deletion happens only at
              GATE-DISCOVERY-RAW-DELETE, which requires Discovery sealed +
              LOCK complete (human_approval present). Neither exists here.
contract §16  "无 PASS 禁止删除"; deletion record must state
              who/when/why/what/checksum/manifest identity
RUAC  §6      admission-immutable artifact chain: the historical 3-day dataset
              is already recorded as CONTEXT/EXPLORATORY provenance
              (contract rebinding H-R4)
~~~

| Aspect | Option B |
|---|---|
| Deletions required | unsealed partial days (09-06, 09-07) *and* the sealed 09-05 manifest + its pinned day files |
| Retention/WORM constraints | deletion gate (`GATE-DISCOVERY-RAW-DELETE`) is not available pre-LOCK; WORM forbids overwrite; the sealed manifest cannot be re-created for the same day |
| Human approval | explicit, plus a change to retention semantics if deletion is to precede LOCK |
| Provenance risk | **high** — historical provenance that is currently cited by the contract rebinding record would be destroyed or restated |
| History pollution risk | **high** — a reused root mixes an abandoned attempt with a new formal Discovery window in one namespace |
| Retention-semantics change | required, therefore a governance change with its own Human Gate, not a housekeeping action |
| Recommendation | **NOT RECOMMENDED** |

---

## 7. STORAGE PREFLIGHT

Measured (this session, read-only):

~~~text
D: total 100.0 GB | used 72.41 GB | free 27.59 GB
system disk watermark : WARNING  fraction 0.724097  write_allowed=true
old root budget       : 0.0384 GB of 22.0 GB (SAFE, fraction 0.001746)
watchdog budget args  : -BudgetGb 22 -WarnGb 15 -CritGb 8 (GB, free-space)
watermark states      : SAFE <0.70 <= WARNING <0.85 <= THROTTLE <0.95 <= PAUSED
                        (both scopes write only in SAFE/WARNING; never deletes)
~~~

BTC storage measurements anchored on the unit feasibility report
(`docs/audits/2026-09-05-btc-only-current-data-feasibility/report.md` §4):

~~~text
BTC raw ≈ 0.209 GB/day mean ; range 0.145-0.328 GB/day
D=30 : raw 6.3 GB  |  raw + canonical(10%) + audit(1.5 GB) = 8.4 GB
D=60 : raw 12.5 GB |  total 15.3 GB
~~~

Projection if a fresh 30-day Discovery window runs on D: (new root starts at
0 GB, old root stays as-is):

| Scenario | Added | Projected D: watermark | write_allowed |
|---|---|---|---|
| D30 raw only | +6.3 GB | 0.7871 WARNING | yes |
| D30 mean incl. canonical + audit | +8.4 GB | 0.8081 WARNING | yes |
| D30 worst-case raw (0.328 GB/day) + canonical + audit | +12.3 GB | 0.8471 WARNING | yes |

~~~text
NEW ROOT STORAGE = PASS
~~~

Caveat for the Human Gate (FACT + INFERENCE): the worst case lands at 0.847,
i.e. immediately below the 0.85 THROTTLE line where evidence writes stop
fail-closed (no auto-delete). A 30-day window is feasible, but the margin is
thin in a high-volatility regime. No data was deleted or moved to widen it, and
none may be without a Human Gate.

---

## 8. CLOCK PREFLIGHT

Two different measurements disagree, and the difference is diagnostic:

~~~text
(a) GOVERNED CHECK — the one the collector runs at start
    utc_drift.run_clock_check()  (local sampled before fetch, threshold 1.0 s,
    reference = Binance fapi/v1/time; fail-closed in collector.py:118-125)
    -> status = FAIL, observed_drift_s = -1.766

(b) DIAGNOSTIC RE-MEASUREMENT (3 samples, this session)
    rtt_s=3.685  local_before -> server -> local_after : server INSIDE window
    rtt_s=3.348  local_before -> server -> local_after : server INSIDE window
    (3rd sample: SSL handshake timeout)
    bound on true offset: (-3.465 s .. +0.220 s) and (-3.209 s .. +0.139 s)

(c) INDEPENDENT NTP MEASUREMENT
    w32tm /stripchart /computer:time.cloudflare.com /dataonly /samples:4
    -> +00.4284509 s   (then 3 samples: 0x800705B4 timeout)
    w32tm /query /status -> source time.cloudflare.com,0x9 ;
                            last successful sync 2026-09-15 10:22:48 local
                            (02:22:48Z) ; poll interval 1024 s ;
                            leap indicator 3 (not synchronised)
    w32tm /query /source -> access denied (0x80070005, needs elevation)
    service state       -> w32time Running / Automatic
~~~

INFERENCE: the true clock offset is on the order of +0.4 s (inside the 1.0 s
contract threshold), and the governed check's `-1.766 s` is dominated by
measurement geometry — it samples local time *before* a request whose
round-trip is ≈3.4 s, so a perfect clock would still report ≈ −RTT/2.
Corroboration: the WS endpoint is healthy on the same machine (6806 messages in
12 s), so this is a latency/measurement property of the HTTPS path (the
environment routes through a local proxy: `data_proxy.http_proxy =
http://127.0.0.1:7890`), not a broken clock.

~~~text
Clock (governed check, as the collector would run it now) : FAIL
Clock (true offset, independent NTP measurement)          : ≈ +0.43 s (OK)
NTP configuration                                          : NOT modified
~~~

BLOCKER for Gate 2 only: if Discovery were started over the current network
path, `run_collector` would raise `RuntimeError: collector UTC clock check
failed` before any connection (fail-closed, by design). Resolving it means
either improving the network path to Binance's HTTPS endpoint or taking a
separate governance decision about the check's latency sensitivity. **Neither
was done here**: changing the check, its threshold, or its method is a
governance change (Forbidden Shortcuts #6) and out of scope for this round.

---

## 9. COLLECTOR CAPABILITY PREFLIGHT

~~~text
python executable   : D:\SigForge\.venv\Scripts\python.exe -> Python 3.11.9
package capability  : websockets 16.0 (>= 12.0 required)
collector CLI       : available — subcommands run, seal, audit, preflight,
                      preflight-unit, status, monitor
config validity     : config/research/bbo_cd_collector.json parses;
                      status="CONFIGURED / NOT STARTED"; root = old root;
                      symbols=["BTCUSDT"]; allocatable_capacity_gb=22
endpoint capability : Binance USD-M Futures bookTicker WS reachable —
                      connected=True, 6806 messages in 12 s, no missing and no
                      extra symbols (in-memory probe; writes nothing)
keyless             : collector exposes no credential parameter
collector started   : NO
data written        : NONE (probe is in-memory; no root was created)
~~~

Capability verdict: **PASS** for endpoint, tooling and configuration. The probe
is the governed `run_unit_preflight` WS check with an in-memory counter; it is
not a Discovery start and produced no artifact.

---

## 10. WATCHDOG STATUS

~~~text
task name      : SigForge-HBboCD-Watchdog        state = Ready
trigger        : every 5 minutes (PT5M)
action         : pwsh -File scripts/forward_collector_monitor_alert.ps1
                 -Root "D:/sigforge_research/h-bbo-cd-btcusdt-h6"
                 -PythonExe "D:\SigForge\.venv\Scripts\python.exe"
                 -BudgetGb 22 -WarnGb 15 -CritGb 8
last run       : 2026-09-15 12:38:27 local, LastTaskResult = 1 (ALERT)
alert-only     : YES — the wrapper only appends to {Root}/logs/monitor-alerts.log
                 on non-zero exit; cli._run_monitor documents "Never restarts
                 anything: it only discovers and alerts"; script comment
                 "NEVER blind-restarts"
restarts collector : NO     launches collector : NO
scheduler modified : NO (read-only inspection only)
~~~

Current alert reason (live re-run of the monitor, read-only):

~~~text
verdict    : ALERT (exit 1)
liveness   : STALE        (heartbeat.running=true but ts=2026-09-07T07:40:15Z)
process    : process_alive=false
days       : 09-05 sealed=true
             09-06 partial, resume_in_place=false
             09-07 partial, resume_in_place=false
restart    : RESTART_SAFE ("process dead and no partial WORM day blocks a fresh
             start") — because 2026-09-15 itself has no files
disk       : OK ("disk headroom sufficient"; free 27.59 GB, root 0.04 GB)
problems   : restart=RESTART_SAFE, disk=OK
~~~

INFERENCE: the watchdog is alerting because a collector is not running for a
unit that is expected to be collecting — it is **not** alerting about disk and
**not** alerting about WORM. Its alert volume is expected while Discovery is
unauthorized. Whether the watchdog should be re-scoped to the new root, or
left alone until Gate 2, is a Gate-2-adjacent decision; no scheduler change was
made.

---

## 11. DISCOVERY START PREREQUISITES

| # | Prerequisite | Verdict | Evidence |
|---|---|---|---|
| 1 | Admission | **PASS** | admission.json APPROVED; hashes recompute; Tier 1 only |
| 2 | PDA | **PASS** | PDA-001 APPROVED; active spec = `preregistration.v2.md`; D=30, V=60 |
| 3 | Identity | **PASS (as required)** | `classification_state=PENDING_IDENTITY`, `classification` absent — correct pre-Discovery state |
| 4 | LOCK | **PASS (absent, correctly)** | no `lock.json`; LOCK requires post-Discovery hypothesis identity |
| 5 | Evidence root (WORM) | **FAIL for the configured root** | preflight `ROOT_WORM_SAFETY` FAIL (sealed manifest 2026-09-05); passes only for a fresh root |
| 6 | Storage budget | **PASS** | 0.0384/22 GB now; D30 mean +8.4 GB → D: 0.808 WARNING, write_allowed |
| 7 | Clock | **FAIL** (governed check) | `-1.766 s` vs 1.0 s threshold; true offset ≈ +0.43 s by NTP; latency-dominated |
| 8 | Collector capability | **PASS** | Python 3.11.9, websockets 16.0, CLI present, config valid, WS 6806 msgs/12 s |
| 9 | Watchdog | **PASS (alert-only)** | task Ready, 5-min; never restarts or launches; current alert = collector-not-running |
| 10 | Evidence-role boundary | **PASS** | historical 3 days remain CONTEXT/EXPLORATORY; no `ALPHA_EVIDENCE` token anywhere in the root |
| 11 | Discovery Start authorization | **ABSENT** | no authorization artifact; clean-day count is 0 by construction |

~~~text
DISCOVERY START PREREQUISITES = 9 PASS / 2 FAIL
  FAIL #5 evidence root (resolvable by Option A, a Human decision)
  FAIL #7 clock governed check (environment/network; needs a Human decision or
          a better network path; NOT resolvable by editing the gate)
~~~

---

## 12. RECOMMENDATION

~~~text
RECOMMENDATION = OPTION A (new evidence root)
~~~

Reasons: (1) no existing evidence is destroyed, moved or re-sealed; (2) the
sealed manifest and its pinned sha256 day files stay verifiable; (3) WORM is not
violated — nothing is overwritten or resumed; (4) the new Discovery provenance is
unambiguous and its clean-day count starts from zero; (5) no one has to explain
"why the old root may start again"; (6) the Research Audit chain (identity →
preregistration → dataset → evidence role → leakage → multiplicity → OOS → claim)
is far easier to pass when the formal Discovery window is a single clean
namespace; (7) historical exploratory data cannot be confused with formal
Discovery evidence.

No governance document opposes Option A. The contract's retention machine
(§16) constrains *deletion*, not the *creation* of a separate evidence
namespace, and it presupposes a path from `DISCOVERY_RAW_ACTIVE` onward.

Two items are explicitly **not** resolved by this recommendation and must be
decided by the Human (they are governance choices, not implementation details):

~~~text
D1  the evidence-root path lifecycle/naming for a second attempt of one unit
    (section 5 derives a PROPOSAL from observed conventions; no rule exists)
D2  the clock/network precondition for Gate 2 (section 8) — how the governed
    1.0 s UTC-drift check is to be satisfied operationally
~~~

---

## 13. HUMAN GATE

~~~text
DISCOVERY START HUMAN GATE

Research Unit:          H-BBO-CD-BTCUSDT-H6
Current Stage:          PHASE B / PRE-DISCOVERY
Evidence Root:          D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915
                        (PROPOSED - not created)
Historical Root:        D:\sigforge_research\h-bbo-cd-btcusdt-h6
Historical Root Action: PRESERVE / NO DELETE / NO RESUME / NO RE-SEAL
Formal Discovery:       NOT STARTED
Collector:              NOT RUNNING
LOCK:                   ABSENT
Authorization Required: YES
~~~

**Gate 1 — authorize the new evidence root (no collection).**

> Authorize creation/initialization of the proposed new Discovery evidence root
> for H-BBO-CD-BTCUSDT-H6 (path as above or a Human-selected alternative),
> preserve the historical root `D:\sigforge_research\h-bbo-cd-btcusdt-h6`
> unchanged (no delete, no resume, no re-seal, CONTEXT/EXPLORATORY only), and
> permit the resulting update of `config/research/bbo_cd_collector.json` and the
> SigForge-HBboCD-Watchdog task target. Do **not** authorize collector start.

**Gate 2 — authorize Discovery Start (a separate, later decision).**

> After the new root exists and the preflight passes on it, authorize
> Discovery Start for H-BBO-CD-BTCUSDT-H6: collector start against the new root,
> 30 clean UTC days per the active spec, with the Discovery boundary recorded.

The two gates must not be collapsed: root creation is reversible housekeeping,
whereas a started Discovery window begins the irreversible clean-day clock and
the eventual LOCK evidence chain.

---

## 14. EXPLICIT NON-ACTIONS

~~~text
no collector started            no Discovery started        no data captured
no new root created             no directory created for the proposal
no config file modified         no scheduler/task modified
no watchdog modified            no LOCK created
no classification asserted      no candidate / certification / handoff
no StrategyDecision / TradeIntent / real trading
no Safety Gate / HITL / OMS / Ledger / Truth change
no threshold change (22 bps / n>=50 / claim plane / 200 / 3 / 1d untouched)
no new alpha evidence           no evidence re-sealed, deleted or re-roled
no historical root modification no retention semantics change
no production code change       no commit, no push, no PR
no NTP modification
~~~

Only one artifact was added: this report
(`docs/audits/2026-09-15-h-bbo-cd-discovery-start-decision-package/report.md`).
No Change Ledger row is required (docs-only record; no governance semantics
changed).

---

## 15. NEXT STEP

~~~text
NEXT STEP CLASSIFICATION : [HUMAN GATE]

1. Human decides Gate 1 (new evidence root; plus the two decisions D1/D2 above).
2. If APPROVED: create the root, re-point the collector config and the watchdog
   task target, then re-run preflight-unit on the new root.
3. Then Human decides Gate 2 (Discovery Start / collector start).
4. Only after Gate 2: Discovery runs for 30 clean UTC days  [WAIT / EVIDENCE].

CODE DEVELOPMENT IS NOT THE NEXT STEP. NO DEVELOPMENT GAP EXISTS IN PHASE B
PRE-DISCOVERY.
~~~

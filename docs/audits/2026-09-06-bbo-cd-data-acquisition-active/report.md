# H-BBO-CD-BTCUSDT-H6 — Data Acquisition Start（PRE-START GATE PASS → ACTIVE）

* date_utc：2026-09-05（执行 2026-09-06 Asia/Shanghai）
* Human Gate：Data Acquisition Start（track-F blocker repair 后重跑）
* 结果：**PRE-START GATE = PASS → DATA ACQUISITION = ACTIVE**
* DISCOVERY = NOT STARTED（无既有 auto-rule；正式 Discovery Start 属
  下一 Human Gate）

---

## 1. Pre-Start Gate（逐项 PASS）

| Check | 结果 | Evidence |
|---|---|---|
| Contract binding / fingerprint | PASS | STATUS=BINDING/APPROVED；
  SHA-256=8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8 |
| Unit identity | PASS | H-BBO-CD-BTCUSDT-H6 / INITIALIZED / NOT STARTED |
| Prereg | PASS | PREPARED / NOT LOCKED |
| Isolated research root | PASS | D:/sigforge_research/h-bbo-cd-btcusdt-h6
  （≠ S:/sigforge/l1_spike；≠ 19-symbol root） |
| UTC clock | PASS | status=PASS；observed_drift_s=-0.152；
  threshold_s=1.0；checked_at_utc=2026-09-05T16:42:51Z |
| System disk watermark | PASS | state=WARNING fraction=0.7674
  （write_allowed=true；阈值 SAFE/WARNING 可写） |
| 22GB research budget | PASS | state=SAFE used=0.0GB / budget=22GB |
| BTCUSDT-only preflight-unit | PASS | verdict=PASS；symbols=[BTCUSDT]；
  WS connected；messages=1358/20s；missing=[]；extra_symbols=[] |
| Track F infrastructure | PASS | heartbeat/watchdog/reconnect/daily
  sealing/coverage/monitor/WORM/canonicalization/manifest 可用
  （tests + repair commit 34369f2） |

无任何 FAIL → 允许 Data Acquisition Start（Human Gate 已批准）。

---

## 2. Collector Start

```text
launcher  = scripts/start_bbo_cd_collector.ps1 -Start
python    = D:\SigForge\.venv\Scripts\python.exe（venv）
collector = H-BBO-CD-BTCUSDT-H6 collector（BTCUSDT only；
            --storage-guard --capacity-gb 22 --utc-clock-check）
PID       = 5212
log       = D:\sigforge_research\h-bbo-cd-btcusdt-h6\logs\
            bbo-cd-20260906T004335Z.{out,err}.log
err log   = empty（无崩溃）
```

## 3. Runtime Verification（start 后 ~60-90s）

```text
process alive          = True（PID 5212）
heartbeat              = running=True；messages_seen≈7,871→8,000+；
                         active_day=2026-09-05（UTC）；
                         reconnect_attempts=0；fresh（age_s<1）
raw JSONL.gz           = root/raw/2026-09-05/BTCUSDT.jsonl.gz
                         exists；size≈75KB+（持续增长）
canonical CSV.gz       = root/binance-futures/book_ticker/BTCUSDT/
                         BTCUSDT-2026-09-05.csv.gz exists；size≈30KB+
first data UTC         = 2026-09-05T16:43:36.262Z
                         （BTCUSDT bid=79884.70 ask=79884.80）
manifest               = 首个 UTC day 为 partial（WORM：不 seal 当日）；
                         sealed-day manifest 机制由既有 tests 覆盖，
                         将于 UTC rollover 首次产出
status                 = RUNNING（partial day 2026-09-05；1 symbol）
monitor                = HEALTHY；exit_code=0；disk headroom OK；
                         process_alive=True；heartbeat RUNNING
```

## 4. Safety / No-Start-of-Research

```text
NO hypothesis · NO LOCK · NO Validation · NO Discovery start
NO delete/remove/purge · Mode B unchanged ·
GATE-DISCOVERY-RAW-DELETE = REQUIRED（未触发）
```

## 5. Git / Evidence

```text
HEAD = 34369f251737dc06dadf9c27be22302220ca95da（未变）
COMMIT（本轮）= NONE（无代码变更；runtime evidence 在数据 root 与
  docs/audits 新目录）
Frozen Zone = CLEAN · USER WIP = untouched · P5/M2/M2′/Production = unchanged
```

> STOP — WAIT FOR HUMAN GATE（下一 Gate：FORMAL DISCOVERY START）。

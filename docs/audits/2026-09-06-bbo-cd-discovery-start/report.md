# H-BBO-CD-BTCUSDT-H6 — FORMAL DISCOVERY START

* date_utc：2026-09-05（执行 2026-09-06 Asia/Shanghai）
* Human Gate：正式启动 H-BBO-CD-BTCUSDT-H6 Discovery（APPROVED）
* discovery_start_utc：**2026-09-05T16:48:37Z**
* 状态：**DISCOVERY = ACTIVE**（60 clean UTC days；尚未 auto 进入
  Hypothesis Formation / LOCK）

---

## 1. Discovery Accounting（写入 ledger）

```text
target_clean_days = 60（Contract）
clean day        = 完整 UTC day（collector 全时运行、heartbeat 连续、
                  sealed manifest 在场、coverage audit PASS、
                  clock/watermark/WORM 无 SYSTEM_FAILURE；
                  任一缺失 → NON_CLEAN + 记录 reason）
non-clean day    = 不计入 clean counter；保留为 audit evidence
calendar day     = window 内完成的 UTC day（含 non-clean）
禁止             = result-driven early stop / rolling discovery /
                  重复 look / universe-feature-horizon-threshold-cost 重选
停止条件         = 60 clean days → DISCOVERY COMPLETE →
                  WAIT FOR HUMAN GATE（不自动 Hypothesis/LOCK）
```

## 2. Evidence Separation

```text
Data Acquisition evidence（raw）:
  D:/sigforge_research/h-bbo-cd-btcusdt-h6/
    raw/{UTC day}/BTCUSDT.jsonl.gz
    binance-futures/book_ticker/BTCUSDT/*.csv.gz
    heartbeat.json · logs/ · manifests/（UTC rollover 后 sealed）
Discovery evidence（ledger/audit）:
  docs/audits/2026-09-06-bbo-cd-discovery-start/
    discovery-ledger.json（daily 更新；clean/non-clean/calendar 计数）
    report.md · evidence.json
```

## 3. Start Snapshot

```text
collector PID = 5212（alive）
heartbeat     = running=True；messages_seen=45,659；
                active_day=2026-09-05（UTC）；reconnect=0
raw bytes     = 438,292（2026-09-05）
csv bytes     = 168,591（2026-09-05）
first data    = 2026-09-05T16:43:36.262Z（BTCUSDT）
UTC day 2026-09-05 = partial start day（16:43:36 起）
                → 完成时预计 NON_CLEAN（reason: partial start）
counters now  = CLEAN=0 · NON_CLEAN=0 · CALENDAR=0
                （首个完整候选 day = 2026-09-06 UTC）
```

## 4. 持续记录机制

每日 UTC rollover 后审计前一 UTC day（sealed manifest / heartbeat
连续性 / coverage / clock / watermark / WORM），更新
`discovery-ledger.json`；达到 60 clean days 后 ledger 置
`DISCOVERY_COMPLETE` 并 STOP — WAIT FOR HUMAN GATE。

## 5. Safety / Git

```text
LOCK = NONE · VALIDATION = NONE · CERTIFICATION = NOT REACHED ·
REAL_TRADING_ELIGIBLE = FALSE
NO delete/remove/purge · Mode B / GATE-DISCOVERY-RAW-DELETE unchanged
Contract / C9-R / n semantics / 22bps / P5 / M2 / M2′ / Frozen /
Production = unchanged
```

> STOP — WAIT FOR HUMAN GATE（60 clean days 达成或异常时）。

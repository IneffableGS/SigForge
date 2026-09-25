# H-BBO-CD-BTCUSDT-H6 — FORMAL DISCOVERY START

* date_utc：2026-09-16（执行 2026-09-16 Asia/Shanghai）
* Human Gate：**H-BBO-CD DISCOVERY START** — `AUTHORIZE H-BBO-CD DISCOVERY START = YES`
* authorization artifact：`docs/audits/2026-09-16-bbo-cd-discovery-start/authorization.json`
* baseline HEAD：`d1ebdc9482c696021076e60de2b8e6e0dedbbd60`
* discovery_start_utc：**2026-09-16T05:23:04Z**（本地 13:23:04 +08:00）
* 状态：**DISCOVERY = ACTIVE**（目标 30 clean UTC days；未 auto 进入
  Hypothesis Formation / LOCK）

---

## 0. 前置条件（进入 Discovery 前）

```text
UTC CLOCK ENVIRONMENT = STABLE_PASS
  Option A（NtpServer 0x9 -> 0x8）已由 Human 应用；窗口 1446.43 s ≥ 1024 s；7/7 PASS；
  LI=0 · Stratum=3 · max abs_drift=0.2988592 s · threshold=1.0 s；
  Event134=0 · WLAN 中断=0 · reboot=0 · W32Time restart=0
research unit   : admission APPROVED（Tier 1 only）· identity_state=BOUNDARY_ONLY ·
                  classification_state=PENDING_IDENTITY · lock_state=NOT_LOCKED ·
                  lock.json ABSENT · active spec = preregistration.v2.md · D=30（PDA-001）
evidence root   : D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915
                  （启动前仅含既有 watchdog 的 logs/monitor-alerts.log；无 raw/manifest/csv/snapshot）
preflight-unit  : verdict PASS（ROOT_WORM_SAFETY · SYMBOLS · SYSTEM_DISK_WATERMARK ·
                  RESEARCH_BUDGET · WEBSOCKETS_VERSION · KEYLESS_COLLECTOR · WS_COVERAGE）
                  ws.connected=true · messages=3736 · symbols_with_events=[BTCUSDT] · missing=[]
storage         : system_disk state=WARNING fraction=0.724456 write_allowed=true auto_delete=false
```

## 1. Discovery Accounting（写入 ledger）

```text
target_clean_days = 30（active spec；PDA-001 将 60 改为 30，Human-approved）
clean day        = 完整 UTC day（collector 全时运行、heartbeat 连续、sealed manifest 在场、
                  coverage audit PASS、clock PASS、watermark 非 THROTTLE/PAUSED、WORM integrity；
                  任一缺失 → NON_CLEAN + 记录 reason）
non-clean day    = 不计入 clean counter；保留为 audit evidence
calendar day     = window 内完成的 UTC day（含 non-clean）
禁止             = result-driven early stop / rolling discovery / 重复 look /
                  universe-feature-horizon-threshold-cost 重选
停止条件         = clean_days == 30 → DISCOVERY_COMPLETE → WAIT FOR HUMAN GATE
                  （不自动 Hypothesis Formation、不自动 LOCK）
```

**本次启动日至多为 partial**：`2026-09-16` 于 05:23:04Z 起采集，属不完整 UTC day，
按既有规则预期为 **NON_CLEAN**（reason: partial start）。**本记录不声称任何 clean day。**

## 2. Evidence Separation

```text
Discovery raw（WORM）:
  D:/sigforge_research/h-bbo-cd-btcusdt-h6-discovery-20260915/
    raw/2026-09-16/BTCUSDT.jsonl.gz                     （权威原始流，gzip JSONL）
    binance-futures/book_ticker/BTCUSDT/BTCUSDT-2026-09-16.csv.gz （Tardis 兼容规范化 CSV）
    heartbeat.json · logs/bbo-cd-20260916T132304Z.{pid,out.log,err.log}
Discovery governance（ledger / audit）:
  docs/audits/2026-09-16-bbo-cd-discovery-start/
    authorization.json · evidence.json · discovery-ledger.json · report.md（本文件）
历史 root（不变）:
  D:/sigforge_research/h-bbo-cd-btcusdt-h6  → PRESERVED，CONTEXT / EXPLORATORY，永不 resume/re-seal/覆盖
```

Discovery observation 仅为 market-data / data-quality observation：**不是** ALPHA_EVIDENCE、
不是 Validation evidence、不是 Certification evidence、不是 Strategy Authority 输入。

## 3. Start Snapshot

```text
collector PID = 25796（alive）
heartbeat     = running=true · protocol=bookticker-collector-heartbeat-v1 · version=0.1.0
                messages_seen=15,745 · malformed=0 · duplicates=0 · reconnect_attempts=0
                active_day=2026-09-16（UTC）· symbols=[BTCUSDT]
                raw_bytes=143,533 · csv_bytes=47,967 · u_skip_count=12,092（信息性）
first data    = 2026-09-16T05:23:04.975Z 起（raw E=1789536185399 ms → 05:23:05.399Z）
source        = wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker
schema        = CSV header: symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount
                （timestamp/local_timestamp 为 µs since epoch UTC；E ms × 1000 == timestamp）
u_skips 说明  = 代码确认为信息性：bookTicker 的 u 是订单簿 update id，前向跳变属正常，
                不代表数据丢失；仅 u <= prev 才计 duplicates（本快照 duplicates=0）
```

## 4. 持续记录机制

每日 UTC rollover 后审计前一 UTC day（sealed manifest / heartbeat 连续性 / coverage /
clock / watermark / WORM），更新 `discovery-ledger.json`；达到 30 clean days 后 ledger
置 `DISCOVERY_COMPLETE` 并 STOP — WAIT FOR HUMAN GATE。

## 5. Safety / Git

```text
LOCK = NONE · CLASSIFICATION = PENDING_IDENTITY · VALIDATION = NONE ·
CERTIFICATION = NOT REACHED · REAL_TRADING_ELIGIBLE = FALSE
TradeIntent = NONE · Orders = 0 · OMS touched = NO · Layer5 touched = NO · Mainnet = NOT STARTED
NO delete/remove/purge · Mode B / GATE-DISCOVERY-RAW-DELETE unchanged
Frozen Zone diff = 0 · thresholds（22 bps / n>=50 / 200-3 / 1d / 1.0 s）unchanged
no commit · no push · no PR
```

> STOP — WAIT FOR HUMAN GATE（达到 30 clean days、或出现 §19 failure 状态时）。

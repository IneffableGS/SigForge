# H-BBO-CD-BTCUSDT-H6 — Data Acquisition Start（PRE-START GATE）

* date_utc：2026-09-05（执行 2026-09-06 Asia/Shanghai）
* Human Gate：Data Acquisition Start 已授权
* 结果：**BLOCKED（pre-start gate 未通过）** — collector NOT STARTED
* 依据：§12/§13 fail-closed —— pre-start 暴露本 Gate 批准范围之外的
  Track F 代码/配置问题 → STOP，不自动修复，不扩大 scope。

---

## 1. State Confirmation（读取核对）

```text
CONTRACT = BINDING / APPROVED
CONTRACT SHA-256 = 8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8
UNIT = H-BBO-CD-BTCUSDT-H6 / INITIALIZED / NOT STARTED
PREREG = PREPARED / NOT LOCKED
TRACK F = READY（commit 8a02d34 收口三项 gap）

LOCK = NONE · VALIDATION = NONE · SIGNAL = NONE
```

Git（本轮只读）：

```text
HEAD = 8a02d3450b9c64b3ee2b4f8fe1b6df5a26b7cfd7
branch master = origin/master +2（ahead 2；未 push）
USER WIP = untouched（既有 7 modified tracked + untracked 未触碰）
Frozen Zone = CLEAN（上一轮 post-commit check PASS）
```

---

## 2. Pre-start Gate 结果

| Check | 结果 | Evidence |
|---|---|---|
| Contract（BTCUSDT only / source / root / current-data-only） | PASS | config/research/bbo_cd_collector.json +
  initialization artifact 绑定 |
| Root 隔离 | PASS（配置层面） | root = D:/sigforge_research/h-bbo-cd-btcusdt-h6
  ≠ S:/sigforge/l1_spike；root 目录尚未创建（无数据） |
| UTC clock drift | **PASS** | run_clock_check → status=PASS，
  observed_drift_s=-0.103，threshold_s=1.0，
  checked_at_utc=2026-09-05T16:35:38Z（binance fapi serverTime） |
| Disk watermark（runtime gate） | **BLOCKER B1** | 当前实现
  check_capacity(used_gb('D:/'), 22.0) → used=76.73GB，
  fraction=3.49 → **PAUSED**，collector 将 fail-closed 拒绝启动 |
| Legacy preflight 适用性 | **BLOCKER B2** | stock preflight 固定探测
  19 symbols（含 ETH/SOL）且要求 ≥30 GB free；D: free=23.27GB；
  与 BTCUSDT-only / 22GB budget 语义冲突 |
| Infrastructure（heartbeat/watchdog/reconnect/sealing/monitor/WORM/
  canonicalization/manifest） | PASS（代码+tests） | commit 8a02d34；
  14 个 test_bookticker_* 全绿 |

```text
PRE-FLIGHT = FAIL（2 BLOCKER）
COLLECTOR = NOT STARTED
```

---

## 3. Blockers（report-only；不实现）

### B1 — disk watermark capacity 语义

```text
问题：committed disk_watermark.check_capacity(used_gb, capacity_gb)
把整盘已用（76.73GB）当作 used、把 22GB（研究 allocatable budget）
当作 capacity → fraction=3.49 → PAUSED → 无法启动。

最小修复 proposal（需新批准 + tests）：
  - 语义 A（推荐）：fraction = used/(used+free)（整盘使用率），
    capacity 参数不再传入 runtime gate；D: 现为 76.7% → WARNING
    （仍可写），SAFE/WARNING/THROTTLE/PAUSED 阈值不变；
  - 语义 B：used = research root 下已用字节 vs 22GB allocatable
    （需 root 存在 + dir-size accounting）；
  - 22GB allocatable 作为 storage budget metadata 保留于 config。
```

### B2 — BTCUSDT-only preflight

```text
问题：stock preflight（preflight.py）固定：
  - WS 探测 19-symbol runbook（违反本 Gate 不得连接其他 symbol）；
  - DISK_SPACE 要求 ≥30GB free（D: free=23.27GB → FAIL；
    research budget 为 ~22GB）。

最小修复 proposal（需新批准 + tests）：
  - preflight 增加可选 --symbols（默认 legacy 19）与容量/root 参数，
    或新增 research-unit preflight 入口（BTCUSDT-only；root 存在性
    + watermark + clock + WORM + keyless）；
  - legacy 调用与行为不变。
```

---

## 4. No-Start 确认

```text
NO collector process started
NO Binance WS connection attempted（只调用 keyless REST /fapi/v1/time
  用于 clock check）
NO data created · NO raw JSONL · NO Discovery day accumulated
NO delete / purge
DISCOVERY = NOT FORMALLY STARTED（无既有 auto-rule；
  正式 Discovery Start 属下一 Human Gate）
```

---

## 5. Git / Safety

```text
MODIFIED（本轮）= none（只读 + evidence 文档）
UNTRACKED（新增）= docs/audits/2026-09-06-bbo-cd-data-acquisition-start/
COMMIT = NONE（§13：不创建 cosmetic commit）
PUSH = NO · PR = NO · MERGE = NO
```

> STOP — WAIT FOR HUMAN GATE（批准 B1+B2 最小修复后重跑 pre-start
> gate → Data Acquisition Start）。

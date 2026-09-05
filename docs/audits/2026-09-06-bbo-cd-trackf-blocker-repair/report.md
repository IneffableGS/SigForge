# H-BBO-CD-BTCUSDT-H6 — Minimal Track F Blocker Repair（B1 + B2）

* date_utc：2026-09-05（执行 2026-09-06 Asia/Shanghai）
* Human Gate：批准 B1（disk watermark capacity/budget 语义）+ B2
  （BTCUSDT-only research preflight）
* 状态：**REPAIR COMPLETE**；collector NOT STARTED；无 WS 连接；无 Data。

---

## 1. B1 — Disk Watermark 语义分离（system disk vs research budget）

```text
system disk watermark : fraction = used/(used+free)（所在盘）
research budget       : fraction = root 已用 bytes / budget_gb（22GB）
capacity_gb 参数       = research storage budget，绝不冒充 disk capacity
fail-closed           : THROTTLE(≥85%)/PAUSED(≥95%) → StorageWatermarkError
无任何 delete/remove/purge（模块级测试断言）
collector 集成         : 新增 --storage-guard（默认 off = legacy 不变）；
                        启用时启动 gate + 周期检查 system disk + budget
验证（本机 D:）        : system_disk = WARNING(0.7674) → 可写；
                         research_budget = SAFE(0.0GB of 22GB)
```

## 2. B2 — BTCUSDT-only Research Preflight

```text
新增 CLI 子命令        : preflight-unit（--root --symbols --budget-gb
                        --ws-seconds --skip-ws）
新增 run_unit_preflight：ROOT_WORM_SAFETY · SYMBOLS（单一 BTCUSDT）·
                        SYSTEM_DISK_WATERMARK · RESEARCH_BUDGET ·
                        WEBSOCKETS_VERSION · KEYLESS_COLLECTOR ·
                        WS_COVERAGE（seen ⊆ requested；extra symbols → FAIL）
legacy preflight       : run_preflight / `preflight` 子命令未改
                        （仍为 19-symbol runbook + ≥30GB free 语义）
```

## 3. 未变项

```text
Contract / C9-R / prereg / n semantics / 22bps = 全部未改
P5 / M2 / M2′ / Frozen Zone / Production = 未触碰
collector NOT STARTED · NO Binance WebSocket connection（本轮）
NO Data · NO Discovery
```

## 4. Tests / Checks

```text
new/affected pytest = 61 passed（disk_watermark · utc_drift ·
                       preflight_unit · config · collector · preflight · cli）
full bookticker + governance + authority = 181 passed
（所有 test_bookticker_* 文件 + tests/governance +
 tests/test_alpha_authority_readiness.py）
legacy preflight 路径仅代码级确认未改 + 既有 tests 覆盖（未做真实
19-symbol WS 探测——本轮禁止连接 WS）
```

## 5. Git / Safety

```text
HEAD（pre-commit）= 8a02d3450b9c64b3ee2b4f8fe1b6df5a26b7cfd7
COMMIT = single independent commit（commit 后记录 SHA）
PUSH = NO · PR = NO · MERGE = NO
USER WIP = untouched
```

> STOP — WAIT FOR HUMAN GATE（重跑 pre-start gate → Data Acquisition
> Start）。

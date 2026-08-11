# Native Soak — Metrics

**Soak Cycle #2 Day0:** 2026-08-08 17:02 UTC（WP-08F F-5 demo soak）
**Day14 target:** 2026-08-22 17:02 UTC
**数据根：** `data/soak_testnet_v2/`（Cycle #1 2026-07-22 记录保留）

指标只服务 Operational Stability；**不**作为 Day14 前优化策略/Alpha 的依据。

---

## 1. 指标定义

| Metric | 定义 | 计算 / 来源 |
|--------|------|-------------|
| **Recovery PASS Rate** | `PASS` 次数 / Recovery 尝试次数 | `ops/recovery-report-*.json` 中 `verdict`；日检与 Drill 均计入 |
| **Trade Success Rate** | 成功成交订单 / 带 `--confirm` 的交易尝试 | `oms_orders.status=filled` vs 尝试日志 / Incident |
| **Fill Success Rate** | 有 `execution_fills` 且 dual-ID 完整的成功单 / 成功下单意图 | fill 行与 `oms_orders` 对齐 |
| **live_alpha Count** | `evaluation_entries.kind='live_alpha'` 累计 | `sigforge_evaluation.db` |
| **Restart Count** | 进程重建次数（含计划 Drill + 非计划重启） | 日检 + Drill 表 |
| **Incident Count** | Incident Log 条目数 | [native-soak-incident-log.md](./native-soak-incident-log.md) |
| **Mismatch Count** | Recovery 报告中 `matched=false` 的次数 | recovery-report + Incident |

### 辅助计数（每日记录）

| 辅助 | 来源 |
|------|------|
| `oms_orders` | `sigforge.db` |
| `execution_fills` | `sigforge.db` |
| open positions | `positions` where status=open |

---

## 2. Day0 Baseline（2026-07-22）

| Metric | Value |
|--------|-------|
| Recovery PASS（Day0 最终） | 1（report `20260722T090310Z`） |
| Trade Success | 3/3（Mini Soak） |
| Fill Success | 3/3 |
| live_alpha Count | **3** |
| Restart Count | 1+（Mini Soak 内多次新进程 recovery） |
| Incident Count | 见 Incident Log Day0 条目 |
| Mismatch Count（已解决） | BTC wallet 假 mismatch（已 hardening）；ETH 1.027 orphan（已平仓） |
| oms_orders | 3 |
| fills | 3 |

---

## 3. 累计跟踪表（运营填写）

| 日期 | Day# | Recovery attempts | Recovery PASS | PASS Rate | Trade ok/try | Fill ok | live_alpha | Restarts | Incidents | Mismatches |
|------|------|-------------------|---------------|-----------|--------------|---------|------------|----------|-----------|------------|
| 2026-07-22 | 0 | — | PASS | — | 3/3 | 3 | 3 | ≥1 | see log | 0 open |
| 2026-07-23 | 1 | 1 | PASS | 100% | 0/0 | 3 | 3 | 0 (planned) | 0 new | 0 |
| 2026-07-24 | 2 | | | | | | | | | |
| 2026-07-25 | 3 | | | | | | | | | |
| 2026-07-26 | 4 | | | | | | | | | |
| 2026-07-27 | 5 | | | | | | | | | |
| 2026-07-28 | 6 | | | | | | | | | |
| 2026-07-29 | 7 | | | | | | | | | |
| 2026-07-30 | 8 | | | | | | | | | |
| 2026-07-31 | 9 | | | | | | | | | |
| 2026-08-01 | 10 | | | | | | | | | |
| 2026-08-02 | 11 | | | | | | | | | |
| 2026-08-03 | 12 | | | | | | | | | |
| 2026-08-04 | 13 | | | | | | | | | |
| 2026-08-05 | 14 | | | | | | | | | |

---

## 4. Day14 Operational Review 参考阈值（非自动 Promotion）

| Metric | GO 倾向 | 需解释 / NO-GO 倾向 |
|--------|---------|---------------------|
| Recovery PASS Rate | ≥ 95%（含 Drill） | 反复 mismatch / ERROR 未根治 |
| Trade Success Rate | 多数尝试可成交；失败均有 Incident | 系统性无法成交 |
| Fill Success Rate | 成功单均有 fill + dual-ID | 有 order 无 fill / 无 exchange_order_id |
| live_alpha Count | 持续增长；Hard 样本质量合格 | 长期 0 或大量无效样本 |
| Restart Drill | Day3/7/12 全 PASS | 任一次全链路失败且未修复 |
| Incident Count | 可接受；均有关闭或缓解 | 未关闭的 Emergency / 数据损坏 |
| Mismatch Count | 0 未解决 mismatch | 带病运行超过 24h |

最终 GO/NO-GO 以人工 Operational Review 为准；**禁止**用指标倒逼改架构。

---

## Soak Cycle #2 Metrics（Day0 = 2026-08-08，WP-08F F-5 demo soak）

### 2b. Day0–Day2 Baseline（8000 soak_testnet_v2，截至 2026-08-10）

| Metric | Value |
|--------|-------|
| Recovery PASS | 运行期 recovery_state=synced / truth_verified=true |
| Trade Success Rate | 42/42 filled（oms_orders=execution_fills=42） |
| Fill Success Rate | 42/42（dual-ID 完整） |
| live_alpha Count | **21** |
| Restart Count | 见 Cycle #2 日检 / Drill 表 |
| Incident Count | 见 [native-soak-incident-log.md](./native-soak-incident-log.md) |
| Mismatch Count | 0（恢复后无未解释 mismatch） |
| open positions | 0 |

### 3b. 日累计表（Cycle #2，Day0 = 2026-08-08）

| Soak Day | 日期 | oms_orders | fills | live_alpha | Restart | Incident |
|----------|------|------------|-------|------------|---------|----------|
| 0 | 2026-08-08 | 42 | 42 | 21 | 0 | |
| 1 | 2026-08-09 | | | | | |
| 2 | 2026-08-10 | | | | | 当前日期 |
| 3 | 2026-08-11 | | | | RD-1 | |
| 4 | 2026-08-12 | | | | | |
| 5 | 2026-08-13 | | | | | |
| 6 | 2026-08-14 | | | | | |
| 7 | 2026-08-15 | | | | RD-2 | |
| 8 | 2026-08-16 | | | | | |
| 9 | 2026-08-17 | | | | | |
| 10 | 2026-08-18 | | | | | |
| 11 | 2026-08-19 | | | | | |
| 12 | 2026-08-20 | | | | RD-3 | |
| 13 | 2026-08-21 | | | | | |
| 14 | 2026-08-22 | | | | Day14 Review | |

> 历史 Cycle #1（Day0 2026-07-22）指标保留在上方第 2/3 节，不改写。

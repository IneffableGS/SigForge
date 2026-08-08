# WP-08F F-2 Readiness / Design Review

> Status: **ASSESSMENT + DESIGN ONLY — implementation NOT started**
> Date: 2026-08-07
> Baseline: `f7427ea`（F-1 已封存）

## 1. Executive Summary

F-1 已在真实 Binance Demo Trading 验证完整最小闭环：

```text
Demo → Order → Ack → Fill → Ledger → Reconciliation → Reduce-only Cleanup → Flat
```

F-2 的目标不是重复 F-1，而是把 **订单生命周期中"非顺利路径"**（open order
查询 / cancel / partial fill / UNKNOWN 恢复 / restart recovery / duplicate
防护 / position reconciliation）放到真实 Demo venue 上验证，并与现有
Fake/FileVenue 进程级验证形成互补。

结论：**F-2 应拆为 F-2A / F-2B / F-2C 三个子阶段**，避免一次扩大范围。

## 2. 生命周期能力矩阵

| 能力 | F-1 / WP-08B~E 已验证 | 需真实 Demo 再验证 | 可保持 Fake/FileVenue | 无需验证 |
| --- | --- | --- | --- | --- |
| Order submit + ack | ✅ REAL (F-1) | — | — | — |
| Fill 落库 + ledger | ✅ REAL (F-1) | — | — | — |
| Reduce-only cleanup | ✅ REAL (F-1) | — | — | — |
| Order query (`fetch_order`/`query_order`) | ⚠️ F-1 只读用了一次 | ✅ F-2A | — | — |
| Open order 列表 (`fetch_open_orders`) | ❌ 未验证 | ✅ F-2A | — | — |
| Cancel order | ⚠️ adapter 有方法，真实未用 | ✅ F-2A | — | — |
| Duplicate / idempotency（同 client_order_id 重提） | ✅ SIMULATED (WP-07 unit) | ✅ F-2A | — | — |
| Partial fill | ❌ 未验证 | ✅ F-2B（limit 部分成交） | — | — |
| UNKNOWN / timeout 恢复 | ✅ 进程级 (WP-08C/08B, FileVenue) | ✅ F-2B | — | — |
| Restart recovery（真实 venue） | ⚠️ 启动 recovery 真实失败路径见过 (-2015) | ✅ F-2B | — | — |
| Position reconciliation（startup） | ✅ SIMULATED (08B) | ✅ F-2C | — | — |
| Crash window A~D + pending 跨进程 | ✅ REAL process (08C) | — | ✅ 保持 | — |
| Watchdog / supervisor | ✅ REAL (08E) | — | — | — |
| SQLite WAL/busy_timeout | ✅ 已实施 (08B) | — | — | — |

## 3. F-2 还缺的真实生命周期能力（重点）

1. **Order query / open-order 恢复**：F-1 只验证了"下单后立刻 closed"的顺利
   路径。真实 venue 上未验证：下单后查询状态、`fetch_open_orders` 列表、
   limit 单停留在 open 时的行为。
2. **Cancel**：`BinanceExchange.cancel_order` 存在但从未在真实 Demo 验证；
   OMS 中 cancel 仅出现在 protector 保护路径。
3. **Partial fill**：limit 单部分成交 → 剩余 open → 后续 close/cancel 的
   完整语义未在真实 venue 验证。
4. **UNKNOWN / timeout 恢复**：WP-08C 用 FileVenue 验证了进程级语义，但
   真实 venue 的"查询失败保持 UNKNOWN、查询成功才 resolve"未验证。
5. **Restart recovery**：启动恢复在真实 venue 上成功路径从未验证
   （-2015 时只验证了失败路径）。
6. **Position reconciliation**：真实持仓与内部 position 的一致性对账。
7. **Duplicate / idempotency**：同 `client_order_id` 重复提交在真实 Demo 的
   行为（应返回原单，不产生第二笔）。

## 4. 最小 F-2 Scope

### F-2A — Real Query / Cancel / Idempotency Drill

验证（真实 Demo，只读 + 自己创建的小单）：

- `fetch_order` 状态查询（open / closed）
- `fetch_open_orders` 列表
- `cancel_order` 取消自己创建的 open limit 单
- 同 `client_order_id` 重复提交 → 返回原单（无第二笔）
- cleanup：确保无残留 open order / position

### F-2B — Real UNKNOWN / Partial-Fill / Restart Recovery

验证（真实 Demo，受控）：

- limit 单部分成交（partial fill）→ ledger / position 语义
- 制造 UNKNOWN（例如响应丢失场景的模拟）→ `LedgerRecoveryService`
  对真实 venue reconcile → 有单不重试 / 无单才 retry
- 重启进程 → startup recovery 在真实 venue 成功 → READY
- 异常不自动 retry；查询失败保持 UNKNOWN

### F-2C — Real Position Reconciliation

验证（真实 Demo，只读）：

- 下单后 startup recovery 的 position sync 与 venue 一致
- fill/position/ledger 三方对账
- 外部修改（手动/Demo 界面）持仓后的 reconciliation 检测

### 明确不在 F-2 范围

- 策略 / alpha / 自动交易
- 高频 / 网格 / 批量订单
- 真实资金
- Feishu / notification 重构
- `_fill_seq` / SQLite 架构变更
- 3Commas (WP-09) / Strategy Port (WP-10)

## 5. Frozen Zone（绝对禁止修改）

```text
src/sigforge/layer5_execution/oms.py
src/sigforge/layer5_execution/truth/**
src/sigforge/layer5_execution/risk/**
src/sigforge/layer5_execution/safety/**
src/sigforge/layer5_execution/recovery/**
src/sigforge/layer5_execution/approval_policy.py
src/sigforge/layer5_execution/submission/ledger.py
src/sigforge/layer5_execution/exchange/binance.py（除已批准的 environment 透传）
src/sigforge/application/confirm_outcome.py
src/sigforge/notifications/feishu_callback.py
```

若 F-2 发现必须修改 frozen zone：停止，报告文件/行号/原因/替代方案。

## 6. F-2 拆分建议

**应拆分为 F-2A → F-2B → F-2C**：

- F-2A 最小、最快，只验证 query/cancel/idempotency（无 partial/UNKNOWN 复杂性）；
- F-2B 依赖 F-2A 的 query/cancel 能力（partial fill 需要 cancel 收尾），且涉及
  UNKNOWN 恢复与重启，复杂度最高；
- F-2C 依赖 F-2B 的恢复链路，做最终三方对账。

每个子阶段独立 TDD + 独立 commit，避免一次扩大范围。

## 7. Implementation Plan（等待批准）

### 目标

在真实 Binance Demo Trading 上验证订单生命周期非顺利路径，与既有
Fake/FileVenue 进程级验证互补；不改变任何安全语义。

### 验证场景（每子阶段）

| 子阶段 | 场景 | 真实 Demo 操作 |
| --- | --- | --- |
| F-2A | open limit 单 → query → cancel；同 cid 重复提交 | 单笔小 limit 单 + cancel（受控） |
| F-2B | partial fill → UNKNOWN 模拟 → ledger reconcile → restart recovery | 单笔 limit 单（部分成交或模拟 UNKNOWN）+ 进程重启 |
| F-2C | position sync + 三方对账 | 只读 + 受控小单 |

### 测试

- 新增脚本级 drill（沿用 `f1_demo_order_drill.py` 模式，独立脚本）
- Unit：query/cancel/idempotency 字段映射（mock ccxt）
- 进程级：UNKNOWN 恢复语义（复用 crash_drill_helpers）
- 真实 Demo：每子阶段单笔受控订单 + cleanup

### 真实 Demo 操作边界

- 仅 `--env demo` + `--confirm`（HITL）
- 单笔、最小合法数量（复用 `calculate_min_test_amount`）
- 不下第二笔非必要订单；不自动 retry；不进入 soak

### 交付物

- F-2A/B/C drill 脚本 + 测试（独立 commit）
- 每子阶段 REAL EXECUTION REPORT
- 最终 F-2 汇总（生命周期能力矩阵更新）

### Acceptance Criteria

```text
F-2A: open order query/cancel 一致；同 cid 不产生第二笔；无残留
F-2B: UNKNOWN 保持 fail-closed；venue 有单不重试；重启 recovery → READY
F-2C: exchange position == internal position == ledger；三方一致
每项: Mainnet 零接触；无 secret leak；frozen zone 零变化
```

### 风险

- Binance Demo 平台后端不稳定（社区 -1109 报告）→ 分类为外部环境问题，
  记录 BLOCKED，不绕行
- partial fill 依赖流动性 → 用 limit 单控制
- cancel 竞态（已成交后 cancel 返回错误）→ 先 query 再 cancel

### 是否需要新的 commit

**是**。每个 F-2 子阶段独立 commit（`wp08f2a:` / `wp08f2b:` / `wp08f2c:`），
不 amend `f7427ea`，不 push。

---

Status: **ASSESSMENT + DESIGN COMPLETE — implementation NOT started**

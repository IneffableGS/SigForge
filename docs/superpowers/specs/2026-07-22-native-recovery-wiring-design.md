# Native Recovery Wiring — Design Spec

> **Status:** Implemented — pending OV-03C re-verification  
> **Plan:** [`../plans/2026-07-22-native-recovery-wiring-implementation-plan.md`](../plans/2026-07-22-native-recovery-wiring-implementation-plan.md)  
> **Date:** 2026-07-22  
> **Scope:** PositionSync / FillRecovery DI + Fail-Closed Mandatory Restart + Recovery CLI  
> **Depends on:**  
> - [`2026-07-20-native-shadow-testnet-live-design.md`](./2026-07-20-native-shadow-testnet-live-design.md) (Accepted)  
> - [`2026-07-19-personal-live-trading-mvp-design.md`](./2026-07-19-personal-live-trading-mvp-design.md) (WP-08 Recovery modules)  
> - OV-04C PASS · OV-03C Readiness · Recovery Wiring Architecture Review (Round 1 & 2)  
> **Runbook impact:** [`docs/ops/native-shadow-testnet-live-runbook.md`](../../ops/native-shadow-testnet-live-runbook.md) §6 Position Sync · [`docs/ops/ov03c-native-soak-readiness.md`](../../ops/ov03c-native-soak-readiness.md)

### Non-claim

本 Spec **不**宣称 production live readiness、PnL 正确性、自动对账完备性。  
Recovery CLI 为 **Thin Wrapper**；Human HITL 与 Emergency 仍由既有 Runbook 约束。  
本 Spec **不**修改 Promotion Gate 阈值、Sample Quality 规则、ops_gate Phase 判定逻辑。

---

## 0. 冻结决策摘要

| 项 | 选择 |
|----|------|
| DI 位置 | Pipeline 内装配（Composition Root） |
| Recovery 触发 | **Explicit**（CLI / Soak Script / Runbook） |
| Mandatory Restart | **Fail-Closed**（PositionSync 初始 blocked） |
| Flag | 单一 `recovery_v0`（不拆 position_sync_v0 / fill_recovery_v0） |
| CLI | `sig-forge admin native-recovery`（运维面） |
| Symbol sync | Active Exposure 默认；`--all-symbols`；Day0/Promotion 强制全量一次 |
| Venue size | 经 `ExchangeClient`；可扩 Protocol 最小方法；无 PositionProvider |
| Initial blocked | 仅 `testnet` / `live`；paper/dry_run 不 blocked |
| 成交真相 | 仅 `OMS.record_fill()`；FillRecovery 不得旁路 |
| 禁止 | 启动自动 recover、Pipeline 内 reconcile 业务、新服务/Runner/Dashboard |

---

## 1. 背景

### 1.1 已验证能力（OV-04C）

Native Testnet 主链已闭环：

```
TradeIntent → Approval → RiskGuard → OMS → Binance Testnet
  → Fill → Outcome → EvaluationLedger → live_alpha
```

Dual-ID lifecycle（`internal_order_id` / `exchange_order_id`）与 `oms_orders` 持久化已通过烟雾测试。

### 1.2 当前缺口

WP-08 模块 `PositionSync`、`FillRecovery` **已实现**，但：

- `build_testnet_app` → `_build_execution_pipeline` → `ExecutionPipeline.__init__` **未**创建或注入二者
- `RiskGuard` 已支持 `recovery_v0` / `position_sync` 构造参数，但 Pipeline 构造时 **未传入**
- `settings.execution.recovery_v0` 未从 factory 传入 Pipeline

### 1.3 阻塞 OV-03C / 14d Soak 的根因

当 `recovery_v0=True` 且 Operator 忘记执行 `position_sync.sync()`：

```
PositionSync._opens_blocked == False   # 当前默认
→ RiskGuard._position_sync_hits() 空
→ OPEN / ADD / REVERSE 仍可通过（testnet/live）
```

这是 **Fail-Open**，不满足 Restart Mandatory（Spec §8）与 Small Capital Live 安全要求。

---

## 2. 问题陈述

| ID | 问题 | 严重性 |
|----|------|--------|
| P1 | Recovery 模块未接入 Native testnet 工厂路径 | Blocker（OV-03C） |
| P2 | Restart 后未 sync 仍可 OPEN | **Critical**（Fail-Open） |
| P3 | 无标准 ops 入口执行 recover + sync + 报告 | High（Soak 运维） |
| P4 | Soak Day0 缺少「先 recovery 再交易」强制流程 | High |

---

## 3. 架构决策

### ADR-R1: Pipeline 为 Composition Root，非 Recovery Owner

**决策：** `ExecutionPipeline` 负责**创建与持有** `PositionSync`、`FillRecovery`，并将 `position_sync` 注入 `RiskGuard`。

**理由：**

- OMS 与 PositionSync 同进程、同生命周期
- RiskGuard 已定义 `position_sync` 依赖；无需新规则矩阵
- Factory 仅传递 `recovery_v0` flag，不膨胀 factory 装配逻辑

**拒绝：**

- Factory 外构建 OMS+Sync 再塞入 Pipeline（破坏封装）
- Pipeline 内实现 reconcile / 定时 sync / 启动 recover
- 新建 RecoveryService / Daemon

### ADR-R2: Explicit Recovery（禁止 Startup Auto Recovery）

**决策：** `build_testnet_app()` / `build_live_app()` **不得**在构造或绑定阶段自动调用 `sync()` / `recover_open_orders()`。

**理由：**

- `build_app` 必须可预测、可测试、无副作用
- 网络异常、部分成交、Promotion 窗口下的自动 recover 审计困难
- Live 模式隐藏副作用风险更高

**触发方：** `sig-forge admin native-recovery`（或 soak 脚本调用同等逻辑）。

### ADR-R3: Mandatory Sync Fail-Closed（PositionSync 状态机）

**决策：** 当 `recovery_v0=True` 且 `mode ∈ {testnet, live}` 时，PositionSync **构造后** `opens_blocked=True`，表示「尚未证明 OMS 与 venue 仓位一致」。仅当 `sync()` 返回 `matched=True` 时 `clear_open_block()`。

**理由：**

- RiskGuard 已只读 `opens_blocked`；**不修改** RiskGuard 规则矩阵
- Runbook Mandatory 必须由代码 enforce，不能仅依赖 Operator 纪律
- 与 Round 2 架构评审 **CONDITIONAL GO** 条件一致

**拒绝：**

- 未 sync 仅 Warning 仍允许 OPEN（方案 2）
- 在 `execute_intent` 内嵌自动 sync

### ADR-R4: 单一 `recovery_v0` 总开关

**决策：** 不拆分 `position_sync_v0` / `fill_recovery_v0`。

**理由：** 避免半残配置（sync on / recover off）；WP-08 已按统一 flag 建模；Soak 运维一个旋钮。

### ADR-R5: Recovery CLI Thin Wrapper

**决策：** 新增 `sig-forge admin native-recovery`（或顶层 `native-recovery` 子命令），编排已有 API + 写 ops JSON。

**理由：** VPS 重启标准动作；可审计；不引入新业务逻辑。

---

## 4. 数据流

### 4.1 正常交易主链（不变）

```
TradeIntent
  → RiskGuard.pre (含 position_sync opens_blocked 检查)
  → Approval (HITL)
  → RiskGuard.post
  → OMS.execute_intent / lifecycle
  → Exchange
  → OMS.record_fill()
  → Outcome → EvaluationLedger → live_alpha
```

**本 Spec 不修改** `execute_intent` 及上述顺序。

### 4.2 Restart Recovery 链（Explicit，ops 触发）

```
Operator / cron / soak script
  ↓
sig-forge admin native-recovery [--config-dir …] [--data-dir …]
  ↓
build_testnet_app (或 build_live_app)   # 仅装配，无副作用
  ↓
1) FillRecovery.recover_open_orders()
     → exchange.fill_stream(order_id / client_order_id)
     → OMS.record_fill() (已有)
     → _refresh_order_status (已有 lifecycle helper)
  ↓
2) 对每个 monitored symbol:
     PositionSync.sync(symbol, venue_size=from_exchange, mode=…)
  ↓
3) 输出 console + data/ops/recovery-report-{ts}.json
  ↓
若 opens_blocked=False → 允许后续 OPEN 类 intent
若 opens_blocked=True  → 禁止 OPEN（RiskGuard 已有行为）
```

### 4.3 RiskGuard 与 PositionSync 交互（不变规则，变初始状态）

```python
# guard.py — 规则矩阵不变
if not recovery_v0 or position_sync is None: pass
elif position_sync.opens_blocked and intent is OPEN-class: block
```

变化仅在 PositionSync：**初始** `opens_blocked=True`（testnet/live + recovery_v0）。

---

## 5. PositionSync 状态机

### 5.1 状态变量

| 变量 | 含义 |
|------|------|
| `_opens_blocked` | 是否禁止新开仓类 intent |
| `_last_alert` | 最近一次 mismatch / 失败说明 |
| `_synced_once` | （可选显式属性）是否至少完成一次 sync 调用 |

### 5.2 转移表

| 前置 | 事件 | 后置 `_opens_blocked` | 说明 |
|------|------|----------------------|------|
| `recovery_v0=False` | 任意 | `False` | 与今日行为一致；paper/dry_run 不受影响 |
| `recovery_v0=True`, mode∈{testnet,live} | `__init__` | **`True`** | Fail-Closed：未证明对齐 |
| blocked | `sync()` matched | `False` | 允许 OPEN |
| blocked | `sync()` mismatch | `True` | 保持 blocked + alert |
| blocked | `sync()` 异常未完成 | `True` | 不 clear；CLI 报告失败 |
| unblocked | 后续 `sync()` mismatch | `True` | 运行中 mismatch 重新 latch |
| blocked | `clear_open_block()` | `False` | 仅 matched 路径调用 |

### 5.3 构造签名扩展（PositionSync）

新增可选参数（向后兼容）：

```text
PositionSync(
  oms,
  *,
  recovery_v0: bool = False,
  mode: str | TradingMode = "paper",   # 用于判定是否 initial blocked
)
```

**Initial blocked 规则：**

```text
if recovery_v0 and mode in {testnet, live}:
    self._opens_blocked = True
else:
    self._opens_blocked = False
```

`recovery_v0=False` 时忽略 mode，保持 `_opens_blocked=False`。

### 5.4 与 Spec §8 Runbook 对齐

| Runbook 要求 | 本 Spec 实现 |
|--------------|--------------|
| Promotion 前 Mandatory Sync | CLI native-recovery + opens_blocked 检查 |
| Restart 后首笔 OPEN 前 Mandatory | Fail-Closed 初始 blocked |
| 30min / 15min 周期巡检 | Runbook 建议；**非** Pipeline 硬编码 scheduler |

---

## 6. FillRecovery 边界（冻结）

### 6.1 允许

| 动作 | 路径 |
|------|------|
| 查询 venue 订单/成交 | `exchange.fill_stream(...)` |
| 写入成交事实 | `OMS.record_fill()` |
| 刷新订单 lifecycle | 既有 `_refresh_order_status` / transition API |
| 按 dual-ID 查询 | `exchange_order_id` / `client_order_id`（已实现） |

### 6.2 禁止

- 猜测成交、合成 fill_id、无 venue 证据的 `record_fill`
- 自动 submit / cancel 订单
- 自动调整 OMS position（非 fill 路径）
- 修改 Promotion Gate / ops_gate / Sample Quality
- 新建 Ledger 表或双写 EvaluationLedger

### 6.3 与 OMS contract 关系

FillRecovery **仅**作为 `OMS.record_fill()` 的调用方；不扩展 `record_fill` 签名、不改变 OrderResult 语义。

---

## 7. DI 与构造顺序

### 7.1 目标顺序（Pipeline `__init__`）

```
RiskEngine
  ↓
OMS(exchange, risk_engine, repository, …)
  ↓
PositionSync(oms, recovery_v0=…, mode=…)
FillRecovery(oms, exchange, recovery_v0=…)
  ↓
RiskGuard(
  risk_engine,
  recovery_v0=…,
  position_sync=position_sync,
  …existing kwargs…
)
  ↓
PositionSizer
  ↓
ApprovalManager
  ↓
Protector
```

### 7.2 Pipeline 新增/变更

**新增构造参数：**

- `recovery_v0: bool = False`

**新增实例属性：**

- `self.recovery_v0`
- `self.position_sync: PositionSync | None`（recovery_v0 时可非 None）
- `self.fill_recovery: FillRecovery | None`

**当 `recovery_v0=False`：**

- `position_sync` / `fill_recovery` 可为 `None`，或创建但 no-op（**推荐 None** 以减少误用）

**当 `recovery_v0=True`：**

- 必须创建二者并注入 RiskGuard

### 7.3 Factory 变更

`_build_execution_pipeline` 增加：

```text
recovery_v0=settings.execution.recovery_v0,
```

传入 `ExecutionPipeline(...)`。

`build_testnet_app` / `build_live_app` / `build_dry_run_app` 经 `_build_execution_pipeline` 自动受益；dry_run/paper 在 `recovery_v0=False` 默认下无行为变化。

---

## 8. Recovery CLI 设计

### 8.1 命令

```text
sig-forge admin native-recovery [options]
```

**Options（建议）：**

| 选项 | 默认 | 说明 |
|------|------|------|
| `--config-dir` | `config` | Soak 使用 `config/soak_testnet` |
| `--data-dir` | `data` | Soak 使用 `data/soak_testnet` |
| `--symbols` | settings.symbols 或 CLI 列表 | sync 覆盖 symbol |
| `--skip-recover` | false | 仅 sync（调试） |
| `--skip-sync` | false | 仅 recover（不推荐 Soak Day0） |
| `--json` | false | stdout JSON |
| `--report-path` | auto | `data/ops/recovery-report-{ts}.json` |

### 8.2 执行步骤（Thin Wrapper）

1. `build_testnet_app` 或按 mode 选择 factory（**不** trade）
2. 断言 `backend=native`, `signal_bridge is None`（Soak 门禁）
3. `recover_count = fill_recovery.recover_open_orders()`（若未 skip）
4. 对每个 symbol：从 exchange 取 venue position → `position_sync.sync(...)`
5. 收集 report 字段
6. 写 JSON；exit code：`0` if not opens_blocked else `2`

### 8.3 Report 字段（JSON）

```json
{
  "ts": "ISO8601",
  "mode": "testnet",
  "backend": "native",
  "adapter": "BinanceExchange",
  "flags": { "recovery_v0": true, "oms_lifecycle_v0": true, … },
  "recover_count": 0,
  "symbols": [
    {
      "symbol": "BTC/USDT",
      "oms_size": "0.0011",
      "venue_size": "0.0011",
      "matched": true,
      "alert": null
    }
  ],
  "opens_blocked": false,
  "last_alert": null,
  "verdict": "PASS"
}
```

### 8.4 禁止

- 常驻进程 / daemon / scheduler
- Dashboard / Web UI
- 调用 `execute_intent` / 自动下单
- 修改 RiskGuard / Promotion / Emergency latch

### 8.5 Soak 脚本集成

更新 `scripts/native_soak_trade.py` 文档/流程（可选薄改）：

```text
Day0:
  1) native-recovery (must PASS, opens_blocked=false)
  2) native_soak_trade.py …
```

---

## 9. Soak Day0 流程（调整后）

```
1. 使用 config/soak_testnet + data/soak_testnet
2. build_testnet_app（进程或 CLI 内）
3. 确认 runtime:
     mode=testnet, backend=native, adapter=BinanceExchange, signal_bridge=null
4. sig-forge admin native-recovery --config-dir config/soak_testnet --data-dir data/soak_testnet
5. 确认:
     recover 完成, sync matched, opens_blocked=false, report 已写入 data/ops/
6. 开始 14d Soak 交易（HITL 仍适用）
```

**禁止：** 跳过 native-recovery 直接交易。

---

## 10. 异常处理

| 场景 | 行为 | Operator 动作 |
|------|------|---------------|
| VPS 重启 | 新进程 PositionSync 初始 blocked | 运行 native-recovery |
| 忘记 sync | OPEN blocked（Fail-Closed） | 运行 native-recovery |
| Binance API 超时 | sync 异常 → 保持 blocked | 重试 CLI；查网络/proxy |
| Position mismatch | blocked + alert | 人工对齐；禁止 OPEN；CLOSE/REDUCE 仍按既有规则 |
| Fill 丢失 | recover 可能补写 via record_fill | 先 recover 再 sync |
| recover 失败 | 可能仍有 SUBMITTED 订单 | 查 report；勿强行 OPEN |
| recovery_v0=False | 全 no-op；不 blocked | 开发/paper 路径不变 |
| Emergency Active | 既有 kill_switch 行为 | 不与本 Spec 冲突 |

**原则：** 异常时 **Fail-Closed**（禁止 OPEN），不 Fail-Silent。

---

## 11. 测试计划

### 11.1 新增测试文件

`tests/test_native_recovery_wiring.py`

| ID | 用例 | 断言 |
|----|------|------|
| A | `recovery_v0=True`, `build_testnet_app` | `pipeline.position_sync` / `fill_recovery` 非 None；`risk_guard.position_sync is pipeline.position_sync` |
| B | 未 sync，testnet，OPEN intent | `RiskGuard.pre` 失败，含 `POSITION_SYNC` |
| C | sync matched 后 OPEN | `RiskGuard.pre` 通过（无 POSITION_SYNC block） |
| D | sync mismatch 后 OPEN | blocked；含 `POSITION_SYNC` |
| E | FillRecovery | 无 venue fill 时不调用 record_fill / 返回 0 |
| F | `recovery_v0=False` | 与 baseline 一致；initial not blocked；无 DI 对象或 None |
| G | paper mode + recovery_v0=True | initial **不** blocked（或按 spec 仅 testnet/live blocked） |
| H | CLI native-recovery（可选 integration） | 写 report JSON；exit code 与 opens_blocked 一致 |

### 11.2 回归

```bash
pytest tests/test_position_sync_blocks_open.py \
       tests/test_fill_recovery.py \
       tests/test_native_recovery_wiring.py \
       tests/test_oms_lifecycle_wiring.py \
       tests/integration/test_wp_g01b_golden_chain.py -q
```

### 11.3 OV 验收

- 重跑 OV-03C Readiness：PositionSync/Recovery **INJECTED**
- Soak Day0：native-recovery PASS → 首笔 trade PASS

---

## 12. 风险分析

| 风险 | 级别 | 缓解 |
|------|------|------|
| Operator 不知进程 blocked 无法 OPEN | Medium | CLI report + 明确 error reason |
| 首次 sync matched 但 fill 仍丢失 | Medium | Day0 顺序：recover → sync |
| Pipeline 职责膨胀 | Medium | 禁止 auto sync；Recovery 逻辑留模块内 |
| dual-ID recover 查询错误 | Low | 沿用 fill_recovery 现有 exchange/client id |
| flag 误开 on paper | Low | initial blocked 仅 testnet/live |
| Live 重启未跑 recovery | Critical | Fail-Closed + Runbook + CLI 标准动作 |

---

## 13. 文件修改清单

| 文件 | 目的 | 预计行数 |
|------|------|----------|
| `src/sigforge/layer5_execution/pipeline.py` | 增 `recovery_v0`；重排 OMS→Sync/Recovery→RiskGuard；挂属性 | +35–55 |
| `src/sigforge/application/factory.py` | 传 `settings.execution.recovery_v0` | +2–5 |
| `src/sigforge/layer5_execution/recovery/position_sync.py` | initial blocked；构造接受 mode | +15–25 |
| `src/sigforge/cli/admin.py` | 注册 `native-recovery` 子命令 | +80–120 |
| `src/sigforge/cli/admin_native_recovery.py`（可选拆分） | CLI 实现与 report | +100–150 |
| `tests/test_native_recovery_wiring.py` | DI + Fail-Closed + recover 边界 | +120–180 |
| `docs/ops/native-shadow-testnet-live-runbook.md` | Day0 / Restart 步骤 | +15–30 |
| `docs/ops/ov03c-native-soak-readiness.md` | 更新 readiness 为 CONDITIONAL→GO | +10–20 |
| `scripts/native_soak_trade.py` | 文档/可选调用 recovery 前置检查 | +5–20 |

**合计估计：** ~400–600 行（含测试与文档）

**不修改：**

- `oms.py` / `record_fill` 签名
- `contracts/execution.py` OrderResult
- `risk/guard.py` 规则矩阵（仅构造参数已有）
- `pipeline.execute_*` 执行流
- Promotion / ops_gate 核心逻辑

---

## 14. Frozen Principles 符合性

| 原则 | 符合 |
|------|------|
| Pipeline = Composition Root，非 Recovery Owner | ✅ |
| Explicit Recovery，无 startup auto | ✅ |
| Mandatory Sync Fail-Closed | ✅ |
| 单一 recovery_v0 | ✅ |
| FillRecovery 仅 record_fill 路径 | ✅ |
| 不改 OMS contract / OrderResult | ✅ |
| 不改 RiskGuard 规则矩阵 | ✅ |
| 不改 execute_intent 主链 | ✅ |
| 不改 Promotion Gate | ✅ |
| 无新服务 / Runner / Dashboard / Ledger | ✅ |
| Flags 默认 OFF | ✅ |

---

## 15. 实施门禁

### 进入 Implementation Plan / 编码前

- [x] §16 开放问题已冻结（见 §16 Frozen Decisions）
- [ ] 本 Spec Review Approved（用户确认后）
- [x] PositionSync initial blocked 仅作用于 testnet/live
- [ ] 确认 Soak 配置 `config/soak_testnet` 已含 `recovery_v0: true`

### 编码完成后的 OV 门禁

- [ ] 测试 A–H 全绿
- [ ] OV-03C Readiness 更新为 GO
- [ ] Day0：native-recovery PASS → soak trade PASS

---

## 16. Frozen Decisions（原开放问题 — 2026-07-22 冻结）

### 16.1 CLI 命名 — **冻结：方案 A**

| 项 | 决策 |
|----|------|
| 命令 | `sig-forge admin native-recovery` |
| 分类 | **运维管理动作**（状态恢复 / 生命周期 / 风控辅助），**非**交易动作 |
| 同级对齐 | 与 `sig-forge admin ops-gate` 同属 admin ops 面 |
| 禁止 | `sig-forge trade recover`、顶层 `sig-forge native-recovery`（避免交易语义污染） |

**理由：** Recovery 不产生 TradeIntent、不下单；与 trade/execution 命令面隔离，降低 `trade recover` 类误用风险。

### 16.2 Multi-Symbol Sync — **冻结：方案 B（Active Exposure Sync）**

| 项 | 决策 |
|----|------|
| 默认 symbol 集 | **Active Exposure Set** = OMS `list_open_positions()` 非零仓位 symbols ∪ OMS recoverable orders（SUBMITTED / PARTIAL_FILLED）所涉 symbols |
| mismatch 策略 | Active set 内**任一** mismatch → `opens_blocked=True` |
| 空 Active set | recover 完成后 Active set 为空 → 视为「无 OMS 敞口待证」：执行一次 **empty-exposure pass**（不逐个 venue 扫 settings.symbols）并将 `opens_blocked=False`（仅表示 OMS 侧无敞口）；**不**等同于证明 venue 无孤儿仓 |
| 可选全量 | `--all-symbols`：遍历 `settings.symbols`，任一 mismatch → blocked |
| Day0 / Promotion / Restart Mandatory | Runbook **要求至少一次** `--all-symbols`（捕捉 OMS 未知的 venue 孤儿仓）；日常重启默认 Active Exposure |

**理由：**

- `settings.symbols` ≠ 当前风险暴露；全量默认同源失败会阻塞无关交易
- Active Exposure 贴合 Recovery「对已有风险对账」语义
- 孤儿 venue 仓风险用 `--all-symbols` + Day0/Promotion Mandatory 覆盖，**不**为此新增 AccountSync / VenueScan 服务

**拒绝：** 默认全量 `settings.symbols` 作为唯一策略。

### 16.3 Venue Position 数据来源 — **冻结：复用 ExchangeClient，不新增 PositionProvider**

| 项 | 决策 |
|----|------|
| 调用链 | CLI / Thin Wrapper → `pipeline.oms.exchange`（`ExchangeClient`）→ `BinanceExchange` / Fake → venue API |
| 禁止 | PositionSync 或 CLI 直接依赖 ccxt / Binance SDK |
| 新抽象 | **不**新增 `PositionProvider` |
| Protocol 缺口 | 当前 `ExchangeClient` **尚无** `fetch_position_size`；Implementation Plan 允许在 **既有 Protocol** 上增加最小方法（如 `fetch_position_size(symbol) -> Decimal`），由 BinanceExchange + FakeExchange 实现。这是扩展现有 venue 隔离边界，**不是**新分层 |

**理由：** MVP 隔离面已是 `ExchangeClient`；多 venue 复杂化后再考虑 Provider。PositionSync 继续接收 `venue_size` 参数，不内嵌 venue SDK。

### 16.4 Dry Run initial blocked — **冻结：方案 B（dry_run 不 blocked）**

| 项 | 决策 |
|----|------|
| 规则 | `if recovery_v0 and mode in {testnet, live}: opens_blocked=True`；否则 `False` |
| `paper` | 不 initial blocked |
| `dry_run` | **不** initial blocked（无真实资金敞口；Shadow 验证不被 Restart Mandatory 饿死） |
| `testnet` / `live` | initial blocked（Fail-Closed） |

**理由：** Restart Mandatory 服务于真实 execution lifecycle；dry_run/paper 无真实仓位风险。与 TradingMode 语义及 `allow_real_order=false` 约束一致。

### 16.5 决策冻结表（汇总）

| 问题 | 最终方案 | 冻结 | 理由 |
|------|----------|------|------|
| CLI 命名 | `sig-forge admin native-recovery` | ✅ | 运维面；对齐 ops-gate；避免 trade 语义污染 |
| Multi-symbol | Active Exposure 默认 + `--all-symbols`；Day0/Promotion 强制全量一次 | ✅ | 暴露驱动 + 孤儿仓 Runbook 覆盖 |
| Venue position | 经 ExchangeClient；可扩 Protocol 最小方法；无 PositionProvider | ✅ | 复用既有隔离；YAGNI |
| Dry-run blocked | 仅 testnet/live initial blocked | ✅ | Fail-Closed 对准真实执行档 |

---

## 17. Spec 正文对齐修订（由 §16 冻结回写）

以下条款覆盖初稿中与 §16 冲突的表述，以本节为准：

1. **§8.1 CLI：** 固定为 `sig-forge admin native-recovery`（非顶层命令）。
2. **§8.2 步骤 4：** 默认 Active Exposure Set；支持 `--all-symbols`。
3. **§5.3 / §5.2：** initial blocked 仅 `mode ∈ {testnet, live}`。
4. **§7.2：** `PositionSync(..., mode=pipeline.mode)`；dry_run/paper 不因 `recovery_v0` 单独 initial block。
5. **§9 Day0：** 步骤含 `native-recovery --all-symbols`（至少一次）再确认 `opens_blocked=false`。
6. **§13：** 若 Protocol 缺 position API，允许 `exchange/base.py` + `binance.py` + `fake.py` 最小扩展（计入 Implementation Plan，仍禁止 PositionProvider）。

---

## 18. 进入 writing-plans 门禁

| 条件 | 状态 |
|------|------|
| DI A + Explicit A + Fail-Closed 方案三 | ✅ 冻结于 Spec 主体 |
| §16 四项开放问题 | ✅ 已冻结 |
| 不扩架构 / 无新服务 / 不改主链 | ✅ |
| 用户 Approve 本 Spec → writing-plans | ⏳ 待确认 |

**裁决：** §16 冻结完成后，**允许进入 writing-plans**（Implementation Plan）。  
**仍禁止：** 在 Plan 批准前直接编码。

---

## 19. 版本历史

| 日期 | 变更 |
|------|------|
| 2026-07-22 | 初稿：DI + Fail-Closed + Explicit Recovery + CLI |
| 2026-07-22 | §16 四项开放问题冻结；回写 CLI / Active Exposure / ExchangeClient / dry_run；开放 writing-plans |

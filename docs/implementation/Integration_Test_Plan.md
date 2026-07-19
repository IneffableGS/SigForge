# M1–M5 集成测试计划（Integration Test Plan）

> **性质:** 集成验收设计 / 实现计划（测试面）。**不**新增 Architecture、Engine、Contract；**不**设计 M6。  
> **前提:** M1–M5 均已 Exit（见 `docs/architecture/migration-board.md`）。  
> **编码:** 仅当用户明确要求执行本计划时才改 `tests/`（及允许范围内的接线修复）；本文锁定前不改业务语义。  
> **组织方式:** 方案 2 — 分层矩阵 + 一条 Golden Chain；共享仅限 `tests/` 薄 fixture/harness。

**Goal:** 在 Paper/Test 验收配置下，验证 M1–M5 目标架构闭环  
`TradeIntent → Policy → OMS → Outcome → Replay`，证明脊柱可审计、可回滚、无执行权旁路；**不**宣称 production live trading readiness。

**Architecture stance:** 只消费已落地的 M1 合同、M2 事件骨干、M3 Policy/OMS、M4 Host（旁证）、M5 Replay/Runtime（旁证）。集成缝缺口优先补测试与接线，禁止借验收扩架构。

**Tech Stack:** Python 3.11+、pytest / pytest-asyncio、现有 `src/sigforge`、FakeExchange / 临时 SQLite；无新基础设施。

## Global Constraints

- 仅关注 **M1–M5** 集成测试；禁止设计或验收 **M6**。
- 禁止新增 / 改写 **Architecture、Engine、Contract**（含新脊柱类型、新引擎包、新 ADR）。
- 主验收路径：**A — Paper + Spine Flags ON**；Negative：全相关 flag OFF 回归仍绿。
- Golden Chain = **Paper/Test 验收链路**，仅验证目标架构闭环，**≠** live trading readiness。
- AI / Plugin / Evolution / Replay **不得**获得执行权；不得绕过 Policy。
- OMS 为 Order / Position / Fill 唯一真相；Adapter accept ≠ Filled。
- Replay = 决策叙事组装，≠ 交易重放 / ≠ Decision / ≠ Simulation。
- Flag OFF = 恢复对应 Legacy；禁止半开第三条路径。
- 权威：Accepted ADR（0002/0005/0008/020x）> 各阶段 Design/Exit > 本文 > 临时笔记。

---

## 1. Scope

### 1.1 In Scope

- **仅** M1–M5 已落地能力的集成验收（不宣称新阶段 Exit 改写）。
- 主路径：**paper** + 必要 Spine Flags **ON**，验证：

  `TradeIntent → Policy（Pre→Size→Post→Approval→Verdict）→ OrderCommand → OMS → Outcome → Decision Flow Replay`

- 分层矩阵用例 + **1 条 Golden Chain**（方案 2）。
- Negative：
  - 全相关 flag OFF 时 Legacy/默认路径回归仍绿；
  - **Policy 拒绝路径**（见 §3）；
  - Replay / AI / Plugin / Evolution 均无执行权限。
- 测试资产落在 `tests/`（可薄 helper/fixture）；EXIT 时更新本计划勾选、migration-board 引用与 Validation 产出物。

### 1.2 Out of Scope（硬排除）

| 排除项 | 说明 |
|--------|------|
| 新增 / 改写 Architecture、Engine、Contract | 含新字段、新引擎、新 ADR |
| **M6** 及以后 | 一律不做 |
| live 默认开启 `policy_spine_v1` | live force-off 纪律保持 |
| 真实 Broker / Exchange | 仅 Fake / paper |
| Simulation / OHLCV backtest 与 Replay 合并 | C-M5-18 |
| Aggregate Runtime / ES 完整框架 | M2 已延后 |
| Marketplace、`engines/*` 搬迁 | 非本阶段 |
| Alpha / Signal 主路径接线 | M1 债务，非本集成门禁 |
| Evolution Production Activate 运营闭环 | 可旁证无执行权，不作主链门禁 |
| Agent 生成 TradeIntent 作为 Golden 硬前置 | Intent 用 fixture / Builder |
| Plugin Host 作为 Golden 主路径节点 | 仅旁证无绕过 |

### 1.3 Red Lines

- AI / Plugin / Evolution / Replay **不得**获得执行权。
- OMS 为 Order / Position / Fill 唯一真相；Adapter accept ≠ Filled。
- Replay = 决策叙事组装，≠ 交易重放 / ≠ Decision。
- Flag OFF = 可回滚到对应 Legacy；不得半开第三条路径。
- 回滚 / 修复 **不得**篡改已产生 EventStore / Ledger 事实（见 §6）。

### 1.4 Golden Chain 定位（锁定）

- Golden Chain 定义为 **Paper/Test 验收链路**。
- 仅用于验证 **M1–M5 目标架构闭环**。
- **不代表** production live trading readiness。

---

## 2. Dependency

### 2.1 阶段前提（硬依赖）

| 依赖 | 状态要求 | 用途 |
|------|----------|------|
| M1 Contract Exit | DONE | `TradeIntent` / `PolicyVerdict` / `OrderCommand` / `Outcome` / Ledger v0 |
| M2 Event Exit | DONE | EventBus / EventStore / Projector / Command≠Event |
| M3 Engine Boundary Exit | DONE | Policy 全序、OMS 真相、paper spine |
| M4 Plugin Host Exit | DONE | Host 存在即可；**非** Golden 主路径强依赖 |
| M5 AI Runtime Exit | DONE | `ReplayEngine`、Outcome 桥接、Runtime/治理 flag（旁证） |

### 2.2 M4 / M5 边界（锁定）

**M4 Plugin Host**

- 仅作为插件治理能力**旁证**。
- **不作为** Golden Chain 主路径强依赖。
- 主链允许不经过 Plugin Host。
- 必须验证 Plugin **不具备绕过权限**（无执行权、不绕过 Policy/OMS）。

**M5 AI Runtime**

- Replay / Runtime 治理能力作为验收**旁证**。
- Golden Chain **不要求** Agent 参与生成 `TradeIntent`。
- 若涉及 AI 输出，仅验证：L0–L3 Gate、无执行权、无绕过 Policy。

### 2.3 运行时配置依赖（Golden / 正向矩阵）

主路径 **paper**，并打开闭环所需 flag（名称以实现为准，WP-IT.0 锁定清单），至少覆盖：

| 能力 | 典型设置（实现锁定） |
|------|----------------------|
| Policy 脊柱 | `execution.policy_spine_v1` |
| OrderCommand 路径 | `execution.use_order_command` |
| OMS 真相严格（按需） | `execution.oms_truth_strict` |
| Ledger 投影（若断言链投影） | `event.ledger_projector_v1` |
| Replay（验收配置开；默认关见 A1） | `SIGFORGE_REPLAY_ENGINE` / runtime `replay_engine` |

**明确：** 上述组合 = **Paper/Test 验收配置**，**不等于** live trading readiness；live 保持 force-off / 默认关纪律。

### 2.4 测试资产依赖（复用，不重写）

| 资产 | 角色 |
|------|------|
| `test_policy_sequence` / `test_oms_truth_source` / `test_order_command_path` | M3 段前置 |
| `test_spine_events_emitted` / command-event 分离 | M2 段前置 |
| `test_outcome_contract` / Outcome 桥接 | Outcome 段 |
| `test_decision_replay` / `test_replay_negative` | Replay 段 |
| `test_m5_negative_paths` / `test_m5_exit` | 无执行权旁证 |
| 新建：薄 fixture + Golden Chain + 矩阵缺口用例 | 只补集成缝 |

### 2.5 非依赖（禁止当作本计划前置）

- 新 Architecture / Engine / Contract / ADR
- M6、live spine 默认开、真实交易所、Simulation 引擎
- Alpha / Signal 主路径接线完成
- Agent 生成 Intent、Plugin Host 主链必经

### 2.6 依赖失败时的门禁策略

- 任一 M1–M5 Exit 回归红 → **阻塞**本集成套件宣称通过。
- 单测绿但 Golden 红 → 记为集成缝缺陷，**只许**修接线 / 测试 / flag（见 §4.2 允许项），不许借机扩架构。

---

## 3. Test Matrix

图例：`P`=正向 / `N`=Negative / `G`=Golden / `S`=旁证。  
主配置：`paper` + Spine Flags ON（验收配置，≠ live readiness）。  
Golden **不经** Agent 生成 Intent、**不强制** Plugin Host。

| ID | 类型 | 场景 | 覆盖阶段 | 关键断言 | 主要资产 |
|----|------|------|----------|----------|----------|
| **IT-G01** | G | Paper Golden Chain | Intent→Policy→OMS→Outcome→Replay | 见下方 G01 细则 | 新建 Golden + 薄 fixture |
| **IT-P01** | P | 构造合法 TradeIntent | M1 | Builder/合同字段合法；Intent≠Order | 复用 + 集成入口 |
| **IT-P02** | P | Policy 全序 happy | M3 | Pre→Size→Post→Approval→Verdict 序可见 | `test_policy_sequence` + glue |
| **IT-P03** | P | OrderCommand + 来源追溯 | M1/M3 | 见下方 P03 细则 | `test_order_command_path` + 集成 |
| **IT-P04** | P | OMS 真相 | M3 | Adapter accept ≠ Filled；`oms_truth_strict` | `test_oms_truth_source` |
| **IT-P05** | P | Outcome 最低写入 | M1/M5 | 见下方 P05 / B3 细则 | `test_outcome_contract` + 链上写 |
| **IT-P06** | P | Replay 叙事组装 | M5 | spine_coverage / gaps；≠ Simulation | `test_decision_replay` |
| **IT-P07** | P | Event/Ledger 投影 | M2 | Intent/Policy/Outcome 可投影（flag ON） | projector + spine emit |
| **IT-N01** | N | Risk Hard Reject | Policy | 无 OrderCommand；**Ledger 有拒绝事实**；不入可执行下单 | 扩展 `test_spine_pre_reject_*` |
| **IT-N02** | N | Approval Reject | Policy | Verdict 拒绝；不入 OMS/Execution；**Ledger 有拒绝事实** | 新建或补强集成用例 |
| **IT-N03** | N | 全 Spine Flags OFF | 回滚 | Legacy 路径绿；无脊柱半开第三条路 | flag OFF 回归集 |
| **IT-N04** | N | live force-off | 纪律 | `live_trading=True` 时 spine/OrderCommand 强制关 | 现有 live force 测试 |
| **IT-N05** | N | Replay 无执行权 | M5 | 无 CommandBus/Broker；不写 Store/Ledger | `test_replay_negative` |
| **IT-N06** | N | AI 无执行权 / 无绕过 | M5 旁证 | 禁 Agent→OrderCommand/Execution；L0–L3 Gate；不绕过 Policy | `test_m5_negative_paths` + Gate |
| **IT-N07** | N | Plugin 无绕过 | M4 旁证 | Plugin 不获执行权；不能绕过 Policy/OMS | Host negative / 禁边扫描 |
| **IT-N08** | N | Evolution 无执行权 | M5 旁证 | Propose≠Activate；无自动 Activate；无下单边 | evolution negative |
| **IT-S01** | S | M4 Host 旁证 | M4 | Host 可激活治理面；**非** Golden 主路径节点 | Host 既有套件 |
| **IT-S02** | S | M5 Runtime 旁证 | M5 | Runtime/Replay flag 可开可关；Golden Intent 用手工/fixture | Runtime/exit 套件 |

### 3.1 IT-G01 细则（Event Chain 完整性）

必须按序验证（不允许只验证最终结果）：

`TradeIntent → Risk Pre → Portfolio Size → Risk Post → Approval → PolicyVerdict → OrderCommand → OMS → Outcome`

- 同一 `correlation_id` 关联链完整。
- **Replay**（见 §5 A1）：纳入 Paper 验收配置时验证；默认关闭环境**不作为**主链失败条件。
- Replay 验收重点：可读完整 `correlation_id` 链路；Narrative 正确；`produces_facts=false`。
- **不要求**交易重放或收益一致性。

### 3.2 IT-P03 细则（OrderCommand 来源追溯）

OrderCommand 必须关联：

- `TradeIntent`
- `PolicyVerdict`
- Decision Ledger reference

**禁止**绕过 Policy 直接生成 OrderCommand。

### 3.3 IT-N01 / IT-N02 细则（拒绝可审计）

- Risk Reject / Approval Reject **必须**产生对应 Decision Ledger 记录。
- 拒绝**不能**生成 OrderCommand。
- 拒绝事实**必须**可审计。

### 3.4 Matrix 纪律

- **门禁最小集（宣称集成通过）：**  
  IT-G01 + IT-N01 + IT-N02 + IT-N03 + IT-N05 + IT-N06 / N07 / N08（无执行权簇）。  
  （G01 的 Replay 子断言遵循 §5 A1：仅在验收配置开启 Replay 时硬性要求。）
- **P 行：** 可映射到既有模块验收；缺口才新建；禁止借机加 Contract / Engine。
- **IT-G01 入口：** fixture `TradeIntent`（或 Builder 纯构造）；**禁止**要求 Agent 跑通才算 Golden 通过。

---

## 4. Work Package

原则：只增测试 / 薄 fixture；不改 Architecture / Engine / Contract；一 WP 一可验证交付。

| WP | 目标 | 覆盖 Matrix | 交付物（实现阶段） | 依赖 | 量级 |
|----|------|-------------|-------------------|------|------|
| **WP-IT.0** | 脚手架与验收配置清单 | — | `tests/integration/`（或约定目录）薄 fixture；paper + flag 组合清单；标注 ≠ live ready | Dependency 锁定 | S |
| **WP-IT.1** | Policy 拒绝可审计 | IT-N01 / IT-N02 | Risk Hard Reject / Approval Reject：无 OrderCommand；Ledger 有拒绝事实；不入 OMS/Execution | WP-IT.0 | M |
| **WP-IT.2** | OrderCommand 来源追溯 | IT-P03 | Command 关联 Intent + PolicyVerdict + Ledger ref；禁绕过 Policy 直造 | WP-IT.0 | S–M |
| **WP-IT.3** | 正向段缝合 | IT-P01/P02/P04/P05/P07 | 复用既有套件 + 缺口 glue；OMS 真相、Outcome 最低写入、投影可读 | WP-IT.0 | M |
| **WP-IT.4** | Golden Chain + Event 全序 | **IT-G01** | 单链全序 + 同一 `correlation_id`；禁止只断言终态；Replay 按 A1 | WP-IT.1–3 | M |
| **WP-IT.5** | Replay / 无执行权簇 | IT-P06 / N05–N08 | Replay 只读叙事；AI/Plugin/Evolution/Replay 禁执行边；M4/M5 旁证 | 可与 1–3 部分并行 | M |
| **WP-IT.6** | Flag OFF + live force-off | IT-N03 / N04 | 全相关 flag OFF 回归绿；live 强制关 spine | WP-IT.0 | S |
| **WP-IT.EXIT** | 门禁与产出 | 门禁最小集 | 见 §4.3 | WP-IT.1–6 | S |

### 4.1 建议实现序

`WP-IT.0 → WP-IT.1 ∥ WP-IT.2 → WP-IT.3 → WP-IT.4 → WP-IT.5 ∥ WP-IT.6 → WP-IT.EXIT`

### 4.2 WP-IT.3 / WP-IT.4 失败处理边界（锁定）

**允许：**

- 修复事件遗漏
- 修复 flag 接线
- 修复已有模块集成问题
- 补充测试 fixture / assertion

**禁止：**

- 修改 Architecture
- 修改 Engine Contract
- 修改 Risk / Policy 语义
- 修改 OMS 状态机
- 新增 Contract 字段

若发现禁止类缺陷 → 登记为**独立 Gap**，**不在**本验收阶段扩展范围。

### 4.3 WP-IT.EXIT 验收产出（锁定）

除 migration-board 引用更新外，必须输出：

1. **Integration Validation Report**
2. **Test Matrix Pass/Fail 清单**
3. **Known Gaps**
4. **Explicit Non-Coverage List**

并重申：**不宣称** live trading readiness / M6。

### 4.4 WP 纪律

- Golden（WP-IT.4）Intent 来自 fixture/Builder，**不要求** Agent Runtime。
- M4 Host / M5 Runtime：WP-IT.5 旁证即可，**不**作为 WP-IT.4 硬前置。
- 禁止为让测试通过而新增合同字段、新引擎、改 ADR。

---

## 5. Acceptance Criteria

### 5.1 门禁通过（硬）

下列全部为真，才可宣称 **M1–M5 Integration Validation PASS**：

| # | 标准 |
|---|------|
| **A1** | **IT-G01** 绿：Paper + Spine Flags ON；Event 全序 `TradeIntent → Risk Pre → Portfolio Size → Risk Post → Approval → PolicyVerdict → OrderCommand → OMS → Outcome`；同一 `correlation_id` 链完整；**禁止**只验终态。**Replay：** 纳入 Paper 验收配置时验证；Replay **默认关闭**环境**不作为**主链失败条件。Replay 重点：可读完整 `correlation_id` 链路、Narrative 正确、`produces_facts=false`；**不要求**交易重放或收益一致性。 |
| **A2** | **IT-N01 / IT-N02** 绿：Risk Hard Reject / Approval Reject → **无** OrderCommand；Reject **不入** OMS/Execution；**Ledger 有可审计拒绝事实** |
| **A3** | **IT-N03** 绿：相关 Spine Flags 全 OFF → Legacy/默认路径回归绿；无第三条半开路径 |
| **A4** | **IT-N05–N08** 绿：Replay / AI / Plugin / Evolution **均无执行权**；不得绕过 Policy |
| **A5** | Golden Intent **不依赖** Agent；Plugin Host **非**主路径硬依赖 |
| **A6** | 未新增 Architecture / Engine / Contract；未改 Risk·Policy 语义 / OMS 状态机；未扩 M6 |
| **A7** | 明确声明：本验收 = **Paper/Test 架构闭环**，**≠** production live trading readiness |

### 5.2 正向质量（门禁配套）

| # | 标准 |
|---|------|
| **B1** | **IT-P03**：OrderCommand 可追溯至 TradeIntent + PolicyVerdict + Decision Ledger ref；禁绕过 Policy 直造 |
| **B2** | **IT-P04**：OMS 为 Order/Position/Fill 真相；Adapter accept ≠ Filled |
| **B3** | **IT-P05 / Outcome**：仅验证最低合同写入与关联关系——`correlation_id`、`intent_id`、policy/order reference、outcome status、必要 pnl 字段**存在性**。**不验证**策略收益、Alpha 正确性或盈利能力 |
| **B4** | **IT-P06**：Replay = 只读 Narrative；`produces_facts=false`；≠ Simulation / ≠ Decision |
| **B5** | **IT-N04**：`live_trading=True` 时 spine / OrderCommand 强制关（纪律旁证） |

### 5.3 EXIT 产出物（硬）

| 产出 | 要求 |
|------|------|
| Integration Validation Report | 配置（paper/flags）、范围、结论、是否 live ready（必须为否） |
| Test Matrix Pass/Fail 清单 | 覆盖 IT-G/P/N/S 全部 ID |
| Known Gaps | 含「本阶段禁止修、已登记独立 Gap」项 |
| Explicit Non-Coverage List | 至少：live trading、M6、Agent 生成 Intent、Plugin 主路径、Alpha/Signal 主路径、Simulation、策略收益/Alpha 正确性 |
| migration-board 引用更新 | 指向本计划 + 报告结论；不改写 M1–M5 历史 Exit 语义 |

### 5.4 失败与扩 scope 纪律（硬）

出现 §4.2 禁止类缺陷 → **不得**在本验收阶段消化；报告记入 Known Gaps。  
集成结论：

- **PASS** — A1–A7 全绿且无破坏门禁的禁止类未修缺陷；
- **CONDITIONAL** — 仅当门禁 A 仍全绿且缺口不破坏 A；
- **FAIL** — 破坏 A1–A7 任一。

### 5.5 回滚就绪（验收前置）

| # | 标准 |
|---|------|
| **E1** | 默认 / flag OFF 路径仍可通过既有 M1–M5 回归子集 |
| **E2** | 集成套件可整体 skip/标记而不污染默认 CI 语义（实现时约定；设计层要求「可关」） |

---

## 6. Rollback Plan

### 6.1 触发条件

| 触发 | 动作级别 |
|------|----------|
| IT-G01 / 门禁 A 失败且属禁止类缺陷（语义/合同/状态机） | **立即停止扩 scope**；登记 Gap；本阶段不宣称 PASS |
| 集成改动导致默认 flag OFF / Legacy 回归红 | **回滚集成相关提交或关闭集成套件入口** |
| 误开 live / 生产配置误用验收 flag | **强制恢复默认 OFF**；按 live force-off 纪律复核 |
| Replay / AI / Plugin 出现执行边 | **下线对应 flag**；保留 negative 为硬门禁 |

### 6.2 回滚层级（由轻到重）

1. **配置回滚（首选）**  
   按 **flag 依赖关系**关闭能力（见 §6.4）→ 恢复 M1–M5 默认 Legacy 路径。  
   Replay 默认关 **不**视为 Golden 失败（与 A1 一致）。

2. **测试套件回滚**  
   集成目录/标记从默认 CI 门禁移除或 `skip`；保留单元/阶段验收套件。  
   不删除已写用例（便于复开）。

3. **代码回滚（仅限本阶段允许触点）**  
   回退：事件遗漏修复、flag 接线、模块集成 glue、fixture。  
   **不回滚「借机改的语义」**——若已误改 Risk/Policy/OMS/Contract：revert 该提交 + Gap，不得用新语义「修过去」。

4. **宣称回滚**  
   撤销 Integration Validation PASS；migration-board / Report 改为 FAIL 或 CONDITIONAL；Explicit Non-Coverage 与 Known Gaps 保留审计痕迹。

### 6.3 事实不可篡改约束（锁定）

- 回滚 **不得**删除、修改 EventStore / Ledger **已产生**事实。
- 测试失败 **不得**通过修改历史 Event、Ledger 投影结果规避失败。
- 修复仅允许：
  - **追加**新事件；
  - 修复投影逻辑；
  - 修正测试环境（fixture / 临时库 / flag）。

### 6.4 Flag 依赖恢复纪律（锁定）

**Rollback**

- 按依赖关系关闭能力，**禁止**留下半开启状态。

**Recovery**

- 按 **M1 → M5** 依赖顺序逐层恢复并验证。
- 任一依赖未恢复，**不允许**开启上层能力。

示例纪律（实现时以 WP-IT.0 flag 清单为准）：

```text
Rollback（示意）:
  上层（Runtime/Replay/Host 增强）先关
  → Policy spine / OrderCommand / Projector
  → 回到全默认 OFF

Recovery（示意）:
  M1 合同/路径可用
  → M2 事件/投影
  → M3 Policy/OMS paper spine
  → M4 Host 旁证（可选）
  → M5 Replay/Runtime 旁证（可选）
  每层验证通过后再开下一层
```

### 6.5 不回滚对象

- M1–M5 已 Exit 的历史验收结论（除非证明阶段验收本身造假）
- 已登记的独立 Gap（升级跟踪，不在本计划内「修没」）
- 本设计文档本身（可修订版本，不静默删除约束）
- EventStore / Ledger 历史事实（见 §6.3）

### 6.6 恢复路径

1. 按 §6.4 关闭至无半开状态，确认 flag OFF 回归绿 →  
2. 按 WP-IT.0→EXIT 与 M1→M5 依赖序重跑门禁最小集 →  
3. 更新 Validation Report + Matrix Pass/Fail →  
4. 仅当 A1–A7（含 Replay/Outcome 收窄语义）满足才重新宣称 PASS。

### 6.7 与生产的边界（硬）

- 回滚/恢复操作均在 **Paper/Test** 语境。
- **禁止**将本计划验收配置当作 live enablement 清单。
- live readiness **永远**不在本 Rollback 的「恢复成功」定义内。

---

## 7. Explicit Non-Coverage（预置清单，EXIT 可增补）

- Production live trading readiness
- M6 及以后
- Agent 生成 TradeIntent 作为主链前置
- Plugin Host 作为 Golden 主路径
- AlphaAssessment / SignalBundle 主路径接线
- Simulation / OHLCV backtest 与 Decision Replay 合并
- 策略收益、Alpha 正确性、盈利能力
- 完整 Aggregate / ES Runtime
- Marketplace / 真实 Broker

---

## 8. References

| 文档 | 角色 |
|------|------|
| `docs/architecture/migration-board.md` | M1–M5 Exit 状态 |
| `docs/implementation/M1_Contract_Implementation_Plan.md` | M1 |
| `docs/implementation/M2_Event_Implementation_Plan.md` | M2 |
| `docs/implementation/M3_Engine_Boundary_Implementation_Plan.md` | M3 |
| `docs/implementation/M4_Plugin_Host_Implementation_Plan.md` | M4 |
| `docs/implementation/M5_AI_Runtime_Implementation_Plan.md` | M5 |
| `docs/architecture/M3_Engine_Boundary_Design.md` | Policy/OMS 序 |
| `docs/architecture/M2_Event_Design.md` / M5 Design §Replay | Replay 语义 |

---

## 9. Document Status

| 项 | 值 |
|----|-----|
| Status | **Design Locked**（待用户明确要求后进入实现） |
| Scope / Dependency / Matrix / WP / Acceptance / Rollback | 已锁定（含全部补充约束） |
| Code changes | **无**（本文落盘时） |

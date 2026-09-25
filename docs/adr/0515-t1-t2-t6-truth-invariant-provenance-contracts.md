# ADR-0515: T1/T2/T6 — Truth / Cross-State Invariant / Decision-Level Provenance Contracts

> **Status: DRAFT — Contract Design（待 Human Gate 批准，不实施）**
> Date: 2026-09-02 · Baseline: `master @ 495b0bd` + Third-Order Audit（
> `docs/audits/2026-09-01-third-order-production-architecture-audit.md`）
> Type: Architecture Contract Design / ADR（Human-Gated；本文不构成 implementation 授权）
> 证据标注：VERIFIED / PARTIAL / NOT VERIFIED / EVIDENCE MISSING（不把未验证内容升级为缺陷）

## 1. Purpose

为 Third-Order Audit 的三项核心 P2 债务建立契约设计：

- **T1 — Position / Balance / PnL Truth Contract**：消除 Position/Balance/PnL 多表示与
  “PnL 生产者自由”漂移。
- **T2 — Cross-State Invariant Contract**：为跨状态机组合（LIVE + SafetyState +
  Submission + Position + Readiness）建立机器强制的不变量与拒绝语义。
- **T6 — Decision-Level Provenance Contract**：让任意历史 TradeIntent 可复盘
  （“T 时刻看到哪些数据、以哪些版本产生”）。

三者必须互不冲突：T6 定义记录信封（contract 层，先立）；T1 定义结果 Truth
（fills→position/pnl），T6 的 evaluation provenance 引用其结果；T2 消费 T1 的
“synced”谓词与 R7 readiness，作为唯一跨机不变量门。

## 2. Current State（现状，全部 VERIFIED 或标注）

### 2.1 T1 现状

- Position 契约：`contracts/position.py`（position_id/symbol/side/size/entry_price/
  stop-take/trailing/signal_id/status/opened-closed/leverage/liquidation）——
  **无 fee/funding/pnl 字段**（VERIFIED）。
- 两个 position 构建器并存：
  - `position_service.build_position_from_execution`（layer5_execution/position_service.py:15-40）
    从**单次 OrderResult** 构建并 `save_position`（VERIFIED）。
  - `repository.recompute_position(symbol)`（persistence/repository.py:619-660）
    从**不可变 fill 历史做加权均价多 fill 投影**；OMS.recompute_position 委托之，
    注释明示 “source of truth when lifecycle flags ON”（oms.py:155-162）（VERIFIED）。
- fill 历史：`effective_fills_for_symbol` + `record_execution`（idempotent，exchange_order_id/
  fill_id 去重；fee_usdt 可入账；filled_at 存在）（VERIFIED）。
- Balance：**仅 exchange 侧**，无本地 balance truth（VERIFIED）。
- PnL：`pnl_pct` 由 ledger payload 生产者提供（layer7_evolution/alpha/analyzers.py:34-35
  只读），无统一 PnL 计算；funding 仅出现在 TCA 记录（expected_funding_bps），
  未入 position 链（VERIFIED）。
- 多 fill / cancel-replace / funding / restart 场景的 position 一致性：
  投影逻辑已覆盖多 fill 加权平均，但 **position_service 单填构建与投影并存**、
  **fee/funding/PnL 无绑定**（PARTIAL）。

### 2.2 T2 现状

- SafetyState：冻结合法转移图（safety/state.py:26-59），非法转移抛错（VERIFIED）。
- SubmissionState：intent_id PK 单飞；UNKNOWN 由 ledger_recovery 任意年龄 fail-closed
  恢复（recovery/ledger_recovery.py:48-57）（VERIFIED）。
- TradingMode 晋升：相邻晋升 + confirm token + check_readiness（environment/keys/
  kill_switch/capital/trading_state）——**不含 position synced / submission 无 UNKNOWN /
  R7 readiness 检查**（VERIFIED，mode_runtime.py:178-253）。
- R7 readiness：33 项能力 fail-closed，但**无生产调用方**（仅测试）
  （VERIFIED，application/readiness/small_live_readiness.py:60-74）。
- 危险组合 `LIVE + NORMAL + UNKNOWN + stale position + READY` 可构造；当前靠
  pipeline/submission/recovery 的分布式 fail-closed 缓解，**无单点总断言**（VERIFIED）。

### 2.3 T6 现状

- `DecisionProvenance`（contracts/provenance.py）已是 TradeIntent 上的 canonical
  provenance 块（v1）：decision_id/strategy_id/hypothesis_id/agent_id/alpha_ref/
  expected_edge_bps/regime/candidate_rank/selection_reason/universe_provenance/
  direction_reason/sizing_rationale/data_provenance(dict)/model_version（VERIFIED）。
  - 现状：schema 已定义，但注释明示 “P0-D fills these later；v1 = None”；
    data_provenance 为空 dict、model_version=None —— **契约在、填充缺**（PARTIAL）。
- DecisionLedger：append-only（correlation_id/stage/ref_id/payload/created_at/event_id，
  event_id 唯一索引）——payload 可承载 provenance 块，schema 可 additive 扩展
  （VERIFIED，persistence/decision_ledger.py:11-28）。
- manifest：run-level（code/config/model/schema/mode/python/platform）；
  **无 dependency versions / dataset identity / feature version / regime version /
  seed / 时区**（VERIFIED，persistence/manifest.py:47-89）。
- 结论：decision-level replay = PARTIAL（run-level YES，decision-level NO）。

## 3. T1 — Position / Balance / PnL Truth Contract

### 3.1 Canonical Owner（目标）

| Truth | Canonical Owner | 表示 | 写者 | 读者 | 恢复 |
| --- | --- | --- | --- | --- | --- |
| Position | **Fill 历史投影**（`repository.recompute_position` 为唯一 canonical builder） | Position（扩展字段） | OMS.record_execution / pipeline（经 L5） | application/cli/api/evaluation | 从 fill 历史重投影 |
| Balance | **Exchange venue（唯一）** | 本地只读投影（新增只读查询，无本地写） | — | risk/position/report | 查询 venue |
| PnL | **单一派生计算**（fills+fees+funding → realized/unrealized） | PnLRecord（新契约，additive） | 派生层（非生产者自由） | evaluation/TCA/报告 | 从 fills+position 重算 |

### 3.2 关键决策

1. **position_service.build_position_from_execution 降级为 intent-preview（非 canonical 写）**；
   canonical 写仅经 fill 投影（`recompute_position`）。过渡期双写仅允许投影结果覆盖
   （preview 永不覆盖 canonical）。
2. **Position 扩展（additive，向后兼容）**：`realized_fees_usdt`、`unrealized_fees_usdt`、
   `funding_usdt`、`realized_pnl_usdt`、`unrealized_pnl_usdt`（默认 None；旧行不受影响）。
3. **PnLRecord 新契约**：`position_id / symbol / window / realized / unrealized /
   fees / funding / source_fills[fill_id...] / computed_at / algorithm_version`——
   单一计算实现（`compute_pnl(fills, fees, funding, position)`），禁止生产者直写
   `pnl_pct`；EvaluationLedger 的 pnl_pct 改为引用 PnLRecord（N3 mirror 同时收敛）。
4. **fail-closed**：fill 不完整（缺 fee/filled_at）→ PnL 计算标 PARTIAL/UNKNOWN，
   不产出伪精确值；balance 查询失败 → UNKNOWN，不缓存旧值当新值。

### 3.3 场景覆盖（设计必须验证）

| 场景 | 设计语义 |
| --- | --- |
| multi-fill entry | 投影加权均价（已有实现，recompute_position:619-660）→ 契约测试锁定 |
| partial fill | 每笔 fill 独立入账；position 只按投影结果更新 |
| cancel/replace | 原订单生命周期关闭 + 新 fill 追加；投影自洽 |
| funding | 进入 PnLRecord 与 Position.funding_usdt；不进 entry_price |
| restart | 从 fill 历史重投影（幂等）；无 fill 则 UNKNOWN（不伪造） |
| reconciliation | reconciliation/position_sync 为收敛机制；synced 谓词供 T2 消费 |
| duplicate callback | record_execution 幂等（exchange_order_id/fill_id 去重）|

### 3.4 Migration Boundary

- 非 Frozen 先行：contracts/position.py（additive 字段）、persistence（投影扩展、
  PnLRecord 存储）、contracts/pnl_record.py、评估引用改造。
- **Frozen Zone 涉足**：layer5_execution/position_service.py / oms.py（写路径收敛）——
  按 C1-FZ 模式需**独立 Human Gate**；本设计不授权实施。

## 4. T2 — Cross-State Invariant Contract

### 4.1 形式化不变量（机器强制，违反即拒绝）

设 `mode ∈ {PAPER, TESTNET, LIVE}`、`safety ∈ SafetyState`、
`submission ∈ {RESERVED, SUBMITTING, SUBMITTED, UNKNOWN, FAILED}`、
`pos_sync ∈ {SYNCED, PENDING, FAILED}`、`ready ∈ {READY, NOT_READY}`。

```
I1: mode = LIVE ⇒ safety = NORMAL
I2: mode = LIVE ⇒ ∄ submission in {UNKNOWN, SUBMITTING}（或已过 recovery 阈值且未收敛）
I3: mode = LIVE ⇒ pos_sync = SYNCED（opens_blocked = False）
I4: mode = LIVE ⇒ ready = READY（R7 接线后）
I5: promote → LIVE 前置：I1 ∧ I2 ∧ I3 ∧ I4
I6: 违反 I1–I4 任一 ⇒ 拒绝新 intent 提交（fail-closed）+ 保持 opens_blocked + 告警
```

### 4.2 检查位置（Check Placement）

- **非 Frozen 先行**：`application/readiness`（R7 接线 + invariant 求值器）、
  startup 校验、periodic 巡检（复用 watchdog 节奏）、CLI/API promote 入口。
- **Frozen Zone**：pipeline 入口（新 intent 提交前）强制 I6 —— 需独立 Human Gate。
- 违反语义：拒绝新 intent（`REJECTED reason=invariant_<id>`）、opens_blocked 保持、
  incident 告警；**不静默降级**；恢复需显式 reconciliation/授权。

### 4.3 与 R7 关系

T2 的 I4 即 R7 readiness 的机器接线（N4 收口）：`current_readiness_verdict()` 从
“仅测试消费”升级为 promote/pipeline 的强制前置。R7 保持 fail-closed，不新增能力。

## 5. T6 — Decision-Level Provenance Contract

### 5.1 契约策略

**扩展既有 `DecisionProvenance`（v2，additive），不另造平行块。** v1 字段保留；
v2 新增/改为 mandatory（在 decision 记录落盘时强制填充）：

| 字段 | 类型 | 来源 | 备注 |
| --- | --- | --- | --- |
| dataset_identity | {source, window, fingerprint} | layer1 采集/DB truth | mandatory |
| feature_version | str | FactorPanelStore / factor schema | mandatory |
| model_artifact_hash | str | forecast model artifact sha256 | mandatory |
| regime_version | str | regime 实现 + 参数 hash | mandatory |
| config_hash | str | settings/profile 确定性 hash | mandatory（复用 manifest config hash） |
| code_version | str | git HEAD + dirty | 复用 manifest |
| dependency_fingerprint | str | 依赖锁/版本 hash | mandatory（AR-06 补缺） |
| random_seed | int \| None | 决策链（当前无随机 → None） | 若引入随机则 mandatory |
| timezone | str | UTC | mandatory |
| input_snapshot_hash | str | 决策输入（行情/因子/regime 快照）sha256 | mandatory |
| universe_ref | UniverseRef | 既有 | 保持 |

### 5.2 Replay 最小证据集

`DecisionLedger(correlation_id, provenance_v2) + manifest(run) + fills + Position 投影 +
config_hash + dependency_fingerprint`。判定：给定历史 TradeIntent，可由上述集合
重建“T 时刻输入、模型、参数、状态”并复算 decision → PARTIAL→YES 迁移路径。

### 5.3 Migration Boundary

- 非 Frozen：contracts/provenance.py（v2 字段）、decision_ledger payload 写入器、
  manifest 扩展（dependency/时区）、DecisionProvenance 填充器（factory/decision 链）。
- 不触碰：layer5 pipeline 现有语义；EvaluationLedger 语义不变（只读投影仍只读）。

## 6. 三者依赖关系（避免冲突）

```text
T6（记录信封，contract 层，无运行时依赖）
   │ 定义 decision 记录的 provenance 字段
   ▼
T1（结果 Truth：fills → Position/PnL）
   │ T6.evaluation provenance 引用 PnLRecord/position_id（outcome_ref）
   ▼
T2（跨机不变量门）
   │ 消费 T1.synced 谓词 + R7 readiness；违反即拒绝（I6）
   └── 决策拒绝事件亦可入 T6 decision record（invariant_reason）
```

- 无循环：T6 不依赖 T1/T2 计算；T1 不依赖 T2；T2 只读消费 T1/R7。
- 顺序：**T6 契约 → T1 契约 → T2 门**；但 T6 的 evaluation 引用字段需等 T1
  PnLRecord 定义（接口先立，实现后补）。

## 7. Impact Scope

| 域 | T1 | T2 | T6 |
| --- | --- | --- | --- |
| contracts/ | position.py（add）、pnl_record.py（新）、provenance.py（v2） | — | provenance.py（v2） |
| persistence/ | repository 投影扩展、PnLRecord 存储 | — | manifest 扩展、decision payload |
| application/ | 评估引用改造 | readiness 接线、invariant 求值器 | decision provenance 填充器 |
| layer5_execution（Frozen） | position_service/oms 写收敛（**Human Gate**） | pipeline 入口强制（**Human Gate**） | — |
| tests | 投影/PnL 场景测试 | 不变量组合测试 | replay 证据测试 |

## 8. Test / Evidence Plan（契约级）

- T1：multi-fill/partial/cancel-replace/funding/restart 投影测试（复用 recompute_position
  语义锁定）；PnL 计算单实现测试；“preview 不覆盖 canonical”测试；EVIDENCE：
  投影结果与 fill 历史逐字段一致。
- T2：I1–I6 组合测试（含危险组合拒绝）；promote 前置测试；startup/periodic 校验测试。
- T6：DecisionProvenance v2 必填字段校验测试；replay 最小证据集重建测试
  （给定 record+manifest+fills → 复算 decision）；manifest dependency_fingerprint 测试。
- 全部为**新增测试**，不改既有断言/阈值。

## 9. Implementation Wave 最小切分建议

- **Wave A（T6，非 Frozen，契约先行）**：provenance.py v2 + manifest 扩展 +
  decision payload 写入 + 填充器 + replay 证据测试。
- **Wave B（T1，非 Frozen 先行）**：Position additive 字段 + PnLRecord 契约/存储 +
  projection 收口（persistence/contracts/application）+ 场景测试。
- **Wave C（T1 Frozen 部分）**：position_service/oms 写路径收敛 —— **独立 Human Gate
  （C1-FZ 模式）**。
- **Wave D（T2 非 Frozen）**：R7 接线 + invariant 求值器 + promote/startup/periodic
  检查 + 组合测试。
- **Wave E（T2 Frozen 部分）**：pipeline 入口 I6 强制 —— **独立 Human Gate**。
- 顺序依赖：A → B → D（D 消费 B 的 synced 谓词）；C/E 可并行但均需 Human Gate。

## 10. Risks & Open Questions

- **R1**：T1 双构建器收敛期间，若 preview 覆盖 canonical → 设计禁止（测试锁定）。
- **R2**：T2 I2 的 UNKNOWN 阈值——按 age 还是按 reconciliation 结果收敛？
  （设计默认：按 recovery 收敛结果，不引入新 age 阈值；待 Human Gate 确认。）
- **R3**：T6 dependency_fingerprint 需要依赖锁文件——当前 repo 无 lockfile
  （EVIDENCE MISSING）→ 需先定锁策略（pip freeze 快照 or 正式 lockfile）。
- **R4**：Frozen Zone 两个 Human Gate（T1-C、T2-E）按 C1-FZ 模式逐项批准。
- **R5**：PnL 单一实现是否复用现有 TCA/execution_gap（C3 复用原则）→ 是，PnLRecord
  计算实现应复用 build_execution_gap_report / TCA 组件，不建第二套（设计约束）。

## 11. 未决（等待 Human Gate 裁决）

1. T2 I2 的 UNKNOWN 收敛判定方式（age vs reconciliation-only）。
2. T6 dependency_fingerprint 的锁策略。
3. T1-C / T2-E 两个 Frozen Zone 修改是否批准（逐项，C1-FZ 模式）。
4. Wave A–E 的实施授权范围（本 ADR 不授权）。

---

*End of ADR-0515 (DRAFT). Next action: STOP — 等待 Human Gate 批准；不实施任何代码。*

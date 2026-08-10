# Wave N Phase 0 — Architecture Gap Audit & Next-Mainline Plan

> Type: read-only audit + planning artifact (Superpowers brainstorming /
> writing-plans). HEAD: `ac3e15d` (Wave M Phase 5). No code changes, no commits.

## 1. 当前状态

- Branch `codex/production-alpha-pipeline`, HEAD `ac3e15d`.
- 已收尾 Wave：Production Alpha Pipeline (A1–C2)、Wave K (P1–P5 authority)、
  Wave L (P1–P3 learning)、Wave M (P1–P5 combination)。
- Wave K/M 的 production enablement 均被各自 readiness gate **有意 BLOCKED**
  （无真实 edge / 无真实多 alpha evidence / 未批准 / audit_only）。

## 2. E2E 主线连续性审计（Alpha → Decision → TradeIntent → Outcome → Learning）

| 环节 | 状态 | 真实调用链 |
|---|---|---|
| Alpha 产生 | **seam（未运行）** | `alpha-produce` CLI 可用；orderbook 因子集只在 `factor_research` profile；**生产 analyze 不调用** |
| Alpha → Decision | **seam（未运行）** | `alpha_provider=None` 为默认；**全仓零生产调用方注入**（[factory.py](D:/SigForge/src/sigforge/application/factory.py:1625)）；Wave K authority/combination readiness 均 BLOCKED |
| TradeIntent | **已接** | C1 `alpha_ref` + Wave K P3 authority 元数据（仅当信号注入时） |
| Outcome | **已接（CLI/cron）** | fill→eval ledger（G4/C2 `alpha-attribution --auto`） |
| Learning | **seam（未运行）** | Wave L assessment/triggers/driver 完备；driver 无调度；H4 仅展示 |

**中心发现**：Alpha runtime 治理平面（produce → resolver → shadow → authority →
combination → learning）**全部以 seam 建成，但生产决策链从不调用它**。这是
"做了但没有真正进入生产决策链"的最大结构性缺口。

## 3. 完成 vs seam vs placeholder/orphan 清单

### 完成（真实进入生产）
- L5 执行（Frozen）、forecast 模型链（heuristic/structural/ml-direction/kronos）、
  council/PM 决策、AlphaGate（forecast edge 驱动）、fill/outcome ledger。

### Seam（建成、可测、但生产不调用）
- `alpha_provider`（Wave B）— 零生产调用方
- Wave K authority（状态机/gate consumer/binding/comparison/readiness）
- Wave L learning（assessment/triggers/driver/status）
- Wave M combination（core/context/weights/comparison/readiness）
- Wave I resolver / Wave F/G shadow 链路

### Orphan 原语（零生产消费者）
- `AlphaGateInputs`（Wave F1）— 仅 bridge 定义 + shadow 对比
- `AlphaRuntimeScoreAdapter`（Wave G2）— 仅测试
- `attach_alpha_shadow` — 仅注入信号时可达
- `bandit/selector_shadow`（Wave F3）— 零调用方

### Placeholder / 缺失
- **真实 `expected_edge_bps` 映射（缺失）** — Wave K enablement 的硬 blocker
- orderbook 因子集生产启用（缺失）— 信号生产者未运行
- regime v2 执行 profile 启用（缺失，默认 False）
- bandit/RL/online learning（ADR-0303 明确 deferred）

## 4. Wave K/L/M 未闭合 seam 与重复/孤立检查

- **Wave K**：gate consumer + binding 仅在 alpha_provider 注入时生效；生产无调用 →
  authority enablement 维持 BLOCKED（设计使然，但生产链路缺失是根因）。
- **Wave L**：driver 无调度入口、H4 消费仅展示；且依赖真实 alpha outcome（当前无）。
- **Wave M**：combination context 仅当 signals 注入时 attach；readiness BLOCKED。
- **重复/双轨**：`ShadowEvaluationPipeline` 的 family 分数（ledger 源）与运行时
  AlphaSignalInput（resolver 源）是两套并行"alpha 分数"世界，尚无统一入口。
- **轻微重复**：learning_loop 本地 `_validation_*` 与 runtime_factory helpers
  （已记录，非阻塞）。

## 5. 候选下一 Wave（排序）

1. **Wave N — Production Alpha Runtime Enablement（shadow 生产化）**：让真实
   alpha 信号在生产 analyze 路径运行（shadow/advisory），产出真实可归因 outcome。
2. **Wave O — Outcome → Learning 生产闭合**：driver 调度 + H4 消费工作流 +
   attribution→health 自动化（依赖 Wave N 的 production outcome）。
3. **Wave P — Real Edge Source + Authority Enablement**：真实 edge 验证（研究）
   + Wave K readiness 过渡（依赖 Wave N/O 的真实 outcome 样本）。
4. **Regime v2 Enablement**：执行 profile 启用 + regime 条件化决策上下文（横切，
   依赖生产 runtime 才有意义）。

## 6. 为什么 Wave N 第一名

- 它是"能力存在但生产不运行"缺口的直接解：**alpha_provider 零生产调用方**是
  Wave K/L/M 全部 readiness BLOCKED 的共同根因。
- 它是下游一切的**前置依赖**：没有生产 alpha 信号/outcome，就没有真实证据 →
  edge 验证 → authority/combination enablement → learning 闭环。
- additive 且安全：shadow-only、不改决策权重、不碰 Frozen。

## 7. Wave N 建议（Production Alpha Runtime Enablement — shadow）

### 目标
让受治理的 research alpha 在生产决策路径中以 **shadow/advisory** 方式持续运行：
真实 factor data → ProductionAlphaSignal → resolver → DecisionState
(alpha_signals / alpha_shadow / alpha_combination) → TradeIntent.alpha_ref →
decision/evaluation ledgers → attribution → learning assessment/triggers。
**不启用 decision authority**（Wave K/M 保持 BLOCKED）。

### Phase 划分与边界
- **P1 — Production Alpha Provider**：真实 provider（复用 A1/A2 producer +
  bridge）接入 analyze seam；orderbook 因子集在研究 profile 启用（profile
  data_dir 隔离）；默认（无 profile 标志）路径零变化。
- **P2 — Production Shadow Runtime**：API/CLI/analyze 在启用 profile 注入
  provider → resolver → shadow + combination context 真实 attach；attribution
  开始积累；无决策权重变化；provider 缺失 fail-closed。
- **P3 — Outcome Closure**：fill→eval ledger alpha_ref 解析（G1）自动化 +
  `alpha-attribution --auto` 生产化；Wave L assessment 基于真实 outcome。
- **P4 — Learning Loop Driver**：Wave L driver 按需/定时调度（ops 触发）+ H4
  人工消费 trigger 工作流；不自动执行。
- **P5 — Runtime Enablement Readiness**：分层 readiness gate（复用 Wave K/M
  模式）；**decision authority enablement 明确排除**，仅评估 shadow runtime
  生产化 readiness。

### 依赖
P1→P2→P3→P4→P5；复用 Wave I resolver、Wave F/G shadow、C1 alpha_ref、G4
attribution、Wave L learning、Wave M combination、orderbook 数据（已有）。

### 禁止事项
- 不启用 decision authority / 不产生 expected_edge_bps / 不把 combined_score
  接入 gate
- 不碰 L5/OMS/Safety/HITL/live_preflight/Frozen；不接 portfolio→capital→execution
- 不实现 bandit/RL/online learning/HMM；不自动 promotion/live
- 不新增 registry/ledger/persistence；默认路径零变化；canonical 0 污染

### 完成后 E2E 能力
```
真实 factor panel ─▶ ProductionAlphaSignal ─▶ Wave I resolver
  ─▶ DecisionState.alpha_signals/alpha_shadow/alpha_combination（advisory）
  ─▶ TradeIntent.alpha_ref ─▶ decision/evaluation ledgers
  ─▶ attribution ─▶ learning assessment/triggers ─▶ H4 人工审查
  ─▶（未来）真实 evidence → edge 验证 → authority/combination enablement
```

## 8. 明确排除（非当前主线阻塞点）

- L5/OMS/live execution：已 Frozen，非缺口。
- bandit/RL/online learning：ADR-0303 deferred，且需要先有真实 outcome。
- Portfolio→capital：ADR-0304 边界。

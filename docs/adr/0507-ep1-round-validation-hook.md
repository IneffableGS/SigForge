# ADR Review: run_round ↔ validation_runner 接入契约 + 连续验证触发（EP1 后续）

> **ADR-0507: Round Validation Hook & Continuous Trigger（评审版）**
> **Status: Approved — v0.2**（评审修订 3 条已冻结：AD-2 真相写入归属 / AD-3 冻结快照 / AD-4 source 三态）
> **Implemented:** `docs/implementation/EP1_Phase5_Implementation_Log.md`（2026-08-04，已合入）
> **Architecture Freeze: A2 v0.1 · EP1 v0.2 · B3 v0.3（接线扩展）**
> **Date: 2026-08-04**
> **Related:** `docs/audit/migration-impact-ep1-production-wiring.md`（开放问题 2/4、D-4 defer）、`docs/adr/0503-automated-experimentation.md`（BE-1/BE-2/BE-6、validate_step parity）、`docs/adr/0501-research-generator-draft-approval.md`（W2）、`docs/adr/0504-continuous-learning-loop.md`（B4 cycle cursor）、`docs/implementation/EP1_Phase3_Implementation_Log.md`（D-1 冻结）

## Context

EP1 Phase 1-4 已落地生产验证链路（`run_validation` 全链 + `sf alpha validate` CLI + factor 单遍测量），但"连续学习循环"仍是断链：

1. **G-A 循环断点**：`sf alpha approve`（`approve_draft` → registry 注册，status=backlog）与 `sf alpha validate`（生产 harness 单假设验证）是两个独立 CLI 步骤；没有任何路径自动验证已批准假设。"实验轮 → 人类批准 → 验证"需要人工逐个触发。
2. **G-B 双验证路径**：`run_round` 的轮内验证走 legacy `validate_step`（experiment.py:94）——无 guardrail、无测量（ics 由外部 `ics_provider` 传入）、共享单一 `window_returns`、仅 factor。生产 harness `run_validation`（validation_runner.py:224）已具备 guardrail（`can_auto_validate`）/ signal 路径 / 每假设派生 wr / trace_id / skip 语义，但 run_round 未接线。
3. **G-C 触发时机未冻结**（迁移分析 §6 开放问题 4）：仅 CLI 手动；B3 轮内与定时触发均未接线（D-4 defer 项）。
4. **G-D source 解析约定**：假设契约（`AlphaHypothesis`）不携带 horizon/window_days/ic_method/source-type；全链路依赖隐式约定 `SourceSpec.for_factor(hypothesis.source)`（provider_for / validate_step / CLI 默认）。

本 ADR 冻结：轮内验证的接入契约（run_round ↔ validation_runner）、连续验证 v0.1 触发时机、source 解析约定、legacy 路径处置。只冻结架构决策，不描述代码实现。

## Current Architecture Findings

- **F1. 手动生产验证已可用**：`sf alpha validate`（cli/alpha.py:191）→ `run_validation`：`can_auto_validate`（terminal/regime skip）→ `_measure`（factor/signal，per-hypothesis source_spec）→ 派生/显式 wr → scorecard → gate → evidence（trace_id + window_returns_source）→ lifecycle。dry-run 临时副本零写入。
- **F2. 批准 ≠ 验证**：`approve_draft`（draft.py:451）经 Lifecycle Ledger 注册 `AlphaHypothesis(status="backlog")`，不触发任何测量/验证；draft 从 DraftStore 移除。
- **F3. B3 轮停于队列**：`sf alpha experiment run` → `run_experiment`（experiment.py:445）→ `run_round`（experiment.py:260）→ `_generate_batch` → G1-G5 → `store.save`；CLI 不传 `approval_callback/ics_provider/window_returns`，轮内零验证（W2：机器停在队列）。
- **F4. run_round 轮内验证路径为 legacy**：`approval_callback` 批准后 → `validate_step`（experiment.py:94）：scorecard(ics, 共享 window_returns) → gate → evidence → lifecycle；`ics_provider: Callable[[str], list[float]]`（迁移分析 开放问题 2）无法承载 source_spec / signal / wr 派生上下文；`provider_for`（validation_runner.py:355）为 factor-only 纯测量。
- **F5. B3 退出门强依赖 legacy 路径**：`scripts/b3_exit_gate.py` 以 `run_round(approval_callback=, ics_provider=, window_returns=)` 锁定 validate_step 与 a2 exit gate 的 parity（B3-E5）；`tests/test_experiment_validate_parity.py` 锁定。
- **F6. 假设契约不含测量上下文**：`AlphaHypothesis`（hypothesis_registry.py:33）仅含 source（factor_id 或 signal spec 字符串）/ direction / regime / falsifiable_ic_range / invalidation_condition / status；无 horizon / window_days / ic_method / source-type。
- **F7. 触发基础设施碎片已存在**：BE-3 频率门 `evaluate_schedule`（experiment.py）+ B4 cycle cursor（`sf alpha cycle advance`，严格序 + A-D 断言）；无定时调度器。

## Architectural Decisions

- **AD-1：`run_validation` 是生产验证唯一入口。** 生产路径（CLI / 轮内 / 未来调度）一律经 `validation_runner.run_validation`。`experiment.validate_step` 废弃（生产用途）：保留为 legacy/reference（零删除纪律，前例：`factor_window_returns`），仅 B3 退出门与 parity 测试引用。
- **AD-2：轮内验证 = 注入式 `validate_hook`；Hook 不负责真相写入。** `run_round` / `run_experiment` 新增 `validate_hook: Callable[[AlphaHypothesis], ValidationRun] | None`：由调用方（CLI / 退出门）注入以 `run_validation` + store 装配为后端的钩子；experiment.py 保持数据无关（B3 边界：编排不持有 store 路径）。真相写入链路冻结为 `validate_hook → run_validation → EvaluationLedger / LifecycleLedger`；**run_round 不重复写 verdict / lifecycle event**——快照只负责选择候选并调用 hook，证据与生命周期写入的唯一来源是 run_validation（可审计：轮内 ledger 事件数 == 各候选 run_validation 事件数之和）。旧 `ics_provider` + `window_returns` 参数 deprecated（兼容 B3 退出门；validate_hook 存在时优先且不再调用 validate_step）。迁移分析 开放问题 2 的答案：升级接线而非签名——`ics_provider: Callable[[str], list[float]]` 退役（保留仅供 legacy fixture）。
- **AD-3：连续验证 v0.1 触发 = 轮起始一次性 candidate snapshot。** `run_round` 在生成前建立**冻结快照**：`status == "backlog"` 且 `can_auto_validate` 通过且 source 受支持（factor）的已注册假设，一次性纳入本轮候选集；**快照冻结后，本轮每个 candidate 最多自动验证一次**（round 中途新批准的假设不进入本轮；不重复验证同一假设）。skip 语义：source 不支持（signal → deferred / 未知 → unsupported_source）与 guardrail skip（terminal / regime）均**明确 skip + reason**，不写证据、不判 killed、不使整个 round 失败。轮内不批准 draft（W2 不变：draft 队列永不被自动验证；backlog = 已过人类治理的批准态）。手动 `sf alpha validate` 保留（单假设人工通道）。定时/调度触发 defer（需调度器 + operator 控制；BE-3/B4 碎片不构成 v0.1）。
- **AD-4：source 解析三态 v0.1（skip ≠ killed，坏 source 不毁轮）。** 自动验证按以下规则解析：`factor:xxx`（默认裸 factor id，`SourceSpec.for_factor(hypothesis.source)`，horizon=4h / window_days=210 / cross_sectional_pearson，与 provider_for / validate_step / CLI 默认一致）→ **自动验证**；`signal:xxx` → **deferred**（显式 skip + `signal_auto_validation_deferred`，保持 backlog，不写证据）；未知/不支持 source（如 `model:xxx` 或不可解析前缀）→ **skip + `unsupported_source`**。任何 skip 均不得被误判为 killed，也不得使整个 round 失败（逐候选 skip，round 继续生成与其余验证）。signal 自动验证整体 defer（需 V1 契约加 source-type 标记——独立 ADR；延续"B1 不升级 V1 契约"冻结）。手动 CLI 的 `--source` / `--symbol` 显式覆盖保留。
- **AD-5：guardrail 不变。** `can_auto_validate`：terminal（passed/killed）不重验；regime != all → 显式 skip（`regime_slicing_not_supported_phase1`，保持 backlog，不写证据）——regime 切片为独立 ADR-B。自动验证仅触碰已批准假设（status=backlog），绝不过队列。
- **AD-6：轮级共享 window_returns 退役。** 生产路径经 `run_validation` 每假设派生 wr（factor：per-ts 等权均值；signal：per-bucket 均值）；ep1-baseline 固定常量 `window_returns` 仅是 fixture 产物，不再是轮级生产参数。
- **AD-7：D-1 细化。** Phase 3 D-1 冻结"`experiment run --production` 不做"——本 ADR 以 validate_hook 轮内接线取代该旗标方案：轮即生产验证驱动器，不加新旗标；`sf alpha validate` 仍是单假设手动通道。

## Alternatives Considered

- **Alt-1：升级 `ics_provider` 签名承载 source_spec**（`Callable[[str], (ics, wr)]` 等）——拒绝：测量与 wr 派生继续割裂，store 装配泄漏进 experiment.py，且不解决 guardrail / signal / skip 语义；harness 已封装全部。
- **Alt-2：run_round 自行打开 factor/signal store**——拒绝：破坏 B3 边界（编排不持有持久化路径），复刻 CLI 装配逻辑。
- **Alt-3：`sf alpha approve` 内联触发验证**——拒绝：批准是治理动作（W2 记录独立）；把验证资源消耗混入批准污染治理记录，且批准时点无 store 上下文，破坏离线/纯治理流程。
- **Alt-4：v0.1 即上定时调度器**——拒绝：需要调度器 + operator 控制面；轮节奏已能闭合循环，BE-3/B4 碎片不足以支撑 v0.1 调度。
- **Alt-5：维持 validate_step 作为轮内验证路径（现状）**——拒绝：G-B 未解（无 guardrail / signal / 派生 wr / skip 语义），legacy 已被 run_validation 取代。

## Consequences

- **正面**：循环断点闭合——轮起始自动验证 backlog 假设，实验轮兼作验证轮；生产路径单一（run_validation），guardrail / evidence / trace 语义统一；B3 编排保持数据无关。
- **负面/成本**：run_round / run_experiment 签名变更（+validate_hook，deprecate ics_provider/window_returns）；B3 退出门需在 deprecated 路径与 hook 路径间维持双绿；CLI `experiment run` 需 store 装配 + 扫描报告；新测试面（扫描守卫 / hook 纯测量 / dry-run 零写 / guardrail 保持）。
- **parity 风险**：validate_step 与 run_validation 的判定语义已被 `test_experiment_validate_parity.py` + ep1 parity 锁定；hook 接入不得改变证据/生命周期写入形态（trace_id、window_returns_source、validating → passed/killed 顺序）。
- **范围纪律**：不扩展 AlphaHypothesis 契约（AD-4 defer）；不改 scorecard/governance/memory/lifecycle/registry；不动 B4 cursor；signal 自动验证 defer。

## Migration Boundary

- **Phase 1（接线）**：`validate_hook` 契约 + run_round 轮起始 backlog 扫描 + CLI `experiment run` store 装配与扫描报告；旧参数 deprecated 兼容；B3 退出门双路径全绿。
- **Phase 2（收尾）**：新测试（hook 纯测量、扫描守卫、dry-run 零写、guardrail 保持、signal 手动路径不受影响）+ 文档 + 迁移分析 开放问题 2/4 标记决议。
- **Phase 3（defer，不在本 ADR 实施范围）**：定时/调度连续验证（ADR-0507 AD-3）；signal-source 自动验证（V1 source-type 标记 ADR）；regime 切片（ADR-B）。~~`validate_step` / `ics_provider` / `provider_for` 最终删除评审~~ —— **已关闭（2026-08-04）**：ADR-0511 Injected Measurement Evidence 落地 + Legacy Path Deletion 完成（见 `docs/implementation/EP1_Phase9_Implementation_Log.md`），零删除纪律退出条件达成。

## Phase Applicability

Phase 5（B）—— Autonomous Alpha Operating System 的 Continuous Learning Loop 接线（EP1 后续 / B3 轮内）。

## Review Trigger

- B3 轮节奏或 max_rounds 语义变化。
- 调度器 / operator 定时触发落地（AD-3 defer 项启动）。
- signal-source 假设需要轮内自动验证（V1 source-type 标记）。
- regime 切片落地后 guardrail 语义变化。

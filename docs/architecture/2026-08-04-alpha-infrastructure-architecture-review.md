# SigForge Alpha Infrastructure Architecture Review

日期：2026-08-04

角色视角：Principal Engineer / Principal Quant Architect（A2 + B 阶段整体架构评审）

评审基线：`master` commit `82a086c`（B5 Outcome Wiring 合入后，已 push；`37d571e..82a086c` 与远端同步）

审阅范围：`src/sigforge/layer7_evolution/alpha/`（44 文件）、`src/sigforge/layer7_evolution/bandit/`（10 文件）、`src/sigforge/layer7_evolution/ledger.py`、`src/sigforge/cli/alpha.py`、`scripts/*_exit_gate.py`、`docs/A2_Alpha_Research_Infrastructure.md`、`docs/B_Autonomous_Alpha_Operating_System.md`、`docs/adr/0401 + 0501–0505`、`docs/audit/*exit_gate_report*`、`docs/implementation/B1–B5_*`。

方法：代码事实核验（codegraph + 源码直读 + CLI 面扫描）；不重新运行完整测试门（合入时基线已确认：A2/B1/B2/B3/B4/B5 六退出门全部 PASS，B1–B5 定向测试全绿）。

## 0. 评审摘要

**总体判断：A2 + B1–B5 已经交付了"Alpha Research Infrastructure"的完整骨架。** 蓝图里的 7 项能力全部存在对应实现，且关键架构决策（Ledger-as-truth 三层模型、Hypothesis ≠ Strategy ≠ Bandit Arm、W2 人工治理、机器零 Ledger 写入、双路径原则、零平行存储）在代码中真实落地，不是文档承诺。

**最大缺口：这是"可运行、可演示的闭环"，还不是"持续运行的操作系统闭环"。** M1 通用 IC 测量桥（`measure_ic_series`）没有接入生产数据管线；两周期闭环目前由退出脚本（手造 IC 序列）与 orderbook legacy 路径驱动。Research → Validation → Memory → Allocation 的"操作系统化"（连续、真实数据、无人值守）尚未发生——这正是从 A（基础设施）走向 B（Autonomous Alpha OS）的必经之路。

**次要风险：真相源从 1 个 Ledger 变成 3 个 Ledger + 1 个 JSON store，跨库一致性靠调用顺序而非原子性；DraftStore JSON 无 schema 版本；LLM 路径与契约级确定性的边界未文档化。**

## 1. 现状全景：分层与数据流

```text
ResearchDirective (symbols/sources/contexts/budget/lineage/school)
      │
      ▼
research_agent (规则核 + LLM 可选，Memory 注入 + 数据注入)
      │  GeneratorProvenance (version + directive_hash + seed)
      ▼
DraftHypothesis ── G1 V1 Contract → G2 Falsifiability → G3 Lineage → G4 Memory Collision → G5 Dedup
      │  （DraftGateVerdict: gate_version + created_at；机器只筛除，不判定价值）
      ▼
DraftQueue（ReviewState=PENDING）→ Human Governance（approve_draft，唯一 Ledger 写入通道）
      │  author_of_record + school + lineage 进 creation evidence
      ▼
LifecycleLedger（真相源，append-only）── Registry（运行态投影，restore_from_ledger 重建）
      │
      ▼
Validation（build_scorecard → ValidationSpec → evaluate_hypothesis_gate → record_validation_evidence → update_status）
      │  canonical 层方向归一（raw 证据原样保留）
      ▼
Alpha Memory（Evidence View + Death Ledger + cycle digest）── Knowledge Graph（纯读投影）
      │
      ├─ Cycle Validation（check_exit_a/b/c/d）── CycleLedger（cycle advance 事实域）
      │
      └─ ResearchStrategyCandidate（attributed_arm 派生）→ BanditEligiblePool（_assert_not_arms）
              │
              ▼
      B5 Outcome Wiring：paper_alpha → EvaluationLedgerRewardHook → bandit_outcome_reward → settle/void/query
```

真相源分层（按 A2 冻结）：
- **LifecycleLedger**（`alpha/lifecycle.py`）= 假设生命周期事实真相源；`HypothesisTransitionEvent` append-only，状态 = 事件回放（`replay()`）。
- **Registry**（`alpha/hypothesis_registry.py`）= 运行态投影；`update_status` 事件驱动，`restore_from_ledger` 重建。
- **Alpha Memory / Knowledge Graph** = 只读投影；唯一写入是 Ledger / Evidence Ledger append。
- **EvaluationLedger**（`layer7_evolution/ledger.py`）= 验证证据 + outcome 记录真相源（`alpha_validation` / `bandit_settled` / `bandit_outcome_reward` / `bandit_reward_void` / `bandit_state` / `paper_alpha`）。
- **CycleLedger**（`alpha/cycle_ledger.py`，独立 `alpha_cycle.db`）= B4 周期推进事实域，唯一例外存储（BC-1 论证：周期历史无任何现有投影副本）。

## 2. 7 项能力映射表

| # | 能力（AxiomQ 理念） | SigForge 实现 | 状态 | 备注 |
|---|---|---|---|---|
| 1 | AI-native Quant Research | `alpha/research_agent.py`（规则核 + LLM 适配，`_llm_generate` 未配置时静默回退规则路径） | B1 交付 | LLM 输出先过 V1 + lineage 预筛才返回；机器只产候选，研究治理权在人类 |
| 2 | Research Agent | `research_agent.generate_drafts` / `inject_memory` / `rule_generate` | B1 交付 | Memory 注入 = death ledger + known sources/contexts；provenance 三要素契约（Q6） |
| 3 | Alpha Hypothesis Generation | `alpha/research_directive.py` + `alpha/draft.py` + `alpha/gates.py`（G1–G4）+ `alpha/dedup.py`（G5） | B1 交付 | budget 截断 + lineage 受控词表（6 code）+ 契约级确定性（规则路径） |
| 4 | Knowledge Graph | `alpha/knowledge_graph.py` 纯读投影 + `sf alpha graph <deaths\|trace\|exhausted\|neighbors\|collisions>` | B2 交付 | 7 类受控边；语义相似 = advisory Jaccard，永不产生消除性 verdict；零写入 |
| 5 | Automated Experimentation | `alpha/experiment.py`（`ExperimentConfig` / `validate_step` / `run_experiment` / `simulate_experiment`） | B3 交付 | 编排器非新引擎；`max_concurrent_cycles=1` 冻结；schedule 三门在产生任何写之前拒绝 |
| 6 | Alpha Memory | `alpha/lifecycle.py` + `alpha/memory.py`（`build_memory_view` / `ValidationEvidence` / 死因账本 / `cycle_digest`） | M0/M2 交付 | 证据链 = IC → Gate → Reason；raw + normalized IC 双保留 |
| 7 | Continuous Learning Loop | `alpha/cycle.py`（A/B/C/D 断言）+ `alpha/cycle_ledger.py`（advance 显式命令） | M5/B4 交付 | 推进是 operator 显式命令，非无人定时器（按设计）；空周期允许 vacuous pass（用户确认） |

## 3. 边界合规审计（6 项冻结原则逐条核对）

1. **Hypothesis ≠ Strategy ≠ Bandit Arm** — `loop.py` `_assert_not_arms` 硬守卫；`build_strategy_candidates` 只收 `passed` + `judgment=validated` 的假设；candidate 永不成为 arm（`ARM_IDS` 固定学派）。**合规。**
2. **W2 人工批准** — `approve_draft` 是进入 Lifecycle Ledger 的唯一通道；`experiment.run_round` 通过 `approval_callback` 注入人类审批，模块内永不直接调用 `approve_draft`。**合规。**
3. **机器不判定研究价值** — G1–G5 只做确定性低价值筛除；B2 `semantic_neighbors` 明确 advisory、不写 GateVerdict；研究意图 / novelty / 是否消耗验证资源是人的专属权力。**合规。**
4. **不引入平行存储** — Memory / Graph 零写、零新存储；CycleLedger 是文档化例外（周期事实域唯一真相源）。**合规（附注：见 4.2 G2 多库一致性）。**
5. **死因规避不放宽** — `check_draft_against_memory` + lineage 豁免（EXTENDS_PRIOR / COUNTER_HYPOTHESIS / OVERRIDE_PRIOR）在 G4 与 approve 双层执行。**合规。**
6. **B1–B5 验证引擎零改动** — B2/B3/B4/B5 退出门均含 M1 定向回归 + 前序退出门 subprocess 全绿；B3 以固定种子 parity 锁定 `validate_step` 与 A2 harness 一致。**合规。**

## 4. 架构评审发现

### 4.1 符合预期的关键设计（验证通过）

- **Draft 层与 Hypothesis 层分离真实落地**：`ReviewState`（draft 层）与 `HypothesisStatus`（生命周期）是两个枚举；`DraftBatch` 无持久化 status 字段，batch 状态派生（ADR-0501 AD-1 / AD-5）。
- **GateVerdict 版本化 + 时间戳**：`DraftGateVerdict.gate_version`（如 `falsifiability_gate_v1`）+ `created_at` 必填，历史 verdict 可重放（ADR-0501 AD-7）。
- **canonical 层不改原始证据**：`ValidationEvidence` 同时携带 `ic_mean`（raw）与 `normalized_ic_mean`（canonical）；Gate 在 canonical 域判决，Memory 可回答"判决是什么"与"原始证据是什么"。
- **IC method 显式化**：`IcMethod`（cross_sectional / directional）成为 `SourceSpec` 必填字段，阈值按 method 命名空间隔离（`ValidationPolicy.ic_mean_min_for`）。
- **统一 ValidationPolicy（数据对象）**：计算下限（3）/ 判决门槛（200）/ 窗口门槛（10）单点定义，gate / scorecard / decay 消费同一 policy。
- **B5 归属与回滚纪律**：`attributed_arm` 仅从 creation evidence 的 `school` 字段派生（无新真相源）；无归属 candidate 不进 feedback pool；`void_reward` 幂等 append-only，`rebuild_policy_from_ledger` checkpoint 重放（零删除覆盖）。
- **CLI 面完整可审计**：`sf alpha draft|list|approve|reject|agent draft|experiment run|cycle check|cycle advance|graph *|outcome settle|reward|rollback|query` 与冻结命令集一致。

### 4.2 关键缺口（影响"操作系统"运转）

- **G1 — 通用 IC 测量桥未接生产数据（最大缺口）**：`measure_ic_series`（`alpha/measure.py`）的 factor 路径依赖注入的 `factor_store`，signal 路径输出 **batch 级单点** `IcPoint(ts="batch", ic=ic)`——无法积累到 `judgment_min_samples=200` 的判决门槛。当前两周期闭环的 IC 序列由 `scripts/a2_exit_gate.py` 手造，生产侧仍在走 `orderbook_alpha` legacy 评估器。**M1 的"Generic IC Engine"已实现但未接线**；EP1 parity 基线（`scripts/ep1_validate_migration.py` / `docs/audit/b1_validation_parity_baseline.md`）存在，但缺一个把真实 factor panel / signal store → ValidationSpec → Gate 连续驱动的生产 harness。
- **G2 — 真相源从 1 扩到 3 + 1，跨库一致性无原子性**：LifecycleLedger / EvaluationLedger / CycleLedger 三个独立 SQLite + DraftStore JSON。`approve → validate → advance → settle` 组合操作靠调用顺序保证，无跨库事务、无统一备份/归档策略。A2 的"Ledger 是真相"原则在单域内成立，跨域组合时依赖纪律。
- **G3 — DraftStore JSON 无 schema 版本**：`DraftHypothesis.from_dict` 无版本字段；V1.1 contexts（B2 预留）升级会破坏既有 `alpha_drafts.json` 兼容；REJECTED / ELIMINATED 审计轨迹（ADR-0501 AD-9）落在无版本 JSON 上，不可迁移。
- **G4 — LLM 路径与确定性契约的边界未文档化**：Q6 三要素 provenance 只承诺"可重放输入"，规则路径才是确定性核心；LLM 路径 temperature 0.2 不保证同 seed 同输出。B1 验收的"契约稳定率 ≥90%（3 轮）"只在规则路径被验证。需要一条 ADR 条款明确：LLM 是候选 provider，其产出质量由 B2 advisory matcher + 人工治理校准，不进入确定性契约。
- **G5 — 空周期 vacuous pass → ADVANCED**（用户确认的设计决策）：无新假设/新活动时周期仍可推进，"连续学习"当前语义是"推进许可"而非"学习发生"；B-E3 相关性护栏是人工 `cycle check`，不是推进闸门。建议作为观察项记录，B-E1 无人干预 cycle 的现实化需重新审视。

### 4.3 架构债清单（三层处理）

**必须修复**
- 退出脚本无保护 `rmtree`：`scripts/a2_exit_gate.py:152`、`scripts/b1_p0_baseline.py:140`、`scripts/b1_exit_gate.py:430` 直接 `shutil.rmtree(data_dir)`（data_dir 来自命令行参数），存在误删工作目录风险。应加路径守卫（仅允许删除显式命名的 `data/<gate>_exit_gate` 目录且 resolve 后必须在 repo 内）。

**应该修复（有明确触发条件）**
- legacy 双路径退役：`evaluate_gate`（方向盲）在 orderbook test-mode 路径保留、`generate_factor_hypothesis` 经 `draft_from_legacy` 适配但未删除——冻结条件"退出 A2 后删除"，需在 A2 退出报告里给出实际删除计划；`research_alpha` / L3 降级项仍挂账。
- `measure_ic_series` signal 路径的 batch 级单点语义需要与 `ValidationSpec.sample_n` 语义对齐（否则 signal 假设永远达不到判决门槛）。

**记录即可**
- 三库一致性 / 备份策略（G2）；DraftStore 版本化（G3）；LLM 边界文档（G4）；B2 Jaccard matcher 校准（advisory，质量阈值留 B 阶段）；vacuous pass 观察项（G5）。

## 5. 风险等级表

| 风险 | 等级 | 影响 | 建议 |
|---|---|---|---|
| M1 测量桥未接生产数据（G1） | 高 | 闭环停留在演示/脚本驱动，Alpha OS 不成立 | EP1 生产接线：真实 factor panel / signal store → 连续验证 harness；以 parity 报告锁定 |
| 退出脚本无保护 rmtree | 高 | 误删数据目录 | 路径守卫（必须项，下一 Issue 即修） |
| 多库一致性无原子性（G2） | 中 | 组合操作中断时跨库漂移 | 文档化事务边界 + 启动时一致性校验（count/checksum） |
| DraftStore 无版本（G3） | 中 | V1.1 升级破坏审计轨迹 | 加 schema_version + 迁移钩子 |
| LLM 非确定性与 Q6 边界（G4） | 中 | 验收指标误导 | ADR 条款明确确定性契约仅覆盖规则路径 |
| 空周期 vacuous pass（G5） | 低 | "连续学习"退化为推进许可 | B-E1 现实化评审时重新审视 |

## 6. 下一步建议（按优先级）

1. **（P0）EP1 生产接线**：把 `measure_ic_series` 接到真实数据源，打通"factor panel / signal store → ValidationSpec → Gate → Evidence → Memory"的连续验证 harness——这是从 A2 基础设施走向 B 操作系统的关键一步；以 `validation_migration_parity_report.md` 固定迁移前后判决对比。
2. **（P0）退出脚本 rmtree 加固**：三处 `shutil.rmtree` 加路径守卫。
3. **（P1）真相源治理**：三库一致性校验 + 备份策略；DraftStore 增加 `schema_version`。
4. **（P1）LLM 边界文档化**：一条 ADR 条款或 B 蓝图修订，明确确定性契约仅覆盖规则路径。
5. **（P2）legacy 双路径退役计划**：A2 退出时删除 `evaluate_gate` / `generate_factor_hypothesis` 的明确触发条件与影响面。

## 7. 结论

A2 + B1–B5 是一次成功的 Alpha Research Infrastructure 建设：**架构分层、治理边界、真相源纪律都在代码中兑现**，六个退出门全绿不是文档装饰。当前系统的正确下一跃迁不是再加能力，而是**把已验证的闭环从"脚本驱动"切换到"生产数据驱动"**——接线 M1 测量桥、硬化退出脚本、治理多库真相源，然后才具备讨论"Autonomous Researcher"（B 阶段）的前提。
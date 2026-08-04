# A2 M4 — Draft Pipeline Issue Spec

> **Status: Approved for Implementation (frozen by A2 v0.1 blueprint §6 M4 + 访谈决策 W2/R1)**
> **Freeze:** A2 v0.1 · ADR-EP1 v0.2
> **前置:** EP1 + M2-b + M3 完成（ValidationSpec 契约、Alpha Memory 证据视图、Research Loop 接线就绪）
> **关联:** `docs/A2_Alpha_Research_Infrastructure.md`（M4、退出标准 A/B、双路径原则）、`docs/implementation/A2_M2b_Evidence_Memory_View.md`、`docs/implementation/A2_M3_Research_Loop_Wiring.md`

## 1. 目标

把"草拟 + 人工批准"做成薄层、可用的管线：

```
Memory 注入 + 数据注入 → 结构化草稿 → V1 契约校验 → 人工批准 CLI
```

- 人是 **author of record**（W2）：草稿由人类作者署名；批准把草稿桥接到 Lifecycle Ledger。
- Legacy 生成器 `generate_factor_hypothesis` **不删除**：标记 `deprecated`，作为 **Legacy Adapter** 保留，用于回归测试、输出对比、灰度迁移；A2 退出后再删除。

## 2. 范围与边界

**范围内**
- `src/sigforge/layer7_evolution/alpha/draft.py`：
  - `DraftHypothesis`：结构化草稿（V1 五要素 + 署名 + provenance + extends/override）。
  - `validate_draft_contract`：V1 契约校验（5 要素合法性，单一事实点）。
  - `check_draft_against_memory`：死因规避（Memory 注入）——(source, regime) 与已杀假设碰撞时，仅 `extends_prior` 或 `human_override` 可放行（退出标准 A）。
  - `approve_draft` / `reject_draft`：批准 → 注册为 `AlphaHypothesis` 并写入 Lifecycle Ledger（creation event 证据携带 author-of-record + provenance）；驳回 → 返回决策，不触碰 Ledger。
  - `draft_from_legacy` / `legacy_alignment_report`：Legacy Adapter + 输出对齐（mapped / missing 字段）。
  - `DraftStore`：草稿 JSON 存储（注册前 pending 态；注册后由 Ledger 接管真相）。
- CLI `sig-forge alpha draft|list|approve|reject`（注册到 `main.py`）。
- 验证：`tests/test_draft_pipeline.py`；更新 `tests/test_p2_evolution.py` 断言 deprecation + 输出对齐。

**范围外（不做）**
- 不删除 `generate_factor_hypothesis`（仅 `DeprecationWarning` + Legacy Adapter）。
- 不做草稿的自动 IC 验证（那是 M1 引擎的职责，批准后由验证循环驱动）。
- 不做 Bandit / execution / policy / B 阶段 Autonomous Researcher。

## 3. 冻结契约

1. **V1 契约单点**：`validate_draft_contract` 校验 5 要素（source / expected_direction / effective_regime / falsifiable_ic_range / invalidation_condition）；direction ∈ {long, short, neutral}，regime ∈ {trending, ranging, high_volatility, event_risk, all}，range 为 lo ≤ hi 的二元组，缺失或非法 → 不可批准。
2. **死因规避（退出标准 A）**：草稿 (source, regime) 与任一 killed 假设碰撞（regime 按 overlap 判定，"all" 视为全域）时，必须满足其一——(a) `extends_prior` 指向该 killed 假设（reason 记 `EXTENDS_PRIOR`）；或 (b) `human_override` 附证据（reason 记 `HUMAN_OVERRIDE`）。否则批准被 blocked。
3. **author of record（W2）**：批准时 creation event 的 evidence 必须携带 `author_of_record`、`provenance`、`extends_prior`/`human_override`、`rationale`、`symbol`（结构化 JSON）。
4. **Ledger 才是真相**：批准 = 注册进 `HypothesisRegistry`（自动 append creation event）；驳回 = 仅返回决策对象，不写 Ledger、不注册。
5. **Legacy Adapter 双路径**：`draft_from_legacy` 只映射 legacy 能提供的字段（source / description / rationale），缺失的 V1 契约字段显式列出（direction / regime / range / invalidation），由人类作者补齐后才可批准。

## 4. 验收标准

- 契约校验：合法草稿 ok；缺任一 5 要素或非法 direction/regime/range → failed。
- 死因规避：killed (source, regime) 碰撞无 extends/override → blocked；extends_prior 指向 killed id → 放行（EXTENDS_PRIOR）；human_override 附证据 → 放行（HUMAN_OVERRIDE）。
- 批准：注册新 `AlphaHypothesis`（id 自动递增，如 H06），status=backlog，ledger creation event 证据含 author_of_record + provenance。
- 驳回：返回 rejected 决策，registry 无新增、ledger 无新增。
- Legacy：`generate_factor_hypothesis` 触发 `DeprecationWarning` 且仍可调用；`draft_from_legacy` 输出对齐（mapped/missing 字段正确）。
- CLI：`alpha draft/approve/reject/list` 端到端可用（approve 后草稿从 store 移除）。

## 5. 退出 Gate

- `rtk pytest tests/test_draft_pipeline.py tests/test_p2_evolution.py` 全绿。
- alpha 受影响面回归全绿（`test_alpha_*`、`test_loop_wiring`、`test_alpha_memory_view`、`test_lifecycle_ledger`、`test_registry_ledger`）。
- 不修改 Bandit / execution / policy 任何行为；legacy 生成器行为不变（仅加 deprecation 标记）。

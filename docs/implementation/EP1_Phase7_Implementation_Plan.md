# EP1 Phase 7 Implementation Plan — regime-sliced validation

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/adr/0509-regime-sliced-validation.md` v0.2 Approved（AD-1..AD-8；HR-1/HR-2/HR-3；D1..D7 全部 A）· `docs/implementation/EP1_Phase7_Issue_Breakdown.md` v0.1（5 issues；7 条边界断言 R1..R7）
> **评审点（本计划冻结七项实现决策）：**
> ① regime label 存储 = 独立表（`regime_label(ts, symbol, label, label_version, source)`），新模块 `layer7_evolution/alpha/regime_label.py`（D7=A）；point-in-time 标注管线写入该表；
> ② **P0 前置 = 历史数据可得性探测**（ohlcv/fg/news 能否按 ts 回放构造 MarketSnapshot）——探测结果决定 I1 标注管线实现方式；数据不可得则按 AD-1 收缩（切片范围=有标注 ts 子集，样本不足走 AD-5）；
> ③ factor 切片 = `factor_ic_series_with_returns` 增加 `regime` + `label_provider` 参数，`"all"` 不过滤（HR-1），非 all 过滤 ts 集合（R2）；
> ④ signal 切片 = 统一 label 表过滤（按 signal 产生 ts 的 label），**不依赖 `analysis_signals.regime` 列**（AD-1：该列降级为观测 context）；`evaluated_in_window(regime=...)` 不用于测量过滤；
> ⑤ `can_auto_validate` 移除 regime skip（regime 假设进入自动验证）；terminal 不重验保持；
> ⑥ `ValidationEvidence.measured_regime` + ledger 行 regime 改传 measured_regime（HR-2）+ death ledger 双分组（declared / measured）；
> ⑦ 判定语义零改动：scorecard / governance / Gate threshold / terminal verdict 不变（Approval Record）；样本不足 → `insufficient_evidence` → backlog、不 kill、无 terminal（HR-2 / R4）。
> **范围:** 新增 `regime_label.py`（存储 + 标注管线）+ `measure.py`（factor 切片 + signal 过滤）+ `validation_runner.py`（regime 参数 + guardrail）+ `memory.py`（measured_regime + 双分组）+ `experiment.py`（如需）+ 测试 + 文档。

## 0. 评审修订（4 护栏，P0 前冻结）
1. **P0 探测只读、零业务写入**：只检查 OHLCV / funding / news 能否按 ts 回放构造 MarketSnapshot；不创建/修改 regime_label 生产数据；探测结果写审计文档。
2. **历史数据不足不伪造 PIT label**：按 AD-1 收缩到"切片范围 = 有真实 PIT label 的 timestamp 子集"；禁止用全量训练标注 `detect_training_regime` 冒充生产 label（HR-3）。
3. **all 路径 parity 硬断言**：`regime=all` → label_provider 不参与过滤 → 原有 IC / window_returns 完全不变 → 既有 parity 全绿（HR-1 / R1）。
4. **measured_regime 不覆盖 declared_regime**：Evidence 明确携带 `declared_regime`（假设声明）与 `measured_regime`（实际 PIT label），二者都保留，不能通过重命名或覆盖解决（HR-2 / R4）。
## 1. 实施总则
- **样本集合语义（HR-1）**：regime 切片只改变验证样本集合。`"all"` 不过滤（IC 序列与现状零 diff）；非 all 只含 `label(ts) == effective_regime` 的 ts。**不做跨 regime 聚合**。
- **point-in-time 硬边界（HR-3）**：`label(ts) = f(data[:ts])`；生产切片 label 只来自标注管线；`detect_training_regime`（全量 bars）禁入生产验证链（R3）。
- **声明 vs 实测（HR-2）**：`declared_regime`（假设契约）与 `measured_regime`（切片实测）同时进入证据；样本不足 → `insufficient_evidence` → backlog、不 kill、无 terminal verdict（R4）。
- **判定语义零改动（Approval Record / R7）**：scorecard / governance / Gate threshold / terminal verdict 不变；factor/signal 继续统一进 `run_validation`。
- **唯一 label source（AD-1）**：测量过滤只用统一 regime label 表；`analysis_signals.regime` 列不参与测量（降级为观测 context）。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线 + **历史数据可得性探测** + 范围基线 | — | S | 基线全绿；探测结论记录（决定 I1 数据源） |
| P1 | regime label 存储 + 标注管线 → measure 切片 → 接线 + guardrail | I1, I2, I3 | M | 切片/接线单测全绿；all parity 未破 |
| P2 | measured_regime 证据升级 + 测试矩阵 | I4, I5 | M | R1..R7 断言全绿；退出门全绿 |
| P3 | 文档 + 回归 + 合入 | I5 | S | 零判定改动断言 + 定向回归全绿 + 合入 |

## 3. 相位实施明细
### P0 — 基线 + 探测
- **动作:** 定向测试基线（round_validation_hook / cli_experiment / validation_runner / generic_ic_measurement / memory 相关）+ B3 退出门 + EP1 生产接线门；记录基线；还原时间戳漂移产物。
- **探测:** 历史数据可得性——检查现有 layer1_data 设施能否按 ts 构造 point-in-time MarketSnapshot（ohlcv 窗口 + fg + news 快照）：`derivative_history` / `feature_store` / `hub` / `news_archive`。产出探测结论（哪些 ts 可标注、数据源、成本）。
- **范围基线:** 记录 `git diff --name-only` + `git status --short`，冻结：P1–P3 结束后变更文件限制在 `regime_label.py`（新增）/ `measure.py` / `validation_runner.py` / `memory.py` / `experiment.py`（如需）/ `cli/alpha.py`（如需）/ 新增测试 / 文档，不得触碰 scorecard / governance / policy / lifecycle 判定。
- **验收:** 基线全绿；探测结论记录到 Log（决定 I1 数据源实现）。

### P1 — 切片设施（I1 → I2 → I3）
- **I1 (M)：regime label 存储 + point-in-time 标注管线**
  - 新增 `layer7_evolution/alpha/regime_label.py`：
    - `RegimeLabelStore`：`regime_label(ts, symbol, label, label_version, source)` 表；upsert / query(ts) / list_ts(regime)。
    - `label_regime_for_ts(ts, ...)`：按 ts 构造 MarketSnapshot（ohlcv 截至 ts + fg/news 该 ts 快照）→ RegimeEngineV2.assess → dominant_regime 落表（HR-3：只用 `data[:ts]`）。
    - 数据源按 P0 探测结论实现；不可得 → 表保留接口，标注范围收缩（AD-1）。
  - **验收:** point-in-time 断言（label 不用未来数据）；表可版本化（label_version）；query 确定性。
- **I2 (S)：measure 层切片**
  - `factor_ic_series_with_returns` 增加 `regime="all"` + `label_provider=None` 参数：非 all 且 label_provider 非 None → `timestamps = [ts for ts in timestamps if label_provider(ts) == regime]`；all 不过滤（HR-1）。
  - `_measure` signal 路径：查全量信号 → 按统一 label 过滤（signal 产生 ts 的 label == effective_regime，非 all 时）；**不读 `analysis_signals.regime` 列**。
  - **验收:** all IC 序列零 diff（R1）；非 all 只含匹配 ts（R2）；无匹配 ts → no_ic_points（R5）。
- **I3 (S)：接线 + guardrail**
  - `run_validation` / `_measure` 增加 `regime` 参数（默认 `"all"`，来自 `hypothesis.effective_regime`）。
  - `can_auto_validate` 移除 regime skip；terminal 不重验保持。
  - `make_validate_hook` / CLI 装配：factor 路径注入 label_provider（RegimeLabelStore）；signal 路径传 regime。
  - **验收:** H03/H04/H05 进入快照候选；snapshot 分类更新（regime 不再 guardrail_skipped）。

### P2 — 证据升级 + 测试矩阵（I4 → I5）
- **I4 (S)：measured_regime 证据升级**
  - `ValidationEvidence` 增加 `measured_regime: str = ""`（= 实际切片 regime；all → "all"）。
  - `record_validation_evidence`：ledger 行顶层 regime 传 measured_regime（HR-2）。
  - `memory.py` death ledger：新增按 measured_regime 分组（保留 declared 分组）。
  - **验收:** evidence payload 含 measured_regime；声明 vs 实测可区分（R4）。
- **I5 (M)：测试矩阵 + 退出门 + 文档**
  - 新增/更新测试：
    - R1 all parity（IC 序列与现状零 diff）；R2 切片只含匹配 ts；R3 point-in-time（label 不用未来数据；detect_training_regime 不进入生产路径）；R4 declared ≠ measured + sample_n<200 → backlog 无 terminal；R5 无该 regime ts → no_ic_points；R6 200 保持；R7 判定语义零改动（scorecard/gate 结果形态不变）。
    - guardrail 更新后 snapshot 分类断言（regime 假设进候选）。
    - signal 切片：统一 label 过滤（非 analysis_signals.regime）。
  - 既有测试更新：can_auto_validate regime skip 相关断言（H03/H04/H05 分类变化）。
  - B3 退出门 + EP1 生产接线门复跑。
- **验收:** R1..R7 全绿；既有定向回归全绿；双退出门全绿。

### P3 — 文档 + 回归 + 合入（I5）
- **动作:** `docs/implementation/EP1_Phase7_Implementation_Log.md`；ADR-0509 标记 Implemented；定向回归 + 退出门。
- **验收:** `git diff --name-only` 仅冻结文件；门全绿。

## 4. 测试执行顺序
1. **P0 基线 + 探测**（先于一切实现）：定向基线 + 双退出门 + 历史数据探测。
2. **P1**：I1 label 存储/标注单测 → I2 切片单测（all parity + regime 过滤）→ I3 接线 + guardrail。
3. **P2**：I4 evidence → I5 R1..R7 矩阵 + 双退出门。
4. **P3**：定向回归全绿 + 合入。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| 历史数据不可得 → 标注管线无真实数据 | 高 | P0 探测前置；不可得则接口落地 + 范围收缩（AD-1），切片靠注入 label 测试覆盖 |
| can_auto_validate 移除 regime skip 破坏既有测试/退出门 | 高 | P0 基线先锁定；H03/H04/H05 分类断言显式更新；B3 门 deprecated 路径复跑 |
| all parity 被切片改动破坏 | 高 | R1 零 diff 断言；I2 只在非 all 走过滤分支 |
| signal 切片误用 analysis_signals.regime 列 | 中 | I2 明确统一 label 过滤；测试断言不读该列 |
| measured_regime 升级破坏 memory 序列化 | 中 | ValidationEvidence 默认值兼容 + 序列化/投影测试同步 |
| 判定语义被连带改动 | 高 | R7 + Approval Record 断言；scorecard/governance/policy/lifecycle 零改动清单 |

## 6. 定义完成（EP1 Phase 7 DoD）
- [ ] P0 基线确认 + 历史数据探测结论记录
- [ ] I1：regime_label 表 + point-in-time 标注管线（HR-3）
- [ ] I2：factor ts 过滤（HR-1/R2）+ signal 统一 label 过滤（AD-1）
- [ ] I3：run_validation/_measure regime 参数 + guardrail 移除 regime skip
- [ ] I4：ValidationEvidence.measured_regime + ledger + death ledger 双分组（HR-2）
- [ ] I5：R1..R7 断言全绿 + 退出门全绿 + Implementation Log + ADR-0509 标记 Implemented
- [ ] 零判定改动：scorecard / governance / policy / lifecycle 未触碰（Approval Record）

## 7. EP1 Phase 7 之后（记录，不在本期）
- 跨 regime 聚合（B2 Knowledge Graph context 维度）。
- 定时/调度连续验证（ADR-0507 AD-3 defer）。
- signal_spec 数据层过滤（按信号名过滤，独立评估）。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。
# EP1 Phase 7 Implementation Log — regime-sliced validation

> **Status:** Implemented（定向验证通过，已合入）
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0509-regime-sliced-validation.md` v0.2 Approved（AD-1..AD-8；HR-1/HR-2/HR-3；D1..D7 全部 A；4 实施护栏）· `docs/implementation/EP1_Phase7_Issue_Breakdown.md` v0.1（5 issues；R1..R7）· `docs/implementation/EP1_Phase7_Implementation_Plan.md` v0.1
> **Related:** ADR-0507（AD-5 regime skip → 本阶段兑现）、ADR-0508、`docs/audit/regime-pit-data-probe.md`（P0 探测结论）

## 范围
regime label 存储 + point-in-time 标注 + factor/signal 切片 + guardrail 更新（regime 假设进入自动验证）+ measured_regime 证据升级（declared/measured 双保留）。scorecard / governance / policy / lifecycle / experiment.py / cli/alpha.py 零改动。

## P0 结论（探测）
- **历史数据可得性**（`docs/audit/regime-pit-data-probe.md`）：PIT 标注最小可行集 = 历史 OHLCV 回放（ccxt 可拉，需扩展 since）；fg（coingecko）为 event_risk 增强项；news PIT 查询弱可得（后置）。
- RegimeEngineV2 在 fg/news 缺省时仍可出 label（event_risk=0 降级，trending/ranging/high_volatility 由 vol/MA 决定）。
- 测试不得依赖网络 → 标注管线测试用注入 label/label_provider；生产接线按数据源可用性推进。

## 评审修订（4 护栏，已并入实施）
1. **P0 探测只读、零业务写入**：探测仅阅读源码/接口，未创建或修改 regime_label 生产数据。
2. **历史数据不足不伪造 PIT label**：无真实 label 的 ts 不进切片（AD-1 收缩）；`detect_training_regime` 未进入 `regime_label.py` 生产路径（HR-3，测试断言无 import/调用）。
3. **all 路径 parity 硬断言**：`regime="all"` 时 label_provider 不参与过滤，IC/window_returns 与现状零 diff（`test_all_baseline_parity_no_slicing_diff`）。
4. **measured_regime 不覆盖 declared_regime**：`ValidationEvidence` 同时携带 `declared_regime`（假设契约）与 `measured_regime`（实际切片）；death ledger 双分组（`death_ledger_by_regime` declared / `death_ledger_by_measured_regime` measured）。

## 实现项
- **P7-I1** `regime_label.py`（新模块）：`RegimeLabelStore`（`regime_label(ts, symbol, label, label_version, source)` 表，D7=A）+ `label_regime_from_bars`（纯 PIT 标注，输入"截至 ts"窗口，HR-3）+ `label_provider`（ts → label，日期粒度归一）。
- **P7-I2** 切片：`factor_ic_series_with_returns` 增加 `regime` + `label_provider`（非 all 过滤 ts，R2）；`_measure` signal 路径按统一 label 过滤（不读 `analysis_signals.regime` 列，AD-1）。
- **P7-I3** 接线 + guardrail：`run_validation`/`_measure` 增加 `regime`/`label_provider`；`regime=None` 默认从 `hypothesis.effective_regime` 派生（regime 假设直接调用也正确切片）；`can_auto_validate` 移除 regime skip（AD-8，regime 假设进入自动验证）。
- **P7-I4** 证据升级：`ValidationEvidence` 增加 `declared_regime` + `measured_regime`（HR-2）；ledger 行 regime 改传 measured_regime；`DeathCause` 增加 `measured_regime`；`death_ledger_by_measured_regime` 新增。
- **P7-I5** 测试矩阵：`tests/test_regime_sliced_validation.py`（10 用例，R1..R7 + 存储 + PIT 契约）；round_validation_hook / validation_runner / cli_alpha_validate 的旧 regime guardrail 断言更新（regime 假设不再 skip）。

## 边界断言落地（R1..R7）
- **R1** all = baseline：`test_all_baseline_parity_no_slicing_diff`（IC/window_returns 零 diff）。
- **R2** 切片只含匹配 ts：`test_regime_slicing_keeps_only_matching_ts`。
- **R3** point-in-time：`test_label_regime_from_bars_*` + `test_detect_training_regime_not_used_by_label_module`（HR-3）。
- **R4** declared ≠ measured + 样本不足 → backlog 无 terminal：`test_measured_regime_in_evidence_and_sample_threshold`。
- **R5** 无该 regime ts → no_ic_points：`test_regime_no_labelled_ts_no_ic_points`。
- **R6** judgment_min_samples=200 保持：样本不足走 `insufficient_evidence`（R4 测试断言 backlog）。
- **R7** 判定语义零改动：guardrail 更新后 scorecard/gate/verdict 形态不变；`test_guardrail_no_longer_skips_regime` + terminal 不重验保持。

## 测试
- `tests/test_regime_sliced_validation.py`：**10 passed**。
- 定向回归（round_validation_hook / cli_experiment / cli_alpha_validate / validation_runner / generic_ic_measurement / alpha_memory_view / memory_known_sources / draft_pipeline / experiment_validate_parity / regime_sliced_validation）：**119 passed**。
- B3 退出门 + EP1 生产接线门：**PASS**（P0 与 P2 两轮）。
- 时间戳漂移产物（exit gate report）已还原。

## 已知语义（记录）
- `run_validation` 的 `regime` 参数默认 `None` → 从 `hypothesis.effective_regime` 派生；显式传值覆盖（hook 路径显式传 effective_regime）。
- 无 label_provider 时非 all 切片退化（不过滤）——测量层无 label 数据源时的收缩；CLI 生产接线（label 注入）留待真实数据管线接入。
- signal 路径切片按统一 label 表（signal 产生 ts 的日期），`analysis_signals.regime` 列保持观测 context（B2 KG 消费），不参与测量过滤。
- event_risk 标注依赖 fg/news（P0 探测）；v0.1 未接入 fg 拉取，event_risk 假设（H05）受数据可得性约束。

## 遗留（Phase 7 之后 / 独立工作项）
- 真实 PIT 标注管线生产接线（ohlcv since 扩展 + fg 接入 + news PIT 查询；数据源按 probe 结论推进）。
- CLI/实验 run 的 label_provider 注入（当前 guardrail 已放开，切片依赖注入 label）。
- 跨 regime 聚合（B2 Knowledge Graph context 维度）。
- 定时/调度连续验证（ADR-0507 AD-3 defer）。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。
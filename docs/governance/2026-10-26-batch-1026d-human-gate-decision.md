# HG-BATCH-1026D — 完成 OI-13 剩余部分、OI-35、OI-34

> **类型：** 治理决定记录（把会话中所有者的决定落成文件）+ 实施授权
> **日期（UTC）：** 2026-10-26
> **变更台账：** CHG-2026-10-035
> **状态：** **已批准** — 所有者 2026-10-26 原话："那就完成OI-13 剩余部分、OI-35、OI-34"
> **approved_by：** IneffableGS（仓库所有者）。本文由 AI 助手起草，只负责记录决定。
> **不在范围内（不变）：** 冻结区；受保护阈值与 `PRODUCTION_MIN_EDGE_BPS`；D7 / C06–C08 / HITL；真实下单；**H-NEWINFO 预注册文档、锁文件及其冻结的实现文件**；历史证据。

## 一、OI-13 剩余部分：最大 import 循环 4 → 3（下限）

L4 编排器原来通过函数内 import 调用 5 个 L7 辅助函数：alpha 引用传递、影子对比、已解析 alpha、路由组合、离线仓位乘数。改动如下：

- `DecisionOrchestrator` 新增 `alpha_hooks` 与 `offline_sizing_loader` 两个参数，由 `application.factory_cognitive` 注入。注入的 `application/alpha_hooks.py` 包装同样的 L7 函数，import 仍是延迟的，行为与原来一致。
- **fail-closed：** 传入 alpha 信号或 alpha 解析器却没有配置 hooks 时，抛出 `AlphaHooksMissing`；开启离线仓位却没有加载器时，构造阶段就抛 `ValueError`。不会悄悄丢掉 alpha 上下文，也不会悄悄改用中性乘数。
- `EvaluationRecord` 合同（连同 `AgentAttribution`）移到 `contracts/evaluation_record.py`；`layer7_evolution.evaluation_record` 与 `layer7_evolution.schema` 原样再导出。`test_m5_exit` 要求的文件路径仍然存在。
- 结果：layer4_decision 离开循环。剩下的 {application, layer5_execution, layer7_evolution} 由冻结区内的引用构成，冻结区不变时这就是下限。上限下调为 3。

## 二、OI-35：Santiment 每日同步

- 新增配置项 `data_providers.santiment.slug_metrics`，按币种覆盖指标列表：solana 只同步社交量，其交易所流入 / 流出与鲸鱼交易量在 Santiment 上为空。这样正常的一次同步返回 0。
- 同步按"相同指标列表"分组调用：没有按币种覆盖时仍是一次调用，与原来相同。`--json` 输出保留 `requested.metrics`，新增 `requested.metrics_by_slug`。失败信息带异常类型（超时异常的文字为空）。
- 计划任务 `SigForge-Santiment-Sync` 每天 08:30 运行（已注册，手动运行结果 0）。
- 免费套餐的数据仍滞后 30 天，标为 restricted，不作为主数据源（不变）。

## 三、OI-34：订单流面板增量构建

- 冻结的 `derivative_panels.build_flow_panel` **未改动**，H-NEWINFO 预注册与锁文件也未改动。
- 新增 `layer2_factor/flow_panel_incremental.py`，直接使用冻结文件中的 `flow_factor`、覆盖率规则、时点筛选与远期收益复制逻辑，只处理"已写入的最新时点之前 48 小时"之后的时点。
- 以下情况运行冻结的全量构建：每 7 天一次、面板为空时、状态文件缺失时。全量构建也能补上底层面板后来回填的旧时点。
- 状态文件是面板旁边的 `factor_panel_v2_1h_flow.state.json`，面板表结构不变。
- 等价性（事实）：
  - 测试中，先全量、再追加数据后增量，结果与对同一份数据做冻结全量重建逐行一致；
  - 真实数据副本上同样逐行一致（299 行）。
- 计划任务脚本 `scripts/ops/accumulate_factor_panels.py` 改用增量构建器。
- **对 H-NEWINFO 的影响（推断）：** 因子定义、时点、远期收益与覆盖率规则都来自冻结文件，写入的行与冻结构建器相同。所以 H-OFLOW-1H 的评估输入不变；改变的只是每日积累的调度方式。预注册 §2 写的"由 `derivative_panels.py` 构建"仍成立：每周的全量构建由它完成，增量部分也复用它的函数。

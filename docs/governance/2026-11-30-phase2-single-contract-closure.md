# Phase 2 单合约研究时钟关闭记录

> **状态：**CLOSED WITH CONDITIONS
> **日期：**2026-11-30
> **批准：**所有者于 2026-11-30 批准按 `READY FOR CLOSURE WITH CONDITIONS` 正式关闭。
> **变更号：**CHG-2026-11-078
> **HEAD：**`4be04c51886e25c165a16dfaf25c2c42e1f21e98`
> **代码提交：**批准本身没有把代码并入 HEAD。本条所在的提交写入已审计的 A/B/C/D 实现、测试夹具修复和本记录。无关 WIP 不在该提交中。

本记录只关闭已经审计的 A/B/C/D 合同及其现有实现。它不扩大功能，不修改 Frozen Zone，不授权提交或推送，不授权 Phase 3。

## 1. 判定

Phase 2（单合约研究时钟，`phase2_single_contract`）按带条件关闭。

关闭保留三类事实：

1. B、C、D 的合同条件继续有效。
2. 全量测试的两项基线失败继续有效，差异没有被解决。
3. 批准当时 A/B/C/D 实现和三项测试夹具修复尚未进入 HEAD。随后由本条所在的提交写入；范围文件、实验交易器、选币质量和前端等待提交的改动不在其中。

## 2. A/B/C/D

实现指纹（关闭时）：

- `generic_intraday_strategy.py`、`intraday_backtest.py`、`intraday_backtest_job.py` 与范围文件的合并 diff 指纹：`599f8a7b0fc3b4f863f551159b31e90f3022b170`。范围文件的 18 行属于既有 WIP，不属于本关闭的代码。
- `research_input_manifest.py`：`d6127a12b13c2889fee998d48cf9da8108032118`。

| 项 | 结论 | 合同 |
|---|---|---|
| A 规格保留 | 成立 | `research_clock` 只在 payload 含该键时保留。合法值只有 `phase2_single_contract`。没有该键的规格保持原来的 12 个字段。规格入口与 `run_spec` 使用同一字符串。 |
| B 研究输入清单 | 成立，带条件 | `source_slice_sha256` 是实际加载的源序列。`research_series_sha256` 是严格重采样后的执行序列。额外指标周期来自策略 `prepare` 缓存的消费序列。`identity` 关联 `record_id`、`spec_sha256`、`research_clock`，这些键不进入 OHLCV 哈希。`origin` 追溯实际 `bar_source` 与库文件。`fact_class` 为 `RESEARCH_INPUT`。成交、部分平仓、盈亏、权益曲线和未实现盈亏属于 `derived_not_hashed`。 |
| C 执行准入 | 成立，带条件 | 只接受精确类型 `GenericDeclarativeStrategy`。非空 `sequence_model_id`、预绑定 `ml_signal`、非 `market` 订单在 `prepare` 和订单循环之前拒绝。未准入指标与 `funding_bps_per_8h > 0` 仍拒绝。不带 `research_clock` 的路径仍走原引擎。 |
| D 经济记账 | 成立，带条件 | 只有一次 TP1 部分平仓，记在持仓上，不另建第二笔 `IntradayTrade`。终局平仓形成一笔成交。`total_net_pnl` 只含已平仓成交。样本结束仍持仓时 `OPEN_AT_SAMPLE_END`，未实现盈亏按最后收盘价标记，且不计入 `total_net_pnl`。反事实是另一次研究运行。 |

## 3. 必须继续保留的条件

**B。** Manifest 标识研究输入。它不是执行重放权威，不自动启动重跑，也不新增 `ReplayManifest` 类型。

**C。** `cost_bps_per_side` 只在正式规格入口 `_reject_phase2_spec` 拒绝。`run_backtest` 没有这个参数。

**D。** 引擎只有一次 TP1，然后一次终局平仓。研究探索账本不是生产 OMS 对账，研究盈亏不是生产账户已实现盈亏。

## 4. 测试夹具修复

三个测试文件只包含夹具修复，没有改生产合同：

- `tests/test_validation_runner.py`：按 `hypothesis_id == T21` 读取测量来源。
- `tests/test_weekly_rebalance_dynamic.py`：快照使用墙上时钟；过期 `TradeIntent` 仍被拒绝。
- `tests/test_deep_sequence_and_timeframe.py`：插入补上可空的 `taker_buy_volume`，值为空，不编造主动买量。

已记录结果：injected 与 measured 两种顺序通过；过期意图拒绝原文为 `TradeIntent 已过期`，执行数为 0；三个 deep sequence 用例越过插数且后续断言通过；三个文件联合 38 passed，退出码 0。

## 5. Phase 2 定向回归

`test_phase2_clock_preservation.py`、`test_phase2_research_clock.py`、`test_phase2_manifest_accounting.py`、`test_intraday_backtest.py`：45 passed，退出码 0。旧路径包含在最后一项中。

## 6. 全量测试与两项基线失败

命令：

`pytest -q --tb=line -n 2 --dist load --timeout=900`

排除 `windows_only`、`embedding_integration` 和 `tests/test_tsfm_kronos_inference.py`。

结果：2 failed，10257 passed，21 skipped，233 warnings，退出码 1，693.40 秒。这不是无排除项的全仓库通过。

两项失败保持独立，本关闭不修改它们，也不把差异写成已解决：

1. `tests/characterization/test_frontend_governance_honesty.py::test_refusal_copy_present`。已提交的前端治理拒绝文案与 characterization 旧断言分叉。不属于 Phase 2 引擎。不改文案，不改旧断言。
2. `tests/test_weekly_backtest.py::test_the_engine_reproduces_the_incubation_evidence`。S2-INDEX20 在 1e-9 内容差内吻合。S2-U100、S3-FUNDCARRY-1W、S5-RIDGE、S5-GBM-D3 偏离。冻结证据与 1e-9 容差保持原样，不重生成证据，不放宽容差。

## 7. 事实边界

研究事实是输入哈希、序列、规格哈希和时钟。经济事实是已平仓成交的净盈亏。执行可行性事实是止损优先的模拟约定、`BAR_OPEN_TIME_PROXY`，以及资金费、价差、冲击和交易所部分成交标为 `NOT_MODELED`。执行事实没有产生。

研究成交不是交易所成交。探索记录不是 Qualification，也不是 Certification。Manifest 不是重放权威。研究盈亏不是生产账户已实现盈亏。Phase 2 拒绝序列模型和预绑定 `ml_signal`，模型输出不形成生产交易授权。`authorizes_orders` 为 `False`，`stat_kind` 为 `EXPLORATORY`。

## 8. 保护区与未提交事实

关闭时核验：

- Frozen Zone 与 `docs/registries` 为零 diff。
- 范围文件 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` 仍是既有的 18 行新增、0 行删除。
- 关闭批准本身不把代码并入 HEAD。本条所在的提交只包含已审计的研究时钟实现、三个测试夹具修复、命名登记和本记录。
- 范围文件的 18 行、实验交易器、选币质量、前端和其他既有 WIP 仍留在工作区，不由本提交带走。

## 9. 延期，且不转为 Phase 2 的新要求

- 第二段部分止盈。
- 生产 OMS 账本对账。
- 从 Manifest 自动重跑。
- 新的 `ReplayManifest` 类型。
- Binance 历史可得性审计。
- Phase 3。

Phase 3 必须等待单独的人工授权。本记录不授权启动 Phase 3。

## 10. 人工批准

所有者已于 2026-11-30 批准按 `READY FOR CLOSURE WITH CONDITIONS` 关闭。该批准覆盖本记录中的条件、两项基线失败，以及“实现尚未提交”这一事实。它不覆盖 Frozen Zone、提交、推送或 Phase 3。

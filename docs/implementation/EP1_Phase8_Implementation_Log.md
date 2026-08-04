# EP1 Phase 8 Implementation Log — real PIT regime label pipeline

> **Status:** Implemented（定向验证通过，已合入）
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0510-pit-regime-label-pipeline.md` v0.2 Approved（AD-1..AD-8；HR-1/HR-2/HR-3；D1..D8 全部 A；D7 强化）· `docs/implementation/EP1_Phase8_Issue_Breakdown.md` v0.1（6 issues；L1..L8）· `docs/implementation/EP1_Phase8_Implementation_Plan.md` v0.1
> **Related:** ADR-0509（label 存储 / 切片）/ ADR-0507（AD-3 defer）/ `docs/audit/regime-pit-data-probe.md`（P0 探测）

## 范围
真实 PIT regime label 生产接线：`DataQuery.since`（OHLCV 历史回放）+ `FearGreedSource.fetch_history`（fg 历史）+ 标注管线（日线回放 → RegimeEngineV2 → regime_label 增量幂等）+ CLI `sf alpha regime label` + `--regime-label-db` 注入。scorecard / governance / policy / lifecycle / validation_runner 判定路径零改动。

## 实现项
- **P8-I1** `DataQuery.since: int | None = None`（ms 时间戳，默认 None → 现有 7 处构造点零变化）+ `CcxtOHLCVSource` / `CcxtExchangeOHLCVSource` 传 `query.since` 给 `fetch_ohlcv`（L1）。
- **P8-I2** `FearGreedSource.fetch_history(limit<=365)`：alternative.me fng 历史序列 [(date, value)]，失败返回 []（无 fallback）；`fetch`（limit=1）行为不变（L5）。
- **P8-I3** `regime_label.py`：`label_regime_from_bars` 增加 `fear_greed_index` 参数（fg 缺省 → event_risk=0，不伪造）；`annotate_regime_labels(store, symbol, ts_list, ohlcv_provider, fg_provider, lookback_days)`——增量幂等（跳过已有 label_version，PRIMARY KEY 幂等）、PIT 窗口只用 `data[:ts]`（HR-1）、失败 ts 不落表（D7 / L3）。
- **P8-I4** CLI `sf alpha regime label`：`--symbol / --since / --until / --lookback-days / --label-db / --data-dir / --json`；批量拉取日线窗口 + fg 历史 → 逐 ts 标注；数据源失败 → 报告 failed + 非零退出码（L6）；无调度器（HR-3 / L8）。
- **P8-I5** `--regime-label-db` 注入：`sf alpha validate` / `sf alpha experiment run` 装配 `RegimeLabelStore.label_provider(symbol)` → `run_validation(label_provider=...)` / `make_validate_hook(label_provider=...)`；无参数 → None → 非 all 切片退化全样本、验证不失败（HR-2）。
- **P8-I6** 测试矩阵：`tests/test_pit_regime_label_pipeline.py`（6 用例，L1..L8）。

## 边界断言落地（L1..L8）
- **L1** DataQuery.since 默认 None——`test_data_query_since_default_none` + 既有调用回归。
- **L2** PIT 窗口（HR-1）——annotate 只用 `data[:ts]`（ohlcv_provider 过滤 `timestamp <= day_ms`）。
- **L3** 无 fallback（D7）——`test_annotate_no_fallback_on_failure`（失败 ts 不落表、无 unknown 条目）+ 离线 CLI 测试（label_map 空）。
- **L4** 增量幂等——`test_annotate_incremental_idempotent_and_pit`（重复执行零新增）。
- **L5** fg 缺失 → event_risk=0——`test_annotate_fg_provider_used_and_missing_degrades`。
- **L6** 离线/失败：CLI 非零退出码 + 已标注保留——`test_cli_regime_label_offline_failure_report` / success 注入测试。
- **L7** 判定语义零改动——validation_runner / regime_sliced_validation 回归全绿。
- **L8** 无调度器——只实现独立 CLI 子命令。

## 测试
- `tests/test_pit_regime_label_pipeline.py`：**6 passed**。
- 定向回归（regime_sliced_validation / round_validation_hook / cli_experiment / cli_alpha_validate / validation_runner / generic_ic_measurement / alpha_memory_view / memory_known_sources / draft_pipeline / experiment_validate_parity / pit_regime_label_pipeline）：**125 passed**。
- B3 退出门 + EP1 生产接线门：**PASS**（P0 与 P2 两轮）。
- 时间戳漂移产物（exit gate report）已还原。

## 已知语义（记录）
- 标注 CLI 生产接线需要网络（binance ccxt + alternative.me）；测试全程注入（monkeypatch 数据源），无网络依赖。
- `label_version="pit_v1"`（ADR-0510 AD-8）；增量幂等由 PRIMARY KEY (ts, symbol, label_version) 保证。
- fg 历史限 365 天；超出部分 fg 缺省（event_risk=0，不 fallback，该 ts 仍以 ohlcv 标注）。
- CLI 失败语义：数据源异常 → 全 ts failed → 非零退出码；部分 ts 失败 → 已标注保留 + 非零退出码（L6）。

## 遗留（Phase 8 之后 / 独立工作项）
- news PIT 查询（`NewsArchive.before`，后置独立子项）。
- 定时/调度标注（HR-3 defer；ADR-0507 AD-3）。
- 跨 regime 聚合（B2 Knowledge Graph context 维度）。
- `validate_step` / `ics_provider` / `provider_for` 最终删除评审（零删除纪律退出条件）。
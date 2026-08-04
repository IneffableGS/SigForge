# EP1 Phase 8 Issue Breakdown — real PIT regime label pipeline

> **Status: Draft for Review — v0.1**
> **Date: 2026-08-04**
> **Basis:** `docs/adr/0510-pit-regime-label-pipeline.md` v0.2 Approved（AD-1..AD-8；HR-1/HR-2/HR-3；D1..D8 全部 A；D7 强化）
> **Scope:** DataQuery.since + fg 历史 + 标注管线（日线回放→RegimeEngineV2→regime_label）+ CLI 子命令 + --regime-label-db 注入 + 测试

## 目标
真实 PIT regime label 生产接线：H03/H04/H05 获得可切片验证的真实 label；label 表只含 PIT 校验通过的 label（无 fallback / 无 future 回填 / 无 unknown 条目）；独立 CLI 增量标注；验证判定语义零变化。

## 代码事实（评审依据）

- `DataQuery`（`layer1_data/models.py:23`）：symbol/kind/timeframe/limit，无 since；构造点 7 处（hub.py / topics.py / engine.py / volume_ping_scanner.py）。
- `CcxtOHLCVSource.fetch`（`layer1_data/sources/ohlcv.py:45`）：`fetch_ohlcv(symbol, timeframe, None, limit)`——since 硬编码 None。
- `FearGreedSource`（`layer1_data/sources/social.py`）：`fng/?limit=1` 只拉最新；alternative.me 支持 `?limit=N`（≤365）。
- `NewsArchive.recent`（`layer1_data/news_archive.py:59`）：无 `published_at <= ts` 过滤（v0.1 后置，不实现）。
- `RegimeLabelStore` / `label_regime_from_bars` / `label_provider`（`layer7_evolution/alpha/regime_label.py`，Phase 7 已就绪）。
- `make_validate_hook(label_provider=...)`（`validation_runner.py`）已支持注入；`experiment run` / `sf alpha validate` 未装配。
- RegimeEngineV2（`layer2_forecast/regime_engine_v2.py`）：MarketSnapshot(ohlcv + fear_greed_index) → dominant_regime；fg 缺省 → event_risk=0。

## Issue 拆分（6 issues）

### I1 — DataQuery.since + CcxtOHLCVSource 传参（数据层唯一扩展点）
- `DataQuery` 增加 `since: int | None = None`（ms 时间戳）；`CcxtOHLCVSource.fetch` 传 `query.since` 给 `fetch_ohlcv`。
- 现有 7 处构造点零改动（默认 None → 现状行为）。
- **验收:** 默认 None 时行为与现状逐位一致（回归）；since 传参后拉取窗口正确。

### I2 — FearGreedSource 历史序列
- `FearGreedSource` 支持 `?limit=N`（N<=365）历史拉取；返回序列（date, value）。
- **验收:** limit=1 行为不变（现状）；limit=N 返回 N 条历史；日期降序/升序语义冻结。

### I3 — 标注管线（增量幂等）
- 按日线 OHLCV 回放（`since = ts - lookback_days`，lookback 覆盖 MA20/MA50，如 70 日线）→ 构造 MarketSnapshot（ohlcv 截至 ts + fg(ts)）→ RegimeEngineV2 → dominant_regime → `RegimeLabelStore.upsert(ts, symbol, label, label_version="pit_v1")`。
- **HR-1 / D7 强化**：只用 `data[:ts]`；标注失败不落表；无 fallback / 无 future 回填 / 无 unknown 条目。
- 增量：跳过已有 label_version 的 ts（PRIMARY KEY 幂等）。
- **验收:** 增量幂等（重复执行零新增）；fg 缺失 → event_risk=0（不 fallback）；PIT 窗口断言。

### I4 — CLI `sf alpha regime label`
- 新增子命令：`sf alpha regime label [--symbol] [--since] [--until] [--label-db]`（HR-3：独立 CLI，无调度器）。
- 按 ts 增量标注；失败返回非零退出码 + 已标注 ts 保留。
- **验收:** CLI 端到端（注入/离线测试）；退出码语义；重复执行幂等。

### I5 — CLI/实验注入（--regime-label-db）
- `experiment run` / `sf alpha validate` 增加 `--regime-label-db`；装配 `RegimeLabelStore.label_provider(symbol)` → `make_validate_hook(label_provider=...)`。
- 无该参数 → label_provider=None → 非 all 切片退化（全样本），验证不失败（HR-2）。
- **验收:** 注入后 regime 假设按 label 切片验证；无参数时行为与 Phase 7 一致。

### I6 — 测试矩阵 + 退出门 + 文档
- 测试：I1 回归（7 处构造点零变化）/ I2 fg 历史 / I3 增量幂等 + PIT + 无 fallback / I4 CLI / I5 注入 / 离线退化。
- 既有定向回归（round_validation_hook / regime_sliced_validation / validation_runner / cli_*）。
- B3 退出门 + EP1 生产接线门；Implementation Log + ADR-0510 标记 Implemented。

## 边界断言（L1..L8）

- **L1** `DataQuery.since` 默认 None → 现有调用零变化（7 处构造点回归）。
- **L2** PIT 窗口（HR-1）：标注只用 `data[:ts]`；禁止 `data[ts:]` / `data[:end]`。
- **L3** 无 fallback（D7）：标注失败不落表；表只含真实 PIT label；未知 ts 不存在 → label_provider None → 切片排除。
- **L4** 增量幂等：重复执行零重复写入（PRIMARY KEY (ts, symbol, label_version)）。
- **L5** fg(ts) = 序列中日期 <= ts 的最后一条；fg 缺失 → event_risk=0（不 fallback）。
- **L6** 离线/失败：CLI 非零退出码 + 已标注保留；验证轮不受影响（HR-2）。
- **L7** 判定语义零改动：scorecard / governance / Gate threshold / terminal verdict 不变（HR-2 / ADR-0509 R7）。
- **L8** 无调度器（HR-3）：只实现独立 CLI，不引入定时触发。

## 验收门

- 定向测试全绿：新增标注管线 + 增量幂等 + PIT + 无 fallback + CLI + 注入 + 回归。
- B3 退出门 + EP1 生产接线门全绿。
- 变更面冻结：`layer1_data/models.py`（DataQuery）/ `layer1_data/sources/ohlcv.py` / `layer1_data/sources/social.py` / 新增标注模块（可放 `layer7_evolution/alpha/regime_label.py` 扩展或独立模块）/ `cli/alpha.py` / 测试 / 文档。
- 零判定改动：scorecard / governance / policy / lifecycle / validation_runner 判定路径不变（label_provider 已抽象）。

## 明确不做
- news PIT 查询（`NewsArchive.before`，后置独立子项）。
- 定时/调度标注（HR-3）。
- RegimeEngineV2 算法改动。
- 跨 regime 聚合（B2 KG）。
- fallback label / unknown 条目 / future 回填（D7 强化）。
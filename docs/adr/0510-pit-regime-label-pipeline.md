# ADR-0510: Real PIT Regime Label Pipeline（真实 point-in-time regime label 标注管线）

> **Status: Approved — v0.2**
> **Architecture Freeze: A2 v0.1 · EP1 v0.2**
> **Date: 2026-08-04**
> **Related:** `docs/adr/0509-regime-sliced-validation.md`（AD-1/AD-2/HR-3；label 存储）· `docs/audit/regime-pit-data-probe.md`（P0 探测结论）· `docs/implementation/EP1_Phase7_Implementation_Log.md`（遗留：真实标注管线生产接线）

## Context

EP1 Phase 7 已落地切片机制（`regime_label` 表 + `label_provider` 抽象 + factor/signal 切片 + guardrail 放开），但 **PIT label 尚无真实数据源接线**：`regime_label` 表为空，切片依赖注入 label。H03/H04/H05 虽进入自动验证，实际无 label 可切（无 label_provider 时退化全样本）。

本 ADR 冻结：真实 PIT 标注管线的数据源接线（OHLCV 历史 + fg 历史）、ts 粒度、标注触发与增量策略、CLI/实验注入、离线/失败语义。只冻结架构决策，不描述代码实现。

## Approval Record（v0.1 → v0.2）

**D1–D8 全部 Approved（A 方案）。**

### 硬规则 HR-1 — PIT > 覆盖率
- 历史数据不足时**收缩样本**，不允许未来数据回填。
- 冻结：`label(ts) = f(data[:ts])`；**禁止任何 `data[ts:]` / `data[:end]` 参与标注**（与 ADR-0509 HR-3 一致）。

### 硬规则 HR-2 — Label > Validation
- 标注失败**不改变验证判定逻辑**，只改变可用验证样本集合。
- scorecard / governance / Gate threshold / terminal verdict 语义在任何标注状态下不变（Approval Record / ADR-0509 R7）。

### 硬规则 HR-3 — CLI > Scheduler
- 本阶段只实现**可复用的独立 CLI**；定时调度继续 defer（ADR-0507 AD-3），不提前引入调度器。

### D7 强化 — PIT 数据不可得 ≠ regime 不成立
- 数据缺失时：**不生成任何 fallback label、不用未来数据补齐、不将 unknown 当作某个 regime**。
- `regime_label` 表**只包含实际成功生成且通过 PIT 校验的 label**；未知 ts 在表中**不存在**（label_provider 返回 None → 切片排除）。
- 验证阶段只在**有 label 的时间集合**上进行（ADR-0509 AD-1 收缩）。

## Current Architecture Findings

### F1. OHLCV 历史源可拉但 since 未暴露
- `CcxtOHLCVSource.fetch`（`layer1_data/sources/ohlcv.py:45`）：`fetch_ohlcv(symbol, timeframe, None, limit)`——**since 硬编码 None**，只拉最近 N 根。
- `DataQuery`（`layer1_data/models.py:23`）：无 since 字段；构造点 7 处（hub.py / topics.py / engine.py / volume_ping_scanner.py），加字段默认 None 不影响现有调用。
- ccxt `fetch_ohlcv` 第 3 参数即 since（ms）——扩展点明确。

### F2. fg（fear_greed）只有最新值，无历史接口
- `layer1_data/sources/social.py`：`FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=1"`——`FearGreedSource` 只拉最新 1 条。
- alternative.me fng API 支持 `?limit=N`（最长 365 天历史）——扩展点明确。
- RegimeEngineV2：`fg_extreme = sigmoid(k1*(|fg-50|-35))`，fg 极值驱动 event_risk；缺省时 event_risk=0。

### F3. news 归档无 PIT 查询
- `NewsArchive.recent(symbol, limit)`（`layer1_data/news_archive.py:59`）：`ORDER BY id DESC LIMIT ?`——无 `published_at <= ts` 过滤。PIT news 需新增 `before(symbol, published_at)` 查询（v0.1 后置）。
- RegimeEngineV2：news.urgency 驱动 event_risk（与 fg 二选一取 max）。

### F4. 标注接入点已就绪（Phase 7）
- `RegimeLabelStore`（`layer7_evolution/alpha/regime_label.py`）：`regime_label(ts, symbol, label, label_version, source)` 表 + `upsert/label_for/list_ts/label_map/label_provider`。
- `label_regime_from_bars(ohlcv_bars)`：纯 PIT 标注（输入"截至 ts"窗口，HR-3）。
- `label_provider(ts) -> str | None`：日期粒度归一（`[:10]`），factor/signal 切片共用。
- CLI/实验注入点：`make_validate_hook` 已有 `label_provider` 参数（未从 CLI 装配）。

### F5. 网络与测试约束
- 生产标注需要网络（ccxt binance public + alternative.me）；**测试不得依赖网络**——标注管线测试用注入（已有 `label_regime_from_bars` 纯函数 + `RegimeLabelStore` 内存态）。
- 离线/数据失败不得使验证轮失败（ADR-0509 AD-1 收缩语义 / HR-2）。

## Architectural Decisions（Approved）

### AD-1 — 标注管线 = 按日线 OHLCV 回放 + fg 历史（news 后置）
- 标注 ts 粒度 = **日**（ISO 日期，与 Phase 7 label 粒度一致）；OHLCV timeframe = `1d`。
- 每 ts：构造 MarketSnapshot（ohlcv 窗口截至 ts 的日线 + fg(ts)）→ RegimeEngineV2.assess → dominant_regime → `RegimeLabelStore.upsert(ts, symbol, label, label_version="pit_v1", source="regime_engine_v2")`。
- **HR-3 / HR-1**：ohlcv 窗口尾部 = ts（`data[:ts]`）；`detect_training_regime` 不进入。

### AD-2 — DataQuery 增加 since（OHLCV 历史回放的唯一扩展点）
- `DataQuery` 增加 `since: int | None = None`（ms 时间戳）；`CcxtOHLCVSource.fetch` 传 `query.since` 给 `fetch_ohlcv`。
- 现有 7 处构造点零改动（默认 None → 现状行为）。
- 标注管线按 `since = ts - lookback_days` 拉窗口（lookback 覆盖 MA20/MA50，如 70 日线）。

### AD-3 — fg 历史扩展（alternative.me limit=N）
- `FearGreedSource` 支持历史序列（`?limit=N`，N<=365）；标注管线取"截至 ts 的最新 fg 值"（fg(ts) = 序列中日期 <= ts 的最后一条）。
- 效果：event_risk 可标注（fg 极值）。

### AD-4 — news PIT 后置（v0.1 不做）
- `NewsArchive.before(symbol, published_at)` 为独立子项；v0.1 标注 = ohlcv + fg（event_risk 由 fg 覆盖；news 为增强，后置到有归档数据验证时）。

### AD-5 — 标注触发 = CLI 子命令 + 增量幂等
- 新增 `sf alpha regime label [--symbol] [--since] [--until]`：按 ts 增量标注（跳过已有 label_version 的 ts，幂等 upsert）。
- 增量语义：只标注缺失 ts；重复执行零重复写入（PRIMARY KEY (ts, symbol, label_version) 幂等）。
- 不在 experiment run 内自动标注（编排保持数据无关，B3 边界）；CLI/实验 run 只装配 label_provider。
- **HR-3**：独立 CLI，不引入调度器。

### AD-6 — CLI/实验注入
- `experiment run` / `sf alpha validate` 增加 `--regime-label-db`；`make_validate_hook` 从 `RegimeLabelStore.label_provider(symbol)` 装配 label_provider。
- 无 `--regime-label-db` → label_provider=None → 非 all 切片退化（全样本，ADR-0509 收缩），验证不失败（HR-2）。

### AD-7 — 离线/失败语义：PIT 数据不可得 ≠ regime 不成立
- 标注失败（网络/数据缺失）→ **不落表**（无 fallback / 无 future 回填 / 无 unknown 条目，D7 强化）。
- `regime_label` 表只含真实 PIT label；未知 ts 在表中不存在 → label_provider 返回 None → 切片排除（ADR-0509 AD-1）。
- 标注 CLI 失败仅返回非零退出码 + 已标注 ts 保留；验证轮不受影响（HR-2）。

### AD-8 — 审计与版本
- `label_version="pit_v1"`（算法/输入版本变化时升版本，旧 label 保留可回放）；`source="regime_engine_v2"`。
- fg 数据源 provenance 记入 source 后缀（如 `regime_engine_v2|fng`）——可选，v0.1 用单一 source 标记。

## Alternatives Considered

- **Alt-1 标注管线直连 ccxt（绕过 DataQuery）**：拒绝。绕过统一数据层，hub/cache/fallback 链失效；DataQuery 加 since 影响面小（默认 None）。
- **Alt-2 标注用 4h timeframe（与 factor ts 对齐）**：拒绝。MA20/MA50 语义随 timeframe 漂移，label 粒度与 Phase 7 冻结（日）冲突；日线更稳。
- **Alt-3 experiment run 内自动标注**：拒绝。编排持有数据管线违反 B3 边界（编排不持有持久化路径）；标注是数据准备，独立 CLI（HR-3）。
- **Alt-4 标注失败使轮失败**：拒绝。违反 ADR-0509 收缩语义（无 label → 不切片，不毁轮；HR-2）。
- **Alt-5 全量重标（覆盖同 ts）**：拒绝。破坏审计（label_version 语义）；增量 + 版本化才是可回放真相。
- **Alt-6 fallback label / unknown 条目 / future 回填**：拒绝（D7 强化）。PIT 数据不可得 ≠ regime 不成立；任何 fallback 都会污染切片样本，破坏 PIT 安全边界（HR-1）。

## Consequences

**正向**
- H03/H04/H05（及全部 regime 特定假设）获得真实 PIT label，切片验证真正闭环。
- event_risk 经 fg 极值可标注；OHLCV/fg 双源覆盖 4 类 regime（news 后置增强）。
- 数据层唯一扩展点（DataQuery.since），hub/cache/fallback 语义保留。
- 硬约束固化：PIT 安全（HR-1）、验证判定不变（HR-2）、无调度膨胀（HR-3）。

**成本与风险**
- 网络依赖：标注 CLI 需网络（binance + alternative.me）；测试注入不依赖。
- ccxt `fetch_ohlcv` 的 since 分页：长窗口需分页拉取（日线 70 天 1 页即可）。
- alternative.me fng 历史限 365 天——超出部分 fg 缺省（event_risk 退化为 0，**不生成 fallback**，该 ts 仍以 ohlcv 标注）。
- 标注范围受数据窗口限制：factor panel 若 ts 超出 ohlcv/fg 可得范围 → 无 label → 切片收缩（ADR-0509 AD-1）。

**不扩大范围**
- 不做 news PIT（后置独立子项）。
- 不做调度/定时标注（HR-3 / ADR-0507 AD-3 defer）。
- 不改 RegimeEngineV2 本身（label 算法冻结，仅接线数据）。
- 不改 scorecard / governance / policy / lifecycle。

## Migration Boundary

**范围内（批准后实施）**
1. `DataQuery.since` + `CcxtOHLCVSource` 传参（默认 None，现有调用零变化）。
2. `FearGreedSource` 历史序列（limit=N）。
3. 标注管线：按日线回放 → MarketSnapshot（ohlcv+fg）→ RegimeEngineV2 → RegimeLabelStore.upsert（增量幂等）。
4. CLI `sf alpha regime label` 子命令。
5. `experiment run` / `sf alpha validate` 的 `--regime-label-db` 装配。
6. 测试：标注管线（注入 ohlcv/fg）+ 增量幂等 + CLI + 离线退化（无 fallback / 无 future 回填）。

**范围外（明确不做）**
- news PIT 查询（后置）。
- 定时/调度标注（HR-3）。
- RegimeEngineV2 算法改动。
- scorecard / governance / policy / lifecycle 改动。
- 跨 regime 聚合（B2 KG）。

## Decision Record（v0.1 → v0.2）

- **D1** OHLCV since：**A=`DataQuery.since`（Approved）**；B 拒绝。
- **D2** 标注 timeframe：**A=日线 1d（Approved）**；B 拒绝。
- **D3** fg 历史：**A=扩展 `FearGreedSource` limit=N（Approved）**；B 拒绝。
- **D4** news PIT：**A=后置（Approved）**；B 拒绝。
- **D5** 标注触发：**A=独立 CLI `sf alpha regime label`（Approved）**；B / C 拒绝。
- **D6** 增量：**A=增量幂等（Approved）**；B 拒绝。
- **D7** 离线/失败：**A=不落表 + 切片收缩，验证不失败（Approved，含强化：无 fallback / 无 future 回填 / 无 unknown 条目）**；B 拒绝。
- **D8** CLI 注入：**A=`--regime-label-db` 装配 label_provider（Approved）**；B 拒绝。
- **硬约束**：HR-1 PIT > 覆盖率 / HR-2 Label > Validation / HR-3 CLI > Scheduler 冻结。
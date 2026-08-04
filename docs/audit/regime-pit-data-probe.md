# P0 探测：Regime PIT label 历史数据可得性（EP1 Phase 7）

> **Status:** 探测完成（只读，零业务写入）— 2026-08-04
> **Basis:** `docs/adr/0509-regime-sliced-validation.md` v0.2（AD-1 / HR-3）· `docs/implementation/EP1_Phase7_Implementation_Plan.md` v0.1（P0 前置探测）
> **护栏:** 只检查数据可得性，不创建/修改 regime_label 生产数据；不伪造 PIT label；禁止 `detect_training_regime` 冒充生产 label。

## 探测目标
按任意历史 ts 构造 point-in-time MarketSnapshot（ohlcv 窗口截至 ts + fg/news 该 ts 快照）喂 RegimeEngineV2.assess，评估 PIT regime label 标注的可行性。

## 数据源清单与可得性

### OHLCV 历史 — 部分可得（需扩展）
- `CcxtOHLCVSource.fetch`（`src/sigforge/layer1_data/sources/ohlcv.py:45`）：`fetch_ohlcv(symbol, timeframe, None, limit)`——**since 硬编码为 None，只拉最近 N 根**（limit<=1000）。
- `DataQuery`（`layer1_data/models.py:23`）：无 since 字段。
- ccxt 底层 `fetch_ohlcv` 本身支持 since——**当前封装未暴露**。PIT 标注需扩展 since 支持（按 `since = ts - lookback_bars` 拉窗口）。
- 可行窗口：若 factor panel ts 粒度 4h，500 bar ≈ 83 天。**point-in-time 覆盖范围 = 数据可回放窗口**。

### Funding / OI 历史 — 可得
- `fetch_funding_history_with_source` / `fetch_open_interest_history_with_source`（`layer1_data/sources/funding_history.py`）+ `FeatureStore` 缓存（`data/feature_store/derivatives.db`）。
- `prepare_backtest_derivatives`（`layer1_data/derivative_history.py`）已支持历史回放循环。
- 注：RegimeEngineV2 当前**不消费 funding/OI**（仅 ohlcv + fg + news）——本探测不依赖此项。

### Fear & Greed 历史 — 可得（增强项）
- `coingecko.py` 数据源存在；fg 为每日指数，历史可拉。
- RegimeEngineV2：`fg = snapshot.fear_greed_index; if fg is not None: fg_extreme = ...`——**fg 缺省时 fg_extreme=0**。

### News 历史 — 弱可得
- `NewsArchive`（`layer1_data/news_archive.py`）：`news_archive` 表 + `store / recent(symbol, limit) / count`。
- **`recent` 无 point-in-time 过滤**（只能取最近 N 条，不能按 created_at <= ts 查询）——PIT news 需要扩展查询。
- RegimeEngineV2：news 缺省时 `urgency_score=0`。

## 结论

1. **PIT 标注最小可行集 = 历史 OHLCV 回放**：RegimeEngineV2 在 fg/news 缺省时仍可出 label（`event_risk=0` 降级，trending/ranging/high_volatility 由 vol/MA 决定）。需扩展 OHLCV 源暴露 since。
2. **fg 历史（coingecko）为增强项**：接入后可标注 event_risk（fg 极值）；不接入则 **event_risk 恒 0，无 ts 标为 event_risk**（H05 受限）。
3. **news PIT 查询需扩展**（recent → 按 ts 过滤），v0.1 可后置。
4. **网络依赖**：生产标注需网络（ccxt/coingecko）；**测试不得依赖网络** → 标注管线测试用注入（StaticOHLCVSource / fixture label），生产管线接真实源。
5. **收缩规则（AD-1）**：无真实 PIT label 的 ts 不进 regime 切片；all 不受影响（HR-1）。

## 对 I1 的决策影响
- I1 标注管线 = 按 ts 拉历史 OHLCV 窗口（扩展 since）→ MarketSnapshot(ohlcv=截至 ts 窗口) → RegimeEngineV2.assess → dominant_regime 落 `regime_label` 表。
- v0.1 范围：ohlcv-only 标注（trending / ranging / high_volatility）；fg 增强（event_risk）作为 I1 内独立子项，按接入成本决定；news PIT 后置。
- 标注管线接口对测试注入友好（label_provider 抽象），生产实现可替换。

## 只读声明
本次探测仅阅读源码与接口定义，未创建/修改任何 regime_label 生产数据，未调用网络拉取。
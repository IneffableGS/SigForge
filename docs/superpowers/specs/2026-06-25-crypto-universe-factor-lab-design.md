# Crypto Universe + Factor Lab 设计规格

**日期:** 2026-06-25  
**状态:** Iteration 1 已实现；GP mine + ingest 已产品化  
**前置:** `2026-06-25-crypto-only-roadmap.md`、`2026-06-25-alpha-os-dual-engine-design.md`  
**关联:** `SymbolRegistry`、`layer2_forecast/features.py`、`AlphaDecayMonitor.information_coefficient`

---

## 1. 背景与目标

用户目标（已确认）：

1. **全币种**：覆盖所选交易所上符合条件的全部加密货币（非固定 3–5 个主流币）。
2. **可选单币**：可单独选择「某交易所 + 某一个币」做深分析（保留现有 `analyze` 体验）。
3. **可配置分析策略**：按资金、风险偏好、持仓约束等 **Analysis Profile** 决定扫描深度与因子组合。
4. **因子挖掘**：横截面因子面板、IC/IR、分组收益、衰减与去冗余 — **Crypto 版因子实验室**。

**因子范围 C（全开，分层算力）：**

| 因子族 | 全市场频率 | 说明 |
|--------|------------|------|
| 技术（价量） | 每轮扫描（如 1h / 4h） | 动量、波动、RSI、MA 偏离、量比 |
| 衍生品 | 每轮扫描 | 资金费率、OI 变化、多空比、清算偏置 |
| 链上 | **日频全市场** + Top-K 实时 | 全市场用缓存/代理指标；深分析币拉完整链上 |
| 新闻/叙事 | **日频全市场** + Top-K 实时 | 全市场用 symbol-agnostic 宏观 + 币种标签匹配；Top-K 跑 L3 情绪 |

> **原则：** 不是「每个币跑满 L3.5 LLM 辩论」，而是 **全市场轻量因子 + Top-K 深分析 + 因子挖掘闭环**。

**产品定位调整：**

```
SigForge = Crypto Alpha OS + Universe Scanner + Factor Lab
         （单币深分析 + 全市场因子研究 + live α 验证）
```

**非目标：**

- A 股 / 期货 / 期权
- QuantConnect 级跨资产数据湖与券商生态
- 多租户 SaaS
- 亚秒级 HFT
- 第一版支持 >3 家交易所（Binance 先行，接口预留）

---

## 2. 架构概览

```mermaid
flowchart TB
    subgraph L0[L0 Universe]
        EX[ExchangeSelector]
        FIL[UniverseFilter]
        REG[SymbolRegistry 扩展]
    end

    subgraph Profile[Analysis Profile]
        CTX[user_context 资金/风险/持仓]
        STR[strategy 因子权重/深分析档位]
    end

    subgraph FL[L2.5 Factor Lab]
        COMP[FactorCompute 分批]
        PANEL[(factor_panel SQLite/Parquet)]
        IC[IC / IR / Quintile]
        LB[factor_leaderboard]
    end

    subgraph Route[Analysis Router]
        SINGLE[single → AnalyzeService 满 L1-L4]
        SCAN[universe → 轻扫 + 因子]
        TOPK[Top-K → 深分析]
    end

    subgraph L7[L7 Alpha OS]
        GATE[AlphaGate]
        REP[alpha-report 组合级]
    end

    subgraph L5[L5 Freqtrade]
        FT[动态 pair_whitelist]
    end

    EX --> FIL --> REG
    Profile --> Route
    REG --> COMP --> PANEL --> IC --> LB
    SCAN --> TOPK --> SINGLE
    LB --> GATE --> FT
    TOPK --> REP
```

### 2.1 与现有层边界

| 层 | 保留 | 新增/变更 |
|----|------|-----------|
| L1 | `MarketDataHub`、各 DataKind | `UniverseSnapshotService` 批量 ticker/OHLCV；交易所工厂扩展 |
| L2 | `ForecastEngine`、ml-direction | **不替代**；因子分用于排序，预测用于 Top-K |
| L2.5 | — | **Factor Lab**（本 spec 核心） |
| L3/L3.5 | Research / Scenario | 仅 **Top-K** 或 `profile` 允许时启用 |
| L4 | Council | 单币满血；扫描阶段用 **合成因子分** 代替合议 |
| L5 | FT Bridge | **动态 whitelist** 来自 factor rank |
| L7 | alpha-report、decay | **组合级** IC、因子归因字段 |

---

## 3. L0 Universe — 交易所与币种选择

### 3.1 配置模型

```yaml
universe:
  enabled: true
  exchange: binance              # phase1: binance | phase2: okx, bybit
  market_type: swap              # swap | spot
  quote: USDT
  mode: universe                 # single | universe | watchlist
  symbol: null                   # mode=single 时必填，如 SOL/USDT
  refresh_hours: 6
  filters:
    min_volume_24h_usdt: 5_000_000
    min_listing_days: 7
    exclude_symbols: [USDC/USDT, BUSD/USDT]
    exclude_leverage_tokens: true   # 3L/3S 等
    max_symbols: 250
  storage:
    markets_cache: data/universe/markets_cache.json
    ticker_cache_ttl_sec: 300
```

### 3.2 选择模式语义

| mode | 行为 |
|------|------|
| `single` | 仅 `symbol`；走 `analyze` / UI 深分析页 |
| `watchlist` | `config.symbols` + `watchlist.json` 收藏 |
| `universe` | 过滤器后全市场列表；走 `scan` / Factor Lab |

### 3.3 API / CLI（计划）

| 接口 | 说明 |
|------|------|
| `GET /universe/exchanges` | 已注册交易所与 market_type |
| `GET /universe/symbols?exchange=&search=&limit=` | 分页全市场搜索 |
| `POST /universe/refresh` | 强制刷新 markets + ticker 缓存 |
| `GET /universe/stats` | 过滤后币数、24h 总成交额等 |

```powershell
sig-forge universe list --exchange binance --search SOL
sig-forge universe refresh
sig-forge universe stats
```

### 3.4 UI

- 顶栏：**交易所** 下拉 → **现货/合约** → **搜索框**（单币）
- 模式切换：**单币分析** | **全市场扫描** | **因子实验室**
- 全市场页：表格列 = symbol + 核心因子 + 综合分 + 操作「深分析」

### 3.5 实现要点

- 扩展 `SymbolRegistry`：`exchange` / `market_type` 入参，不仅 Binance swap。
- `ccxt_factory` 按 `universe.exchange` 创建实例（复用 `settings.exchange` 迁移）。
- 限流：批量 ticker 用 `exchange.fetch_tickers()` 一次拉取，避免 per-symbol REST 风暴。

---

## 4. Analysis Profile — 用户情境与策略

### 4.1 配置模型

```yaml
analysis:
  default_profile: universe_momentum
  profiles:
    single_deep:
      mode: single
      deep_analysis: full          # full | lite | factor_only
      scenario_enabled: true
      council_enabled: true

    universe_momentum:
      mode: universe
      deep_analysis: top_k
      top_k: 15
      factor_sets: [technical, derivatives]
      factor_weights:
        momentum_7d: 0.35
        volatility_20d: -0.15
        volume_ratio: 0.25
        funding_zscore: 0.25
      scenario_enabled: false
      council_enabled: false       # 扫描阶段否；Top-K 时 true

    universe_carry:
      mode: universe
      top_k: 10
      factor_sets: [technical, derivatives]
      factor_weights:
        funding_rate: 0.45
        oi_change_24h: 0.30
        momentum_3d: 0.25

    factor_research:
      mode: universe
      deep_analysis: none
      factor_sets: [technical, derivatives, onchain, news]
      ic_enabled: true

    live_alpha:
      mode: watchlist
      deep_analysis: top_k
      top_k: 5
      factor_sets: [technical, derivatives, onchain, news]
      alpha_gate: true

  user_context:
    capital_usdt: 10000
    max_positions: 8
    max_single_weight: 0.15
    risk_level: medium             # low | medium | high
    allow_short: true
    prefer_timeframe: 4h
```

### 4.2 Router 行为

```
resolve_profile(name) → UniverseMode + FactorConfig + DeepConfig

if mode == single:
    AnalyzeService.analyze(symbol, profile=...)

if mode in (universe, watchlist):
    symbols = resolve_universe(...)
    panel = FactorEngine.compute(symbols, profile.factor_sets)
    ranked = FactorEngine.rank(panel, profile.factor_weights)
    if profile.deep_analysis == top_k:
        for sym in ranked[:top_k]:
            AnalyzeService.analyze(sym, profile=..., lite_council=...)
    if profile.ic_enabled:
        FactorICService.run(panel, horizons=...)
```

### 4.3 CLI

```powershell
sig-forge analyze BTC/USDT --profile single_deep
sig-forge scan --profile universe_momentum
sig-forge scan --profile universe_momentum --dry-run   # 仅输出榜单
```

---

## 5. L2.5 Factor Lab — 因子定义（范围 C）

### 5.1 因子注册表（v1）

**技术 `technical`**

| factor_id | 定义 | 输入 |
|-----------|------|------|
| `return_1d` | 1 日收益率 | OHLCV |
| `return_7d` | 7 日收益率 | OHLCV |
| `return_30d` | 30 日收益率 | OHLCV |
| `volatility_20d` | 20 日年化波动 | OHLCV |
| `rsi_14` | RSI(14) | OHLCV |
| `ma_dev_20` | 收盘价相对 MA20 偏离 | OHLCV |
| `volume_ratio` | 当日量 / 20 均量 | OHLCV |
| `volume_rank_cs` | 成交额横截面分位 | ticker |

**衍生品 `derivatives`**

| factor_id | 定义 | 输入 |
|-----------|------|------|
| `funding_rate` | 当前资金费率 | funding |
| `funding_zscore` | 费率相对 30 日 z-score | funding 历史 |
| `oi_change_24h` | 持仓量 24h 变化率 | OI |
| `long_short_ratio` | 多空比偏离 1 | derivatives |
| `liq_bias` | 清算热力偏置（枚举映射数值） | Coinglass |

**链上 `onchain`（C：日频全市场 + Top-K 加深）**

| factor_id | 全市场 | Top-K 加深 |
|-----------|--------|------------|
| `exchange_netflow_proxy` | 日缓存 | 实时 snapshot |
| `active_addresses_proxy` | 日缓存 | 可选 |
| `whale_flow_proxy` | 跳过 | Cryptoquant 若有 Key |

**新闻 `news`（C：日频全市场 + Top-K 加深）**

| factor_id | 全市场 | Top-K 加深 |
|-----------|--------|------------|
| `macro_news_sentiment` | 全局 RSS 宏观情绪（同值广播） | — |
| `symbol_news_count_24h` | 标题币种匹配计数 | L3 细情绪 |
| `symbol_news_sentiment` | 规则/轻量 LLM 批量 | L3 HybridCognition |

### 5.2 计算分层（范围 C 的算力策略）

```mermaid
flowchart LR
    T[每 1h/4h 扫描] --> TECH[technical + derivatives 全 universe]
    D[每日 00:15 UTC] --> ONC[onchain 日频批处理]
    D --> NEWS[news 日频批处理]
    TOP[Top-K 列表] --> DEEP[实时 onchain + L3 新闻]
    TECH --> PANEL[(factor_panel)]
    ONC --> PANEL
    NEWS --> PANEL
    DEEP --> PANEL
```

| 批次 | 触发 | 币数 | 超时预算 |
|------|------|------|----------|
| `scan_fast` | cron / `scan` | ≤ max_symbols | 5–15 min（并行 worker） |
| `scan_daily` | cron | ≤ max_symbols | 30–60 min |
| `deep_enrich` | Top-K 后 | top_k | 每币 30–90s |

**并行度：** `universe.compute_workers: 8`（可配置），CCXT 权重队列防 ban。

### 5.3 因子面板存储

**SQLite 主存（与现有 `data/` 一致）：** `data/factor_panel.db`

```sql
-- factor_values: 长表
CREATE TABLE factor_values (
  ts TEXT NOT NULL,           -- ISO UTC bucket
  exchange TEXT NOT NULL,
  symbol TEXT NOT NULL,
  factor_id TEXT NOT NULL,
  value REAL,
  tier TEXT NOT NULL,         -- fast | daily | deep
  PRIMARY KEY (ts, exchange, symbol, factor_id)
);

-- forward_returns: IC 标签
CREATE TABLE forward_returns (
  ts TEXT NOT NULL,
  exchange TEXT NOT NULL,
  symbol TEXT NOT NULL,
  horizon TEXT NOT NULL,      -- 4h | 1d | 3d
  return_pct REAL,
  PRIMARY KEY (ts, exchange, symbol, horizon)
);

-- factor_ic: 聚合结果
CREATE TABLE factor_ic (
  computed_at TEXT NOT NULL,
  factor_id TEXT NOT NULL,
  horizon TEXT NOT NULL,
  window_days INTEGER NOT NULL,
  ic_mean REAL,
  ic_ir REAL,
  hit_rate REAL,
  sample_n INTEGER,
  PRIMARY KEY (computed_at, factor_id, horizon, window_days)
);
```

可选：大批量导出 Parquet 到 `data/factor_panel/` 供外部分析。

### 5.4 因子挖掘流程

1. **打标签：** 对每个 `(ts, symbol)` 计算 forward return（多 horizon）。
2. **横截面 IC：** 每个 `ts` 上 `corr(factor_value, forward_return)`。
3. **滚动汇总：** `ic_mean`、`ic_ir = mean/std`、|IC| hit rate。
4. **五分位组合：** Q1–Q5 组合收益曲线（多空可选）。
5. **相关矩阵：** 因子间相关 > 0.7 提示冗余。
6. **衰减：** 近 30d vs 前 30d IC 对比（复用 `information_coefficient` 思路）。
7. **输出：** `factor_leaderboard.json` + API + UI 热力表。

### 5.5 CLI

```powershell
sig-forge factor compute --profile factor_research
sig-forge factor ic --horizon 4h --window 30d
sig-forge factor rank --profile universe_momentum --top 30
sig-forge factor report --factor funding_zscore --json
sig-forge factor correlate --window 30d
```

---

## 6. 与 Alpha OS / 执行集成

### 6.1 AlphaGate 扩展

- 扫描阶段：`composite_factor_score` 替代单一 `min_edge_bps` 粗筛。
- Top-K 深分析：仍用现有 `compute_expected_edge_bps` + `min_edge_bps`。
- **组合级：** 新建 `portfolio_alpha` 视图 — 多币加权 excess vs BTC。

### 6.2 Freqtrade 动态 whitelist

```
scan → rank → top_k symbols
→ 写入 data/freqtrade_whitelist.json
→ admin ft-sync-whitelist（或 FT config 热加载文档约定）
→ SignalBridge 仅对 whitelist 内币发信号
```

### 6.3 layer_health 与 Profile

| Profile | layer_health |
|---------|--------------|
| `single_deep` | 严格（现有默认） |
| `universe_momentum` | 扫描阶段 **关闭** require_scenario / require_memory |
| `factor_research` | 仅要求 OHLCV + ticker；衍生品 optional |

新增：`layer_health.profile_overrides` 按 profile 名覆盖。

---

## 7. HTTP API 摘要

| Method | Path | 说明 |
|--------|------|------|
| GET | `/universe/exchanges` | 交易所列表 |
| GET | `/universe/symbols` | 搜索/分页 |
| POST | `/universe/refresh` | 刷新缓存 |
| POST | `/scan` | body: `{ profile, timeframe }` |
| GET | `/factor/rank` | query: profile, top |
| GET | `/factor/ic` | query: factor_id, horizon, window |
| GET | `/factor/report` | 单因子详细报告 |
| POST | `/analyze` | 扩展 `profile` 字段 |

---

## 8. 实施迭代（4 期）

### Iteration 1 — Universe 选择器（2–3 周）

- [ ] `universe` 配置块 + settings 模型
- [ ] `UniverseService`：refresh、filter、stats
- [ ] 扩展 `SymbolRegistry` / `ccxt_factory`
- [ ] API + CLI `universe *`
- [ ] UI：交易所 + 搜索 + 单币/全市场切换

**验收：** Binance USDT swap 过滤后列表可刷新；UI 可选任意单币并 `analyze`。

### Iteration 2 — Factor MVP 技术+衍生品（3–4 周）

- [ ] `FactorRegistry` + `FactorEngine.compute_fast`
- [ ] `factor_panel.db` schema + migration
- [ ] `forward_returns` 标签任务
- [ ] `factor ic` / `factor rank` CLI
- [ ] `scan --profile universe_momentum` 输出榜单

**验收：** 全市场一轮 technical+derivatives < 15min（250 币，8 worker）；IC 报告可生成。

### Iteration 3 — 范围 C：链上 + 新闻 + Profile Router（3–4 周）

- [ ] `scan_daily` 链上/新闻日频批处理
- [ ] Top-K `deep_enrich` 接 L3 + onchain 实时
- [ ] `AnalysisProfile` + Router 接入 `analyze` / `scan` / `watch`
- [ ] `layer_health.profile_overrides`
- [ ] UI 因子实验室页（榜单 + IC 表）

**验收：** `factor_research` profile 四族因子均有值；Top-K 深分析与单币 `single_deep` 结果可对比。

### Iteration 4 — 交易闭环（3–4 周）

- [ ] `factor rank` → AlphaGate → FT whitelist 同步
- [ ] 组合级 `alpha-report` 字段
- [ ] `live_alpha` profile + testnet soak 文档
- [ ] 云 cron：`universe refresh` → `factor compute` → `scan` → `fill-ingest`

**验收：** testnet 多币（≤ max_positions）自动轮动；alpha-report 含组合 excess。

---

## 9. 云资源与成本（范围 C）

| 档位 | 规格 | 用途 |
|------|------|------|
| 扫描机 | 8C16G, 100GB | fast scan + daily batch |
| 可选 GPU | 按小时 | **不用于**因子 MVP；仅 Kronos 训练 |
| OpenAI | 按量 | 新闻因子日频 batch + Top-K L3 |

**降本开关：**

```yaml
factor_lab:
  news:
    llm_batch_enabled: true
    llm_top_k_only: true      # true 时全市场仅用规则情绪
  onchain:
    daily_only: true
```

---

## 10. 风险与约束

1. **幸存者偏差：** 新上币过滤 `min_listing_days`。
2. **流动性：** `min_volume_24h_usdt` 强制；小币因子 IC 可能过拟合。
3. **API 限流：** 必须 ticker 批量 + worker 池 + 退避。
4. **新闻因子：** 全局宏观因子对全市场同值，仅适合 beta；alpha 靠 `symbol_news_*`。
5. **链上延迟：** 日频因子不适合超短线 profile；`universe_momentum` 4h 不依赖实时 whale。
6. **不保证盈利：** Factor Lab 产出研究指标，live 验证仍走 Alpha OS 门槛。

---

## 11. Spec 自检

| 检查项 | 状态 |
|--------|------|
| 范围 C 四族因子均有定义 | ✅ |
| 全市场 vs Top-K 算力分层 | ✅ |
| 单币选择与全市场不冲突 | ✅ |
| 与现有 L1–L7 边界清晰 | ✅ |
| 非目标明确 | ✅ |
| 无占位符 TBD 阻塞 I1 | ✅ |

---

## 12. 审阅后下一步

1. 用户审阅本 spec，确认或标注修改。
2. 调用 **writing-plans** 生成 `docs/superpowers/plans/2026-06-25-crypto-universe-factor-lab.md` 四期任务拆解。
3. 更新 `2026-06-25-crypto-only-roadmap.md` 中「轻量 3–5 币」为 Universe + Factor Lab 引用。

---

## 附录 A：与聚宽因子研究对照

| 聚宽 | SigForge Factor Lab |
|------|---------------------|
| `get_factor_values` | `factor compute` + panel DB |
| `factor_analyse` | `factor ic` + quintile |
| 股票池 | `universe.filters` |
| 行业中性 | v2：`neutralize_by`（如 BTC 相关性） |
| 模拟盘 | Freqtrade testnet + live_alpha |

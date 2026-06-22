# SigForge 多样数据源扩展设计（阶段 1）

**日期**: 2026-06-22  
**状态**: 已实现（阶段 1 + 阶段 2）  
**范围**: 链上 / 衍生品补充 / 宏观情绪 / 多链 DeFi — 薄实现（每类有真实字段，可 Fallback）

## 背景与目标

SigForge 定位为**分析为主的加密货币趋势判断**。L1 合约行情（Binance USDT-M 永续）已较完整，但链上、衍生品补充、宏观与 DeFi 仍多为占位或重复拉取 CoinGecko。

**用户确认约束**：

- 预算：**freemium**（免费为主，关键能力通过可选 API Key 解锁）
- 分阶段：**阶段 1 四类各接一层薄实现**；阶段 2 再加深
- **必须接入 Coinglass**（`COINGLASS_API_KEY`）
- **DeFi 关注多链**：至少 Ethereum、Solana，可配置扩展
- 架构方案：**新增 DataKind + Fallback + 结构化字段**（方案 A）

## 非目标（阶段 1）

- Glassnode 全量指标、清算热力图 model2/3、期权 IV 曲面
- 多所 funding 对比、Twitter/Reddit 实时爬虫
- 链上地址级鲸鱼追踪
- 新交易所 / 非 Binance 行情主源

---

## 架构概览

```
register_binance_futures_sources()
  ├─ (现有) OHLCV / FUNDING / OI / ORDERBOOK / TICK / SOCIAL / NEWS
  ├─ ONCHAIN  = Fallback([CoinglassOnChainSource, DerivedOnChainSource])
  ├─ DERIVATIVES = Fallback([CoinglassDerivativesSource, BinanceDerivativesSource])
  ├─ DEFI     = DefiLlamaSource
  └─ MACRO    = EnhancedMacroSource  (去重 dominance，保留市值字段)
```

**原则**：

1. 分析命令始终走 `data_market_mode: mainnet`（方案 A 不变）
2. 每个 `DataKind` 仍只注册一个 Hub 入口（Fallback 包装多源）
3. Coinglass 无 Key 或限流时，ONCHAIN/DERIVATIVES 降级到 Derived / Binance 公开端点
4. DeFi 走 DefiLlama 公开 API，无需 Key

---

## DataKind 与数据契约

### 新增 `DataKind`

| DataKind | 值 | 说明 |
|----------|-----|------|
| `DERIVATIVES` | `derivatives` | 合约市场结构补充（非 Binance 已拉的 funding/OI） |
| `DEFI` | `defi` | 多链 DeFi / 稳定币宏观 |

### `MarketSnapshot` 扩展

```python
derivatives: dict | None = None   # DerivativesMetrics 薄契约
defi: dict | None = None          # DefiMetrics 薄契约
# onchain / macro 保持 dict，但字段规范化（见下）
```

### 结构化字段（阶段 1 薄契约）

#### `OnChainMetrics`（`snapshot.onchain`）

| 字段 | 来源 | 说明 |
|------|------|------|
| `status` | — | `available` / `partial` / `fetch_failed` / `placeholder` |
| `btc_dominance_pct` | Derived / 从 MACRO 去重后仅保留一处 | float |
| `exchange_balance_change_24h_usd` | Coinglass `/api/exchange/balance/list` 聚合 | 交易所余额 24h 变化代理 |
| `exchange_netflow_proxy` | Coinglass net position / balance 衍生 | 净流入代理（有 Key 时） |
| `whale_activity` | 薄规则 | `accumulating` / `distributing` / `neutral`（基于 netflow 符号） |
| `source` | — | 实际命中的 source_id |

**无 Coinglass Key**：`status=partial`，仅 `btc_dominance_pct` + `whale_activity=neutral`。

#### `DerivativesMetrics`（`snapshot.derivatives`）

| 字段 | Coinglass 端点 | Binance Fallback |
|------|----------------|------------------|
| `long_short_ratio` | `/api/futures/global-long-short-account-ratio/history` 最新 | `/futures/data/globalLongShortAccountRatio` |
| `top_trader_long_short_ratio` | `/api/futures/top-long-short-account-ratio/history` 最新 | `/futures/data/topLongShortAccountRatio` |
| `taker_buy_sell_ratio` | `/api/futures/taker-buy-sell-volume/exchange-list` | `/futures/data/takerlongshortRatio` |
| `liquidation_24h_usd` | `/api/futures/liquidation/aggregated-history` 24h 合计 | `null`（无 Key 且无 Binance 等价时） |
| `liquidation_long_usd` / `liquidation_short_usd` | 同上拆分 | `null` |
| `source` | — | — |

**Symbol 映射**：`BTC/USDT` → Coinglass `symbol=BTC`；Binance `BTCUSDT`。

#### `DefiMetrics`（`snapshot.defi`）

| 字段 | DefiLlama | 说明 |
|------|-----------|------|
| `status` | — | `available` / `fetch_failed` |
| `stablecoin_mcap_usd` | `stablecoins.llama.fi/stablecoins` 总流通 | 全局稳定币市值 |
| `stablecoin_change_7d_pct` | 同上 7d 变化 | 可选薄字段 |
| `chains` | `api.llama.fi/v2/chains` | **按配置链过滤** |
| `chains.<id>.tvl_usd` | per chain | 如 `ethereum`, `solana` |
| `chains.<id>.tvl_change_7d_pct` | 历史端点或 chains 列表衍生 | 7d TVL 变化 |
| `source` | — | `defillama` |

**默认链列表**（`config/sigforge.yaml`）：

```yaml
defi_chains:
  - ethereum
  - solana
  - arbitrum   # 可选第三链，薄实现一并带上
```

链 ID 与 DefiLlama `gecko_id` / `name` 映射表内置在 `DefiLlamaSource`（`ethereum`→`Ethereum`, `solana`→`Solana`）。

#### `MacroMetrics`（`snapshot.macro` 增强）

| 字段 | 来源 |
|------|------|
| `total_market_cap_usd` | CoinGecko global |
| `market_cap_change_24h_pct` | CoinGecko global |
| `btc_dominance_pct` | **移除**（避免与 onchain 重复；改由 onchain 或 MACRO 单一出口，推荐 onchain 保留 dominance） |
| `usd_strength_proxy` | 阶段 1 可选：Frankfurter/EURUSD 倒数或跳过 |
| `status` | `available` / `fetch_failed` |

**去重规则**：`GlobalMacroSource` 不再写 `btc_dominance_pct`；dominance 仅 `onchain` 块展示。

---

## Coinglass 集成

### 配置

```yaml
# config/sigforge.yaml
data_providers:
  coinglass_enabled: true
  defi_enabled: true
  derivatives_extra_enabled: true

defi_chains:
  - ethereum
  - solana
  - arbitrum
```

```env
# .env
COINGLASS_API_KEY=your_key_here
```

`EnvSettings` 扩展：`coinglass_api_key: str = ""`（`env_prefix` 可用独立 `COINGLASS_` 或并入 `SigForgeSettings` 从 env 读取）。

### 共享客户端

`src/sigforge/layer1_data/sources/coinglass/client.py`

- Base URL: `https://open-api-v4.coinglass.com`
- Header: `CG-API-KEY: <key>`
- 统一：超时 15s、429/5xx 抛错供 Fallback 捕获、symbol 规范化
- 无 Key：`CoinglassOnChainSource` / `CoinglassDerivativesSource.fetch` 返回 `{"status": "fetch_failed", "reason": "missing_api_key"}`

### 源拆分

| 类 | DataKind | 职责 |
|----|----------|------|
| `CoinglassOnChainSource` | ONCHAIN | exchange balance + net position 薄聚合 |
| `CoinglassDerivativesSource` | DERIVATIVES | 清算 + 多空比 + taker 比 |

每个类单次 snapshot 内 **最多 3 个 HTTP 请求**（阶段 1 控制延迟）；可并行 `asyncio.gather`。

### 速率与缓存

- Hub 现有 `MarketDataCache` 按 `kind:symbol:limit` 缓存
- Coinglass 类 TTL 建议 **120s**（与 `data_cache_ttl_sec` 对齐）
- 质量块标记 `partial` 当 Coinglass 失败但 Fallback 有数据

---

## Binance 公开 Fallback（衍生品）

`BinanceDerivativesSource` — 无 Key 时保证 DERIVATIVES 块非空：

- `GET /futures/data/globalLongShortAccountRatio`
- `GET /futures/data/topLongShortAccountRatio`
- `GET /futures/data/takerlongshortRatio`

参数：`symbol=BTCUSDT`, `period=1h`, `limit=1`（取最新）。

---

## DefiLlama 多链

`DefiLlamaSource`：

1. `GET https://stablecoins.llama.fi/stablecoins` → 总稳定币市值
2. `GET https://api.llama.fi/v2/chains` → 过滤 `defi_chains` 配置项
3. 可选：`GET https://api.llama.fi/v2/historicalChainTvl/{ChainName}` 取 7d TVL 变化（阶段 1 若超时则仅 `tvl_usd`）

**与交易标的关系**：DeFi 块为**宏观结构上下文**，不强制 `query.symbol` 映射到单链；报告展示 Ethereum + Solana 等配置链摘要。

---

## 注册与 Factory

`registry.py` — `register_binance_futures_sources()` 追加：

```python
hub.register(FallbackDataSource(
    [CoinglassOnChainSource(api_key), DerivedOnChainSource()],
    source_id="fallback_onchain",
    data_kind=DataKind.ONCHAIN,
))
hub.register(FallbackDataSource(
    [CoinglassDerivativesSource(api_key), BinanceDerivativesSource()],
    source_id="fallback_derivatives",
    data_kind=DataKind.DERIVATIVES,
))
if settings.data_providers.defi_enabled:
    hub.register(DefiLlamaSource(chains=settings.defi_chains))
hub.register(EnhancedMacroSource())  # 替换 GlobalMacroSource
```

`build_paper_app(static_data=True)` 注册 `StaticDerivativesSource`、`StaticDefiSource`（含 eth/sol 假数据）。

`register_ccxt_sources` / spot profile **同步注册**相同扩展（分析主网逻辑不变）。

---

## Hub 变更

`hub.get_snapshot()` 增加：

```python
derivatives = await fetch DERIVATIVES
defi = await fetch DEFI
```

写入 `MarketSnapshot`；`metadata.sources` 记录各块 source_id 与 latency。

---

## 数据质量（`quality.py`）

扩展 `_BLOCK_WEIGHTS`：

| 块 | 权重 |
|----|------|
| onchain | 8 |
| derivatives | 8 |
| defi | 6 |
| macro | 6 |

新增状态：

- `partial`：Fallback 命中或 Coinglass 部分字段缺失
- dominance 重复不再双重计分

---

## L4 消费与报告

### Agent

| Agent | 变更 |
|-------|------|
| `OnChainAgent` | 读 `exchange_netflow_proxy`、`whale_activity` 生成 bias；`partial` 降置信度 |
| `MacroAgent` | 读增强 macro，不再读 dominance |
| **新增 `DerivativesAgent`** | 清算不对称 + 多空比极端 → 风险/偏向 |
| **新增 `DefiAgent`** | 稳定币扩张 + ETH/SOL TVL 趋势 → 流动性环境 |

`DecisionOrchestrator` 并行调用新 Agent（与现有 analyst 并列）。

### 报告

`DataPerspective` 增加：

- `derivatives_long_short_ratio`, `liquidation_24h_usd`
- `defi_stablecoin_mcap`, `defi_eth_tvl`, `defi_sol_tvl`（薄字段展平）
- `onchain_netflow_proxy`, `whale_activity`

`ReportRenderer` §2 数据视角 增加「衍生品结构」「多链 DeFi」「链上资金流」子行。

---

## 文件级改动清单

| 路径 | 动作 |
|------|------|
| `layer1_data/models.py` | +`DERIVATIVES`, `DEFI`；Snapshot 字段；可选 Pydantic 子模型 |
| `layer1_data/sources/coinglass/client.py` | 新建 |
| `layer1_data/sources/coinglass/onchain.py` | 新建 |
| `layer1_data/sources/coinglass/derivatives.py` | 新建 |
| `layer1_data/sources/binance_derivatives.py` | 新建 Fallback |
| `layer1_data/sources/defillama.py` | 新建 |
| `layer1_data/sources/onchain.py` | Derived 保留；dominance only |
| `layer1_data/sources/macro_market.py` | EnhancedMacro 去重 |
| `layer1_data/sources/static_alt_data.py` | 新建 static derivatives/defi |
| `layer1_data/sources/registry.py` | 注册 Fallback 链 |
| `layer1_data/hub.py` | 拉取新 kind |
| `layer1_data/quality.py` | 新块 + partial |
| `core/config/settings.py` | `DataProvidersSettings`, `defi_chains` |
| `config/sigforge.yaml` | 配置项 |
| `application/factory.py` | static 源 + env 传 key |
| `layer4_decision/agents/analysts.py` | 增强 OnChain + 新 Agents |
| `layer4_decision/orchestrator.py` | 注册新 Agent |
| `layer4_decision/reports/schema.py` | 新字段 |
| `layer4_decision/reports/builder.py` | 映射 snapshot |
| `layer4_decision/reports/renderer.py` | Markdown 行 |
| `tests/test_coinglass_sources.py` | mock HTTP |
| `tests/test_defillama_source.py` | mock 多链 |
| `tests/test_diverse_data_hub.py` | snapshot 集成 |
| `tests/test_data_market_mode.py` | 断言新 kind 注册 |

---

## 错误处理

| 场景 | 行为 |
|------|------|
| 无 `COINGLASS_API_KEY` | Coinglass 源 fail → Fallback；报告标注 `coinglass: skipped` |
| Coinglass 429 | 记录 `last_errors`，Fallback |
| DefiLlama 超时 | `defi.status=fetch_failed`，质量降分，不中断 snapshot |
| Binance Fallback 失败 | `derivatives=null`，Agent 跳过 |
| 全失败 | Hub `_fetch_or_empty` 返回 null + error meta |

---

## 测试策略

1. **单元**：Coinglass client mock（Key 有/无）、DefiLlama 过滤 ethereum/solana、Binance derivatives 解析
2. **Fallback**：Coinglass 抛错 → Binance 命中；无 Key → Derived onchain
3. **Hub 集成**：注册后 snapshot 含四块新 metadata
4. **L4**：OnChainAgent 在 `whale_activity=distributing` 时 bias 偏空
5. **报告**：renderer 输出含「多链 DeFi」行

**不依赖真实 API Key 的 CI**：全部 httpx mock；可选 `pytest -m live` 手动冒烟。

---

## 阶段 2 预留（不在本次实现）

- ~~Coinglass 清算热力图、ETF flow、Hyperliquid whale alert~~ ✅ 已实现
- ~~Glassnode 免费档地址指标~~ ✅ 已实现（需 `GLASSNODE_API_KEY`）
- ~~FRED DXY / 美债实际接入~~ ✅ 已实现（`FRED_API_KEY`；无 Key 时 Frankfurter USD 代理）
- ~~`defi_chains` 动态按 `symbol` 选链~~ ✅ 已实现（`defi_symbol_aware`）

### 阶段 2 补充说明

- **链上合并**：`MergedOnChainSource` 合并 Glassnode + Coinglass + Derived
- **宏观**：`EnhancedMacroSource` 替代 `GlobalMacroSource`
- **环境变量**：`GLASSNODE_API_KEY`、`FRED_API_KEY`（与 `COINGLASS_API_KEY` 并列）

---

## 验收标准（阶段 1）

1. 配置 `COINGLASS_API_KEY` 后，`sig-forge analyze BTC/USDT` 报告含：链上净流入代理、清算 24h、多空比
2. 无 Key 时报告仍含 Binance 多空比 + Derived dominance，且不崩溃
3. 报告 DeFi 段展示 **Ethereum + Solana**（及配置的第三链）TVL 与稳定币总市值
4. `pytest` 全绿，新增测试 ≥ 15 例
5. 数据质量分数反映 `partial` / 缺失块

---

## Spec 自检

- [x] 无 TBD 占位
- [x] Coinglass + 多链 DeFi 已写入需求
- [x] 与方案 A（mainnet 分析）一致
- [x] 范围适合单次 implementation plan（约 15–20 文件）
- [x] dominance 去重规则已明确

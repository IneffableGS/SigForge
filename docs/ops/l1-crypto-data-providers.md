# L1 Crypto 数据加深 — Provider / Degraded 运维说明

对应规格：历史设计稿已于 `2026-10` 归档至 tag `pre-refactor-baseline`，现行数据清单见 [data-inventory.md](data-inventory.md)。

全部数据需求、采集任务与时间点、第三方 API 评估见 [数据清单](data-inventory.md)。

## 密钥与配置

| Provider | 配置 / 环境变量 | 无 Key / 无 URL 时 |
|----------|-----------------|-------------------|
| Coinglass 清算 | `COINGLASS_API_KEY` + `data_providers.coinglass_enabled` | `liquidation_*` 可为 null；`liquidation_heatmap_bias` 仍可由 Binance LS 推导，`status=degraded` |
| Coinalyze 清算 | `COINALYZE_API_KEY` + `liquidation_feed.coinalyze_enabled` | 免费 REST `/liquidation-history`；映射 `BTC/USDT` → `BTCUSDT_PERP.A` |
| Binance WS rollup | `liquidation_feed.binance_ws_enabled`（无 Key） | `!forceOrder@arr` 实时汇总至 `data/liquidation_rollup.db`；同所山寨币覆盖最全 |
| Xoomar 市场清算 | `liquidation_feed.xoomar_enabled`（无 Key） | **全市场** 24h 清算宏观上下文（`market_liquidation_*`），非单币 |
| ETF flow | `data_providers.etf_flow`（`url` / `api_key` / `provider`） | `etf_flow_24h_usd=None`，`etf_flow_status=degraded` — **不会**回退 Static 150M |
| Santiment | `SANTIMENT_API_KEY` + `data_providers.santiment` | 无 Key / 无缓存 → onchain/social 跳过 Santiment；Free 计划常见 ~30d lag，仅旁证 |
| CryptoQuant netflow | `CRYPTOQUANT_API_KEY` + onchain providers 含 `cryptoquant` | 无 CQ 时：mempool 高手续费压力 → 有符号 `exchange_netflow_proxy` + `netflow_quality=proxy` + `status=degraded`；无任何链上方向信号时 `netflow_quality=unavailable`（不编造美元净流） |
| DefiLlama 稳定币 | 无需 Key | 优先日窗；否则 `stablecoin_change_24h_pct ≈ 7d/7` 并标 `degraded` |
| FRED | `FRED_API_KEY` | 宏观走 Frankfurter 等降级 |

`sf admin doctor` 的 `data_providers` 块会报告 `coinglass` / `etf_flow` / `santiment` / `cryptoquant` / `fred` / `onchain_stack`。

## ETF provider 说明

截至实现时，**无稳定免 Key 的公开 JSON ETF 流 API**（SoSoValue / Coinglass 等需 Key）。生产路径使用 `EtfFlowSource`（可 mock 的 httpx 解析器）：配置 `etf_flow.url` 后拉取 JSON；失败返回 None + degraded。`StaticDerivativesSource` 仅用于 `static_data` / 测试 Hub。

### Farside sync 调度

免 Key 主路径：用 CLI 抓取 Farside HTML 表并写入本地缓存，供 `EtfFlowSource` 读取。

```powershell
sf admin etf-sync-farside
sf admin etf-sync-farside --asset btc
sf admin etf-sync-farside --json
# 或: powershell -File scripts/etf_farside_sync.ps1
```

- **调度**：Task Scheduler / cron 建议每天在**美东收盘后**跑 1–2 次（表更新滞后于盘中）。
- **落盘**：`data/{data_providers.etf_flow.dir}/{{btc,eth,sol,hype}}.json`（默认 `data/etf_flow/`）。
- **单位**：Farside 表为 US$ millions；写入前 × `1_000_000` → `etf_flow_24h_usd`。
- **映射**：`BTC/*`→`btc.json`，`ETH/*`→`eth.json`，`SOL/*`→`sol.json`，`HYPE/*`→`hype.json`（Hyperliquid ETF）；其他 symbol 无映射 → degraded。
- **失败策略**：单资产失败不覆盖 last-good；CLI 仅在**全部**请求资产成功时 exit 0。`max_age_days`（默认 3）过期 → `status=degraded` 仍可带 last-good 数值。

### Santiment sync 调度

需 Key：CLI 拉 GraphQL 指标写入本地缓存；analyze 热路径只读磁盘（不打 SanAPI）。

```powershell
sf admin santiment-sync
sf admin santiment-sync --slug bitcoin
sf admin santiment-sync --json
```

- **密钥**：`.env` 中 `SANTIMENT_API_KEY`；缺失时 CLI exit 1。
- **配置**：`data_providers.santiment`（`enabled` / `cache_dir` / `slugs` / `metrics` / `max_lag_days_for_primary` / `lag_confidence_floor`）。
- **落盘**：`data/{cache_dir}/{slug}/{metric}.json`（默认 `data/santiment/`）。
- **默认 slug**：`bitcoin` / `ethereum` / `solana`；默认 metrics：`exchange_inflow` / `exchange_outflow` / `whale_transaction_volume_100k_usd_to_inf` / `social_volume_total`。
- **lag**：Free 计划常滞后约 30 天；`lag_days > max_lag_days_for_primary` 时不当主净流；L4 用 `lag_confidence_floor` 折权。
- **失败策略**：单 slug×metric 失败不覆盖 last-good；CLI 汇总 ok/fail，有 fail 则 exit 1。
- **doctor**：`santiment: {enabled, configured, cache_files}`。

## 生产 vs Static

- 主网 diverse registry：`DerivativesStackSource`（+ 可选 ETF）
- `static_data=True` 纸交易 / 单测：可注册 Static 假数据

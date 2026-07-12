# L1 Crypto 数据加深 — Provider / Degraded 运维说明

对应规格：[L1 crypto data deepen design](../superpowers/specs/2026-07-12-l1-crypto-data-deepen-design.md)

## 密钥与配置

| Provider | 配置 / 环境变量 | 无 Key / 无 URL 时 |
|----------|-----------------|-------------------|
| Coinglass 清算 | `COINGLASS_API_KEY` + `data_providers.coinglass_enabled` | `liquidation_*` 可为 null；`liquidation_heatmap_bias` 仍可由 Binance LS 推导，`status=degraded` |
| Coinalyze 清算 | `COINALYZE_API_KEY` + `liquidation_feed.coinalyze_enabled` | 免费 REST `/liquidation-history`；映射 `BTC/USDT` → `BTCUSDT_PERP.A` |
| Binance WS rollup | `liquidation_feed.binance_ws_enabled`（无 Key） | `!forceOrder@arr` 实时汇总至 `data/liquidation_rollup.db`；同所山寨币覆盖最全 |
| Xoomar 市场清算 | `liquidation_feed.xoomar_enabled`（无 Key） | **全市场** 24h 清算宏观上下文（`market_liquidation_*`），非单币 |
| ETF flow | `data_providers.etf_flow`（`url` / `api_key` / `provider`） | `etf_flow_24h_usd=None`，`etf_flow_status=degraded` — **不会**回退 Static 150M |
| CryptoQuant netflow | `CRYPTOQUANT_API_KEY` + onchain providers 含 `cryptoquant` | 无 CQ 时：mempool 高手续费压力 → 有符号 `exchange_netflow_proxy` + `netflow_quality=proxy` + `status=degraded`；无任何链上方向信号时 `netflow_quality=unavailable`（不编造美元净流） |
| DefiLlama 稳定币 | 无需 Key | 优先日窗；否则 `stablecoin_change_24h_pct ≈ 7d/7` 并标 `degraded` |
| FRED | `FRED_API_KEY` | 宏观走 Frankfurter 等降级 |

`sig-forge admin doctor` 的 `data_providers` 块会报告 `coinglass` / `etf_flow` / `cryptoquant` / `fred` / `onchain_stack`。

## ETF provider 说明

截至实现时，**无稳定免 Key 的公开 JSON ETF 流 API**（SoSoValue / Coinglass 等需 Key）。生产路径使用 `EtfFlowSource`（可 mock 的 httpx 解析器）：配置 `etf_flow.url` 后拉取 JSON；失败返回 None + degraded。`StaticDerivativesSource` 仅用于 `static_data` / 测试 Hub。

## 生产 vs Static

- 主网 diverse registry：`DerivativesStackSource`（+ 可选 ETF）
- `static_data=True` 纸交易 / 单测：可注册 Static 假数据

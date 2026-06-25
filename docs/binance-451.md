# Binance HTTP 451 与行情不可用

部分地区访问 Binance 公开 API 会返回 **HTTP 451**（Unavailable For Legal Reasons），导致 OHLCV 为空。

## SigForge 行为

1. **多源 fallback**：期货公开 API → 现货公开 API → CCXT 期货 → CCXT 现货
2. **统一守卫**：K 线数 `< min_ohlcv_bars` 时 `analyze` / `trade` 返回错误，**不会**在空行情下给出交易方向
3. **诊断**：`sig-forge doctor --market-data BTC/USDT`

## 处理建议

| 场景 | 做法 |
|------|------|
| 开发/测试 | `build_app(..., static_data=True)` 或 paper 模式 |
| 生产 | VPN/代理至可访问 Binance 的区域，或部署在境外 VPS |
| 仅回测 | 使用本地 OHLCV 文件 / `forecast-train` 缓存 |

配置项：`config/sigforge.yaml` → `min_ohlcv_bars: 10`

# TimesFM / macro-timesfm 可选宏观预测

SigForge 的 `macro-timesfm` 模型读取 L1 宏观字段（FRED / CoinGecko 风格），预测 crypto 风险偏好与方向。

## 默认行为（无需安装）

未安装 Google TimesFM 时，模型使用 **macro_heuristic**：

- `market_cap_change_24h_pct` — 全市场市值变化
- `dxy_index` / `usd_strength_proxy` — 美元强弱
- `treasury_10y_yield_pct` — 10 年期美债收益率
- `vix` / `vix_proxy` — 波动率偏好

输出写入 ensemble 的 `direction_prob`、`forecast_path`、`quantiles`。

## 配置

`config/sigforge.yaml`:

```yaml
forecast:
  models:
    - heuristic
    - structural
    - macro-timesfm
    - kronos-small
```

确保 `data_providers.fred_enabled: true` 且 `.env` 中有 `FRED_API_KEY`（宏观数据更完整）。

## 可选：Google TimesFM

若已安装 [timesfm](https://github.com/google-research/timesfm) 包，模型会自动尝试 `engine: timesfm`；失败则回退 `macro_heuristic`。

```bash
pip install timesfm
```

> TimesFM 体积与依赖较大，建议在具备 GPU 的环境单独验证；SigForge 不强制该依赖。

## 与 Kronos 的分工

| 模型 | 输入 | 预测对象 |
|------|------|----------|
| `kronos-small` | 单标的 OHLCV | 短中期 K 线路径 |
| `macro-timesfm` | 宏观序列 / 宏观快照 | 风险偏好、大方向 |

## 验证

```bash
sig-forge analyze BTC/USDT          # model_health 中查看 macro-timesfm
sig-forge forecast-walkforward BTC/USDT --bars 200 --json
```

# 预测模型占位插槽（未来扩展）

`layer2_forecast/models/placeholders.py` 中的模型 **故意保留**，作为未来接入点，**默认不进入生产 registry**。

| model_id | 类 | 状态 | 计划 |
|----------|-----|------|------|
| `chronos` | `ChronosForecastModel` | placeholder | Amazon Chronos 时序基座 |
| `timesfm` | `TimesFMForecastModel` | placeholder | 与 `macro-timesfm` 分工前先保留 ID |
| `timegpt` | `TimeGPTForecastModel` | placeholder | Nixtla TimeGPT 实验 |

启用方式（未来）：

1. 在 `registry.py` 增加真实 adapter（非 heuristic 包装）
2. 在 `config/sigforge.yaml` 的 `forecast.models` 列表中加入对应 ID
3. 更新 `docs/forecast/` 部署说明

当前生产 ensemble 见 `config/sigforge.yaml`：`heuristic`、`structural`、`macro-timesfm`、`kronos-small`。

`model_health` 中 `fallback` 表示该模型未成功推理，且可能被 ensemble 去重剔除。

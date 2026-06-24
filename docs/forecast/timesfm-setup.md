# TimesFM / macro-timesfm 可选宏观预测

SigForge 的 `macro-timesfm` 模型在 OHLCV 足够长时优先走 **Google TimesFM 2.5** 真推理。

## 安装

```bash
pip install sigforge[timesfm]
# 或
pip install "timesfm[torch]>=2.0.0"
```

首次推理会从 HuggingFace 下载 `google/timesfm-2.5-200m-pytorch`（约 200M 参数，建议 ≥8GB 可用内存）。

## 配置

`config/sigforge.yaml`:

```yaml
forecast:
  models:
    - macro-timesfm
  timesfm:
    enabled: true
    repo_id: google/timesfm-2.5-200m-pytorch
    max_context: 1024
    max_horizon: 256
```

## 行为

- 成功时 `details.engine` 为 `timesfm-2.5`
- 未安装 / 加载失败 / 内存不足时回退 `heuristic_fallback`，并在 `timesfm_error` 中记录原因
- `doctor --model-health-runtime` 的 `forecast_runtime` 会显示各模型 `ok` / `fallback`

## 验证

```bash
sig-forge admin doctor --model-health-runtime
sig-forge analyze BTC/USDT
```

在 analyze 输出的 `model_health` 中查看 `macro-timesfm` 是否为 `ok`。

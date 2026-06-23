# Plan A — 预测层渐进增强

**日期**: 2026-06-22  
**状态**: 已全部实现  

## 目标

在保留 L1–L7 分层前提下强化 L2：新闻进预测特征、宏观时序腿、历史表现加权 ensemble、Kronos 输出补全。

## 变更摘要

### P2 — 新闻进 L2
- `layer2_forecast/news_features.py`：标题关键词 → `news_signal` / `urgency`
- `features.py` / `StructuralForecastModel`：新闻权重 15%

### P1 — 宏观腿 macro-timesfm
- `models/macro.py`：`MacroTimesFmModel` 读取 `snapshot.macro`（FRED 风格字段）
- 可选 `timesfm` 包；默认 `macro_heuristic` fallback
- `config/sigforge.yaml` models 增加 `macro-timesfm`

### P0 — 动态 ensemble
- `ForecastStore.model_performance` 表 + `model_weights()`
- `ForecastEngine.set_model_weights()` + `_weight_for()`
- `factory._apply_forecast_weights()` 启动时加载历史权重

### Kronos
- 成功推理时输出 `direction_prob`、`forecast_path`、`quantiles`

## 验证

```bash
pytest -q   # 201 passed
```

## 后续（未在本轮）

- ~~FinGPT/LLM 深度消息面（当前仍为关键词）~~ → 已实现 `news_llm.py` + `forecast.news.llm_enabled`
- ~~TimesFM 真实推理部署文档~~ → `docs/forecast/timesfm-setup.md`
- ~~预测 walk-forward 批量 CLI~~ → `sig-forge forecast-walkforward`

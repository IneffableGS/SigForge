# L7 进化与模型重训运维

## 信号结果评估

```bash
sig-forge outcomes --paper
sig-forge forecast-eval --paper
```

## 自动重训检查

```bash
sig-forge forecast-retrain-check --paper --min-evaluated 50 --accuracy-threshold 0.52
sig-forge forecast-retrain BTC/USDT --bars 300
```

## L7 权重更新

`EvolutionService` 在收到 `OUTCOME` 事件后：

1. `TradeEvaluator` 评估交易结果
2. `RuleBasedReflection` 写入 L6 记忆
3. `RegimeWeightOptimizer` 提议 `sigforge_regime_weights.yaml` 调整（默认 dry-run）

PM 在每次决策前调用 `refresh_weights()`，写入配置后下一轮 analyze 即生效。

## 生产建议

- 定期 cron：`forecast-retrain-check` + `outcomes`
- 监控 `GET /metrics` 与 `GET /signals/summary`
- 权重变更前备份 `config/sigforge_regime_weights.yaml`

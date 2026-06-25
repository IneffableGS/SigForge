# Alpha OS Iteration 3 — 完成项

**日期:** 2026-06-25  
**状态:** 已实现

## 交付

1. **AlphaDecayMonitor IC 模式** — `decay_metric: ic|hit_rate`，Pearson IC 作为 decay 指标
2. **Benchmark vs buy-hold** — `alpha/benchmark.py`，alpha-report 含 excess_alpha_bps
3. **Docker Compose Freqtrade** — `--profile freqtrade`，共享 `./data` bridge
4. **Web UI Alpha 面板** — `GET /alpha/report`、`GET /alpha/execution-gap`，`/ui/` 展示

## 配置

```yaml
alpha:
  decay_metric: ic          # 或 hit_rate
  benchmark: btc_buy_hold     # eth_buy_hold | zero
```

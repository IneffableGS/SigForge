# Changelog

## 0.6.0 (unreleased)

### P0 — 执行闭环
- 平空（buy 平仓）、空头加仓、减仓、反手（REVERSE）
- 主网模式 `build_live_app()` / `--live` / API `mode=live`
- 交易确认 API：`GET /trade/pending`、`POST /trade/confirm`、`POST /trade/reject`
- CLI：`trade-confirm`、`positions`
- Web UI 持仓与待确认面板

### P1 — 决策增强
- PM ATR 自适应止损/止盈
- L2 forecast 接入辩论 net 分数
- Walk-forward 基线对比（momentum / buy-hold）

### P2 — 基础设施
- `docker-compose.yml`（含 news + prediction extras）
- `docs/platform-arm.md`、`docs/binance-451.md`

### P3 — 产品化
- 告警历史 API `GET /alerts/history`
- Watch 飞书推送支持 `close` / `reduce`
- 多交易所执行基础（`exchange: okx` via ccxt）

### P4 — L7 闭环
- PM 每次决策前 `refresh_weights()` 读取 L7 更新
- `docs/l7-retrain.md` 运维文档

### P5 — 工程化
- CLI 交易子命令（confirm / positions）
- API 与 OMS 测试覆盖扩展

## 0.6.1 (unreleased)

### 12 项缺口修复
- P1: ml-direction 无 artifact 时自动 bootstrap 训练
- P2: CoinGecko + OKX OHLCV fallback；`data_proxy` 配置
- P3: L6 memory 读回注入 L4 决策链
- P4: `execution.auto_confirm_modes`（默认 paper 自动确认）
- P5: L7 `optimizer_min_trades` + factory 传递 `optimizer_dry_run`
- P6: Kronos/TimesFM 缺依赖时不注册（默认 disabled）
- P7: PM `reverse` 决策 + Supervisor 映射
- P8: Scenario 默认 `run_only_when_news: false`
- P9: L1 OKX ccxt 行情源
- P10: 成交记录 + `GET /pnl/summary` + Web 盈亏面板
- P11: `event_market_enabled: true` 默认接入 analyze
- P12: ARM 平台 memory 自动降级 fake embedding

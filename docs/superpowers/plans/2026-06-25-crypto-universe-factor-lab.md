# Crypto Universe + Factor Lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or executing-plans task-by-task.

**Goal:** 全币种 Universe 选择、Analysis Profile 路由、Factor Lab（C 四族因子）与 Alpha OS 交易闭环。

**Architecture:** L0 Universe → L2.5 Factor Lab → Profile Router → 现有 L1–L7；单币满血 analyze，全市场轻量因子 + Top-K 深分析。

**Tech Stack:** Python 3.11, Pydantic, FastAPI, SQLite factor_panel, CCXT, existing SigForge layers.

---

## Iteration 1 — Universe 选择器

- [x] Plan document
- [x] `universe` settings + `config/sigforge.yaml`
- [x] `layer0_universe/` service, filters, schema
- [x] `ccxt_factory.create_market_data_exchange`
- [x] Extend `SymbolRegistry`
- [x] CLI `universe list|refresh|stats`
- [x] API `/universe/*`
- [x] UI exchange/mode/search
- [x] Tests `test_universe_*.py`

## Iteration 2 — Factor MVP

- [x] `factor_panel.db` schema
- [x] `FactorRegistry` technical + derivatives
- [x] `factor compute|ic|rank` CLI
- [x] `scan --profile universe_momentum`

## Iteration 3 — 范围 C 加深

- [x] onchain/news daily batch
- [x] Analysis Profile Router
- [x] UI factor lab page

## Iteration 4 — 交易闭环

- [x] FT dynamic whitelist
- [x] Portfolio alpha-report

## Iteration 5 — Factor Research（PR-1 后端）

- [x] `research.py` quintile / correlate / decay / report
- [x] CLI `factor report|correlate|leaderboard`
- [x] `factor_leaderboard.json` 导出
- [x] API + UI drill-down（PR-2）

## Iteration 6 — P1 运营深化

- [x] 组合回测 MVP (`factor portfolio-backtest`)
- [x] 自动化调度脚本 + cron 文档
- [x] alpha-report 样本进度 + 飞书推送
- [x] 五分位时序 + IC 热力图 API/UI

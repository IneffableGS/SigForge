# 开仓提醒 · 多币种 · K 线周期切换 — 设计规格

**日期:** 2026-06-24  
**状态:** 已批准  
**关联:** `sig-forge analyze`, Feishu 应用机器人, FastAPI

---

## 1. 背景与目标

SigForge 当前以 CLI + FastAPI 提供 `analyze` / `brief` 分析，飞书推送完整 Markdown 报告。用户需要：

1. **开仓提醒** — 做多/做空信号触发飞书精简卡片，含合理分析与理由  
2. **多币种浏览** — 配置 watchlist + 交易所 USDT 列表搜索/临时添加  
3. **K 线周期快捷切换** — 预设周期切换后指标与分析联动更新（Web debounce 2s 自动重分析）

**交付形态（已确认）：**

- CLI/API 扩展为共用核心  
- **Web 仪表盘**为主交互界面（K 线 + 周期 Tab + 币种列表）  
- **Textual TUI**为终端轻量替代  
- **飞书**仅推送开仓提醒精简卡片（完整 report 仍走 `analyze --push`）

---

## 2. 非目标

- 不在本阶段实现自动下单（提醒 ≠ 执行）  
- 不替换现有完整 Feishu 分析报告  
- 不构建独立 React SPA 构建链（Web 用 FastAPI 托管静态页 + Lightweight Charts）  
- 不实现自定义任意周期输入（仅预设 1m/5m/15m/1h/4h/1d）

---

## 3. 架构概览

```
┌─────────────┐  ┌─────────────┐  ┌──────────────┐
│ Web Dashboard│  │ Textual TUI │  │ sig-forge watch│
└──────┬──────┘  └──────┬──────┘  └───────┬──────┘
       │                │                  │
       └────────────────┼──────────────────┘
                        ▼
              ┌─────────────────┐
              │   FastAPI       │
              │ /analyze        │
              │ /ohlcv          │
              │ /symbols        │
              │ /markets        │
              └────────┬────────┘
                       ▼
       ┌───────────────────────────────────┐
       │ AnalyzeService (timeframe param)    │
       │ AlertEngine + WatchService          │
       │ SymbolRegistry                      │
       └───────────────────────────────────┘
                       │
                       ▼
              Feishu 开仓卡片（精简）
```

---

## 4. 功能规格

### 4.1 开仓提醒（AlertEngine）

**触发条件（全部满足）：**

| 条件 | 说明 |
|------|------|
| `decision.action` | `open_long` 或 `open_short` |
| Risk 批准 | `TradeIntent` 已生成且无 supervisor 阻断错误 |
| 置信度 | `report.core_conclusion.confidence >= alerts.min_confidence` |
| 方向变化 | 相对上次状态：从 `hold`/neutral 变为 long/short 方向 |
| 冷却 | 同 `(symbol, timeframe)` 在 `cooldown_minutes` 内不重复推送 |

**推送内容（飞书 interactive 卡片）：**

- 标题：`🟢 做多提醒` / `🔴 做空提醒` + symbol + timeframe  
- 置信度、Regime、当前价  
- 支撑/阻力/失效条件（来自 `WatchPlan`）  
- 理由：CIO one_liner + 委员会主要分歧摘要  
- 底部：`trace_id`；可选 Web 链接 `http://localhost:8000/ui?symbol=...&tf=...`

**状态持久化：** `data/alert_state.json` — 每 `(symbol, timeframe)` 存上次 `action`、`bias`、`pushed_at`。

### 4.2 多币种（SymbolRegistry）

- **默认列表：** `config/sigforge.yaml` → `symbols`  
- **交易所列表：** `GET /markets?quote=USDT&search=&limit=50` — Binance Vision/CCXT，缓存 1h（`data/markets_cache.json`）  
- **用户收藏：** `data/watchlist.json` — `{ "favorites": ["SOL/USDT", ...] }`  
- **合并 API：** `GET /symbols` 返回 `{ watchlist, favorites, active }`

### 4.3 K 线周期（TimeframeContext）

**预设：** `1m`, `5m`, `15m`, `1h`, `4h`, `1d`

**传播路径：**

1. `AnalyzeService.analyze(symbol, timeframe=...)` → `SnapshotQuery.timeframe`  
2. L1 OHLCV / funding OI period 映射（已有 `normalize_oi_period`）  
3. L2 指标与 forecast：`horizon` 可按周期缩放（`scale_horizon_for_timeframe()`）  
4. Report metadata 标注 `timeframe`  
5. CLI：`sig-forge analyze BTC/USDT --timeframe 15m`  
6. API：`AnalyzeRequest.timeframe: str = "1h"`  
7. Web：周期 Tab → debounce 2000ms → `POST /analyze` + `GET /ohlcv`

**Horizon 缩放规则：**

| timeframe | default_horizon 乘数 | 说明 |
|-----------|---------------------|------|
| 1m | 0.25 | 更短预测窗口 |
| 5m | 0.5 | |
| 15m | 0.75 | |
| 1h | 1.0 | 基准 |
| 4h | 1.5 | |
| 1d | 2.0 | |

实现为 `resolve_horizon(base_horizon, timeframe) -> int`，最小 1，最大 48。

### 4.4 CLI 命令

```powershell
sig-forge analyze BTC/USDT --timeframe 15m [--push]   # 完整报告
sig-forge watch [--symbols BTC/USDT,ETH/USDT] [--timeframe 1h] [--push] [--once]
sig-forge alert-test BTC/USDT --timeframe 1h --push   # 强制格式化测试卡片（忽略冷却）
sig-forge symbols [--search sol]                       # 列出 watchlist + 搜索 markets
```

### 4.5 API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/analyze` | 增加 `timeframe`, `push_alert`（仅 alert 卡片） |
| GET | `/ohlcv?symbol=&timeframe=&limit=` | K 线 JSON 供 Web 图表 |
| GET | `/symbols` | watchlist + favorites |
| GET | `/markets?quote=USDT&search=&limit=` | 交易所列表 |
| POST | `/symbols/favorite` | body: `{ "symbol": "SOL/USDT", "add": true }` |
| POST | `/watch/once` | 单次扫描 watchlist 并评估提醒 |

### 4.6 Web 仪表盘（P2）

- 路径：`GET /ui/` → 静态 `src/sigforge/ui/static/index.html`  
- 库：TradingView Lightweight Charts（CDN）  
- 布局：左币种列表 | 中 K 线 | 右分析面板（bias、RSI、forecast、watch plan）  
- 顶栏：周期 Tab + 当前 symbol  
- debounce 2s 自动重分析

### 4.7 Textual TUI（P3）

- 命令：`sig-forge dashboard`  
- 快捷键：`1/5/15/h/4/d` 切换周期，`/` 搜索币种，`r` 刷新分析  
- 调用本地 API 或直接 `AnalyzeService`（同逻辑）

---

## 5. 配置

```yaml
# config/sigforge.yaml 新增/扩展
symbols:
  - BTC/USDT
  - ETH/USDT

alerts:
  enabled: true
  min_confidence: 0.60
  poll_interval_sec: 300
  cooldown_minutes: 30
  push_channel: feishu_app

ui:
  timeframes: [1m, 5m, 15m, 1h, 4h, 1d]
  debounce_ms: 2000
  web_enabled: true
```

对应 `AlertSettings`, `UiSettings` in `settings.py`。

---

## 6. 分期交付

| 阶段 | 交付物 | 验收标准 |
|------|--------|----------|
| **P1** | timeframe 全链路、AlertEngine、watch CLI、API、飞书开仓卡片 | `sig-forge watch --once --push` 在 mock 决策下推送卡片；`analyze -t 15m` 报告含 15m |
| **P2** | Web `/ui/` 仪表盘 | 浏览器切换币种/周期，K 线与分析联动 |
| **P3** | TUI + markets 搜索 + favorites | `sig-forge dashboard` 可用；`GET /markets` 返回列表 |

---

## 7. 测试策略

- 单元：`AlertEngine.should_push()` — 冷却、方向变化、置信度阈值  
- 单元：`resolve_horizon()` — 各周期缩放  
- 单元：`SymbolRegistry.merge()` — watchlist + favorites  
- 集成：`AnalyzeService.analyze(timeframe="15m")` — snapshot.timeframe 正确  
- 集成：Feishu alert card builder — mock httpx  
- E2E（可选）：`watch --once` 静态数据模式

---

## 8. 风险与缓解

| 风险 | 缓解 |
|------|------|
| Binance 451 导致 watch 批量失败 | 沿用 vision OHLCV fallback；watch 单 symbol 失败不中断整批 |
| 频繁 analyze 耗 API/CPU | cooldown + poll_interval 可配置；Web debounce |
| 飞书卡片 4000 字限制 | alert 卡片专用精简模板，非完整 markdown |
| timeframe 与 forecast 语义不一致 | report 明确标注 timeframe + horizon 实际 bar 数 |

---

## 9. 批准记录

- 2026-06-24：用户确认方案 A（API 核心 + 轻量 Web + TUI），分期 P1→P2→P3，飞书仅开仓提醒。

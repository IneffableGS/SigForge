# SigForge Workflow 双轨真值对照设计（方案 2）

**日期:** 2026-07-12  
**状态:** 已实现  
**前置:** Workflow YAML DAG、纸交易 UX、OpsGate 已落地  
**用户确认:** 对照 AnalyzeService 决策输出（A）+ 节点接近满血验收（C）+ 不含 OpsGate/live 副作用（A）+ 节点对齐与 compare 方案 2

---

## 1. 背景与目标

`analyze`（`AnalyzeService`）与 `workflow run`（YAML DAG）双轨并存。workflow 更薄：缺 enrich、multi-horizon、layer_health 等，且无自动对照工具。

**目标：**

1. 将 workflow **决策段**语义对齐 AnalyzeService（共享实现，防漂移）  
2. 提供 `workflow compare analyze`，对关键决策字段做 diff 验收  
3. workflow 仍不 publish live intent；bridge 仅 paper/shadow  

**非目标：** analyze 主路径改为默认 YAML；workflow 接入 OpsGate 软拦 / TRADE_INTENT bus；浮点比特级恒等；CI 强制联网实盘 compare。

### 成功标准

1. 同配置下，mock/static 场景 compare 关键决策字段匹配（容差内）  
2. 真跑路径：fetch enrich / forecast（含 multi-horizon 开关）/ research / scenario / council 与 analyze 共用逻辑  
3. `workflow compare analyze --symbol ...` 输出 matches + diffs；exit 0/1 有意义  
4. 现有 analyze / workflow / paper 测试回归绿  
5. 文档列出已知允许差异（若有）

---

## 2. 架构

```mermaid
flowchart TB
  subgraph Shared["共享决策能力"]
    F[prepare_snapshot]
    P[forecast]
    S[scenario]
    R[research]
    C[council no-publish]
    G[alpha_gate]
  end

  Analyze[AnalyzeService]
  WF[workflow nodes]
  Cmp[workflow compare]

  Analyze --> Shared
  WF --> Shared
  Analyze --> Cmp
  WF --> Cmp
  WF --> BP[bridge_paper]
  Analyze --> Ops[OpsGate / intent / stores]
```

| 原则 | 落法 |
|------|------|
| 单源决策逻辑 | 抽共享模块；AnalyzeService 与 nodes 同调 |
| compare | 同 symbol/tf/profile；优先共享 snapshot |
| 安全 | `publish_intent=False`；禁止 bridge live |
| 允许差 | 文档化；默认仍报告 diff |

---

## 3. 对齐清单与 compare 契约

### 决策段对齐

| 步骤 | 对齐内容 |
|------|----------|
| fetch | min_bars、market_type、meta（data_market_mode / execution_mode） |
| enrich | 衍生品历史 / news LLM / 事件市场（随 runtime flags） |
| layer_health | 与 analyze 一致或文档注明 |
| forecast | regime router、multi-horizon（若开启） |
| scenario | profile / YAML enabled 语义对齐 |
| research | 同引擎调用 |
| council | 同输入；强制 no-publish |
| alpha_gate | edge/regime；profile 因子分尽力对齐 |
| OpsGate / bus / stores | **仅 analyze** |
| bridge_paper | 仅 workflow；compare 可忽略 |

### 共享模块（拟）

`application/decision_pipeline.py`（或等价）：

- `prepare_snapshot(...)`  
- `run_forecast(...)` / `run_scenario(...)` / `run_research(...)`  
- `run_council(..., publish=False, publish_intent=False)`  
- `run_alpha_gate(...)`  

AnalyzeService 逐步改调；workflow nodes 同调。

### CLI

```text
sig-forge workflow compare analyze --symbol BTC/USDT [-t 1h] [--profile ...] [--json] [--tol-confidence 0.05]
```

**CompareSnapshot 字段：**  
`forecast.trend/confidence/horizon`，`research.sentiment_score/confidence`，`decision.action/confidence`，`regime`，`gate.allowed/reason`。

分类全等；confidence 绝对差 ≤ tol → `matches`。  
exit 0 = match；1 = diff。

---

## 4. 数据流与错误

### 对齐后单次路径

```
shared decision steps
  → analyze: OpsGate / intent / stores / report
  → workflow: bridge_paper
```

### compare

```
shared prepare_snapshot（优先）
  → analyze 决策段 vs workflow 决策段
  → diff → CLI/JSON/exit
```

| 情况 | 行为 |
|------|------|
| 一侧失败 | matches=false + error diff |
| dry-run | 不支持完整 compare（或仅拓扑） |
| live bridge | 拒绝 |

---

## 5. 测试计划

1. `prepare_snapshot` 与 analyze 标志一致（mock）  
2. static/mock 下 forecast/council 关键字段一致  
3. compare：对齐 fixture → exit 0；故意 diff → exit 1  
4. workflow / analyze / paper 回归  

---

## 6. 实现分期

| 步 | 内容 |
|----|------|
| 1 | 抽 `prepare_snapshot`；fetch 节点 + AnalyzeService 改调 |
| 2 | forecast/scenario/research/council/alpha_gate 对齐 |
| 3 | `workflow compare` + CompareSnapshot |
| 4 | 已知差文档；规格已实现；回归 |

---

## 7. 风险

- 抽共享可能触碰 AnalyzeService 大文件 → 小步改调 + 回归  
- 实盘两次拉取仍可能 jitter → compare 优先共享 snapshot；CI 用 mock  
- 「满血」期望管理：不含 OpsGate/live，文档写清  

---

## 8. 五线位置

①②③ 已完成。本规格为 **④**。其后：⑤ JSON Agent/Tool 增强。

---

## 9. 审批记录

| 项 | 确认 |
|----|------|
| 对照 A + 满血 C + 边界无 OpsGate/live | 用户 |
| 方案 2 | 用户 |
| §1–§3 | 可以 |

---

## 10. 已知允许差异（实现记录）

| 项 | 说明 |
|----|------|
| `research_sentiment` | **精确匹配**（非 confidence 容差字段）；`forecast_confidence` / `research_confidence` / `decision_confidence` 才适用 `--tol-confidence` |
| compare「analyze」侧 | 调用 `decision_pipeline` 共享步骤（`collect_pipeline_compare_snapshot`），**非**完整 `AnalyzeService.analyze`：不含 publish intent、OpsGate、TRADE_INTENT bus、evaluation/signal stores、layer_health 后置校验 |
| workflow 路径 | 不含 OpsGate / live publish；`bridge_paper` 仅在 `workflow run` 全图执行，compare 跳过 |
| 对照方式 | 两侧共用一次 `prepare_snapshot`；决策段经共享函数 vs workflow 节点分别产出 `CompareSnapshot` 再 diff |
| CLI | `sig-forge workflow compare analyze --symbol ...`；exit 0 = match，1 = diff |

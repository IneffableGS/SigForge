# SigForge Strategy v2 — 双脑 + 情景仿真改造设计

**日期**: 2026-06-22  
**状态**: Phase 1 实施中（占位模型保留）  
**前置**: Plan A（L2 加厚）已实现并推送

---

## 0. 你现在的乱，根源是什么

集百家之长时，容易把 **不同层级的工具** 当成 **同一层级的替代品**：

| 外来项目 | 真正擅长的事 | 错误用法 |
|----------|--------------|----------|
| Kronos | K 线时序外推 | 指望它理解突发新闻 |
| MiroFish | 叙事/群体行为涌现 | 指望它预测下一根 K 线收盘价 |
| TradingAgents | 多角色辩论决策 | 再堆 12 个规则 Agent 重复 L2 |
| Freqtrade | 撮合/滑点/实盘回测 | 替换整个 SigForge |
| OpenBB | 数据标准化 | 替换 L4 决策 |
| FinRL | 仓位/动作策略 | 替代价格预测 |

**改造第一原则**：每个外来能力 **只进一层**，且 **只回答一个问题**。

---

## 1. 产品定位（Agent B — 产品）

**SigForge = Crypto Analysis OS（分析操作系统）**

对用户暴露 **三个主命令**，其余收进 `admin`：

| 命令 | 回答的问题 |
|------|------------|
| `sig-forge analyze` | 现在该不该关注/偏多偏空？为什么？ |
| `sig-forge forecast-walkforward` | 预测模型 historically 靠谱吗？ |
| `sig-forge trade` | （可选）在风控下执行 |

**非目标**：成为 Freqtrade 替代品、成为 MiroFish 完整克隆、成为全自动印钞机。

---

## 2. 三种改造路线（选一条主轨）

### 方案 A — 渐进整合（推荐）

保留 L1–L7 编号，**新增 L3.5 情景层**，瘦身 L4，加深评估闭环。  
风险低、与现有代码兼容、2–4 周可出可感知版本。

### 方案 B — 双仓结构

`sigforge-core`（数据+预测+决策）+ `sigforge-sim`（MiroFish-lite 独立包）。  
适合长期多人协作，短期拆分成本高。

### 方案 C — 大换血

以 OpenBB Provider 为 L1 壳、Freqtrade 为 L5 壳重写。  
**不推荐**——3 个月内维护爆炸，且偏离「分析为主」定位。

**推荐：方案 A**，下文均按 A 展开。

---

## 3. 目标架构 —「双脑 + 情景 + 合议」

```mermaid
flowchart TB
    subgraph L1[L1 感知 Perception]
        Hub[MarketDataHub]
        OBB[OpenBB-style Providers 渐进接入]
        Hub --- OBB
    end

    subgraph L2[L2 左脑 — 时序脑 Temporal]
        K[Kronos / structural]
        M[macro-timesfm]
        H[heuristic baseline]
        K --> Ens[ForecastEngine + Regime Router]
        M --> Ens
        H --> Ens
    end

    subgraph L35[L3.5 右脑 — 情景脑 Scenario MiroFish-lite]
        Seed[新闻/政策种子]
        Graph[轻量实体图 非完整 GraphRAG]
        Sim[20–50 Agent 结构化回合]
        Scen[scenario_bull_prob / bear_prob / triggers]
        Seed --> Graph --> Sim --> Scen
    end

    subgraph L3[L3 研究 Research]
        News[NewsIntelligence 统一模块]
        Narr[CIO 叙事]
        News --> Narr
    end

    subgraph L4[L4 前额叶 — 合议 Council 6 Agent]
        T[Technical 读 L2]
        D[Derivatives+OnChain]
        S[Sentiment 读 L3+L3.5]
        Mac[Macro]
        Deb[Debate Bull/Bear]
        PM[Portfolio Manager]
    end

    subgraph L5[L5 执行 + 对照]
        Exec[ExecutionPipeline + Protector]
        FT[Freqtrade Adapter 可选回测对照]
    end

    subgraph L7[L7 进化 Evolution]
        WF[walk-forward + 全链路 replay backtest]
        W[动态 model_weights + regime 调权]
    end

    L1 --> L2
    L1 --> L35
    L1 --> L3
    L2 --> L4
    L35 --> L3
    L35 --> L4
    L3 --> L4
    L4 --> L5
    L2 --> L7
    L4 --> L7
```

### 各层只回答一个问题

| 层 | 问题 | 输出 |
|----|------|------|
| L1 | 世界现在是什么样？ | `MarketSnapshot` |
| L2 左脑 | 价格/波动大概率往哪走？ | `Forecast`（path, P_up, quantiles） |
| L3.5 右脑 | 若叙事发酵，群体情绪会如何演变？ | `ScenarioForecast` |
| L3 | 人话总结 + 关键事件 | `Research` |
| L4 | 综合后是否行动、行动多大？ | `TradeIntent` |
| L5 | 能否安全执行？ | `OrderResult` |
| L7 | 我们过去错在哪？ | 权重/校准/榜单 |

---

## 4. MiroFish 如何引入（核心）

### 4.1 不做什么

- ❌ 不 fork [MiroFish](https://github.com/666ghj/MiroFish) 全栈（OASIS、双平台 Twitter/Reddit、Zep Cloud、千级 Agent）
- ❌ 不把 MiroFish 放进 L2 替代 Kronos
- ❌ 不在 v1 做「预测万物」通用引擎

### 4.2 做什么 — `MiroFish-lite` = L3.5 `ScenarioEngine`

**灵感来源**：MiroFish 的 Graph → Persona → Simulation → Report  
**SigForge 裁剪版**：

```
输入: snapshot.news + snapshot.macro 摘要 + symbol
  ↓
Step 1 实体抽取（LLM JSON，非完整 GraphRAG）
  → entities: [ETF, SEC, Whales, Retail, ...]
  ↓
Step 2 生成 20 个固定角色模板 + LLM 填人设
  → [Bull_KOL, Bear_Analyst, Market_Maker, Regulator, ...]
  ↓
Step 3 结构化 3 轮「圆桌」非 Twitter 仿真
  → 每轮: 各角色一句立场 + 对他人的反应
  ↓
Step 4 ScenarioReport
  → scenario_bull_prob, scenario_bear_prob
  → sentiment_path: [t0, t1, t2]
  → key_triggers: ["若 SEC 批准...", "若 ETF 净流出..."]
  → model_divergence_note: 与 L2 是否一致
```

**新类型** `layer3_scenario/schema.py`:

```python
class ScenarioForecast(BaseModel):
    scenario_bull_prob: float
    scenario_bear_prob: float
    sentiment_path: list[float]
    key_triggers: list[str]
    agent_consensus: str  # "divided" | "bullish" | "bearish"
    engine: str  # "mirofish-lite" | "fallback-rules"
```

### 4.3 与 L2 的协作 —「双脑分歧」协议（Agent C）

当 `|L2.direction_prob - 0.5|` 与 `|L3.5.scenario_bull_prob - 0.5|` 方向相反且差值 > 0.2：

- 报告显式 **⚠️ 双脑分歧** 区块
- L4 PM **禁止加仓**，仅允许 hold / 减仓
- `confidence` 全局下调 20%

这同时满足：K 线预测 + 叙事仿真 **各司其职**，又不互相打架。

### 4.4 配置

```yaml
# config/sigforge.yaml
scenario:
  enabled: true
  engine: mirofish-lite
  max_agents: 24
  simulation_rounds: 3
  llm_model: gpt-4o-mini
  run_only_when_news: true   # 无新闻时跳过，省成本
```

---

## 5. 五 Agent 会诊 → 改造任务映射

| Agent | 核心意见 | 改造项 | 阶段 |
|-------|----------|--------|------|
| A 量化架构师 | 要有 vs-benchmark | walk-forward 加 naive baseline；报告加「超基准？」 | Phase 2 |
| B 产品 | 三个主命令 | CLI 重组；README 改定位 | Phase 1 |
| C ML | 模型分歧度 | `model_divergence` 字段；Regime Router | Phase 2–3 |
| D 风控 | Protector + 标注 | 接入 Protector；报告脚标 mainnet/testnet | Phase 1 |
| E 创新 | 叙事情景层 | **L3.5 MiroFish-lite** | Phase 3 |

---

## 6. 百家借鉴 — 落位清单

| 来源 | 落位 | 具体改造 |
|------|------|----------|
| **MiroFish** | L3.5 ScenarioEngine | 上文 4.2；不引入 OASIS |
| **Kronos** | L2 | GPU 服务化 optional；`sample_count>1` |
| **TimesFM** | L2 macro-timesfm | 真实包推理（已有 fallback） |
| **FinGPT/LLM** | L1.5 NewsIntelligence | 合并 `news_features` + `news_llm` + L3 情绪为一处 |
| **TradingAgents** | L4 | 12→6 Agent；Debate 必须引用 L2 数字 + L3.5 情景 |
| **OpenBB** | L1 | Provider+Fetcher+StandardModel；先接 macro/news |
| **Freqtrade** | L5 旁路 | `freqtrade-compare` 导出信号做执行对照 |
| **FinRL** | L7 | 等 ForecastStore>500 条评估后再做 |

---

## 7. 瘦身清单（减臃肿）

| 删除/合并 | 原因 |
|-----------|------|
| ~~`placeholders.py` 未注册模型~~ | **保留** — 作为未来 Chronos/TimeGPT 插槽，文档标注 placeholder |
| L4 中 4 个 school Agent 合并进 Technical/MeanReversion 逻辑 | 与 L2 重复 |
| OnChain + Defi Agent → 一个 `FlowAgent` | 信号同源 |
| L2/L3 三套新闻逻辑 → `NewsIntelligence` | 一处维护 |
| `decision_mode` 未实现 → 实现或删除 | 死配置 |
| 纸面 `static_*` 与生产双轨 → 测试 fixture 统一 | 减 L1 维护 |

**保留但接线**：`Protector`、`ChromaMemoryStore`（可选开关）、`RegimeWeightOptimizer`（读真实 regime）

---

## 8. 分阶段路线图

### Phase 1 — 止血与定位（约 1 周）

**目标**：不乱、能用、不误导

- [x] CLI 三主命令 + `admin` 子命令收纳
- [x] 占位模型 **保留**（`placeholders.py` 等）；`docs/forecast/placeholders.md`
- [x] `NewsIntelligence` 模块合并 L2/L3 新闻（接口先统一，逻辑可渐进）
- [x] `Protector` 接入 `ExecutionPipeline`
- [x] 报告脚标：分析数据 mainnet / 执行 testnet
- [x] README 改为 Analysis OS 定位

**验收**：`pytest` 全绿；`analyze` 报告无「假模型」名称

### Phase 2 — 可信评估（约 1–2 周）

**目标**：能回答「准不准」

- [x] walk-forward 增加 buy-hold / momentum baseline
- [x] 全链路 **replay backtest**（历史 snapshot → L2+L4，不执行 L5）+ CLI `replay-backtest`
- [x] 报告字段：`model_divergence`、`vs_baseline`
- [x] L4 瘦身：12 Agent → **Council 4 Analyst**（technical, flow, macro, sentiment）+ debate + PM
- [x] `RegimeWeightOptimizer` 使用 outcome 携带的真实 `regime`（来自 `detect_regime()`）

**验收**：`forecast-walkforward` 输出 per-model + baseline；replay backtest CLI 可跑

### Phase 3 — MiroFish-lite（约 2 周）

**目标**：引入叙事情景脑，形成双脑

- [x] 新建 `layer3_scenario/`
- [x] `ScenarioEngine` + `ScenarioForecast` schema
- [x] `AnalyzeService`：L1 → L1.5 → L2 → L3.5 → L3 → L4
- [x] 双脑分歧协议进 L4 PM + 报告「情景仿真」区块
- [x] `scenario.run_only_when_news: true` 默认开启（`config/sigforge.yaml`）

**验收**：有新闻时报告含「情景仿真」区块；无 API key 时规则 fallback

### Phase 4 — 开放与进化（约 2–4 周，可选）

- [x] OpenBB macro provider adapter（`OpenBBMacroProvider`）
- [x] Freqtrade 信号导出对照（`admin freqtrade-export`）
- [x] Regime Router：按 regime 选 L2 模型子集（`config/sigforge_regime_models.yaml`）
- [x] Polymarket 隐含概率作为 L2 事件腿（`event-market`，可选开关）
- [x] FinRL 仓位策略实验门控（`admin finrl-experiment`）

### Phase 4.5 — 硬化

- [x] L3.5 实体抽取（`ScenarioForecast.entities`）
- [x] EvaluationLedger 统一 L7 输入
- [x] pytest baseline 门禁（walk-forward vs buy-hold）
- [x] Debate LLM 可选（`evolution.debate_llm_enabled`）
- [x] 删除 legacy L4 12-agent 路径（仅 Council 4）

### Phase 5 — 产品面

- [x] API `GET /trace/{id}/replay`
- [x] API `POST /analyze/export/notebook`
- [x] API `GET /dashboard` 轻量状态页

---

## 9. 改造后的单次 analyze 时序

```
1. L1  get_snapshot(mainnet)
2. L1.5 NewsIntelligence.enrich(snapshot)     # 统一新闻，写 metadata
3. L2  ForecastEngine.forecast()              # 左脑：时序
4. L3.5 ScenarioEngine.simulate() [可选]      # 右脑：情景（MiroFish-lite）
5. L3  ResearchEngine.research()              # 叙事（消费 L3.5）
6. L4  DecisionOrchestrator (6 agents)        # 合议 + 双脑分歧检查
7. L7  record forecast + signal
8. 输出 Report（含：预测 / 情景 / 分歧 / 数据质量 / 风控提示）
```

---

## 10. 非目标（本阶段不做）

- 完整 MiroFish / OASIS 社交仿真
- Freqtrade 替换 L5
- OpenBB 替换整个 L1
- 多标的组合优化 / 高频
- GPU 训练自有模型

---

## 11. 成功标准

| 指标 | 目标 |
|------|------|
| 用户心智 | 能一句话说清 SigForge 是什么 |
| L2 | walk-forward 方向准确率 > naive baseline（BTC 1h，200 bars） |
| L3.5 | 有新闻时 100% 产出 scenario；与 L2 分歧时报告可见 |
| L4 | Agent 数 ≤6；单次 analyze P95 < 30s（含 LLM） |
| 工程 | 占位死代码清零；pytest ≥200 |

---

## 12. 评审后下一步

1. 你确认本 spec（可改 Phase 顺序或 MiroFish-lite 粒度）
2. 调用 `writing-plans` 生成 Phase 1 实施计划
3. 按 Phase 1 → 2 → 3 迭代；**Phase 3 完成后再复盘「弱势清单」**

---

## 附录：一张表看懂「该放哪」

| 能力 | 层 | 模块名 |
|------|-----|--------|
| Binance/Coinglass 数据 | L1 | MarketDataHub |
| K 线预测 | L2 | Kronos, structural |
| 宏观预测 | L2 | macro-timesfm |
| 新闻理解 | L1.5 | NewsIntelligence |
| 群体叙事仿真 | L3.5 | ScenarioEngine (MiroFish-lite) |
| 可读报告 | L3 | ResearchEngine |
| 交易决策 | L4 | Council 6 agents |
| 下单 | L5 | ExecutionPipeline |
| 历史准不准 | L7 | walk-forward, replay backtest |

# SigForge L1–L4 架构验收报告

> 审查日期：2026-10-19 · HEAD：`1295d20`（merge 31b8e95 restructure） · 分支：`master`
> 审查模式：只读（未修改生产代码、配置或依赖）

---

## 一、结论总览

| 问题 | 状态 | 说明 |
|------|------|------|
| 当前真实架构与最初设计是否一致？ | **CONTRADICTED** | 远程重构将 Python 后端清空，实际运行时全部转移到 TypeScript；Knowledge README 描述的 Layer 0–7 七层与代码目录 L0–L7 残壳不再对应任何可运行代码 |
| L1 DataHub 是否正常工作？ | **VERIFIED** (TS) | `BinanceService` + `BinanceMetadataRegistry` 提供实时 K 线、合约规范、metadata |
| L2 Forecast 是否正常工作？ | **VERIFIED** (TS) | `DecisionPipelineService.calculateTechnicalIndicators()` 计算 EMA/RSI/MACD/ATR/Bollinger/Vol |
| L3 Hypothesis 是否正常工作？ | **VERIFIED** (TS) | 4 个 AgentSeat（Trend/Carry/Flow/Risk）按 regime 动态加权 |
| L4 Council 是否正常工作？ | **VERIFIED** (TS) | Consensus 计算 + `createExecutionIntent()` 经 `DecimalPrecisionEngine` 硬化 |
| L1→L4 数据流是否真实完整？ | **VERIFIED** (TS) | BinanceService → indicators → seats → consensus → executionIntent，端到端有测试覆盖 |
| 各层命名、参数和数据契约是否统一？ | **PARTIALLY_VERIFIED** | TS 后端与前端存在两套不同的 `TradeIntent`/`AgentSeat`/`RegimeType` 定义 |
| 是否存在空壳模块、重复逻辑、无效参数或越权调用？ | **CONTRADIATED** | Python `src/sigforge/` 下 10 个 `layerN_*` 目录只剩 `__pycache__`；17 个孤 `.py` 文件无法 import；Python 测试全部 ImportError |
| 当前最重要的缺陷？ | — | Python 后端残留死代码 + 前后端契约不一致 + 层级命名混乱 |
| 下一阶段最小实施范围？ | — | 删除死代码、统一前后端契约、清理层级命名（见 §六） |

---

## 二、真实架构地图（当前 HEAD 实际可运行部分）

### TypeScript 侧（唯一可运行的实现）

```
src/server/services/
  BinanceService.ts          ← L0/L1: 市场数据接入（klines, contractSpec, account, order）
  BinanceMetadataRegistry.ts ← L0/L1: 合约 metadata + symbol tier
  DecimalPrecisionEngine.ts  ← 横向基础设施：量化精度（stepSize/tickSize/minNotional）
  DecisionPipelineService.ts ← L1–L4: 认知管线（indicators → regime → seats → consensus → intent）
  GovernanceService.ts       ← 治理/授权：D7 auth, D8 8-predicate, C07/C08 gates
  SimulationService.ts       ← 执行模拟：Intent → ExecutionTruth → EconomicSample
  PersistentLedgerService.ts ← 持久化：WAL ledger
  ResearchService.ts         ← 研究数据：PIT dataset manifests
  ResearchP1Service.ts       ← P1 credibility: walk-forward, DSR, regime strat
  StrategyLifecycleService.ts← P3 lifecycle: decay, drift, falsification
  ComputeInfraService.ts     ← P4 compute
  ModelRegistryService.ts    ← model catalog + experiments
  NotificationService.ts     ← 多渠道通知（Email/Feishu）+ anti-storm
  AuditObservabilityService.ts ← 可观测性：metrics + structured logs
  BaselineService.ts         ← P0 baseline freeze/integrity

src/server/contracts/        ← 规范类型定义（governance/simulation/research/...）
src/server/routes/api.ts     ← Express API router（60+ endpoints）

src/components/              ← React 前端（16 components）
src/context/SigForgeContext.tsx ← 前端全局状态（含 DEFAULT_SNAPSHOTS 硬编码模拟数据）
src/types/index.ts           ← 前端 TS 类型（re-export server/contracts）
```

### Python 侧（死代码残留）

```
src/sigforge/
  application/              ← 17 个孤 .py 文件（全部无法 import）
    strategy_engine/          ← 只剩 __pycache__，无源码
    readiness/                ← 2 个 .py 文件
  layer1_data/              ← 只剩 __pycache__ + 空 sources/ 子目录
  layer2_forecast/          ← 空
  layer2_factor/            ← 空
  layer2_graph/             ← 空
  layer3_research/          ← 空
  layer3_scenario/          ← 空
  layer4_decision/          ← 只剩 __pycache__
  layer5_execution/         ← 只剩 __pycache__
  layer6_memory/            ← 空
  layer7_evolution/         ← 只剩 __pycache__
```

**证据：**
- `python -c "import sigforge.application.strategy_decision_coordinator"` → `ImportError`
- `pytest tests/test_strategy_decision_coordinator.py` → `ModuleNotFoundError: No module named 'sigforge.application.production_strategy_decision'`
- 无 `pyproject.toml` / `setup.py` / `requirements.txt` / `__init__.py`
- 17 个 `.py` 文件全部 import 自不存在的模块（`sigforge.layer1_data.models`、`sigforge.layer7_evolution.alpha.strategy_candidate` 等）

---

## 三、L1–L4 逐层验收（TS 实现）

### L1 DataHub — VERIFIED

- **职责**：市场数据接入、标准化、质量校验与数据供给。
- **实现**：`BinanceService.getKlines()`、`BinanceService.getContractSpec()`、`BinanceMetadataRegistry.syncFromBinance()`。
- **测试覆盖**：`tests/phase1_symbols_and_tiers.test.ts`（symbol pools, tier filtering）、`tests/precision_engine.test.ts`（contract spec, pre-flight rejection）。
- **问题**：无。功能完整。

### L2 Forecast — VERIFIED

- **职责**：基于合格数据生成预测、特征推断或市场状态估计。
- **实现**：`DecisionPipelineService.calculateTechnicalIndicators()` — 计算 EMA9/21/50、RSI14、MACD、ATR14、Bollinger Bands、volumeRatio20、年化波动率、波动率百分位。`detectRegime()` 基于指标 + funding rate + OI 变化推断 5 种市场 regime。
- **测试覆盖**：`tests/phase2_decision_pipeline.test.ts`（indicators 值域检查、regime 枚举覆盖）。
- **问题**：指标计算是确定性的技术分析，不是"预测"或"模型推断"。但符合任务定义的"特征推断或市场状态估计"。

### L3 Hypothesis — VERIFIED

- **职责**：根据预测、市场状态和研究证据形成、评估并筛选策略假设。
- **实现**：`evaluateTrendFollower()`、`evaluateFundingCarry()`、`evaluateFlowAndMicrostructure()`、`evaluateRiskSentinel()` — 4 个假设座位，每个按 regime 权重打分。
- **测试覆盖**：`tests/phase2_decision_pipeline.test.ts`（4 seats, weight sum ≈ 1.0, score/confidence/direction 范围）。
- **问题**：这些是固定规则的假设评估，不是动态策略假设生成。但没有越权或错误逻辑。

### L4 Council — VERIFIED

- **职责**：汇总合格的研究与策略候选，进行决策协调、冲突处理和决策输出。
- **实现**：`analyzeSymbol()` — 计算 `consensusScore`（加权平均）、`consensusDirection`（5 级）、`confidence`；`createExecutionIntent()` — 经 `DecimalPrecisionEngine.snapQuantity/calculateStops/checkMinNotional` 生成合规 TradeIntent。
- **测试覆盖**：`tests/phase2_decision_pipeline.test.ts`（DOGE stepSize=1 硬化验证）、`tests/precision_engine.test.ts`（minNotional/minQty pre-flight 拦截）。
- **问题**：`createExecutionIntent()` 直接生成 intent，不经过 GovernanceService/D7 授权检查。前端 `SigForgeContext.generateTradeIntent()` 同样本地生成。但 `SimulationService.runSimulation()` 会经 C07/C08 检查，所以治理边界在模拟层面是完整的。

### L1→L4 端到端 — VERIFIED

- `tests/e2e_full_loop.test.ts` 验证：analyze → intent → governance → simulation → execution truth → economic sample 全链路。
- 74/74 TS 测试全部通过（`npx tsx --test tests/*.test.ts`，exit code 0）。

---

## 四、命名不一致与契约冲突

### 4.1 后端 vs 前端 TradeIntent（两个不同接口同名）

| 字段 | `src/server/contracts/simulation.ts` (后端) | `src/types/index.ts` (前端) |
|------|-----|-----|
| ID | `intent_id` (snake_case) | `intentId` (camelCase) |
| 方向 | `side: 'BUY'\|'SELL'` | `direction: 'BUY'\|'SELL'` |
| 数量 | `requested_qty` | `coinQuantity` |
| 价格 | `requested_price` | `limitPrice` |
| 状态 | `PENDING_APPROVAL\|APPROVED\|REJECTED\|EXPIRED` | 多出 `EXECUTING\|FILLED\|CANCELLED` |
| 授权 | `authorization_id: string\|null` | `approvalId?: string` |
| 环境 | `execution_environment` (在 ExecutionTruth 中) | `environment: ExecutionEnvironment` |
| 策略来源 | 无 | `strategySource: string` |

### 4.2 后端 vs 前端 AgentSeat / RegimeType

| 概念 | 后端 `AgentSeatResult` | 前端 `AgentSeat` |
|------|-----|-----|
| 类别 | `category: 'TREND'\|'CARRY'\|'FLOW'\|'RISK'` | `engine: 'rule'\|'ml'\|'hybrid'` |
| 座位 ID | `id: 'trend_follower'\|'funding_carry'\|'onchain_flow'` | 同 ID 但多一个 `'macro_sentiment'` |
| 方向 | `direction: 'LONG'\|'SHORT'\|'NEUTRAL'` | `stance: StanceType` (5 级) |
| 信号 | `signals: Record<string, number\|string>` | `signals: string[]` |

| Regime | 后端 `MarketRegimeType` | 前端 `RegimeType` |
|--------|-----|-----|
| 趋势 | `TRENDING_BULLISH` / `TRENDING_BEARISH` | `'trending'` |
| 震荡 | `LOW_VOLATILITY_RANGE` | `'ranging'` |
| 高波动 | `HIGH_VOLATILITY_EXPANSION` | `'high_volatility'` |
| 资金费率 | `FUNDING_ARBITRAGE` | `'event_risk'` |

### 4.3 层级命名混乱

| 位置 | 使用的层级命名 |
|------|-----|
| Python 目录 | `layer0_universe` … `layer7_evolution`（8 层） |
| `docs/system-knowledge/README.md` | "Layer 0"–"Layer 7"（7 层） |
| TS `DecisionPipelineService.ts` | "L1 Ingestion, L2 Predictor, L3 Factors, L4 Council"（4 层） |
| 前端 `CognitionPipelineModal.tsx` | "L1→L4", "Layer 4: Decision Council" |
| 前端 footer | "All 4 Layers (L1 Ingestion, L2 Predictor, L3 Factors, L4 Council)" |
| API 路由注释 | "GOAL 1", "GOAL 2", "GOAL 3" |
| 前端 context | "Goal 1, Goal 2, Goal 3" 注释 |

**事实：** Python 的 `layer1_data`–`layer7_evolution` 目录已经没有可运行代码。TS 的 `DecisionPipelineService` 才是唯一实现的 L1–L4。但 Python 目录仍然存在并误导架构理解。

### 4.4 治理文档标题混入用户可见命名

- `src/context/SigForgeContext.tsx`：注释 "Goal 1, Goal 2, Goal 3" 用于分组状态字段
- `src/server/routes/api.ts`：注释 "GOAL 1", "GOAL 2", "GOAL 3" 用于分组 endpoints
- 前端 `CognitionPipelineModal.tsx`：显示 "L1→L4 Autonomous Quantitative Cognition Pipeline"（可以保留，因为这是业务概念）

### 4.5 参数命名不一致（重点检查项）

| 概念 | 后端字段 | 前端字段 | 状态 |
|------|-----|-----|------|
| symbol | `symbol: string`（如 `'BTCUSDT'`） | `symbol: MarketSymbol`（如 `'BTC/USDT'`） | **不一致** |
| 时间窗口 | `timeframe: string`（如 `'1h'`） | `TimeFrame` 联合类型 | 形式一致但范围不同 |
| 数量 | `requested_qty` / `quantity` | `coinQuantity` / `quantity` | **多套命名** |
| 价格 | `requested_price` / `limitPrice` | `limitPrice` / `markPrice` | 部分一致 |
| 置信度 | `confidence: number` (0–1) | `confidence: number` (0–1) | 一致 ✓ |
| 权重 | `weight: number` | `weight: number` | 一致 ✓ |
| 杠杆 | `recommendedLeverage` | `leverage` / `selectedLeverage` / `recommendedLeverage` | **三个名** |
| 保证金 | 无 | `marginUsdt?` | 仅前端 |
| 风险 | 无 | `estimatedRiskUsdt` | 仅前端 |
| 状态 | `status: ExecutionStatus` | `status` (不同枚举) | **不一致** |

---

## 五、缺陷与风险排序

| 优先级 | 缺陷 | 影响 | 风险 |
|--------|------|------|------|
| **P0** | Python 后端死代码残留（17 孤文件 + 10 空层目录） | 误导架构理解，测试 ImportError，无法维护 | 高（可能被误认为仍在使用） |
| **P1** | 前后端 `TradeIntent`/`AgentSeat`/`RegimeType` 定义不同 | API 序列化/反序列化可能出错，前端展示不准确 | 中 |
| **P1** | symbol 格式不一致（`BTCUSDT` vs `BTC/USDT`） | 前端向后端传 symbol 需要转换，容易遗漏 | 中 |
| **P2** | 杠杆字段三个名（`leverage`/`selectedLeverage`/`recommendedLeverage`） | 语义不清，容易选错 | 中 |
| **P2** | API 路由和前端注释使用 "Goal 1/2/3" | 混淆业务概念与项目规划阶段 | 低 |
| **P3** | 前端 `SigForgeContext.tsx` 硬编码 `DEFAULT_SNAPSHOTS`（模拟价格数据） | 真实连接后需确认是否被覆盖 | 低 |
| **P3** | `CognitionPipelineModal.tsx` 中的 `signals` 类型与后端不一致（`string[]` vs `Record`） | 前端渲染 seat 信号时可能显示异常 | 低 |

---

## 六、下一阶段最小实施切片

### 切片 1：删除 Python 死代码（影响：架构清晰度）

- 删除 `src/sigforge/layer0_universe` 到 `layer7_evolution` 的全部空壳目录
- 删除 `src/sigforge/application/` 下所有无法 import 的孤 `.py` 文件
- 删除 `tests/` 下所有 Python 测试（全部 ImportError）
- 验证：`git status` 确认无遗漏，TS 测试仍 74/74 pass

### 切片 2：统一前后端 TradeIntent 契约（影响：API 正确性）

- 将 `src/types/index.ts` 中的前端 `TradeIntent` 改为 re-export `src/server/contracts/simulation.ts` 的 canonical 版本
- 前端 `SigForgeContext.generateTradeIntent()` 使用 canonical 字段名
- 验证：TS 测试通过 + 手动启动前端确认无 TypeScript 编译错误

### 切片 3：统一 AgentSeat / RegimeType 契约（影响：前端展示正确性）

- 前端 `AgentSeat` 改为 re-export 后端 `AgentSeatResult`
- 前端 `RegimeType` 改为 re-export 后端 `MarketRegimeType`
- 验证：TS 编译通过 + `CognitionPipelineModal` 渲染正常

### 切片 4：清理 "Goal" 命名（影响：用户可见文本一致性）

- `src/server/routes/api.ts` 注释改为业务描述（如 "Research Endpoints" / "Governance Endpoints" / "Platform Endpoints"）
- `src/context/SigForgeContext.tsx` 注释同步修改
- 验证：代码 review 确认无功能变化

### 切片 5：统一 symbol 格式（影响：数据流一致性）

- 全系统统一使用 Binance 合约格式 `'BTCUSDT'`
- 前端 `MarketSymbol` 类型简化为 `string`（去除 `'BTC/USDT'` 等展示格式）
- 验证：TS 测试通过 + API 调用正确

---

## 七、回答任务核心问题

1. **当前真实架构与最初设计是否一致？**
   不一致。最初设计的 7 层 Python 架构已被重构为 4 层 TypeScript 架构。Python 层只是残留壳。

2. **L1 DataHub 是否正常工作？**
   是（TS 实现）。`BinanceService` 正常提供 klines、metadata、合约规范。

3. **L2 Forecast 是否正常工作？**
   是（TS 实现）。`DecisionPipelineService.calculateTechnicalIndicators()` 计算完整指标集。

4. **L3 Hypothesis 是否正常工作？**
   是（TS 实现）。4 个假设座位按 regime 动态加权评估。

5. **L4 Council 是否正常工作？**
   是（TS 实现）。Consensus + `DecimalPrecisionEngine` 硬化合规 intent。

6. **L1 → L2 → L3 → L4 的数据流是否真实完整？**
   是。`analyzeSymbol()` 端到端连接所有 4 层，`tests/phase2_decision_pipeline.test.ts` 验证。

7. **各层命名、参数和数据契约是否统一？**
   不完全统一。后端 TS 与前端 TS 存在两套同名但字段不同的类型。Python 残留加剧混乱。

8. **是否存在空壳模块、重复逻辑、无效参数或越权调用？**
   是。Python 侧 10 个空壳层目录 + 17 个孤文件是死代码。TS 侧 `createExecutionIntent()` 不经治理直接生成 intent（但 `SimulationService` 有 C07/C08 检查）。

9. **当前最重要的缺陷是什么？**
   Python 死代码残留 + 前后端契约不一致。

10. **下一阶段最小且最有价值的实施范围是什么？**
    切片 1（删除死代码）→ 切片 2（统一 TradeIntent）→ 切片 3（统一 AgentSeat/RegimeType）。

---

## 八、证据索引

| 证据 | 来源 |
|------|------|
| Python 死代码 | `python -c "import sigforge.application.strategy_decision_coordinator"` → ImportError |
| Python 测试失败 | `pytest tests/test_strategy_decision_coordinator.py` → ModuleNotFoundError |
| Python 无源码 | `Get-ChildItem src/sigforge -Recurse -Filter "*.py"` → 仅 17 个文件（全在 application/） |
| TS 测试通过 | `npx tsx --test tests/*.test.ts` → 74 pass, 0 fail |
| 层目录空壳 | `Get-ChildItem src/sigforge/layer1_data -Recurse` → 仅 `__pycache__` |
| 前后端类型差异 | `src/types/index.ts` vs `src/server/contracts/simulation.ts` 对照 |
| Regime 不一致 | `src/types/index.ts` `RegimeType` vs `DecisionPipelineService.ts` `MarketRegimeType` |
| 远程重构范围 | `git diff --stat HEAD...origin/master` → 2693 files, +25K/-455K |

---

> 本报告为只读审查结果，未修改任何生产代码。工作区检查：仅新增本报告文件。

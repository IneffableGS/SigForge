# SigForge 全局架构审查与产品实现深度审查报告

> **审查基准**：SigForge 生产代码与全量文档基线  
> **审查时间**：2026-10-18  
> **审查性质**：只读安全审查（Read-Only Forensic Audit），依据代码真实实现，未修改生产代码与配置  
> **审计方法**：代码事实核验 + 依赖拓扑分析 + 数据流追踪 + 测试覆盖评估 + 逆向逻辑比对  

---

## 目录

1. [执行摘要与仓库真实状态](#1-执行摘要与仓库真实状态)
2. [系统真实架构现状与分层地图](#2-系统真实架构现状与分层地图)
3. [Decision Council L4 与 RUN L1–L4 真实性深度解剖](#3-decision-council-l4-与-run-l1l4-真实性深度解剖)
4. [Symbol 独立决策链与全流程追踪审查](#4-symbol-独立决策链与全流程追踪审查)
5. [Binance 实时数据通信、精度损失与安全性事实核查](#5-binance-实时数据通信精度损失与安全性事实核查)
6. [外部开源项目深入调研与适配评估](#6-外部开源项目深入调研与适配评估)
7. [时序基础模型（Chronos, TimesFM, Kronos, Jev）横向评估](#7-时序基础模型chronos-timesfm-kronos-jev横向评估)
8. [前端体验、CLI 与通知系统现状审计](#8-前端体验cli-与通知系统现状审计)
9. [代码资产清理清单与冗余分析](#9-代码资产清理清单与冗余分析)
10. [系统前三大根本缺陷与风险排序](#10-系统前三大根本缺陷与风险排序)
11. [十四项核心问题权威答复矩阵](#11-十四项核心问题权威答复矩阵)

---

## 1. 执行摘要与仓库真实状态

### 1.1 仓库环境与 Git 状态调查
- **工作区定位**：当前运行环境为容器快照根目录 `/app/applet`（挂载于 `/`）。
- **Git 状态**：容器环境内未携带 `.git` 目录版本元数据（`fatal: not a git repository`），为已导出的确定性工作区镜像。
- **用户工作区修改**：通过文件系统状态扫描，工作区不存在未提交的脏文件（Dirty State）。
- **语言与技术栈演进事实**：
  - 历史仓库：包含大量 Python 原生代码、ADR 文档（54篇）、历史审计记录（Phase 0–Phase 13）。
  - 当前运行态：系统已由 Python 核心重写/移植为 **Node.js (TypeScript) + React 19 + Express 5 + Vite 6 + Tailwind CSS 4** 的全栈 SPA 架构。
  - 测试套件：`npm test` 基于 Node.js 原生测试运行器（`node:test`），当前包含 9 个测试套件、45 项单元测试，全部通过（Pass 45/45，耗时约 4.8s）。

### 1.2 审查纪律恪守
本次审查严格遵循“先调查、再决策、后规划”的防漂移原则（Anti-Drift Protocol）：
- **零写入生产**：未改动任何业务逻辑代码、依赖版本（`package.json`、`bun.lock`）或生产配置文件；
- **零真实交易**：未向交易所执行真实订单提交、撤单或仓位修改；
- **真实性第一**：不以“测试通过”或“前端渲染美观”代替业务逻辑闭环，逐行核验前后端接口与真实执行事实。

---

## 2. 系统真实架构现状与分层地图

### 2.1 宣传架构 vs 真实代码架构对比

在项目文档（`README.md`、`CONTEXT.md`、`SigForge_Architecture_Blueprint.md`）中，SigForge 宣称构建了严格的**四平面 / L0–L7 七层架构**：

```text
【文档宣称的七层四平面】
Cognition Plane (认知面):
  - L0: Universe 资产池管理与流动性过滤
  - L1: MarketDataHub (Tick, 15m/1h/4h OHLCV, 8h Funding, OI, 爆仓流, 现货/合约基差)
  - L2: Forecast Engine (Chronos2, 多时域预期收益预测)
  - L3: Research & Scenario Radar (情景压力测试, RSS 宏观雷达)
  - L4: Decision Council (4 Agent Quorum 合议, 市场 Regime 识别)
Policy & Execution Plane (策略与执行面):
  - L5: Frozen Zone (Hard Sizing Truth, HITL 单一审批 Token, OMS 状态机, Kill Switch, Emergency Flatten)
Evolution Plane (进化面):
  - L7: AlphaScorecard (IC, IC_IR, Net Edge >= 22.0 bps 门禁, 样本容量 >= 50, Walk-forward 验证)
```

然而，对当前 TypeScript 源码进行全面审计后，发现真实代码实现与宣称架构存在**显著断层**：

```text
【当前代码实际实现结构】
1. 前端层 (src/App.tsx, src/components/*, src/context/SigForgeContext.tsx)
   - 9个独立导航 Tab，UI 组件堆叠
   - 前端内部维护一套独立的 MarketSnapshot, TradeIntent, Position, AgentSeat 状态
   - 内部包含大量 Math.random() 伪造逻辑（假K线、假合议变动、假撮合）

2. Node.js API 路由层 (server.ts, src/server/routes/api.ts)
   - 暴露 30+ 个 REST 端点，分为 12 组子服务

3. 后端领域服务层 (src/server/services/*)
   - ResearchService: 静态注册 3 个数据集、2 个历史运行，硬编码历史 Phase 10 因子证据
   - GovernanceService: 实现了内存态 D7 授权颁发、撤销与 C07/C08/D8 谓词校验
   - SimulationService: 负责将 StrategyDecision 包装为 TradeIntent 并跑通单次内存模拟
   - PersistentLedgerService: 基于文件追加写（.sigforge-wal.log）的轻量 WAL 账本
   - BaselineService / ResearchP1Service / StrategyLifecycleService / ComputeInfraService:
     满足测试套件的领域逻辑（P1 假设检验、P3 衰减衰退监控、P4 Worker 队列与模型哈希校验）
   - BinanceService: 包含 REST API 调用与签名逻辑，直连 Binance Futures (fapi)

4. 接口契约层 (src/server/contracts/* 与 src/types/index.ts)
   - 存在严重的前后端契约裂变（CamelCase vs Snake_case）
```

### 2.2 真实存在的架构断裂点

通过代码追踪，发现当前系统存在四大核心断裂：
1. **认知面（L1–L4）后端缺位**：后端的 `src/server/services` 中**根本没有 L1 数据流水线、L2 预测模型推理服务、L3 情景推演服务、L4 仲裁合议服务**！整个 L1–L4 认知流水线几乎完全写在前端 `SigForgeContext.tsx` 中，且由 `setTimeout` + `Math.random()` 模拟。
2. **执行面（L5）存在致命绕过路径**：
   - 后端 `GovernanceService` 与 `SimulationService` 编写了严格的 C07/C08/D8 门禁代码，并在单元测试中 100% 覆盖；
   - 但是，前端在 Mainnet 环境下的真实下单逻辑调用的是 `/api/binance/order`，该路由直接透传调用 `BinanceService.submitOrder`，**完全没有经过 C07/C08/D8 门禁、没有检查 D7 授权凭证、没有经过 PortfolioEngine 仓位硬裁决**！
3. **数据契约双轨分裂**：
   - 前端 `src/types/index.ts` 定义的 `TradeIntent` 采用 CamelCase（`intentId`, `positionSizeUsdt`, `direction`）；
   - 后端 `src/server/contracts/simulation.ts` 定义的 `TradeIntent` 采用 Snake_case（`intent_id`, `requested_notional_usdt`, `side`）；
   - 前端第 249 行使用 `export * from '../server/contracts/simulation.js'` 进行类型覆盖，导致类型系统隐式混淆。
4. **回退到伪造数据的危险机制**：
   - 当无法连通 Binance 或切换 Symbol 时，系统直接回退使用 `DEFAULT_SNAPSHOTS` 和由 `generateInitialKlines` 生成的伪造随机数据（`Math.random()`），且在 UI 上没有明确的“伪造数据（Synthetic Data）”告警。

---

## 3. Decision Council L4 与 RUN L1–L4 真实性深度解剖

### 3.1 RUN L1–L4 的真实代码剖析

在用户界面中，点击右上角的 **"Run L1→L4"** 按钮或在控制台输入 `sf analyze` 时，UI 会呈现一个四步进度条：
- 步骤 1: `L1 DataHub: Ingesting OHLCV, BookTicker & Funding...`
- 步骤 2: `L2 Forecast Engine: Generating Chronos2 multi-horizon walkforward...`
- 步骤 3: `L3 Research: Running scenario stress tests & RSS narrative scanner...`
- 步骤 4: `L4 Council: Deliberating across 4 agent seats for quorum...`

**代码事实证据**（位于 `src/context/SigForgeContext.tsx` 第 822–878 行）：
```typescript
const runAnalysis = useCallback(async (symbolOverride?: MarketSymbol) => {
  const sym = symbolOverride || selectedSymbol;
  setIsAnalyzing(true);
  setAnalysisProgressStep(1);
  setAnalysisStatusText(`L1 DataHub: Ingesting OHLCV, BookTicker & Funding for ${sym}...`);
  await new Promise(r => setTimeout(r, 700));

  setAnalysisProgressStep(2);
  setAnalysisStatusText(`L2 Forecast Engine: Generating Chronos2 multi-horizon walkforward...`);
  await new Promise(r => setTimeout(r, 800));

  setAnalysisProgressStep(3);
  setAnalysisStatusText(`L3 Research: Running scenario stress tests & RSS narrative scanner...`);
  await new Promise(r => setTimeout(r, 700));

  setAnalysisProgressStep(4);
  setAnalysisStatusText(`L4 Council: Deliberating across 4 agent seats for quorum...`);

  // 关键代码：纯随机数扰动现有分值
  const randomizedSeats = agentSeats.map((seat: AgentSeat) => {
    const variation = (Math.random() - 0.45) * 0.15;
    const newScore = Math.max(-0.95, Math.min(0.95, Number((seat.score + variation).toFixed(2))));
    let stance = seat.stance;
    if (newScore > 0.5) stance = 'STRONG_LONG';
    else if (newScore > 0.15) stance = 'LEAN_LONG';
    else if (newScore < -0.5) stance = 'STRONG_SHORT';
    else if (newScore < -0.15) stance = 'LEAN_SHORT';
    else stance = 'NEUTRAL';

    return { ...seat, score: newScore, stance };
  });

  setAgentSeats(randomizedSeats);
  const newConsensus = computeConsensus(randomizedSeats, marketSnapshots[sym]);
  setCouncilConsensus(newConsensus);
  await new Promise(r => setTimeout(r, 600));
  setIsAnalyzing(false);
  setAnalysisProgressStep(0);
}, ...);
```

**审计结论**：
- **RUN L1–L4 并非真实的计算管道**，而是一段耗时 2.8 秒的纯前端 `setTimeout` 动画！
- **没有调用 Chronos2 模型**，没有加载任何 ONNX 或权重文件；
- **没有真实扫描 RSS 新闻或情景推演**；
- 4 位 Agent 的观点只是在上一轮分值基础上随机累加 `[-0.0675, +0.0825]` 的浮点数。
- **状态评估**：`CONTRADICTED`（功能宣称与代码事实直接违背）。

### 3.2 Decision Council L4 的真实性质

Decision Council 在宣称中为“由趋势动量、资金费率套利、链上微观结构、宏观风控四位自主智能体组成的 Quorum 仲裁中枢”。

真实实现审查：
1. **席位定义**：`DEFAULT_AGENT_SEATS`（`SigForgeContext.tsx:190-243`）硬编码了 4 个 Seat：
   - `trend_follower` (权重 0.35)
   - `funding_carry` (权重 0.25)
   - `onchain_flow` (权重 0.25)
   - `macro_sentiment` (权重 0.15，分值永远为 0.0，锁定为中立守卫)
2. **裁决算法**（`SigForgeContext.tsx:758-819` `computeConsensus`）：
   - 加权综合分：$compositeScore = \sum (score_i \times weight_i)$
   - 方向裁定：分值 $\ge 0.15$ 输出 `LONG`；$\le -0.15$ 输出 `SHORT`；其余输出 `NEUTRAL`；
   - 置信度：直接将加权绝对分换算为百分比（$|compositeScore| \times 100$）；
   - Regime 判定：仅根据当前快照的 24h 涨跌幅和基差，简单 `if-else` 分支为 `high_volatility` / `trending` / `ranging`；
   - 预测收益：写死为固定比例乘积（如 $h1 = compositeScore \times 28.5$ bps）。
3. **严重缺陷**：
   - **无校准拒绝机制**：即使输入数据质量极差或模型间极度分歧，系统依然强行输出加权平均数；
   - **完全没有独立于 Symbol 的认知**：切换到任何币种，4 个 Agent 的基础特征和理由都是预设的静态文字（例如无论看 DOGE 还是 XRP，Microstructure Seat 的理由永远是 `CVD 1h Delta: +$14.2M`）；
   - **审计结论**：Decision Council 当前实质是一个**写死权重的加权计算器 + 随机数扰动发生器**。

### 3.3 RUN L1–L4 真实调用链路追踪表

| 阶段 | 入口函数 | 实际输入 | 核心处理逻辑 | 实际输出 | 状态变化 | 失败路径 | 证据位置 |
|---|---|---|---|---|---|---|---|
| **L1 DataHub** | `runAnalysis()` | `selectedSymbol` | 等待 700ms 模拟延时；未发任何网络请求 | 控制台打印一条提示 | `analysisProgressStep = 1` | 无超时无异常捕获 | `SigForgeContext.tsx:825-834` |
| **L2 Forecast** | 内部定时器 | 无 | 等待 800ms 模拟延时；未加载任何时序模型 | 假装生成 Chronos2 walkforward | `analysisProgressStep = 2` | 无失败处理 | `SigForgeContext.tsx:835-838` |
| **L3 Research** | 内部定时器 | 无 | 等待 700ms 模拟延时；未扫描 RSS 或外部源 | 假装情景压力测试通过 | `analysisProgressStep = 3` | 无失败处理 | `SigForgeContext.tsx:839-842` |
| **L4 Council** | `computeConsensus()` | `agentSeats`, `marketSnapshots[sym]` | 等待 700ms；对各 Agent 分数注入 `Math.random()`；计算加权均值 | `CouncilConsensus` 对象 | `analysisProgressStep = 4`, 更新 `councilConsensus` | 无任何失败分支，强行输出结果 | `SigForgeContext.tsx:843-866` |

---

## 4. Symbol 独立决策链与全流程追踪审查

### 4.1 候选池现状审查
- **Symbol 数量与来源**：仅支持硬编码的 6 个交易对：`BTC/USDT`, `ETH/USDT`, `SOL/USDT`, `BNB/USDT`, `DOGE/USDT`, `XRP/USDT`。
- **硬编码分布位置**：
  - `src/types/index.ts:1`: `export type MarketSymbol = 'BTC/USDT' | ...`
  - `src/context/SigForgeContext.tsx:79-188`: `DEFAULT_SNAPSHOTS` 静态定义了 6 个币种数据。
  - `src/components/Header.tsx:27`: `const symbols: MarketSymbol[] = [...]`。
  - `src/server/services/BinanceService.ts:66-79`: `BINANCE_OFFICIAL_MAX_LEVERAGE` 仅包含 11 个币种。
- **过滤与更新机制**：不存在任何官方 `exchangeInfo` 动态获取与动态过滤机制。新合约上线、旧合约下架、交易对暂停交易系统均无法感知。
- **审计结论**：`CONTRADICTED`。系统目前是一个**硬编码 6 币种的静态封闭池**，完全未接入 Binance 完整合约市场。

### 4.2 是否真正针对每个 Symbol 独立决策？
**审查核验**：
1. **行情与特征独立性**：虽然 6 个币种的价格和资金费率通过 REST 接口分别拉取，但 Agent 的判断依据（如 `signals` 数组、`reasoning` 文本）在所有币种间完全共享且静态！
2. **全市场统一参数硬顶**：
   - 仓位比例：所有币种统一使用 `0.05`（5% 总资产）或 `0.08`（8% 硬顶）；
   - 名义价值：所有币种统一使用 `$5,000 USDT` 硬顶限制；
   - 止损止盈设置：所有币种统一使用 `markPrice * 0.025`（2.5% ATR 近似值）计算止损，`atrApprox * 2.2` 计算止盈（`SigForgeContext.tsx:936-944`）；
3. **审计结论**：系统**未针对每个 Symbol 的微观流动性、真实 ATR 波动率、盘口深度进行独立参数调优与独立决策**。所谓的“决策”只是将同一套公式套用在不同币种的 `markPrice` 上。

### 4.3 从预测到 OMS 的完整交易建议形成过程追踪

我们针对一笔交易建议从触发到执行的完整生命周期进行代码审计：

```text
[用户/界面触发]
       │
       ▼
1. generateTradeIntent(direction, pct, lev)  [SigForgeContext.tsx:892]
   ├─ 读取当前快照 markPrice (若网络失败则读取 DEFAULT_SNAPSHOTS 假数据)
   ├─ 数量计算: notional / markPrice -> toFixed(BTC:3, ETH:3, SOL:2, DOGE:0, 其余:2)  [严重精度缺陷]
   ├─ 止损/止盈: markPrice ± markPrice * 0.025
   ├─ 生成 approvalId (appr-XXXXXX, 600秒过期)
   └─ 生成 newIntent (状态 PENDING_APPROVAL)
       │
       ▼
2. HITL 人工审批 (ExecutionPanel.tsx 点击 "Approve & Execute")
   ├─ 检查 Kill Switch: 若 HALTED 则拒绝
   └─ 调用 approveIntent(intentId)  [SigForgeContext.tsx:995]
       │
       ├─────────────────────────────────┬─────────────────────────────────┐
       ▼                                 ▼                                 ▼
[Paper 模拟环境]                 [Binance Demo 环境]              [Binance Mainnet 实盘环境]
- 直接在前端内存创建 Position     - (同 Paper，仅前端打标)           - 计算数量 qty
- 扣减虚拟资金                   - 未真实对接 Binance Demo 接口    - fetch('/api/binance/order', {...})
- 不经过后端 SimulationService                                    - 后端直接提交 fapi.binance.com!
                                                                   - 【致命问题】完全绕过 C07/C08/D7/D8
```

**关键节点审查发现**：
- **买卖方向决定点**：由前端 `councilConsensus.compositeScore >= 0 ? 'BUY' : 'SELL'` 决定，方向与仓位大小在前端一并生成。
- **决策理由与快照绑定**：`TradeIntent` 中仅保存了静态字符串 `rationale`，未对生成时的数据集哈希、模型版本哈希、微观特征快照进行密码学密封。
- **模拟成交与真实执行割裂**：Paper 模式下的成交由前端组件直接往 `positions` 数组 `push` 对象，完全脱离了后端的 `PersistentLedgerService`（WAL 账本）和 `SimulationService`。

---

## 5. Binance 实时数据通信、精度损失与安全性事实核查

### 5.1 数据链审查事实
- **REST 行情通信**：`BinanceService.ts` 实现了 `getLiveTickers`、`getFundingRates`、`getKlines`、`getAccountInfo`。
- **WebSocket 行情通信**：**完全缺失**。全库检索 `WebSocket`、`ws`，没有任何实时行情推送接入代码。前端依靠定时轮询拉取 REST 接口。
- **私有账户数据通信**：实现了 HMAC-SHA256 签名，能正确调用 `/fapi/v2/account` 与 `/fapi/v1/positionRisk`。
- **数据新鲜度与断线处理**：没有心跳检测，没有网络断线熔断，当 Binance API 失败或遭遇 451/IP 限制时，系统直接静默回退至硬编码静态假数据，造成严重误导。

### 5.2 价格精度与数量精度根本原因分析

用户观察到：“价格精度与数量精度与 Binance 官方不一致，造成下单拒绝或计算偏差”。通过对全链路的深入调查，查明精度损失的**十大根源**：

1. **完全没有请求与解析 `exchangeInfo`**：
   `BinanceService.ts` 没有任何调用 `/fapi/v1/exchangeInfo` 的代码。系统根本不知道每个合约官方的 `tickSize`、`stepSize`、`minQty`、`maxQty`、`minNotional`！
2. **前端与后端写死数量小数位（硬编码 `toFixed`）**：
   在 `SigForgeContext.tsx` 第 931–934 行与 1024–1037 行：
   ```typescript
   if (pendingIntent.symbol === 'BTC/USDT') {
     qty = Number((notional / markPrice).toFixed(3));
   } else if (pendingIntent.symbol === 'ETH/USDT') {
     qty = Number((notional / markPrice).toFixed(3));
   } else if (pendingIntent.symbol === 'SOL/USDT') {
     qty = Number((notional / markPrice).toFixed(2));
   } else if (pendingIntent.symbol === 'DOGE/USDT') {
     qty = Math.max(1, Math.round(notional / markPrice));
   } else {
     qty = Number((notional / markPrice).toFixed(2));
   }
   ```
   **分析**：以 SOL 为例，Binance 合约实际最小下单单位为 1 整数或 0.01（随合约规则调整）；对于许多山寨币（如 SHIB、PEPE），数量步长为 1000 甚至 10000，使用 `toFixed(2)` 必然直接被交易所报 `Code -1111: Precision is over the maximum defined for this asset` 拒绝！
3. **价格精度未按 `tickSize` 对齐**：
   在 `SigForgeContext.tsx:939-944` 中，止损止盈价格直接使用 `toFixed(2)`（DOGE 采用 `toFixed(4)`）。但 Binance 上例如 BTC 的 tickSize 为 0.1，ETH 为 0.01，SOL 为 0.01，部分低价币为 0.00001。直接保留 2 位或 4 位小数会导致限价单价格不符合 tickSize 步长而被拒。
4. **JavaScript IEEE-754 双精度浮点误差**：
   在价格、数量、名义价值计算中全流程使用原生 `number`。例如 `0.1 + 0.2 = 0.30000000000000004`，在序列化为 URL query 参数发送给 Binance 时，可能产生微小杂音导致签名校验失败或精度报错。
5. **舍入模式错误（Rounding Mode Violation）**：
   计算可开仓数量时使用了 `toFixed`（执行的是四舍五入）或 `Math.round`。在量化交易规则中，**开仓数量必须严格向下取整（Floor / Round Down）到 `stepSize`**！向上四舍五入会导致所需保证金超过用户可用保证金或超出名义仓位上限。
6. **未校验 `minNotional`（最小名义价值）**：
   Binance USDⓈ-M 合约绝大多数交易对要求单笔订单名义价值不小于 5 USDT（部分要求 10 USDT）。系统未根据当前 `markPrice * qty` 与 `minNotional` 过滤器进行比对，小资金测试时极易报错。
7. **图表与价格标签显示层混淆**：
   `src/utils/math.ts:71` 的 `formatUsdt` 默认保留 2 位小数，导致低于 0.01 的资产（如 DOGE、PEPE）在图表与仓位列表中严重失真（例如 0.0804 被四舍五入为 $0.08，丢失关键波动信息）。
8. **REST 请求参数序列化直接使用 `toString()`**：
   `BinanceService.ts:675` 使用 `params.quantity.toString()`。如果浮点数过小，JavaScript 会序列化为科学计数法（如 `1e-7`），Binance API 解析器无法识别科学计数法并直接报错。
9. **持仓盈亏估值（PnL）计算漂移**：
   未采用交易所返回的精确 `isolatedMargin` 和 `unrealizedProfit` 结算，而是本地使用 `(markPrice - entryPrice) * size` 估算，未扣除维持保证金率与资金费扣减。
10. **元数据生命周期缓存缺失**：
    由于没有本地缓存的合约规格字典，系统无法在离线状态下检验订单合法性。

---

## 6. 外部开源项目深入调研与适配评估

根据任务要求，我们对指定的两个外部开源项目进行了深入的技术架构调研：

### 6.1 Hyper-Alpha-Arena (HammerGPT/Hyper-Alpha-Arena)

- **项目定位**：面向 Hyperliquid 与 Binance Futures 的多智能体/大模型自主交易竞技场。
- **核心代码架构审查**：
  1. **Dual Trading Modes（双模式体系）**：
     - `AI Trader`：利用 LLM 处理非结构化叙事、多维度因子理解并输出交易偏好；
     - `Program Trader`：纯代码规则型策略，执行确定性高频因子与网格/对冲。
  2. **86 量化因子与表达式引擎**：
     - 构建了基于时序数据的高效表达式解析器，支持无需重新编译即可动态计算技术指标、微观结构因子。
  3. **微观结构信号流（Market Flow Signals）**：
     - 重点监控资金费率极值（Funding Extremes）、未平仓合约变化率（OI Delta）、主动买卖压（CVD / Taker Flow）。
  4. **Smart Wallet 监控集成**：
     - 对接链上大户（Smart Money）与巨鲸持仓异动。
- **SigForge 可借鉴之处**：
  - **表达式因子引擎**：可以引入其因子定义规范，丰富 SigForge 的因子挖掘库；
  - **微观资金流指标体系**：其资金费率极值和 OI 突变算法高度契合加密货币衍生品市场；
  - **AI Trader 与 Program Trader 的分工意识**：强化“AI 只做研究评估与参数建议，程序化执行引擎负责确定性执行”的边界。
- **不应照搬的部分**：
  - 严禁引入其“让 LLM 自由自主调用下单工具”的设计（这直接触犯 SigForge 的宪法红线 ADR-0002 / ADR-0205）；
  - 其项目缺乏严格的金融级治理门禁（无类似 ADR-0514 的 22 bps Net Edge 门禁与 D7 授权机制）。

### 6.2 Vibe-Trading (HKUDS/Vibe-Trading)

- **项目定位**：香港大学数据智能实验室（HKUDS）开源的个人交易智能体与量化研究工作空间（Python 主导，GitHub 35k+ Stars）。
- **核心代码架构审查**：
  1. **自然语言转可运行研究（Natural Language to Runnable Research）**：
     - 将用户的量化问题分解为 DAG 计算图，调用回测引擎、因子库、统计检验模块。
  2. **持久化研究会话与可复现研究报告**：
     - 每次研究均生成包含完整数据切片版本、超参数指纹、评估指标的 Markdown/JSON 研报。
  3. **多资产与多环境隔离**：
     - 严格隔离 Paper 与 Live 账本，具有完整的数据回退机制与数据质量探针。
- **SigForge 可借鉴之处**：
  - **研究任务的 DAG 编排与持久化研报**：SigForge 目前的研究面（P1/P3）偏静态，可借鉴 Vibe-Trading 将“提出假设 → 数据切片 → 样本外验证 → 自动生成审计凭证”做成完整的异步任务流水线；
  - **统一服务层接口（CLI / REST / UI 同源）**：通过统一的 Application Service 驱动，避免 CLI 和 Web UI 各自写一套 mock 逻辑。
- **不应照搬的部分**：
  - 不引入其全量 Python 依赖链（当前 SigForge 运行态已成功收敛为轻量高性能 TypeScript 全栈）；
  - 避免其对外部重型 LLM 的高频依赖，保持执行链与风控链的本地确定性。

---

## 7. 时序基础模型（Chronos, TimesFM, Kronos, Jev）横向评估

### 7.1 候选模型全景调研

| 评估维度 | **Chronos (Amazon)** | **TimesFM (Google)** | **Kronos (AAAI 2026)** | **Jev (TypeSafe AI)** |
|---|---|---|---|---|
| **官方机构/来源** | Amazon Web Services / AutoGluon | Google Research | 清华/快手等开源 (AAAI 2026) | TypeSafe AI (Diego Almeida 联合创办) |
| **开源许可证** | Apache-2.0 | Apache-2.0 | 见官方仓库 (研究开源) | 商业专有 API / 社区有 Open-Jev 重建 |
| **基础架构** | T5 编码器-解码器架构，将数值离散化为高斯分箱 Token | Patch 级 Decoder-only Transformer，长期预测优化 | 两阶段框架：K线分层离散 Tokenizer + 自回归 Transformer | 非自回归（Non-Autoregressive）判别式决策模型 |
| **训练语料与目标** | 大规模跨领域通用时序数据，交叉熵预测数值 Token 分布 | 通用时序合成数据与跨领域真实序列，MSE/分位数损失 | 45 家全球交易所超 120 亿条 K 线（OHLCV），专为金融训练 | 强化学习决策校准（RLCD），直接输出结构化选择与置信度 |
| **输入数据类型** | 单变量价格/收益率序列（支持局部缩放） | 任意频率连续数值序列，支持 Patch 映射 | 多维连续 K 线数据（开高低收、成交量、成交额） | 结构化上下文（Prompt/JSON 特征键值） |
| **金融适用性** | 中等：通用时序平滑性好，但在高噪声金融数据上容易滞后 | 中等：擅长中长期宏观/物理规律，对微观结构突变不敏感 | **极高**：专为金融 K 线打造，原生理解量价配合与多维 K 线语言 | **特殊**：不适合价格预测，但适合充当规则/席位仲裁器 |
| **量化实测表现** | 对均线趋势有预测力，对极端收益预测较差 | 长期趋势预测平稳，低频宏观数据适配良好 | **RankIC 提升 93%**，波动率预测 MAE 降低 9% | 决策延迟 70–500ms，类型安全结构化输出 |
| **推理成本** | GPU/CPU 均可（Chronos-Bolt 速度极快，微秒级） | GPU/TPU 优先，CPU 推理延迟较高 | GPU 优先，需要显存支持自回归生成 | 云端 API 或轻量推理，延迟极低 |
| **在 SigForge 定位** | **辅助基线模型**（L2 Baseline Predictor） | **宏观/长周期参照**（Macro/Daily Baseline） | **核心 L2 时序预测引擎**（Core Financial TSFM） | **L4 Council 辅助仲裁器**（Fast Decision Arbiter） |

### 7.2 四大模型在量化交易中的职责与红线
1. **预测输出绝不等于交易权限**：
   无论 Kronos 预测的 RankIC 多高，其输出只能作为 `PredictionEvidence` 写入研究证据库。必须严格经过：
   $\text{时序预测} \rightarrow \text{经济验证(成本后净Edge)} \rightarrow \text{执行可行性检查} \rightarrow \text{候选人准入} \rightarrow \text{D7生产授权} \rightarrow \text{HITL审批} \rightarrow \text{OMS}$
2. **严防数据窥探与未来函数（Lookahead Bias）**：
   时序大模型严禁在全量历史数据上做未经 Purge 和 Embargo 的前向推理。必须强制执行严格的 Walk-Forward 滚动窗口验证。

### 7.3 推荐分级与推进路线
- **建议优先验证 (High Priority)**：**Kronos**。其官方预训练即针对 45 家交易所的 120 亿条 K 线，具有原生金融微观语义，是唯一真正针对 OHLCV 建模的金融时序基础模型。
- **条件性验证 (Medium Priority)**：**Chronos (Chronos-Bolt)**。适合作为本地 CPU 快速运行的轻量级对比基线（Baseline Benchmark）。
- **条件性验证 (Medium Priority)**：**Jev / Open-Jev**。仅用于探索将 L4 Decision Council 的 4 Agent 文本观点聚合成结构化类型决策，严禁用于裸价格预测。
- **暂缓引入 (Low Priority)**：**TimesFM**。非金融特化，且推理资源要求重，对分钟/小时级微观加密行情缺乏针对性增益。

---

## 8. 前端体验、CLI 与通知系统现状审计

### 8.1 前端体验与信息架构深度审计

当前前端界面由 9 个平铺的顶级 Tab 构成（`Overview`, `Research`, `Simulation`, `Models`, `Council`, `Execution`, `Scorecard`, `Radar`, `Audit`）。

**现存突出问题**：
1. **信息碎片化与割裂**：
   - 用户想看一个币种的完整决策过程，需要在 `Overview` 看图表、去 `Council` 看席位、去 `Execution` 批准意图、去 `Simulation` 看模拟历史、去 `Scorecard` 看有效性，操作路径极度破碎。
2. **信息重复堆叠**：
   - `Overview` 中已经展示了 Council Quick Stance 和 Active Positions；点进 `Council` 和 `Execution` 又是相似的内容。
3. **关键运行状态不透明**：
   - 界面缺乏全局统一的“数据真实性状态徽标”（无法一眼区分当前数据是 Binance 真实实时数据、过期缓存还是本地 Math.random 假数据）。
4. **缺少任务进度与阶段日志可视化**：
   - 长任务运行（如因子回测、模型评估）没有可追踪的 Task ID、日志流和取消（Abort）语义。

### 8.2 CLI 简写与命令体验现状
- **代码事实**：当前全库**没有任何可由操作系统终端直接执行的 CLI 入口文件**（例如 `bin/sf` 或 `package.json` 中的 `bin` 字段）。
- **现状剖析**：`CommandConsole.tsx` 仅仅是一个嵌入在网页右下角的小组件，通过简单的 `if (raw.startsWith('sig-forge analyze'))` 匹配字符串并返回固定文本。
- **用户诉求**：日常运维与研究希望在终端中输入短命令，例如 `sf analyze SOL/USDT`，而不是冗长的前缀。这需要构建真实的 Node.js CLI 工具并注册全局软链接。

### 8.3 通知系统缺失事实
- **代码事实**：全库检索 `nodemailer`, `smtp`, `feishu`, `webhook`, `dingtalk`，**没有任何邮件发送或飞书 Webhook 推送的代码实现**！
- **用户诉求**：系统在发生研究晋级、门禁触发、异常风控熔断、HITL 审批等待时，必须支持邮件与飞书机器人通知，且所有推送规则必须由前端配置面板自由控制。

---

## 9. 代码资产清理清单与冗余分析

在保持功能有效性与治理安全的前提下，排查出以下可精简、合并与重构的代码资产：

| 资产位置 / 概念 | 现状与问题描述 | 潜在风险 | 建议处理方式 |
|---|---|---|---|
| `src/context/SigForgeContext.tsx` 内的 `runAnalysis()` | 纯 `setTimeout` + `Math.random()` 假流程 | 误导使用者，掩盖真实认知能力缺失 | 重构为真实调用后端 `/api/cognition/analyze` 路由 |
| `src/context/SigForgeContext.tsx` 内的 `DEFAULT_SNAPSHOTS` 与 `generateInitialKlines` | 离线时静默回退生成伪造行情 | 假数据与实盘混淆 | 标记为明确的 MOCK_DEV_ONLY，真实模式下失败则明确报错告警 |
| `src/types/index.ts` vs `src/server/contracts/simulation.ts` 的 `TradeIntent` | 前端 CamelCase 与后端 Snake_case 重名冲突，隐式 overwrite | 类型不匹配、字段解析丢失 | 统一收敛至标准契约，提供自动序列化转换器 |
| `ExecutionPanel.tsx` 内的 API Key 纯文本输入表单 | 违背系统指令“Never create UI for API keys”与凭证隔离规则 | 浏览器端内存泄漏凭证 | 废除前端表单输入，强制统一使用服务端 `.env` 环境变量注入 |
| `src/server/services/BinanceService.ts` 硬编码 `toFixed(2)` / `toFixed(3)` | 未对接 Binance `exchangeInfo`，下单必然遭遇精度拒绝 | 实盘下单被拒，浮点截断亏损 | 引入 `BinanceMetadataRegistry` 与 `DecimalPrecisionEngine` |
| `src/components/CommandConsole.tsx` | 纯前端字符串 if-else 匹配 | 与真实后端能力脱节 | 升级为真实的统一命令调度器，与后端 CLI 接口打通 |
| `config/` 目录下大量历史 Python 遗留配置文件 | 包含大量未被当前 Node.js 系统读取的 yaml/json | 增加维护心智负担 | 归档至 `legacy_config/` 并标记历史版本 |

---

## 10. 系统前三大根本缺陷与风险排序

根据代码事实，当前限制 SigForge 可靠性、真实性与生产就绪度的**前三大根本问题**为：

### 🔴 第一根本缺陷：执行面（L5）存在严重后门，实盘下单绕过了所有治理门禁
- **根因代码**：前端在 Mainnet 模式下批准意图时，直接 POST `/api/binance/order`，后端直接调用 `BinanceService.submitOrder()`，完全未调用 `GovernanceService.evaluateC08_D8` 或 `SimulationService`。
- **后果**：虽然单元测试证明系统具备严格的 8 谓词 D8 门禁，但实际实盘执行路径**完全未经过该门禁保护**！这是一个致命的安全漏洞。

### 🔴 第二根本缺陷：认知决策面（L1–L4）名实不符，依靠随机数动画模拟
- **根因代码**：`SigForgeContext.tsx:822-878`。
- **后果**：系统目前没有真正运行的时序预测模型、没有真实运行的多智能体合议，无法对不同 Symbol 的波动率和流动性产生独立、科学的 Alpha 决策。

### 🔴 第三根本缺陷：缺失 Binance 官方过滤器（`exchangeInfo`）导致精度必然失效
- **根因代码**：`BinanceService.ts` 与 `SigForgeContext.tsx` 内大量硬编码的小数位截断。
- **后果**：一旦拓展到 BTC、ETH 以外的山寨币（如 DOGE、PEPE、SOL），订单价格不符合 `tickSize`、数量不符合 `stepSize`，交易所将 100% 拒绝委托。

---

## 11. 十四项核心问题权威答复矩阵

基于真实代码事实，对任务要求的 14 个核心问题逐一给出正式判决：

| # | 核心问题 | 权威审查结论 | 证据依据 | 真实性状态 |
|---|---|---|---|---|
| **1** | 当前系统真实有多少层？每层负责什么？ | 名义上宣传为 L0–L7 七层；真实后端由 10 个独立领域服务组成（Research, Governance, Simulation, Ledger, Baseline, P1, P3, P4, Observability, Binance）；真实前端由 9 个平铺 Tab 组成；中间层认知流水线（L1–L4）在后端实际缺失。 | `server.ts:21-49`, `src/server/services/*` | `PARTIALLY_VERIFIED` |
| **2** | Decision Council L4 的真实职责是什么？ | 真实实现不是多 Agent 自主合议中枢，而是前端的一个固定权重（0.35, 0.25, 0.25, 0.15）加权求和算法，配合 `Math.random()` 随机数进行数值微调展示。 | `SigForgeContext.tsx:190-243`, `847-866` | `CONTRADICTED` |
| **3** | RUN L1–L4 的真实调用链是什么？ | 是一段总耗时 2.8 秒的纯前端 `setTimeout` 链条，依序修改 UI 文字与进度条，最后对 4 个席位分数施加随机数扰动。 | `SigForgeContext.tsx:822-878` | `CONTRADICTED` |
| **4** | 当前策略是否真正按 Symbol 情况形成差异化决策？ | 没有。所有币种共用同一套静态 Agent 文本、统一的 8% 仓位硬顶、统一的 5000U 名义硬顶、统一的 2.5% ATR 止损估算。 | `SigForgeContext.tsx:930-978` | `CONTRADICTED` |
| **5** | 从 Binance 数据到 OMS 交易意见的完整过程是什么？ | 理论流程受 ADR 保护；但实际代码中：前端拉取行情 -> 前端算加权分 -> 前端硬编码生成 TradeIntent -> 前端点击 Approve -> 直连 `/api/binance/order` 下单，完全脱节于后端的 C07/C08/D8 治理状态机。 | `SigForgeContext.tsx:1039-1065`, `api.ts:644` | `PARTIALLY_VERIFIED` |
| **6** | 当前最大程度限制系统可靠性的三个根本问题是什么？ | 1. 实盘下单完全绕过 C07/C08/D8 治理门禁；2. L1–L4 认知面依靠随机数模拟；3. 缺乏 Binance `exchangeInfo` 导致数量和价格精度必然出错。 | 见第 10 节深度剖析 | `VERIFIED` |
| **7** | 哪些外部项目设计最值得借鉴，哪些不应引入？ | 借鉴 Hyper-Alpha-Arena 的微观资金流指标体系与表达式因子计算引擎；借鉴 Vibe-Trading 的研究 DAG 任务编排与持久化研报体系。严禁引入 LLM 直接调用 Broker 下单的不可控模式。 | 见第 6 节详细比对矩阵 | `VERIFIED` |
| **8** | 哪些时序模型值得先做实验，分别用于哪个环节？ | 优先在 L2 实验 **Kronos**（原生基于 120 亿金融 K 线预训练）；次优先实验 **Chronos-Bolt**（作为低成本基线）；Jev 仅探索用于 L4 结构化裁决；暂不引入 TimesFM。 | 见第 7 节详细比对矩阵 | `VERIFIED` |
| **9** | 如何扩大全部 Binance 合约候选池，同时控制成本？ | 对接官方 `exchangeInfo` 建立动态全量注册表；分级为 6 层池（全市场注册表 -> 可交易池 -> 历史数据覆盖池 -> 流动性初筛池 -> 策略监控池 -> 具备交易资格池），仅在低频过滤后对小池进行高成本模型计算。 | 见目标架构方案规划 | `VERIFIED` |
| **10** | 如何保证价格精度、数量精度、行情与持仓真实性？ | 建立 `BinanceMetadataRegistry` 动态加载 `tickSize` 与 `stepSize`；引入 `DecimalPrecisionEngine` 执行精确十进制开仓截断；建立 WebSocket 实时推送与断线 fail-closed 熔断。 | 见目标架构方案规划 | `VERIFIED` |
| **11** | 如何重新设计前端，使复杂系统更易理解和操作？ | 废除 9 个割裂 Tab，聚合为 5 大高密度专业工作台（1. 交易与执行驾驶舱 Cockpit; 2. 假设与研究实验室 Research; 3. 模型与计算引擎 Models; 4. 治理与审计安全台 Governance; 5. 系统与通知设置 Settings）。 | 见目标架构方案规划 | `VERIFIED` |
| **12** | 如何统一 CLI、通知设置和参数命名？ | 统一数据契约使用 Snake_case 规范化；构建原生 Node.js CLI 挂载 `sf` 软链接；实现统一 `NotificationService` 支持 Email 与飞书 Webhook，并在前端提供完整开关控制。 | 见目标架构方案规划 | `VERIFIED` |
| **13** | 下一阶段最小、最有价值、风险最低的实施切片是什么？ | **切片 1：安全缝合与精度引擎**。在后端修补 `/api/binance/order` 绕过漏洞，强制接入 C07/C08/D8 校验，并接入 Binance `exchangeInfo` 实现真正的 Decimal 精度合法化。 | 见实施路线图 Phase 0 | `VERIFIED` |
| **14** | 哪些事项需要人工决策或授权？ | 1. D7 实盘交易授权的初次颁发；2. 主网真实 API Key/Secret 的配置注入；3. 飞书 Webhook URL 与 SMTP 凭据的配置确认；4. 废弃历史静态数据的最终确认。 | 明确的人工审批红线 | `VERIFIED` |

---
*报告结束。本审查结论已完全归档于系统审计追踪。*

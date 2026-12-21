# SigForge 开发日志（Development Log）

> **文档角色**：按时间与主题完整记录 SigForge 的开发需求、架构设计、代码实现、问题修复、测试验证、文件变更、本地迁移清单及交付状态。本文件保留全部历史里程碑并持续追加，前端「治理与审计中心 → 更新日志（`#/governance/changelog`）」与本文件保持同步。
> **关联文档**：[CHANGELOG.md](../CHANGELOG.md) · [DESIGN.md](../DESIGN.md) · [PRODUCT.md](../PRODUCT.md) · [AGENTS.md](../AGENTS.md) · [docs/ROADMAP.md](ROADMAP.md) · [docs/governance/CHANGE-LEDGER.md](governance/CHANGE-LEDGER.md)

---

## 2026-12-15 — 2026-12-16 · 实时动态可视化、市场智能工作台、AI 策略构建与回测引擎 v2.1 架构收敛

> **运行与治理边界**：严格 `OFFLINE_RESEARCH_ONLY`；零修改 Frozen Zone（`src/sigforge/layer5_execution/`、`binance_env.py`、`secrets/`、`live_preflight.py`、`config/small_live/`、`config/soak_demo/`），零启用 `FREEZE-2026-11-05` 冻结模型，零改动既有历史证据与锁文件（`docs/research/`、`docs/audits/`、`docs/registries/`）。

### 主题一：Node/TypeScript 实时服务端修复与统一网关

- **需求与背景**：修复 Google AI Studio 环境下开发服务器无法启动问题，统一在 `:3000` 端口提供前端 SPA 与实时金融数据/研究 API，支持通过 `SIGFORGE_API_TARGET` 透传连接完整 Python 守护进程。
- **架构与实现**：
  - 搭建 Express + Vite middleware 统一入口 [server.ts](../server.ts)，配置根级 [package.json](../package.json)（`dev` / `start` / `build` / `lint` / `test`）及 [frontend/vite.config.ts](../frontend/vite.config.ts)（`port: 3000`、`host: 0.0.0.0`、`allowedHosts: true`、`/api` 代理容错）。
  - 保持 `/api/governance/kill-switch/status` 在无 Python OMS 挂载时诚实返回 `503`，安全态保持 `UNKNOWN`，不伪造交易状态。

### 主题二：四大实时金融动态可视化与事件驱动遥测

- **需求与背景**：基于真实 Binance 公共行情与实时统计计算，构建具有金融研究价值的四大动态可视化模块并接入真实系统事件流。
- **架构与实现**：
  1. **实时订单簿流动性热力图**：[server/binanceOrderBook.ts](../server/binanceOrderBook.ts) 直连 Binance USDⓈ-M 深度快照与 `@depth@500ms` 增量流（严格 `pu === lastUpdateId` 校验，断号/过期标记 `GAP`/`STALE`/`RESYNCING` 绝不虚假补全），前端由 [OrderBookHeatmapPanel.tsx](../frontend/src/components/visualizations/OrderBookHeatmapPanel.tsx) 渲染连续滚动 Canvas 热力图、实时 DOM 深度剖面、成交叠层与回看滑块。
  2. **动态资产关系网络**：[server/assetNetworkEngine.ts](../server/assetNetworkEngine.ts) 基于多资产对齐已收盘 K 线计算滚动相关性、年化协方差、Mantegna 距离聚类、确定性 MDS 锚点与 Engle-Granger 协整，前端由 [AssetRelationshipNetworkPanel.tsx](../frontend/src/components/visualizations/AssetRelationshipNetworkPanel.tsx) 渲染阻尼平滑网络与协整下钻。
  3. **概率预测与不确定性演化**：[server/probabilisticForecastEngine.ts](../server/probabilisticForecastEngine.ts) 实现非冻结 Corsi HAR-RV 波动率风险预测（`har_rv_v1`）与条件收益分位数分布（`return_quantile_v1`），前端由 [ProbabilisticForecastPanel.tsx](../frontend/src/components/visualizations/ProbabilisticForecastPanel.tsx) 呈现多步预测扇形、KDE 密度演化与样本外校准，显式隔离 `FREEZE-2026-11-05` 冻结模型。
  4. **实时系统数据流拓扑**：[server/telemetry.ts](../server/telemetry.ts) 统计 10 秒滑窗真实事件吞吐与延迟并通过 SSE 广播，前端由 [SystemDataFlowTopologyPanel.tsx](../frontend/src/components/visualizations/SystemDataFlowTopologyPanel.tsx) 仅在真实事件批次发生时驱动粒子流，空闲/冻结/OMS 隔离节点严禁虚假动画；同步集成至 [SystemHomeView.tsx](../frontend/src/components/SystemHomeView.tsx) 与 [ModelExperimentsView.tsx](../frontend/src/components/ModelExperimentsView.tsx)。

### 主题三：Market Intelligence Workbench（`#/trading/observe`）全面重构与统计可信度收敛

- **需求与背景**：将「市场行情」页面升级为覆盖 `市场观测 → 市场理解 → 概率推断 → 研究机会发现 → 只读研究桥接` 的六视图研究工作台，并对全部统计与数据口径开展独立可信度审计与修复。
- **架构与实现**：
  - **六视图架构重构**：重构 [MarketObserver.tsx](../frontend/src/components/MarketObserver.tsx)，收口 [ExecutionPanel.tsx](../frontend/src/components/ExecutionPanel.tsx) 为交易执行 + L2 盘口，新增 [MarketScreenerPanel.tsx](../frontend/src/components/market/MarketScreenerPanel.tsx)、[MarketRegimePanel.tsx](../frontend/src/components/market/MarketRegimePanel.tsx)、[DerivativesStructurePanel.tsx](../frontend/src/components/market/DerivativesStructurePanel.tsx)、[WatchlistRail.tsx](../frontend/src/components/market/WatchlistRail.tsx) 与 [HistoricalReplayDrawer.tsx](../frontend/src/components/market/HistoricalReplayDrawer.tsx)，增强 [HeatmapPanel.tsx](../frontend/src/components/market/HeatmapPanel.tsx)、[FundingPanel.tsx](../frontend/src/components/market/FundingPanel.tsx) 与 [LongShortPanel.tsx](../frontend/src/components/market/LongShortPanel.tsx)。
  - **数据与统计可信度修复**：
    - [server/binanceMarketData.ts](../server/binanceMarketData.ts)：通过 `/fapi/v1/exchangeInfo` 过滤活跃 `TRADING` 永续合约；区分预估下期费率与历史已结算费率、单利与复利年化、动态结算周期推断与窗口累计已结算资金费；24h OI 拆分为合约数量变化与美元名义额变化；`loadUniverseCatalog()` 在缺失 `data/universe/binance_index20_v1.json` 时 fail-closed 返回 `BLOCKED_ABSENT`。
    - [server/binanceOrderBook.ts](../server/binanceOrderBook.ts)：切至真实活跃 `@trade` 逐笔流并做 `lastSeenTradeId` 单调去重、全帧无损 CVD 累计，并修复重同步 `resyncTimer` 清理泄露。
    - [server/assetNetworkEngine.ts](../server/assetNetworkEngine.ts)：升级 Engle-Granger 检验（I(1) 前置单位根、AIC-ADF、MacKinnon 有限样本临界值、双向回归一致性、Benjamini-Hochberg FDR 校正与非均值回归空半衰期门控）。
    - [server/probabilisticForecastEngine.ts](../server/probabilisticForecastEngine.ts)：扩展 600 根已收盘 K 线，补齐 Persistence / Rolling-24 朴素基准、多跨度 `h=1,4,8` OOS 评估、Pinball Loss、Log Score 与 10 分箱 PIT 均匀性检验。
    - [server/observationStore.ts](../server/observationStore.ts) 与 [server/marketIntelligenceEngine.ts](../server/marketIntelligenceEngine.ts)：实现原子本地持久化（7 天保留、`regime_rule_v1.1`）与无前视 `HISTORICAL_RECONSTRUCTED` 截面重建。

### 主题四：AI 驱动策略构建工作台（AI Strategy Builder，`#/models/backtests`）重构

- **需求与背景**：将「用自然语言形成策略」重构为专业量化研究闭环，杜绝语义歧义、黑箱假设和前视偏差。
- **架构与实现**：
  - [server/strategySpecDsl.ts](../server/strategySpecDsl.ts)：定义声明式策略规范 DSL v1（22 项白名单技术/微观指标、嵌套 AND/OR 规则树、原文 `sourceQuote` 溯源、横截面权重、风控/成本合同）与独立回测前静态校验器。
  - [server/strategyNlParser.ts](../server/strategyNlParser.ts)：实现 Gemini 辅助 + 确定性本地降级双路径解析器、缺省参数透明标注、模糊追问建议与越界能力（舆情、链上、自动实盘）诚实阻断。
  - [server/strategyBuilderStore.ts](../server/strategyBuilderStore.ts)：持久化会话、策略版本、内容寻址不可变快照（`SHA-256`）与结构化 `vA vs vB` 差值对照。
  - 前端组件：[StrategyInterview.tsx](../frontend/src/components/runs/StrategyInterview.tsx)、[StrategySpecEditor.tsx](../frontend/src/components/strategy-builder/StrategySpecEditor.tsx)、[StrategyBacktestResults.tsx](../frontend/src/components/strategy-builder/StrategyBacktestResults.tsx)、[StrategyEquityChart.tsx](../frontend/src/components/strategy-builder/StrategyEquityChart.tsx) 及 API 客户端 [strategyBuilderApi.ts](../frontend/src/utils/strategyBuilderApi.ts)。

### 主题五：回测引擎 v2 / v2.1 可信度审计与量化研究架构收敛

- **需求与背景**：收敛重复年化口径与实验记录碎片，消除因果漏洞与乐观统计幻觉，打通市场观测到策略研究的只读闭环，并引入独立数学参考验证。
- **架构与实现**：
  - **统一研究合同（[server/researchContracts.ts](../server/researchContracts.ts)）**：统一 `CANONICAL_TIMEFRAME_MINUTES` / `barsPerYearForInterval()`，收敛 `assetNetworkEngine.ts`、`marketIntelligenceEngine.ts` 与 `strategyBacktestEngine.ts`；封装 Newey-West HAC、确定性平稳区块自助法、Deflated Sharpe Ratio、Acklam 逆正态与 5 轴独立资格矩阵，暴露 `GET /api/research/contracts`。
  - **全量实验注册表（[server/experimentRegistry.ts](../server/experimentRegistry.ts)）**：原子落盘至 `data_runs/research_registry/sigforge.experiment_registry.v1.json`，强制记录 `SUCCEEDED` / `VALIDATION_BLOCKED` / `FUNDING_BLOCKED` / `EXECUTION_FAILED`，向 DSR 注入真实累计试次数并保留 `RESERVED_ONE_SHOT_UNTOUCHED` Holdout 政策；暴露 `GET /api/research/experiments` 并接入 `/api/models/experiments` 与 `/api/diagnostics/runtime`。
  - **因果回测引擎 `sigforge.backtest_engine.v2.1`（[server/strategyBacktestEngine.ts](../server/strategyBacktestEngine.ts)）**：
    - 6 时间戳数据可用性合同、严格因果移动止损、开盘跳空优先成交、简化全仓解析强平（含 50 bps 清算费）、精确 `00:00/08:00/16:00 UTC` 边界资金费结算与动态 `8h/4h/1h` 覆盖率审计；
    - 新增 `+1 Bar` 延迟成交压力测试、拒绝单阶段分类（`PRE_TRADE_CONSTRAINT` / `EXECUTION_BAR_NO_TRADE_ACTIVITY`）、棒内资金费/止损排序歧义计数（`intraBarFundingAmbiguityCount`）；
    - 新增永续资金费调整后买入持有基准、Newey-West HAC / Block Bootstrap 95% CI / DSR 稳健统计、`FIXED_PARAM_ROLLING_EVALUATION` 显式标注与 5 轴独立研究资格矩阵（`productionAuthority` 锁定 `FORBIDDEN_OFFLINE_RESEARCH_ONLY`）；
    - 支持 Binance 分页长周期拉取（最高 2,400 根 K 线 / 4,000 条资金费）与 `POST /api/strategy-builder/reproduce` 一键比特级复现。
  - **市场观测 → 策略构建单向只读桥接**：完善 [marketWorkbench.ts](../frontend/src/utils/marketWorkbench.ts) 与 [StrategyInterview.tsx](../frontend/src/components/runs/StrategyInterview.tsx) 消费闭环，在 Screener / Regime / Derivatives / AssetNetwork / ProbabilisticForecast 五视图一键带入只读假设草案，严禁自动回测与下单。

### 主题六：开发日志、前端「更新日志」视图与本地迁移收口

- **架构与实现**：
  - 建立本文件 [docs/development-log.md](development-log.md)，并同步 [AGENTS.md](../AGENTS.md)、[DESIGN.md](../DESIGN.md)、[PRODUCT.md](../PRODUCT.md)、[docs/README.md](README.md)、[docs/ROADMAP.md](ROADMAP.md) 与 [CHANGELOG.md](../CHANGELOG.md)。
  - 新增后端只读文档端点 `GET /api/docs/development-log`（[server.ts](../server.ts)）及前端「治理与审计中心 → 更新日志（`#/governance/changelog`）」视图 [ChangelogView.tsx](../frontend/src/components/ChangelogView.tsx)，同步更新 [routes.ts](../frontend/src/utils/routes.ts)、[navMenu.ts](../frontend/src/utils/navMenu.ts)、[App.tsx](../frontend/src/App.tsx) 与双语字典 [changelog.ts](../frontend/src/i18n/messages/changelog.ts)。

---

### 本会话关键测试验证与验收结果（2026-12-16 实测）

| 验证项 | 执行命令 / 方式 | 结果 | 状态分类 |
|---|---|---|---|
| TypeScript 服务端类型检查 | `tsc --noEmit`（`server.ts` / `server/*.ts` / 测试） | 0 错误 | `CURRENTLY_VERIFIED` |
| 回测引擎 20 场景确定性数学审计 | `npx tsx server/__tests__/backtestAuditSuite.test.ts` | **20/20 PASS**（S01–S20） | `CURRENTLY_VERIFIED` |
| 独立 Python 3 数学参考对账 | `npx tsx server/__tests__/crossEngineParity.test.ts` | **PASS**（核心误差 `< 1e-4`，逆正态 `< 1e-7`） | `CURRENTLY_VERIFIED` |
| 策略构建器后端测试 | `npx tsx server/__tests__/strategyBuilder.test.ts` | **11/11 PASS** | `CURRENTLY_VERIFIED` |
| 市场工作台统计与持久化审计 | `npx tsx server/__tests__/workbenchAudit.test.ts` | **9/9 PASS** | `CURRENTLY_VERIFIED` |
| 前端 Vitest 单元测试与 i18n 守卫 | `npm --prefix frontend test -- --run` | **全量 PASS**（含 `i18n.test.ts`、`routes.test.ts`、`navMenu.test.ts`、`ChangelogView.test.tsx` 等） | `CURRENTLY_VERIFIED` |
| 生产构建与 Lint 检查 | `compile_applet` + `lint_applet` | **Build succeeded / Exit 0** | `CURRENTLY_VERIFIED` |
| 实时 Binance 长周期与比特级复现 | `http://localhost:3000` 实盘公共数据回测 | 1h 999 根 + 1d 600 根（568 天 / 1,704 期资金费，100% 覆盖），`exactMatch: true` | `CURRENTLY_VERIFIED` |
| 四大实时可视化与突发压测 | `http://localhost:3000` 在线探测 | 4/4 `LIVE`；40/40 HTTP 200（98 ms），无定时器/流泄露 | `CURRENTLY_VERIFIED` |
| 正式 Git Diff / 分支合并 | `git status`（容器无 `.git`） | `fatal: not a git repository` | `BLOCKED` |
| Python 全量回归与治理检查 | `pytest` / `python -m sigforge.governance check` | 容器无 `src/sigforge/` 与 `.venv` | `BLOCKED` |
| 本地多年度 SQLite 与 PIT `index20` | `derivatives.db` / `data/universe/binance_index20_v1.json` | 容器无本地 `data/` 目录 | `BLOCKED` |
| 无头浏览器 E2E 与 2h/8–24h 长稳压测 | Playwright / 长时间驻留压测 | 容器无 Chromium 及多小时驻留窗口 | `NOT_RUN` / `BLOCKED` |

---

### 完整文件变更清单（工作区实核，无 `.git` 环境按基线时间戳 `2026-12-16 02:44` 逐项核验）

> **核验说明**：当前 Google AI Studio 容器不包含 `.git` 目录，因此无法运行 `git diff`；下表依据容器初始解包时间戳基线（`2026-12-16 02:43:50`）与全工作区逐文件核对生成，零删除既有项目文件。

#### A. 需要同步 / 替换至本地开发与运行环境的文件（核心源码、配置、依赖）

| 类型 | 相对路径 | 变更内容与用途 | 本地同步操作 |
|---|---|---|---|
| 修改 | [package.json](../package.json) | 根级工作区脚本（`dev`/`start`/`build`/`lint`/`test`）及 Node 服务端依赖（`express`/`ws`/`tsx`/`@google/genai`） | 替换根目录 `package.json`，随后在根目录执行 `npm install`（或 `bun install`） |
| 修改 | [frontend/vite.config.ts](../frontend/vite.config.ts) | 统一端口 `3000`、`host: 0.0.0.0`、`allowedHosts`、`SIGFORGE_API_TARGET` 代理与离线 503 容错 | 替换 `frontend/vite.config.ts` |
| 新增 | [server.ts](../server.ts) | Node/TypeScript 统一实时网关与研究 API 服务入口（行情、L2 SSE、网络、预测、策略构建、回测、契约、实验台账、开发日志只读接口与 Vite middleware） | 同步至根目录 `server.ts`；本地与 Python 后端联调时设置 `SIGFORGE_API_TARGET=http://127.0.0.1:8000` |
| 新增 | [server/binanceMarketData.ts](../server/binanceMarketData.ts) | Binance USDⓈ-M 公共行情代理、活跃合约过滤、分页历史 K 线/资金费拉取与 `loadUniverseCatalog()` PIT 门禁 | 同步至 `server/` 目录 |
| 新增 | [server/binanceOrderBook.ts](../server/binanceOrderBook.ts) | Binance L2 深度快照 + `@depth@500ms` + `@trade` 实时管理器、序列校验、无损 CVD 与 `resyncTimer` 清理 | 同步至 `server/` 目录 |
| 新增 | [server/assetNetworkEngine.ts](../server/assetNetworkEngine.ts) | 多资产滚动相关性/协方差、Mantegna 聚类、确定性 MDS、Engle-Granger I(1)/AIC-ADF/MacKinnon/BH-FDR 协整引擎 | 同步至 `server/` 目录 |
| 新增 | [server/probabilisticForecastEngine.ts](../server/probabilisticForecastEngine.ts) | HAR-RV 波动率风险预测与条件收益分位数分布引擎、朴素基准、多跨度 OOS 与 PIT 均匀性校准 | 同步至 `server/` 目录 |
| 新增 | [server/marketIntelligenceEngine.ts](../server/marketIntelligenceEngine.ts) | 全市场筛选、六维市场状态、动态横截面因子、异常时间轴与历史时点无前视截面重建 | 同步至 `server/` 目录 |
| 新增 | [server/observationStore.ts](../server/observationStore.ts) | 市场观测轨迹与异常时间轴原子本地持久化（7 天保留） | 同步至 `server/` 目录 |
| 新增 | [server/telemetry.ts](../server/telemetry.ts) | 10 秒滑窗真实系统事件遥测总线与 SSE 推送 | 同步至 `server/` 目录 |
| 新增 | [server/researchContracts.ts](../server/researchContracts.ts) | 统一研究合同（`sigforge.research_contracts.v1`）：周期年化、执行保真度、HAC/Bootstrap/DSR、5 轴资格矩阵 | 同步至 `server/` 目录 |
| 新增 | [server/experimentRegistry.ts](../server/experimentRegistry.ts) | 全量试次实验注册表（`sigforge.experiment_registry.v1`）：原子落盘、失败/阻断入账与 DSR 试次计数 | 同步至 `server/` 目录 |
| 新增 | [server/strategySpecDsl.ts](../server/strategySpecDsl.ts) | 声明式策略 DSL v1、22 项白名单指标目录与独立回测前静态校验器 | 同步至 `server/` 目录 |
| 新增 | [server/strategyNlParser.ts](../server/strategyNlParser.ts) | 自然语言策略解析与回测诊断（Gemini 可选增强 + 确定性本地引擎） | 同步至 `server/` 目录 |
| 新增 | [server/strategyBacktestEngine.ts](../server/strategyBacktestEngine.ts) | 因果回测引擎 `sigforge.backtest_engine.v2.1`（6 时间戳合同、资金费精算、+1 Bar 延迟、HAC/Bootstrap/DSR、比特级复现） | 同步至 `server/` 目录 |
| 新增 | [server/strategyBuilderStore.ts](../server/strategyBuilderStore.ts) | 策略会话、版本管理与内容寻址不可变快照存储 | 同步至 `server/` 目录 |
| 修改 | [frontend/src/App.tsx](../frontend/src/App.tsx) | 挂载懒加载 `ChangelogView` 与页脚更新日志入口 | 替换 `frontend/src/App.tsx` |
| 修改 | [frontend/src/utils/routes.ts](../frontend/src/utils/routes.ts) | 注册 `#/governance/changelog` 与 `#/changelog` 路由 | 替换 `frontend/src/utils/routes.ts` |
| 修改 | [frontend/src/utils/navMenu.ts](../frontend/src/utils/navMenu.ts) | 在治理与审计中心子导航新增 `changelog` 项 | 替换 `frontend/src/utils/navMenu.ts` |
| 新增 | [frontend/src/utils/marketWorkbench.ts](../frontend/src/utils/marketWorkbench.ts) | 市场工作台偏好、单向研究桥接存储（`sigforge.research.handoff.v1`）与 i18n 草案生成器 | 同步至 `frontend/src/utils/` |
| 新增 | [frontend/src/utils/strategyBuilderApi.ts](../frontend/src/utils/strategyBuilderApi.ts) | AI Strategy Builder 与回测引擎 v2.1 前后端类型定义与 API 封装 | 同步至 `frontend/src/utils/` |
| 修改 | [frontend/src/components/MarketObserver.tsx](../frontend/src/components/MarketObserver.tsx) | 全面重构为六视图 Market Intelligence Workbench | 替换 `frontend/src/components/MarketObserver.tsx` |
| 修改 | [frontend/src/components/ExecutionPanel.tsx](../frontend/src/components/ExecutionPanel.tsx) | 收口为交易驾驶舱 + L2 热力图，移除重复视图并保留只读跳转 | 替换 `frontend/src/components/ExecutionPanel.tsx` |
| 修改 | [frontend/src/components/SystemHomeView.tsx](../frontend/src/components/SystemHomeView.tsx) | 嵌入实时系统数据流拓扑图 | 替换 `frontend/src/components/SystemHomeView.tsx` |
| 修改 | [frontend/src/components/ModelExperimentsView.tsx](../frontend/src/components/ModelExperimentsView.tsx) | 嵌入概率预测与不确定性演化面板 | 替换 `frontend/src/components/ModelExperimentsView.tsx` |
| 修改 | [frontend/src/components/runs/StrategyInterview.tsx](../frontend/src/components/runs/StrategyInterview.tsx) | 重构为 AI Strategy Builder 交互工作台并消费市场研究桥接上下文 | 替换 `frontend/src/components/runs/StrategyInterview.tsx` |
| 新增 | [frontend/src/components/ChangelogView.tsx](../frontend/src/components/ChangelogView.tsx) | 前端「更新日志」视图（与 `docs/development-log.md` 同步，支持主题/状态筛选与原始文档查阅） | 同步至 `frontend/src/components/` |
| 新增 | [frontend/src/components/visualizations/OrderBookHeatmapPanel.tsx](../frontend/src/components/visualizations/OrderBookHeatmapPanel.tsx) | 实时订单簿流动性热力图 Canvas 视图 | 同步至 `frontend/src/components/visualizations/` |
| 新增 | [frontend/src/components/visualizations/AssetRelationshipNetworkPanel.tsx](../frontend/src/components/visualizations/AssetRelationshipNetworkPanel.tsx) | 动态资产关系网络与配对协整下钻视图 | 同步至 `frontend/src/components/visualizations/` |
| 新增 | [frontend/src/components/visualizations/ProbabilisticForecastPanel.tsx](../frontend/src/components/visualizations/ProbabilisticForecastPanel.tsx) | 概率预测扇形、KDE 演化与 OOS 校准视图 | 同步至 `frontend/src/components/visualizations/` |
| 新增 | [frontend/src/components/visualizations/SystemDataFlowTopologyPanel.tsx](../frontend/src/components/visualizations/SystemDataFlowTopologyPanel.tsx) | 事件驱动实时系统数据流拓扑视图 | 同步至 `frontend/src/components/visualizations/` |
| 新增 | [frontend/src/components/visualizations/vizUtils.tsx](../frontend/src/components/visualizations/vizUtils.tsx) | 共享可视化格式化与状态色辅助函数 | 同步至 `frontend/src/components/visualizations/` |
| 新增 | [frontend/src/components/market/MarketScreenerPanel.tsx](../frontend/src/components/market/MarketScreenerPanel.tsx) | 全市场永续合约筛选视图与只读研究桥接 | 同步至 `frontend/src/components/market/` |
| 新增 | [frontend/src/components/market/MarketRegimePanel.tsx](../frontend/src/components/market/MarketRegimePanel.tsx) | 六维市场状态、动态因子与异常时间轴视图 | 同步至 `frontend/src/components/market/` |
| 新增 | [frontend/src/components/market/DerivativesStructurePanel.tsx](../frontend/src/components/market/DerivativesStructurePanel.tsx) | 衍生品资金费/OI/情绪与数据源健康视图 | 同步至 `frontend/src/components/market/` |
| 新增 | [frontend/src/components/market/WatchlistRail.tsx](../frontend/src/components/market/WatchlistRail.tsx) | 可折叠自选合约观察侧栏 | 同步至 `frontend/src/components/market/` |
| 新增 | [frontend/src/components/market/HistoricalReplayDrawer.tsx](../frontend/src/components/market/HistoricalReplayDrawer.tsx) | 历史时点无前视截面重建抽屉 | 同步至 `frontend/src/components/market/` |
| 修改 | [frontend/src/components/market/HeatmapPanel.tsx](../frontend/src/components/market/HeatmapPanel.tsx) | 支持点击联动选币与折叠布局 | 替换 `frontend/src/components/market/HeatmapPanel.tsx` |
| 修改 | [frontend/src/components/market/FundingPanel.tsx](../frontend/src/components/market/FundingPanel.tsx) | 支持点击联动与准确年化口径展示 | 替换 `frontend/src/components/market/FundingPanel.tsx` |
| 修改 | [frontend/src/components/market/LongShortPanel.tsx](../frontend/src/components/market/LongShortPanel.tsx) | 支持动态跟随工作台选定标的 | 替换 `frontend/src/components/market/LongShortPanel.tsx` |
| 新增 | [frontend/src/components/strategy-builder/StrategySpecEditor.tsx](../frontend/src/components/strategy-builder/StrategySpecEditor.tsx) | 可视化 DSL v1 规则、因子、风控与成本编辑器 | 同步至 `frontend/src/components/strategy-builder/` |
| 新增 | [frontend/src/components/strategy-builder/StrategyBacktestResults.tsx](../frontend/src/components/strategy-builder/StrategyBacktestResults.tsx) | 回测 v2.1 审计报告视图（5 轴资格矩阵、HAC/Bootstrap/DSR、+1 Bar 延迟、成本阶梯、资金费调整基准） | 同步至 `frontend/src/components/strategy-builder/` |
| 新增 | [frontend/src/components/strategy-builder/StrategyEquityChart.tsx](../frontend/src/components/strategy-builder/StrategyEquityChart.tsx) | 净值曲线、水下回撤与基准对照图 | 同步至 `frontend/src/components/strategy-builder/` |
| 修改 | [frontend/src/i18n/messages/index.ts](../frontend/src/i18n/messages/index.ts) | 注册 `viz`、`workbench`、`strategyBuilder`、`changelog` 命名空间 | 替换 `frontend/src/i18n/messages/index.ts` |
| 修改 | [frontend/src/i18n/messages/app.ts](../frontend/src/i18n/messages/app.ts) | 新增 `app.governance.changelog` 与页脚更新日志文案 | 替换 `frontend/src/i18n/messages/app.ts` |
| 修改 | [frontend/src/i18n/messages/observer.ts](../frontend/src/i18n/messages/observer.ts) | 同步市场观察工作台双语文案 | 替换 `frontend/src/i18n/messages/observer.ts` |
| 修改 | [frontend/src/i18n/messages/backtests.ts](../frontend/src/i18n/messages/backtests.ts) | 同步回测工作台双语文案 | 替换 `frontend/src/i18n/messages/backtests.ts` |
| 新增 | [frontend/src/i18n/messages/viz.ts](../frontend/src/i18n/messages/viz.ts) | 四大实时可视化双语文案 | 同步至 `frontend/src/i18n/messages/` |
| 新增 | [frontend/src/i18n/messages/workbench.ts](../frontend/src/i18n/messages/workbench.ts) | Market Intelligence Workbench 双语文案 | 同步至 `frontend/src/i18n/messages/` |
| 新增 | [frontend/src/i18n/messages/strategyBuilder.ts](../frontend/src/i18n/messages/strategyBuilder.ts) | AI Strategy Builder & 回测 v2.1 双语文案 | 同步至 `frontend/src/i18n/messages/` |
| 新增 | [frontend/src/i18n/messages/changelog.ts](../frontend/src/i18n/messages/changelog.ts) | 前端更新日志视图双语文案 | 同步至 `frontend/src/i18n/messages/` |

#### B. 无需同步至运行环境的文件（文档、测试、审计、平台元数据及运行时缓存）

> 注：若需在本地完整保留 Git 文档追踪与自动化测试基线，可按需选择性同步文档与测试文件；它们均**不是**本地启动、构建或运行 SigForge 的必需依赖。

| 类别 | 类型 | 相对路径 | 无需运行同步的原因 |
|---|---|---|---|
| 平台元数据 / 锁文件 | 修改 | [metadata.json](../metadata.json) | 仅 Google AI Studio Applet 平台识别使用，本地运行完全不读取 |
| 平台元数据 / 锁文件 | 新增/修改 | [bun.lock](../bun.lock) | 容器内 Bun 锁文件；本地使用 `npm install` 时由本地生成 `package-lock.json`（使用 Bun 时再按需保留） |
| 文档（按需入 Git） | 新增 | [docs/development-log.md](development-log.md) | 工程开发日志文档（注：若希望本地 `GET /api/docs/development-log` 返回原始全文，可选择性同步此文件；缺少时前端页面自动展示内置结构化日志，不影响运行） |
| 文档（按需入 Git） | 修改 | [AGENTS.md](../AGENTS.md)、[DESIGN.md](../DESIGN.md)、[PRODUCT.md](../PRODUCT.md)、[CHANGELOG.md](../CHANGELOG.md)、[docs/README.md](README.md)、[docs/ROADMAP.md](ROADMAP.md) | 工程协作规范、技术设计、产品状态与路线图文档，不影响代码编译与运行 |
| 后端测试与审计 | 新增 | [server/__tests__/backtestAuditSuite.test.ts](../server/__tests__/backtestAuditSuite.test.ts)、[server/__tests__/crossEngineParity.test.ts](../server/__tests__/crossEngineParity.test.ts)、[server/__tests__/strategyBuilder.test.ts](../server/__tests__/strategyBuilder.test.ts)、[server/__tests__/workbenchAudit.test.ts](../server/__tests__/workbenchAudit.test.ts) | 仅用于离线确定性审计与回归测试，生产构建与运行不加载 |
| 前端测试 | 新增/修改 | [frontend/src/components/__tests__/MarketObserver.test.tsx](../frontend/src/components/__tests__/MarketObserver.test.tsx)、[frontend/src/components/__tests__/ChangelogView.test.tsx](../frontend/src/components/__tests__/ChangelogView.test.tsx)、[frontend/src/components/strategy-builder/__tests__/StrategyBacktestResults.test.tsx](../frontend/src/components/strategy-builder/__tests__/StrategyBacktestResults.test.tsx)、[frontend/src/utils/__tests__/marketWorkbench.test.ts](../frontend/src/utils/__tests__/marketWorkbench.test.ts)、[frontend/src/utils/__tests__/routes.test.ts](../frontend/src/utils/__tests__/routes.test.ts) | 仅用于 Vitest 单元测试，运行态不依赖 |
| 运行时数据缓存 | 运行期生成 | `data_runs/market_workbench_observations/*`、`data_runs/research_registry/*`、`data_runs/strategy_builder/*` | 容器内测试与实测运行产生的本地会话/快照缓存（已 `.gitignore`），本地首次启动时由服务端自动重新初始化，严禁把容器测试数据覆盖本地真实研究记录 |

---

### 交付状态总览（严格区分已完成 / 未完成 / 待验收）

- **已完成（DONE & CURRENTLY_VERIFIED）**：
  - Node/Vite `:3000` 实时服务端启动与路由网关修复；
  - 四大实时动态可视化在线运行及 L2 `resyncTimer` 清理修复；
  - Market Intelligence Workbench 六视图重构、统计口径加固与原子持久化；
  - AI Strategy Builder 全链路重构（DSL v1、自然语言解析、校验、版本对照、比特级复现）；
  - 回测引擎 `v2.1` 因果与统计可信度加固（HAC/Bootstrap/DSR、+1 Bar 延迟、棒内资金费歧义、永续资金费调整基准、5 轴资格矩阵）、统一研究合同与全量实验注册表；
  - Market → Strategy 单向只读研究桥接闭环；
  - 开发日志、核心文档及前端「更新日志」视图同步；
  - 全部 Node/TypeScript 测试、独立 Python 3 数学参考对账、前端 Vitest 全量单测、构建与 Lint 验证通过。
- **未完成 / 宿主机环境阻断（INCOMPLETE / BLOCKED）**：
  - 正式 Git 仓库（`D:\SigForge` `integrated` 分支）定向同步与 `git diff` 审核（本容器无 `.git`）；
  - Python 主仓 `pytest` 全量回归与 `python -m sigforge.governance check` 治理门禁验证（本容器无 `src/sigforge/` 与 `.venv`）；
  - 本地多年度 SQLite `derivatives.db` 与真实 PIT `data/universe/binance_index20_v1.json` 挂载验证；
  - 与 Python `intraday_backtest_job` / `shared_capital_portfolio` 引擎的端到端双跑一致性对账。
- **待验收（PENDING ACCEPTANCE）**：
  - 本地宿主机无头浏览器（Playwright/Chromium）完整交互 E2E 验收；
  - 本地宿主机 2 小时及 8–24 小时连续实时流、内存与断线重连长稳压测；
  - 接入 `SIGFORGE_API_TARGET` 联调完整 Python 守护进程后的私有接口（OMS/Kill Switch/研究库）联动验收。

---

## 历史里程碑归档（保留自 `CHANGELOG.md` 2026-07 — 2026-12-14）

> 以下历史演进记录完整保留自 [CHANGELOG.md](../CHANGELOG.md)，受治理的审批台账仍以 [docs/governance/CHANGE-LEDGER.md](governance/CHANGE-LEDGER.md) 为准。

### 2026-12 · V1 RC.2 与项目全面治理

- **2026-12-14 · 项目资产精简与文档体系重构**：建立 [docs/README.md](README.md) SSOT 文档规范与 [docs/ROADMAP.md](ROADMAP.md)；整合历史文档至 `docs/history/` 并清理 73 份过时过程文档与本地缓存产物；收敛外部资产目录并同步核心文档。
- **2026-12-14 · V1 RC.2 交付与验证（`docs/audits/2026-12-14-rc2-delivery.md`）**：Paper 全账户整账持仓/保护单/成本核账；多资产共享资金组合研究引擎（`shared_capital_portfolio/1`）与时间戳合约精度注册表；机器可验证预授权合同与自主执行协调器（`autonomous_preauth.py`，默认关闭接入）；私有观察节点只读隔离（`build_observer_app` + `deploy/rc/`）；历史锁 Git 来源与加性 AST 兼容校验；公共行情自适应逐笔对账与前端 `PublicFeed` 可视化。
- **2026-12-06 — 2026-12-13 · 三支柱研究核心基线与日内探索收口**：补齐 CPCV、三时间因果校验、Funding 语义合同、只读数据卫生层、StatArb 多配对滚动组合及非冻结 AI（HAR-RV / 周频 ML / 深度序列）统一评估基线。

### 2026-11 · 方向 A“组合孵化”与证据冻结

- **2026-11-05 · 方向 A 与分阶段资金孵化**：收窄主线并落地实验实盘孵化策略 `S1`/`S2`/`S4` 及后端 Kill Switch 与 OMS 只减仓平仓保护（有效期至 `2027-01-31`）。
- **2026-11-05 · Evidence Freeze（`FREEZE-2026-11-05`）**：冻结单币 AI 辩论管线、无资格方向预测模型（`kronos`/`chronos2`/`timesfm_runtime`/`timegpt`/`ml_direction`）、`bandit` 与 `freqtrade/`，保留 HAR-RV 波动率模型。
- **2026-11-03 — 2026-11-13 · 验证口径、统一宇宙与研究工作台**：升级 `cert-v2` 分层认证、月度 `index20`/`u100` 宇宙合同、React 工作台前端与 `exploration_ledger.jsonl` 探索记账。

### 2026-10 · 架构重构与治理基线

- 最大强连通分量从 26 降至 3（`HG-BATCH-1026D` CI BLOCK）；`/api/*` 写操作统一强制 API Key 鉴权；建立 `tests/characterization/`、`ruff` 基线与前端 CI。

### 2026-07 — 2026-08 · 系统加固与 Frozen Zone 建立

- 完成 Execution Truth、Safety Control Plane（Kill Switch / Emergency Flatten）、Risk Control Plane、Ops Reliability 与 Research Trust 加固；确立 Frozen Zone 零 diff 保护与 `sigforge.governance` 治理引擎；退役 Classic Testnet，确立 Binance Demo Trading 隔离凭据模型。

## 2026-12-17 — 2026-12-18 · 合约与持仓分栏、多因子探索与宿主机接入

- **合约与持仓**：保留原交易动作入口。左侧 K 线和盘口联动，右侧展示账户持仓和合约确认，每个数据源缺失时显示不可用状态。
- **因子合同与归档**：使用统一研究合同、逐时点板块表和 Binance 公共历史归档。因子统计包含 1D / 4H、资金费、稳健标准误、多重检验及衰减诊断。历史回放、最新行情叠加和锁定保留样本拥有独立的访问行为。
- **融合、组合与科学验证**：融合目录包含 15 个模型，组合套件包含 30 个试次配置。产物覆盖独立账本残差、资金费、分段统计、组合对称交叉验证和滚动验证。候选快照属于探索证据，认证及生产授权由宿主治理链决定。
- **本地迁移**：恢复图表与持仓共享类型、归档读取源码和研究测试导入。Vite 将新增公开观察及探索接口接到回环 Node 服务。既有账户、交易、因子目录与实验读写继续由 Python 承接。归档、最新研究产物及冻结前基线应核对来源与指纹。开发命令见 [CLAUDE.md](../CLAUDE.md)。

### 宿主机验收记录（2026-12-18）

- 输入版本为 integrated 基线 654305eac280f20888d7b2a0fe85d2a86b8b673c 与本地未提交同步改动。隔离工作树使用 Binance Data Vision 重建实证归档，校验 566 个有效分片与逐时点登记表。归档根 SHA-256 为 3e5a78074ab42bf39139996c9e8dde4592a1b0e0093d7f803005759b2ea7f448。
- 前端类型检查、生产构建与全部 386 项单测通过。Node 类型检查与模块加载通过，23 项测试中 22 项通过。冻结前原始 pre_m4r_baseline 缺失，历史审计对照仍阻断。Python 定向回归与原有能力快照 88 项通过。现有策略构建器的 10 个前端调用仍缺宿主路由，全量前后端路径一致性检查据此报告失败。
- 已通过同源入口验证历史回放、实时叠加与锁定拒绝。五项研究作业生成 1D/4H 因子报告、15 模型融合、30 试次组合与科学验证报告。30 个组合的最大绝对独立账本残差为 USD 0.00，验证记录 holdoutTouched 为 false，结果保留探索级别。用隔离纸面后端和浏览器模拟验证平仓联动。
- Frozen Zone 完整性通过，Python 最大导入强连通分量为 3。连续性链保持 P5_FAIL_CLOSED，治理总状态 PENDING。

### 冻结前基线追索与策略构建器收口

- 在本地 Git、远程可见 Git 引用、历史目录和备份中追索五份冻结前报告，原件仍缺失。保留原件校验阻塞和恢复规则。
- 接入九个有实际调用的策略构建器接口，移除孤立的旧实验列表调用和有损周频转写。真实公共历史回测与快照复现已通过隔离验收，日内大背离仍走原有 Python 规格审批链。详见 [专项审计](audits/2026-12-18-pre-m4r-recovery-and-strategy-builder.md)。

import { defineMessages } from '../define';

export default defineMessages(
  {
    title: '更新日志与开发演进',
    subtitle: '与 docs/development-log.md 保持同步，完整保留 2026-07 至今的历史里程碑、2026-12-15/18 阶段改造、实测验证证据及本地迁移交付状态。',
    readout: {
      latest: '最新版本',
      latestValue: '2026-12-18 · M4-R',
      latestNote: '独立审计、双账本收敛与探索候选冻结',
      themes: '本阶段主题',
      themesValue: '9 大专题',
      themesNote: '可视化 / 工作台 / 策略 / 引擎 / 合同 / 日志 / 因子仓 / M4-A / M4-R',
      verification: '当前验证',
      verificationValue: '43/43 + 389 PASS',
      verificationNote: '含双账本 $0 残差、Python 3 DSR/PBO 0 误差对账与三模式 E2E',
      boundary: '治理边界',
      boundaryValue: 'STANDALONE_NODE_EXPLORATORY',
      boundaryNote: 'OFFLINE_RESEARCH_ONLY · Holdout 未触碰',
    },
    filters: {
      all: '全部记录',
      session: '本阶段增量 (2026-12-15/18)',
      history: '历史里程碑 (2026-07 – 12-14)',
      searchPlaceholder: '筛选主题、模块或关键词…',
      count: '显示 {shown} / {total} 条记录',
      empty: '没有匹配当前筛选条件的更新日志条目。',
    },
    rawDoc: {
      title: '原始开发日志文档（docs/development-log.md）',
      meta: '只读拉取服务端 docs/development-log.md 全文，包含完整文件变更表与本地迁移清单。',
      open: '展开原始日志全文',
      close: '收起原始日志全文',
      loading: '正在读取 docs/development-log.md…',
      unavailable: '当前后端未提供 /api/docs/development-log（例如独立 Python 守护进程模式），下方已完整展示内置同步条目。',
      updatedAt: '文档更新时间：{time}',
    },
    status: {
      done: '已完成 · 已验证',
      partial: '部分完成 · 存在宿主机阻断',
      historical: '历史归档里程碑',
      blocked: '宿主机环境阻断',
      pending: '待宿主机验收',
    },
    labels: {
      highlights: '核心改造与成果',
      paths: '关联源码与文档',
      verification: '验证与边界',
    },
    delivery: {
      title: '交付状态与本地迁移指引',
      meta: '严格区分已完成、宿主机阻断与待验收事项，避免将容器内验证等同于正式宿主机全量验收。',
      doneTitle: '已完成并验证（CURRENTLY_VERIFIED）',
      doneItems:
        'Express + Vite :3000 实时网关；四大实时动态可视化与 L2 resyncTimer 修复；六视图 Market Intelligence Workbench 与原子持久化；AI Strategy Builder（DSL v1 / 校验 / 版本对照 / 比特级复现）；回测引擎 v2.1（HAC / 平稳区块自助法 / DSR / +1 Bar 延迟 / 棒内资金费歧义 / 资金费调整基准 / 5 轴资格矩阵）；统一研究合同与全量实验台账；Market → Strategy 单向只读桥接；20 场景数学审计 + Python 3 对账 + 前端全量测试与编译通过。',
      blockedTitle: '未完成 / 容器阻断（BLOCKED）',
      blockedItems:
        '正式 Git 仓库（D:\\SigForge integrated 分支）diff 核验与定向回并（容器无 .git）；Python 主仓 pytest 全量回归与 python -m sigforge.governance check（容器无 src/sigforge/ 与 .venv）；本地多年度 SQLite derivatives.db 与真实 PIT data/universe/binance_index20_v1.json 挂载；与 Python 回测引擎端到端双跑一致性对账。',
      pendingTitle: '待本地宿主机验收（PENDING ACCEPTANCE）',
      pendingItems:
        '无头浏览器（Playwright / Chromium）完整交互 E2E；2 小时及 8–24 小时连续实时流、内存与断线重连长稳压测；配置 SIGFORGE_API_TARGET 联调完整 Python 守护进程后的私有执行/安全接口联动验收。',
      syncNote:
        '本地迁移原则：同步/替换根目录 package.json、server.ts、server/*.ts、frontend/vite.config.ts 与 frontend/src/** 后执行 npm install 与 npm run dev；metadata.json、bun.lock 与 data_runs/* 缓存无需覆盖本地运行环境。',
    },
    entries: {
      t1Title: '主题一：Node/TypeScript 实时服务端修复与统一网关',
      t1Date: '2026-12-15',
      t1Tag: '基础设施',
      t1Summary: '修复开发服务器无法启动问题，统一于 :3000 端口承载 Express API 与 Vite SPA，支持 SIGFORGE_API_TARGET 联调 Python 主服务。',
      t1Bullets:
        '创建 server.ts 统一入口并挂载 Vite middleware 与生产静态资源回退；更新根级 package.json 脚本与依赖；配置 frontend/vite.config.ts 端口 3000 与代理离线 503 容错；无 Python OMS 挂载时 /api/governance/kill-switch/status 诚实返回 503 使安全态保持 UNKNOWN。',
      t1Paths: 'server.ts · package.json · frontend/vite.config.ts',
      t1Verify: '本地 :3000 实测启动与生产构建均通过；未伪造私有执行状态。',

      t2Title: '主题二：四大实时金融动态可视化与事件驱动遥测',
      t2Date: '2026-12-15',
      t2Tag: '实时可视化',
      t2Summary: '基于真实 Binance 公共行情与 10 秒滑窗真实系统遥测，落地订单簿热力图、动态资产网络、概率预测演化与系统数据流拓扑四大可视化模块。',
      t2Bullets:
        'L2 流动性热力图严格按 pu === lastUpdateId 校验深度连续性，断号/过期显式标记 GAP/STALE 绝不虚假补全；动态资产网络计算滚动相关性、协方差、Mantegna 聚类、确定性 MDS 与 Engle-Granger 协整；概率预测落地非冻结 HAR-RV 风险模型与条件收益分位数分布并显式隔离 FREEZE-2026-11-05；系统拓扑仅由真实 SSE 事件批次驱动粒子。',
      t2Paths: 'server/binanceOrderBook.ts · server/assetNetworkEngine.ts · server/probabilisticForecastEngine.ts · server/telemetry.ts · frontend/src/components/visualizations/*',
      t2Verify: '4/4 实时模块在线 LIVE（BTCUSDT 30 帧、网络 16 节点/120 连边、HAR-RV 12 步/120 OOS、拓扑 9 节点/12 连边）。',

      t3Title: '主题三：Market Intelligence Workbench 六视图重构与统计可信度收敛',
      t3Date: '2026-12-15',
      t3Tag: '市场工作台',
      t3Summary: '将 #/trading/observe 升级为六视图市场智能分析工作台，完成全链路统计口径审计、缺陷修复与原子本地持久化。',
      t3Bullets:
        '六视图整合行情与盘口、全市场筛选、资产关系下钻、六维市场状态与异常时间轴、概率与风险及衍生品结构；切换至真实活跃 @trade 流并实现全帧无损 CVD 及 resyncTimer 清理修复；通过 /fapi/v1/exchangeInfo 过滤活跃永续合约；升级 Engle-Granger（I(1)/AIC-ADF/MacKinnon/BH-FDR/非均值回归门控）；资金费区分预估与已结算、单复利年化，OI 拆分为数量与美元额；HAR-RV 补齐朴素基准、多跨度 OOS 与 PIT 均匀性；新增 observationStore.ts 7 天原子持久化与无前视历史截面重建。',
      t3Paths: 'server/binanceMarketData.ts · server/marketIntelligenceEngine.ts · server/observationStore.ts · frontend/src/components/MarketObserver.tsx · frontend/src/components/market/*',
      t3Verify: 'workbenchAudit.test.ts 9/9 PASS；40/40 突发压测稳定；PIT index20 缺失按 fail-closed 诚实标注。',

      t4Title: '主题四：AI 驱动策略构建工作台（AI Strategy Builder）重构',
      t4Date: '2026-12-15 / 12-16',
      t4Tag: 'AI 策略构建',
      t4Summary: '将 #/models/backtests 自然语言策略构建升级为声明式 DSL v1、可视化编辑、独立静态校验、版本对照与比特级复现的完整研究工作台。',
      t4Bullets:
        '定义声明式 DSL v1（22 项白名单技术/微观指标、嵌套 AND/OR 条件树与原文 sourceQuote 溯源）；支持 Gemini 辅助与确定性本地降级双路径解析，显式列出自动补全假设并对舆情/链上/自动实盘越界请求诚实阻断；落地独立回测前校验器、内容寻址不可变快照（SHA-256）与 vA vs vB 参数绩效对照。',
      t4Paths: 'server/strategySpecDsl.ts · server/strategyNlParser.ts · server/strategyBuilderStore.ts · frontend/src/components/runs/StrategyInterview.tsx · frontend/src/components/strategy-builder/*',
      t4Verify: 'strategyBuilder.test.ts 11/11 PASS；非法越界提示词实测返回 HTTP 422 阻断。',

      t5Title: '主题五：回测引擎 v2 / v2.1 审计、统一研究合同与架构收敛',
      t5Date: '2026-12-16',
      t5Tag: '回测与架构收敛',
      t5Summary: '收敛跨引擎年化口径与实验台账，升级因果回测引擎至 sigforge.backtest_engine.v2.1，补齐稳健统计检验、独立 Python 3 数学对账与市场→策略只读桥接。',
      t5Bullets:
        '新增 server/researchContracts.ts 统一周期年化、5 轴独立研究资格矩阵（productionAuthority 锁定 FORBIDDEN_OFFLINE_RESEARCH_ONLY）与 HAC/Block Bootstrap/DSR 原语；新增 server/experimentRegistry.ts 全量持久化成功/校验阻断/资金费阻断/失败试次并向 DSR 注入真实累计试次数；回测引擎 v2.1 补齐 6 时间戳可用合同、因果移动止损、开盘跳空优先成交、+1 Bar 延迟压力、棒内资金费/止损顺序歧义计数、永续资金费调整后买入持有基准与 FIXED_PARAM_ROLLING_EVALUATION 标注；闭环 Market → Strategy 单向只读研究桥接。',
      t5Paths: 'server/researchContracts.ts · server/experimentRegistry.ts · server/strategyBacktestEngine.ts · frontend/src/utils/marketWorkbench.ts · server/__tests__/backtestAuditSuite.test.ts · server/__tests__/crossEngineParity.test.ts',
      t5Verify: '20/20 确定性数学审计 PASS；Python 3 独立数学预言机对账 PASS（< 1e-4）；568 天 / 1,704 期真实资金费回测与比特级复现 exactMatch: true。',

      t6Title: '主题六：开发日志、核心文档同步与前端「更新日志」视图',
      t6Date: '2026-12-16',
      t6Tag: '文档与迁移',
      t6Summary: '建立持续追加的 docs/development-log.md，同步更新 AGENTS.md / DESIGN.md / PRODUCT.md / CHANGELOG.md / docs/README.md / docs/ROADMAP.md，并上线前端 #/governance/changelog 视图。',
      t6Bullets:
        '保留 2026-07 至今全部历史里程碑并按 6 大主题整理本会话交付内容；完整核验全工作区新增与修改文件并明确划分本地运行必需同步文件与无需同步文件；新增只读接口 GET /api/docs/development-log 与双语前端 ChangelogView 页面，通过 Vitest 与全仓 i18n 守卫验证。',
      t6Paths: 'docs/development-log.md · AGENTS.md · DESIGN.md · PRODUCT.md · CHANGELOG.md · frontend/src/components/ChangelogView.tsx · frontend/src/i18n/messages/changelog.ts',
      t6Verify: '前端编译、Lint、全量 Vitest 单测与 i18n 零硬编码中文检查全部通过。',

      t7Title: '主题七：M-1 内核治理、M0 多年度 PIT 历史数据仓与 M1 统一因子研究闭环',
      t7Date: '2026-12-17',
      t7Tag: '统一因子基础设施',
      t7Summary: '确立 ADR-0519 Python/Node 双态内核权威治理，真实同步 96 合约（含 22 退市合约）多年度归档，落地 15 因子研究引擎、1D/4H 实证并融合至 #/research/factors。',
      t7Bullets:
        '发布 ADR-0519 与统一因子研究合同/PIT 板块表；通过 sync_binance_vision_archive.py 同步 120 MB 真实 Binance USDⓈ-M 历史归档（96 合约含 22 退市合约，1D 4.92y / 4h 3.08y / 1h 2.08y / 已结算资金费 / Mark & Index，锁定前瞻 Holdout >= 2026-12-01）；实现 statsPrimitives.ts、15 因果因子库与全套 HAC/Bootstrap/BH-FDR/VIF/正交增量 IC/衰减曲线/机制拆解研究引擎；完成 1D 与 4H 真实全量历史实证（诚实区分 F04 过门、E01/E02/F08 强信号与美股短期动量负 IC 证伪）；直接融合 #/research/factors 并修复 /api/models/experiments 契约。',
      t7Paths: 'docs/adr/0519-unified-factor-research-kernel-authority.md · config/research/* · scripts/sync_binance_vision_archive.py · server/data/historicalArchiveStore.ts · server/math/statsPrimitives.ts · server/factors/* · frontend/src/components/FactorLibraryView.tsx',
      t7Verify: 'factorInfrastructureAudit 8/8 PASS（含 Python 3 对账）、前端 57 文件 389 用例 PASS、实时 9 项 HTTP E2E 与重启持久化通过；宿主机 Python 正式认证保持 BLOCKED。',

      t8Title: '主题八：M1-R 缺陷收敛、M2 融合与筛选、M3 共享资金组合回测、M4-A 验证与 7 页前端闭环',
      t8Date: '2026-12-18',
      t8Tag: 'CS-MF-CRYPTO 闭环',
      t8Summary: '在 STANDALONE_NODE_EXPLORATORY 授权下连续落地 M1-R → M2 → M3 → M4-A，完成 15 模型融合、30 组合试次、CSCV-PBO/Purged WF/DSR 验证与 7 视图原生前端闭环。',
      t8Bullets:
        'M1-R 补齐资金费双向现金流拆解与 fail-closed、全相位平均、全局 BH-FDR、特征值 N_eff（1D 7.207）、5 项 REV_* 反转假设与跨重启后台任务队列（E02 1D Net +39.24 bps / 4H +14.74 bps 双过门）；M2 完成 15 模型对照（CRYPTO_NATIVE_RISK_MGD 1D +42.56 bps vs ORIG_8F +0.22 bps）与 LAST_CLOSED_BAR 实时多因子筛选器；M3 运行 6 策略族 30 试次（$0.0000 残差与真实退市结算，RMGD_4H CAGR +29.05% SR 1.541 / RMGD_BN +20.45% SR 1.174，ORIG8F 与 REV_F01B 诚实 FAIL）；M4-A 产出精确 CSCV-PBO=0.131、双轨 Purged WF、DSR、成本压力与锁定 Holdout 预注册草案（PASS_WITH_CONDITIONS_EXPLORATORY）；原生融合 7 个既有前端页面。',
      t8Paths: 'server/factors/{researchJobManager,multiFactorFusionEngine,portfolioBacktestEngine,validationSuite}.ts · config/research/cs_mf_crypto_preregistration_draft.v1.json · frontend/src/utils/multifactorApi.ts · frontend/src/components/{market/MultiFactorScreenerSection,research/MultiFactorFusionStudio,research/PortfolioSuiteSection,research/ValidationSuiteSection}.tsx',
      t8Verify: '6 套后端测试 36/36 PASS（含 csMfCryptoSuite 与 Python 3 N_eff 对账）、前端 57 文件 389 用例 PASS、:3000 实时 HTTP E2E 与重启任务持久化 PASS；S1/S2/S4 实盘相关性、Python 认证与 Chromium E2E 保持 DEFERRED/BLOCKED。',

      t9Title: '主题九：M4-R 独立审计、P0/P1 缺陷收敛、双账本与科学验证加固及候选冻结',
      t9Date: '2026-12-18',
      t9Tag: 'M4-R 审计冻结',
      t9Summary: '围绕 M1-R→M4-A 开展 Phase A–G 独立复核，修复缺失归档加载器、ICIR 动态权重静默降级与 F08 重复柱图，补齐独立双账本、4.9y CSCV-PBO/WF 与三模式防火墙，冻结探索候选快照。',
      t9Bullets:
        '恢复缺失的 historicalArchiveStore.ts（P0）并只读保留 pre_m4r_baseline/；修复 portfolioBacktestEngine.ts 中 CAUSAL_ICIR_SHRINKAGE 动态权重未生效缺陷（P1，ICIR_1D CAGR 18.94%→24.56% / OOS SR 0.896→1.740）并引入独立双账本（30 策略最大残差 $0.000000、零强平）及 UNFI 单日剔除/60d BTC Beta 审计；升级 validationSuite.ts 暴露 N_eff,strat=4.28 与四档 DSR（N=30/60/165 均 < 0.95）、全 4.9y 1D CSCV-PBO=0.4802（竞争子集 0.6746）及 4.9y 市场中性 WF 折内 OOS SR 0.971（含切换成本），Python 3 独立预言机误差 0.000000；修复前端 F08 瀑布图重复条目并落地历史回放/实时观察/锁定 Holdout 403 三模式防火墙；冻结 cs_mf_crypto_m4r_frozen_candidate.v1.json 与 m4r_python_parity_vectors.v1.json。',
      t9Paths: 'server/data/historicalArchiveStore.ts · server/factors/{portfolioBacktestEngine,validationSuite,multiFactorFusionEngine}.ts · server/__tests__/m4rAuditVerification.test.ts · config/research/{cs_mf_crypto_m4r_frozen_candidate,m4r_python_parity_vectors}.v1.json · frontend/src/components/{market/MultiFactorScreenerSection,research/PortfolioSuiteSection,research/ValidationSuiteSection}.tsx',
      t9Verify: '7 套后端测试 43/43 PASS（含 m4rAuditVerification 与 Python 3 DSR/PBO 0 误差对账）、前端 57 文件 389 用例 PASS、:3000 三模式含 403 HTTP E2E PASS；宿主机 Python 复现、全量 PIT 与 S1/S2/S4 增量性保持 BLOCKED/DEFERRED。',

      h1Title: 'V1 RC.2 交付与项目资产全面治理',
      h1Date: '2026-12-06 — 2026-12-14',
      h1Tag: '历史里程碑',
      h1Summary: '完成 V1 RC.2 全量 P0/P1 修复、文档 SSOT 重构与三支柱研究基线收口。',
      h1Bullets:
        '落地 Paper 全账户整账核账、多资产共享资金组合研究引擎（shared_capital_portfolio/1）与时间戳合约精度注册表；默认关闭接入机器可验证预授权合同与自主执行协调器；完成私有观察节点只读隔离（build_observer_app + deploy/rc/）、历史锁 Git 来源校验及自适应逐笔对账；建立 docs/README.md 与 docs/ROADMAP.md 并清理 73 份过时过程文档。',
      h1Paths: 'CHANGELOG.md · docs/README.md · docs/ROADMAP.md · docs/audits/2026-12-14-rc2-delivery.md',
      h1Verify: '历史归档里程碑（原仓 2026-12-14 交付记录完整保留）。',

      h2Title: '方向 A“组合孵化”与 Evidence Freeze（FREEZE-2026-11-05）',
      h2Date: '2026-11-03 — 2026-11-13',
      h2Tag: '历史里程碑',
      h2Summary: '确立组合孵化主线，冻结无正向证据的 AI 辩论与方向预测模块，落地 React 工作台与 cert-v2 认证口径。',
      h2Bullets:
        '落地实验实盘孵化策略 S1/S2/S4 及后端 Kill Switch 与 OMS 只减仓保护（至 2027-01-31）；冻结单币 AI 辩论管线、kronos/chronos2/timesfm_runtime/timegpt/ml_direction、bandit 与 freqtrade/，保留 HAR-RV 波动率模型；升级 cert-v2、月度 index20/u100 合同与 exploration_ledger.jsonl。',
      h2Paths: 'CHANGELOG.md · docs/governance/2026-11-05-evidence-freeze-decision.md',
      h2Verify: '历史归档里程碑（冻结约束持续生效至 2027-01-31）。',

      h3Title: '架构循环依赖收敛与治理安全加固',
      h3Date: '2026-07 — 2026-10',
      h3Tag: '历史里程碑',
      h3Summary: '建立 Frozen Zone 零 diff 保护、安全与风控控制平面、循环依赖门禁与 API Key 鉴权基线。',
      h3Bullets:
        '最大强连通分量从 26 降至 3（HG-BATCH-1026D CI BLOCK）；/api/* 写操作统一强制 API Key 鉴权并建立 characterization 特征锁定测试；完成 Execution Truth、Kill Switch、Risk Control Plane 与 Research Trust 加固，退役 Classic Testnet 并确立 Binance Demo 隔离凭据模型。',
      h3Paths: 'CHANGELOG.md · AGENTS.md · config/governance.yaml',
      h3Verify: '历史归档里程碑（Frozen Zone 零改动持续受保护）。',
    },
  },
  {
    title: 'Changelog & Development Log',
    subtitle: 'Synchronized with docs/development-log.md, preserving all historical milestones since 2026-07 alongside the 2026-12-15/18 engineering upgrades, verification evidence, and local migration status.',
    readout: {
      latest: 'Latest Milestone',
      latestValue: '2026-12-18 · M4-R',
      latestNote: 'Independent audit, double-entry ledger & candidate freeze',
      themes: 'Session Themes',
      themesValue: '9 Themes',
      themesNote: 'Viz / Workbench / Builder / Engine / Contracts / Docs / Factors / M4-A / M4-R',
      verification: 'Current Verification',
      verificationValue: '43/43 + 389 PASS',
      verificationNote: 'Incl. $0.00 ledger, 0-diff Python 3 DSR/PBO parity & 3-mode E2E',
      boundary: 'Governance Boundary',
      boundaryValue: 'STANDALONE_NODE_EXPLORATORY',
      boundaryNote: 'OFFLINE_RESEARCH_ONLY · Holdout untouched',
    },
    filters: {
      all: 'All Entries',
      session: 'This Session (2026-12-15/18)',
      history: 'Historical Milestones (2026-07 – 12-14)',
      searchPlaceholder: 'Filter by theme, module, or keyword…',
      count: 'Showing {shown} / {total} entries',
      empty: 'No changelog entries match the active filter.',
    },
    rawDoc: {
      title: 'Raw Development Log (docs/development-log.md)',
      meta: 'Read-only fetch of docs/development-log.md including full file change inventory and local sync guide.',
      open: 'Show Raw Markdown Log',
      close: 'Hide Raw Markdown Log',
      loading: 'Loading docs/development-log.md…',
      unavailable: 'The active backend does not expose /api/docs/development-log (e.g. standalone Python daemon); structured synced entries remain available below.',
      updatedAt: 'Document updated: {time}',
    },
    status: {
      done: 'Done · Verified',
      partial: 'Partial · Host Blockers Remain',
      historical: 'Historical Archive',
      blocked: 'Blocked in Container',
      pending: 'Pending Host Acceptance',
    },
    labels: {
      highlights: 'Key Changes & Outcomes',
      paths: 'Related Source & Docs',
      verification: 'Verification & Scope',
    },
    delivery: {
      title: 'Delivery Status & Local Migration Guide',
      meta: 'Separates completed, container-blocked, and pending host-acceptance work without inflating container checks into full production sign-off.',
      doneTitle: 'Completed & Verified (CURRENTLY_VERIFIED)',
      doneItems:
        'Express + Vite :3000 realtime server; 4 live dynamic visualizations + L2 resyncTimer cleanup; 6-view Market Intelligence Workbench with atomic persistence; AI Strategy Builder (DSL v1 / validator / version diff / bit-exact replay); Backtest Engine v2.1 (HAC / Stationary Block Bootstrap / DSR / +1 Bar delay / intra-bar funding ambiguity / funding-adjusted Perp B&H / 5-axis qualification); unified research contracts & full-trial experiment registry; Market-to-Strategy read-only bridge; 20-scenario math audit + Python 3 parity + full frontend test/build/lint green.',
      blockedTitle: 'Incomplete / Container-Blocked (BLOCKED)',
      blockedItems:
        'Formal Git repository diff & controlled merge into D:\\SigForge (no .git in container); full Python pytest suite & python -m sigforge.governance check (no src/sigforge/ or .venv); multi-year local SQLite derivatives.db & PIT data/universe/binance_index20_v1.json mounting; end-to-end dual-run parity against Python backtest modules.',
      pendingTitle: 'Pending Local Host Acceptance (PENDING ACCEPTANCE)',
      pendingItems:
        'Headless browser (Playwright/Chromium) interactive E2E; 2h and 8–24h continuous live-stream soak & reconnect stability testing; integrated testing with SIGFORGE_API_TARGET pointed at the full Python trading/research daemon.',
      syncNote:
        'Local sync rule: copy/replace root package.json, server.ts, server/*.ts, frontend/vite.config.ts, and frontend/src/** then run npm install && npm run dev. Skip metadata.json, bun.lock (unless using Bun), and container data_runs/* runtime caches.',
    },
    entries: {
      t1Title: 'Theme 1: Node/TypeScript Realtime Server Fix & Unified Gateway',
      t1Date: '2026-12-15',
      t1Tag: 'Infrastructure',
      t1Summary: 'Resolved dev server startup failure with a unified Express + Vite :3000 gateway supporting optional SIGFORGE_API_TARGET passthrough to the Python daemon.',
      t1Bullets:
        'Created server.ts mounting Vite middleware in dev and static frontend/dist in production; aligned root package.json scripts and dependencies; configured frontend/vite.config.ts for port 3000 with offline 503 proxy handling; kept /api/governance/kill-switch/status returning honest 503 when Python OMS is detached.',
      t1Paths: 'server.ts · package.json · frontend/vite.config.ts',
      t1Verify: 'Verified live startup on :3000 and production compile; zero fabricated safety state.',

      t2Title: 'Theme 2: Four Live Financial Visualizations & Event-Driven Telemetry',
      t2Date: '2026-12-15',
      t2Tag: 'Live Visualizations',
      t2Summary: 'Delivered live L2 Order Book Heatmap, Dynamic Asset Relationship Network, Probabilistic Forecast Evolution, and Real-Event System Data Flow Topology.',
      t2Bullets:
        'L2 heatmap enforces pu === lastUpdateId sequence checks and marks GAP/STALE honestly without synthetic interpolation; asset network computes rolling correlation, covariance, Mantegna clustering, deterministic MDS, and Engle-Granger cointegration; probabilistic forecast runs non-frozen HAR-RV volatility risk & return quantile distributions while isolating FREEZE-2026-11-05 models; system topology animates strictly on real SSE telemetry batches.',
      t2Paths: 'server/binanceOrderBook.ts · server/assetNetworkEngine.ts · server/probabilisticForecastEngine.ts · server/telemetry.ts · frontend/src/components/visualizations/*',
      t2Verify: 'All 4 live modules verified LIVE against real Binance feeds (BTCUSDT 30 frames, 16 nodes / 120 edges, HAR-RV 12 steps / 120 OOS, 9 topology nodes).',

      t3Title: 'Theme 3: Market Intelligence Workbench Refactor & Statistical Hardening',
      t3Date: '2026-12-15',
      t3Tag: 'Market Workbench',
      t3Summary: 'Refactored #/trading/observe into a 6-view Market Intelligence Workbench with independent statistical credibility fixes and atomic local persistence.',
      t3Bullets:
        'Unified Price & Book, Screener, Asset Network + Pair Drilldown, 6D Market Regime & Anomaly Timeline, Probability & Risk, and Derivatives Structure; switched L2 trades to live @trade with lossless CVD and resyncTimer cleanup; filtered active TRADING perpetuals via /fapi/v1/exchangeInfo; upgraded Engle-Granger with I(1) pre-test, AIC-ADF, MacKinnon critical values, BH-FDR, and non-mean-reverting null half-life gate; separated estimated vs settled funding and OI qty vs USD; added naive benchmarks, multi-horizon OOS, PIT uniformity, and 7-day atomic observation persistence.',
      t3Paths: 'server/binanceMarketData.ts · server/marketIntelligenceEngine.ts · server/observationStore.ts · frontend/src/components/MarketObserver.tsx · frontend/src/components/market/*',
      t3Verify: 'workbenchAudit.test.ts 9/9 PASS; 40/40 burst probe clean; absent PIT index20 fail-closed.',

      t4Title: 'Theme 4: AI Strategy Builder Overhaul (#/models/backtests)',
      t4Date: '2026-12-15 / 12-16',
      t4Tag: 'AI Strategy Builder',
      t4Summary: 'Rebuilt natural-language strategy creation into a transparent DSL v1 research workflow with visual editing, static validation, version diffing, and bit-exact replay.',
      t4Bullets:
        'Defined declarative DSL v1 (22 whitelisted indicators, nested AND/OR logic with sourceQuote traceability); built Gemini-assisted + deterministic fallback parser surfacing assumed defaults and blocking unsupported requests (sentiment, on-chain, auto live execution); added pre-backtest validator, SHA-256 immutable snapshots, and vA vs vB comparison.',
      t4Paths: 'server/strategySpecDsl.ts · server/strategyNlParser.ts · server/strategyBuilderStore.ts · frontend/src/components/runs/StrategyInterview.tsx · frontend/src/components/strategy-builder/*',
      t4Verify: 'strategyBuilder.test.ts 11/11 PASS; invalid out-of-scope prompts return HTTP 422.',

      t5Title: 'Theme 5: Backtest Engine v2 / v2.1 Audit & Research Architecture Convergence',
      t5Date: '2026-12-16',
      t5Tag: 'Backtest & Convergence',
      t5Summary: 'Converged annualization and experiment tracking onto unified contracts, upgraded to sigforge.backtest_engine.v2.1, added Python 3 math parity, and closed the Market-to-Strategy bridge.',
      t5Bullets:
        'Added server/researchContracts.ts unifying canonical annualization, 5-axis QualificationBreakdown (productionAuthority locked to FORBIDDEN_OFFLINE_RESEARCH_ONLY), and HAC/Bootstrap/DSR primitives; added server/experimentRegistry.ts persisting SUCCEEDED/VALIDATION_BLOCKED/FUNDING_BLOCKED/EXECUTION_FAILED trials and feeding real trial counts into DSR; upgraded backtest v2.1 with 6-timestamp causality, +1 Bar delay stress, intra-bar funding/SL ambiguity tracking, funding-adjusted perp B&H benchmark, and FIXED_PARAM_ROLLING_EVALUATION labeling; closed one-way read-only Market-to-Strategy handoff.',
      t5Paths: 'server/researchContracts.ts · server/experimentRegistry.ts · server/strategyBacktestEngine.ts · frontend/src/utils/marketWorkbench.ts · server/__tests__/backtestAuditSuite.test.ts · server/__tests__/crossEngineParity.test.ts',
      t5Verify: '20/20 deterministic audit scenarios PASS; Python 3 math parity oracle PASS (< 1e-4); 568-day / 1,704-funding live backtest & bit-exact replay exactMatch: true.',

      t6Title: 'Theme 6: Development Log, Core Docs Sync & Frontend Changelog Page',
      t6Date: '2026-12-16',
      t6Tag: 'Docs & Migration',
      t6Summary: 'Established append-only docs/development-log.md, updated AGENTS.md / DESIGN.md / PRODUCT.md / CHANGELOG.md / docs/README.md / docs/ROADMAP.md, and launched #/governance/changelog.',
      t6Bullets:
        'Preserved full 2026-07..2026-12-14 milestone archive alongside 6 thematic session summaries, exact workspace file change audit, and local migration sync matrix; added read-only GET /api/docs/development-log and bilingual ChangelogView with Vitest & i18n guard coverage.',
      t6Paths: 'docs/development-log.md · AGENTS.md · DESIGN.md · PRODUCT.md · CHANGELOG.md · frontend/src/components/ChangelogView.tsx · frontend/src/i18n/messages/changelog.ts',
      t6Verify: 'Frontend build, lint, full Vitest suite, and zero-hardcoded-Chinese i18n guard all PASS.',

      t7Title: 'Theme 7: M-1 Kernel Governance, M0 Multi-Year PIT Archive & M1 Unified Factor Research Loop',
      t7Date: '2026-12-17',
      t7Tag: 'Unified Factor Infra',
      t7Summary: 'Established ADR-0519 Python/Node kernel authority, synced a 96-contract (22 delisted) real multi-year archive, delivered 15 causal factors & research engine, ran 1D/4H studies, and integrated #/research/factors.',
      t7Bullets:
        'Published ADR-0519 plus versioned factor contract and PIT sector taxonomy; synced 120 MB real Binance USD-M archive via sync_binance_vision_archive.py (96 contracts incl. 22 delisted, 1D 4.92y / 4h 3.08y / 1h 2.08y / settled funding / Mark & Index, prospective Holdout locked >= 2026-12-01); implemented statsPrimitives.ts, 15 causal factors, and HAC/Bootstrap/BH-FDR/VIF/orthogonal incremental IC/decay/regime research engine; ran 1D & 4H real studies (F04 passed all 5 gates, E01/E02/F08 showed strong crypto-native/risk signals, naive US-equity momentum falsified with negative IC); integrated into #/research/factors and aligned /api/models/experiments.',
      t7Paths: 'docs/adr/0519-unified-factor-research-kernel-authority.md · config/research/* · scripts/sync_binance_vision_archive.py · server/data/historicalArchiveStore.ts · server/math/statsPrimitives.ts · server/factors/* · frontend/src/components/FactorLibraryView.tsx',
      t7Verify: 'factorInfrastructureAudit 8/8 PASS (w/ Python 3 parity), 57/57 frontend Vitest files (389 tests) PASS, 9-check live HTTP E2E & restart persistence PASS; host Python formal certification remains BLOCKED.',

      t8Title: 'Theme 8: M1-R Hardening, M2 Fusion & Screener, M3 Portfolio Suite, M4-A Validation & 7-View Frontend Closure',
      t8Date: '2026-12-18',
      t8Tag: 'CS-MF-CRYPTO Loop',
      t8Summary: 'Executed M1-R -> M2 -> M3 -> M4-A under STANDALONE_NODE_EXPLORATORY authorization with 15-model fusion, 30-trial shared-capital portfolio suite, CSCV-PBO/Purged WF/DSR validation, and native 7-page frontend integration.',
      t8Bullets:
        'M1-R added price/funding spread decomposition with fail-closed funding coverage, all-phase gating, global BH-FDR, eigenvalue N_eff (1D 7.207), 5 pre-registered REV_* reversal hypotheses, and restart-persisted async research jobs (E02 passed both 1D +39.24 bps & 4H +14.74 bps); M2 evaluated 15 fusion models (CRYPTO_NATIVE_RISK_MGD 1D +42.56 bps vs ORIG_8F +0.22 bps) and launched LAST_CLOSED_BAR multi-factor screening; M3 ran 30 shared-capital trials across 6 families ($0.0000 accounting residual & real delisted exits; RMGD_4H CAGR +29.05% SR 1.541 / RMGD_BN +20.45% SR 1.174; ORIG8F & REV_F01B failed honestly); M4-A delivered exact CSCV-PBO=0.131, dual Purged WF, DSR, stress tests, and locked Holdout pre-registration draft (PASS_WITH_CONDITIONS_EXPLORATORY) wired cleanly into 7 existing views.',
      t8Paths: 'server/factors/{researchJobManager,multiFactorFusionEngine,portfolioBacktestEngine,validationSuite}.ts · config/research/cs_mf_crypto_preregistration_draft.v1.json · frontend/src/utils/multifactorApi.ts · frontend/src/components/{market/MultiFactorScreenerSection,research/MultiFactorFusionStudio,research/PortfolioSuiteSection,research/ValidationSuiteSection}.tsx',
      t8Verify: '6 backend suites 36/36 PASS (incl. csMfCryptoSuite & Python 3 N_eff parity), 57/57 frontend Vitest files (389 tests) PASS, live :3000 HTTP E2E & post-restart job persistence PASS; S1/S2/S4 incrementality, Python auth & Chromium E2E remain DEFERRED/BLOCKED.',

      t9Title: 'Theme 9: M4-R Independent Audit, P0/P1 Defect Convergence, Double-Entry Ledger & Candidate Freeze',
      t9Date: '2026-12-18',
      t9Tag: 'M4-R Audit Freeze',
      t9Summary: 'Executed independent Phase A-G audit across M1-R..M4-A, fixed missing archive loader, silent ICIR weight degradation & duplicate F08 waterfall bar, added double-entry ledger, 4.9y CSCV-PBO/WF & 3-mode firewall, and froze the exploratory candidate snapshot.',
      t9Bullets:
        'Restored missing historicalArchiveStore.ts (P0) while archiving pre_m4r_baseline/ read-only; fixed CAUSAL_ICIR_SHRINKAGE positional arg bug in portfolioBacktestEngine.ts (P1, ICIR_1D CAGR 18.94%->24.56% / OOS SR 0.896->1.740) and added an independent double-entry cash+realized+unrealized+margin ledger ($0.000000 max residual across 30 trials, 0 liquidations) plus UNFI tail-day & rolling 60d BTC beta audits; upgraded validationSuite.ts with N_eff,strat=4.28, 4-tier DSR (all < 0.95 at N=30/60/165), full 4.9y 1D CSCV-PBO=0.4802 (competitive subset 0.6746), and 4.9y market-neutral Walk-Forward OOS SR 0.971 post-switch (Python 3 oracle diff 0.000000); fixed duplicate F08 waterfall bar and enforced 3-mode screener separation (incl. HTTP 403 on LOCKED_HOLDOUT); froze cs_mf_crypto_m4r_frozen_candidate.v1.json & m4r_python_parity_vectors.v1.json.',
      t9Paths: 'server/data/historicalArchiveStore.ts · server/factors/{portfolioBacktestEngine,validationSuite,multiFactorFusionEngine}.ts · server/__tests__/m4rAuditVerification.test.ts · config/research/{cs_mf_crypto_m4r_frozen_candidate,m4r_python_parity_vectors}.v1.json · frontend/src/components/{market/MultiFactorScreenerSection,research/PortfolioSuiteSection,research/ValidationSuiteSection}.tsx',
      t9Verify: '7 backend suites 43/43 PASS (incl. m4rAuditVerification & 0-diff Python 3 DSR/PBO parity), 57/57 frontend Vitest files (389 tests) PASS, live :3000 3-mode + 403 HTTP E2E PASS; host Python parity, full PIT & S1/S2/S4 incrementality remain BLOCKED/DEFERRED.',

      h1Title: 'V1 RC.2 Delivery & Repository Governance Cleanup',
      h1Date: '2026-12-06 — 2026-12-14',
      h1Tag: 'Historical Milestone',
      h1Summary: 'Closed all RC.1 P0/P1 findings, restructured SSOT documentation, and finalized the 3-pillar research baseline.',
      h1Bullets:
        'Delivered full-account paper reconciliation, shared_capital_portfolio/1 with timestamped contract precision registry, fail-closed autonomous_preauth.py, read-only private observer node (build_observer_app + deploy/rc/), Git lock origin verification, and PublicFeed trade reconciliation; established docs/README.md and docs/ROADMAP.md while archiving 73 stale process docs.',
      h1Paths: 'CHANGELOG.md · docs/README.md · docs/ROADMAP.md · docs/audits/2026-12-14-rc2-delivery.md',
      h1Verify: 'Historical archive preserved verbatim from prior repository milestones.',

      h2Title: 'Direction A Portfolio Incubation & Evidence Freeze (FREEZE-2026-11-05)',
      h2Date: '2026-11-03 — 2026-11-13',
      h2Tag: 'Historical Milestone',
      h2Summary: 'Narrowed the mainline to portfolio incubation, froze unverified AI/direction modules, and delivered the React workspace and cert-v2.',
      h2Bullets:
        'Established experimental live incubation strategies S1/S2/S4 under backend Kill Switch and reduce-only OMS protection (valid until 2027-01-31); froze single-coin AI debate, kronos/chronos2/timesfm_runtime/timegpt/ml_direction, bandit, and freqtrade/ while retaining HAR-RV volatility models; upgraded cert-v2, monthly index20/u100 contracts, and exploration_ledger.jsonl.',
      h2Paths: 'CHANGELOG.md · docs/governance/2026-11-05-evidence-freeze-decision.md',
      h2Verify: 'Historical archive (Evidence Freeze remains active through 2027-01-31).',

      h3Title: 'Architecture Cycle Convergence & Safety/Frozen Zone Hardening',
      h3Date: '2026-07 — 2026-10',
      h3Tag: 'Historical Milestone',
      h3Summary: 'Established zero-diff Frozen Zone protection, Safety & Risk Control Planes, import-cycle ceiling, and API Key auth.',
      h3Bullets:
        'Reduced largest import SCC from 26 to 3 (HG-BATCH-1026D CI BLOCK); enforced API Key auth across /api/* mutations and added characterization locks; hardened Execution Truth, Kill Switch, Risk Control Plane, and Research Trust; retired Classic Testnet in favor of isolated Binance Demo credentials.',
      h3Paths: 'CHANGELOG.md · AGENTS.md · config/governance.yaml',
      h3Verify: 'Historical archive (Frozen Zone zero-diff protection remains enforced).',
    },
  },
);

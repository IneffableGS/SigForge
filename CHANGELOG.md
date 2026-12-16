# Changelog

本文件记录 SigForge 的高层架构与产品里程碑演进。受治理的详细审批与门禁变更台账以 [docs/governance/CHANGE-LEDGER.md](docs/governance/CHANGE-LEDGER.md) 为准。

---

## 2026-12 · V1 RC.2、市场智能工作台、AI 策略构建与研究架构收敛

- **实时动态可视化、Market Intelligence Workbench、AI Strategy Builder 与回测引擎 v2.1 架构收敛（2026-12-15 – 2026-12-16，详见 [docs/development-log.md](docs/development-log.md)）**：
  - 搭建 Express + Vite `:3000` 实时研究网关（`server.ts`）并落地四大实时金融动态可视化（L2 订单簿流动性热力图、动态资产关系网络、HAR-RV/分位数概率预测演化、真实事件流驱动系统拓扑）；
  - 重构 `#/trading/observe` 为六视图 Market Intelligence Workbench，落地 `@trade` 无损 CVD、活跃合约过滤、Engle-Granger I(1)/AIC-ADF/BH-FDR 协整、资金费/OI 双口径精算、朴素基准与 PIT 均匀性校准、无前视历史截面重建及原子本地观测持久化；
  - 重构 `#/models/backtests` 为 AI Strategy Builder（DSL v1 + 独立校验 + 版本对照 + 不可变快照比特级复现），并将因果回测引擎升级至 `sigforge.backtest_engine.v2.1`（6 时间戳可用合同、`+1 Bar` 延迟压力、棒内资金费歧义计数、永续资金费调整基准、Newey-West HAC / 平稳区块自助法 / DSR、5 轴独立资格矩阵）；
  - 收敛 `server/researchContracts.ts` 统一研究合同与 `server/experimentRegistry.ts` 全量试次实验台账，闭环 `Market Intelligence Workbench → AI Strategy Builder` 只读研究桥接，并新增前端「治理与审计中心 → 更新日志（`#/governance/changelog`）」视图；严格保持 `OFFLINE_RESEARCH_ONLY` 与 Frozen Zone 零改动。
- **项目资产精简与文档体系重构（2026-12-14）**：
  - 建立统一文档总索引与 SSOT 治理规范（`docs/README.md`）及统一项目路线图（`docs/ROADMAP.md`）；
  - 将分散的过程性历史文档（`docs/hardening/` 冗余报告、`docs/refactor/`、`docs/superpowers/` 过程计划、`docs/forecast/`、`docs/ops/` 已退役 runbook）提炼整合为 `docs/history/` 4 份结构化总结并清理 73 份过时/过程文件；
  - 将根目录孤立的 `reports/` 与 `research_notes/` 合并归口至 `docs/research-notes/`；
  - 清理全仓缓存与本地遗留垃圾产物（`__pycache__`、根目录无主 `node_modules/`、`.scratch/`、`report/`、`SigForge/`、`not_a_panel.db`、`liquidation_rollup.db`、废弃 `.venv312`/`.venv312ci`/`.code-review-graph`），消除 Frozen Zone 149 条 `.pyc` 忽略告警；
  - 清理 D 盘 5 个已完结的一次性审计/演练临时工作目录（`SigForge-Audit-20261211`、`SigForge-Evolution-20261212`、`SigForge-Iteration-20261212`、`SigForge-Intraday-20261213`、`SigForge-Run13`）及 `SigForge-V1` 临时缓存，收敛外部资产至唯一主仓 `D:\SigForge` 与 3 个有明确证据/归档职责的外部目录；
  - 清理非冻结模块的确认死代码（6 处 unused imports）及 5 个已失效一次性脚本，重构 `README.md` 并同步核心文档。
- **V1 RC.2 交付与验证（2026-12-14，`docs/audits/2026-12-14-rc2-delivery.md`）**：
  - Paper 全账户整账持仓/保护单/成本核账；多资产共享资金组合研究引擎（`shared_capital_portfolio/1`）与时间戳历史合约精度注册表；
  - 机器可验证预授权合同与自主执行协调器（`autonomous_preauth.py`，经 `HG-RC2-AUTONOMOUS-1214-FZ` 默认关闭接入）；
  - 私有观察节点只读隔离（`build_observer_app` + `deploy/rc/` 离线冷安装/原子回滚/mTLS 冒烟）；
  - 历史锁 Git 来源与加性 AST 兼容校验（`verify_lock_origins.py`）；公共行情自适应逐笔对账与前端 `PublicFeed` 质量可视化。
- **三支柱研究核心基线与日内探索收口（2026-12-06 – 2026-12-13）**：
  - 补齐 CPCV、三时间因果校验、Funding 语义合同、只读数据卫生层、StatArb 多配对滚动组合及非冻结 AI（HAR-RV / 周频 ML / 深度序列）统一评估基线。

## 2026-11 · 方向 A“组合孵化”与证据冻结

- **方向 A 与分阶段资金孵化（2026-11-05）**：收窄主线为“数据 → 因子/ML 研究 → 组合 → 签字风险包络下的执行 → 监控”；落地实验实盘孵化策略 `S1`/`S2`/`S4` 及后端 Kill Switch 与 OMS 只减仓平仓保护（有效期至 `2027-01-31`）。
- **Evidence Freeze（`FREEZE-2026-11-05`）**：冻结单币 AI 辩论管线、无资格方向预测模型（`kronos`/`chronos2`/`timesfm`/`timegpt`/`ml_direction`）、`bandit` 与 `freqtrade/`，保留 HAR-RV 波动率模型。
- **研究工作台与防过拟合闭环（2026-11-10 – 2026-11-13）**：落地 React 五工作台前端、因子提案/假设录入、run-once 受控子进程探索与 `exploration_ledger.jsonl` 探索记账。
- **验证口径与统一宇宙升级（2026-11-03 – 2026-11-04）**：升级 `cert-v2` 分层认证、周期无关研究门禁、月度 `index20`/`u100` 宇宙合同及 `factor_long_short_q30_v2`。

## 2026-10 · 架构重构与治理基线

- **循环依赖收敛**：最大强连通分量从 26 个包降至 3 个包（`HG-BATCH-1026D`，CI BLOCK 门控），模块级循环归零。
- **安全与特征锁定**：`/api/*` 写操作统一强制 API Key 鉴权；引入 `tests/characterization/`（CLI/路由/离线 GET/docs 引用守卫）、`ruff` 基线与前端 CI。

## 2026-07 – 2026-08 · 系统加固与 Frozen Zone 建立

- 完成 Execution Truth、Safety Control Plane（Kill Switch / Emergency Flatten）、Risk Control Plane、Ops Reliability 与 Research Trust 加固；确立 Frozen Zone 零 diff 保护与 `sigforge.governance` 治理引擎；退役 Classic Testnet，确立 Binance Demo Trading 隔离凭据模型。

# Product — SigForge Alpha OS

<!-- impeccable:product-schema 1 -->

> **Verification Baseline**：Verified against local repository at HEAD `ccf7f9cb` (`integrated`, `2026-12-05`).
> **2026-12-12 局部更新**　基于 `1b76f2ad` 工作树修订目标定位与探索诊断说明。其余能力沿用上方历史核验基线。
> **2026-12-13 增量**　市场观察与日内研究的[阶段验收](docs/audits/2026-12-13-iteration.md)和[滚动路线](#日内研究与运行路线)仅覆盖本轮核验的能力。
> **Status Legend**：`IMPLEMENTED` | `PARTIALLY_IMPLEMENTED` | `PLANNED` | `DEPRECATED` | `NOT_VERIFIED`。
> **工程规则、技术设计与路线图导航**：文档总索引见 [docs/README.md](docs/README.md)，协作与保护边界见 [AGENTS.md](AGENTS.md)，系统技术架构见 [DESIGN.md](DESIGN.md)，统一演进路线图见 [docs/ROADMAP.md](docs/ROADMAP.md)，CLI 与运行细节见 [CLAUDE.md](CLAUDE.md)。

---

## 1. 产品定位与核心目标

- **长期定位（PLANNED）**　面向 Crypto 永续合约市场的单所有者日内中低频量化系统。目标是在海外 Linux 云服务器上 7×24 小时持续运行，主攻分钟至小时策略，延续日频、周频研究和已有策略。HFT 不在主攻范围。按事件接收行情，按数据可见性更新特征，按策略时钟决策，按独立授权与场所回报推进执行，按视图需要刷新。
- **研究与运营目标（PLANNED）**　在现有入口内贯通 Alpha 研究、Financial AI、受限自主科研、统计验证与真实市场约束下的模拟。实时工作台通过可追溯事件观察研究、风控和受控交易。自主研究只生成待审提案，冻结与授权边界保持有效。海外部署须先通过 [远程部署清单](docs/ops/deployment-security-checklist.md)。
- **Platform**：Web（本地单用户部署，桌面端浏览器长会话运行；Vite `:3000` 开发代理或后端 `:8000` 托管 `/ui/react/`；独立分析研究实例可运行于 `:3001` → `:8001`）。
- **Users**：单一用户——SigForge 所有者（本地单机部署，用于持续观察行情与账户、发起受控研究、审阅证据、执行人工批准与风控操作；Confirmed 2026-11-07）。
- **Product Purpose**：SigForge 是一个 **Crypto Alpha OS**，为所有者提供统一窗口以管理两条严格隔离的主线：
  1. **Research（研究与验证）**：`data → replay → run → measurement → evidence → claim → qualification → certification`（当前方向 A“组合孵化”：`数据 → 因子/ML 研究 → 组合 → 签字风险包络下的执行 → 监控`）。
  2. **Production（受控执行与监控）**：`authority → decision → intent → C06/C07/C08 → OMS → venue → truth`。
- **核心产品原则**：
  1. **Truth before comfort**：界面如实呈现状态，`UNKNOWN`、`INSUFFICIENT`、`NOT_RUN` 永不伪装为通过；缺失值显示 `--`；模拟/探索数据与实盘执行真相显著区分。
  2. **Deliberate action**：研究结论永远不直接授权下单；浏览器端永远不能发起主网开仓或加仓（`POST /api/binance/order` 恒 403；OMS 页仅在二次确认后提供针对实验交易器自有持仓的只减仓/平仓操作）。
  3. **Density with air**：面向全天盯盘与审阅的轻亮白底精密仪器风格（绿涨红跌，支持简体中文默认与英文切换；视觉 Token 见 [DESIGN.md](DESIGN.md) Part II）。

---

## 2. 核心用户工作流

1. **市场与数据观测工作流**（`IMPLEMENTED`）：通过行情总览与数据健康矩阵查看 Binance 合约行情、本地 Data Vision 历史库（日线/分钟线/Funding/Metrics）覆盖情况与只读账户状态。
2. **受控探索研究工作流**（`IMPLEMENTED`）：在研究工作台（Research & Hypothesis Lab）录入策略/因子假设（含频率、形态与数据适配预检）→ 提交策略规格 / 日内规格 / 模型实验 / 深度序列 / 因子挖掘 / Holdout 提案 → 系统执行不读未来收益的预检 → 所有者二次确认批准 → 后端单并发低优先级子进程运行一次 → 自动写入探索账本（`exploration_ledger.jsonl`）并展示结果。策略构建页可以用自然语言把想法收成一条周度组合规格（缺参数会追问）；所有者确认后才走同一条规格提议与一次探索回测，不向交易所下单。
3. **分阶段资金组合孵化与监控工作流**（`IMPLEMENTED`，限时至 `2027-01-31`）：依据所有者签字的 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` 与后端 Kill Switch，自动运行与监控三个孵化策略：
   - **S1（`S1-COUNCIL-LOWVOL-1W`）**：demo + mainnet，tier 1，基于 `target_council_30` + `universe_quality` + 动态逐仓杠杆（≤37x，日内振幅 >10% 降至 ≤10x），已与撤回的前瞻单元 `H-LOWVOL-1W` 脱钩，阶梯预期重置为 `null`（`OBSERVING`）。
   - **S2（`S2-TSMOM-VT-1W`）**：demo tier 0 + mainnet tier 1（自 `2026-11-16` 起受 demo 晋级门禁约束），25% 目标波动率趋势跟踪组合。
   - **S4（`S4-NEWPERP-FADE`）**：mainnet only，tier 1，新永续合约事件做空 + `ALLUSDT` 2x 逐仓对冲（持有 21 天）。
4. **治理、审计与风险控制工作流**（`IMPLEMENTED`）：查看治理检查状态、确认性检验登记、Kill Switch 开关与只减仓平仓操作、告警通知与审计日志。

---

## 3. 产品能力现状分级

### 3.1 当前已实现能力（`IMPLEMENTED`）
- **五工作台前端与鉴权桥**：Trading & OMS Cockpit、Research & Hypothesis Lab、Models & Compute、Governance & Audit、Settings & Channels，以及市场数据总览（React 19 + Vite 6 + Tailwind 4 + `lightweight-charts`）。
- **数据归档与本地研究库**：Binance USDⓈ-M 历史日线（925 符号）、历史 Funding（393 符号）、日频衍生品指标（217 符号）、20 合约 1m K 线（`minute_klines.db`）及 `index20`/`u100` 月度宇宙合同。
- **研究探索闭环与防过拟合记账**：7 类 run-once 探索任务（周频策略、日内策略、ML 因子实验、深度序列、因子挖掘、Holdout、StatArb 多配对组合 `SA-`）、强制人工审批、探索账本与确认性检验登记（当前累计 22 项）。
- **周频多资产研究与 Phase 2–5 闭环**：周频 TSMOM / XSMOM / 资金费率套息 / 波动率目标组合回测；Phase 2 单合约研究时钟与输入指纹；Phase 3 只读模拟账本投影；Phase 4/5 固定与逐月 PIT `index20` 趋势对照。
- **HAR-RV 波动率风险模型**：已实现且明确不在 Evidence Freeze 范围内，用于风险/波动率建模研究。
- **受控执行与风控护栏**：Frozen Zone 生产执行链、后端 Kill Switch（实验交易器新风险强依赖其正常状态）、OMS 只减仓/一键平仓二次确认、治理门禁检查。
- **探索指标、成本映射与外围只读结果适配（Batch 1）**：补齐 `Sortino`/`CAGR`/`MetricsSemantics`、修正日内 24/7（`365d`）与深度序列（`ddof=1`、复利 MDD）指标口径；通过 `ResearchCostBinding` 将研究引擎成本映射至单一成本注册表；通过 `ExploratoryResultEnvelope` 与 10 维 `RunLineage` 统一保留原始结果与四维独立可信度状态。
- **统计验证诊断与后置禁运切分（Batch 3）**：在 `purged_cv.py` 补齐测试块后真正的 Post-test Embargo 与 `label_horizon` 强制校验；提供共享 `bootstrap.py` 原语；在 4 类探索工作台 job 中接入只读 DSR 诊断并通过 `research_authoring.evaluate_pbo_for_records` 接入多配置 CSCV PBO 诊断。只比较兼容合同的共同 UTC 时段。缺失、冲突、不可计算或超预算返回空指标。四类作业的 DSR 以同类账本已记尝试加当前试次估算，历史不可核时返回 `NOT_EVALUABLE`。这是逐期 Sharpe 标准误近似，不能证明搜索完整性或独立试次数。滚动配对成分的毛贡献不具备配置间比较资格。
- **Funding 语义、三时间合同与 Trend/Momentum 离线收口（Batch 2 零库改部分 + Batch 4）**：新增只读合同 `contracts/funding_semantics.py`（区分 `OBSERVED` / `ZERO_RATE` / `MISSING` / `UNKNOWN_INTERVAL` / `MIXED_INTERVAL`）与 `contracts/feature_label_time.py`（三时间戳因果与 K-fold 隔离校验）；`history_data.align_series_to_bars_strict` 避免静默填零；周频/模型 job 附带 `funding_diagnostics` 并由 `exploratory_result_adapter.py` 计算 `quality_report_hash` 与 `build_exploratory_closure_report` 确定性重放报告，打通 Trend & Momentum 离线研究闭环。
- **Statistical Arbitrage 离线研究基础能力（Batch 5）**：在 `layer7_evolution/research/cointegration.py` 与 `stat_arb_backtest.py` 实现 OLS 对冲比率、ADF、KPSS、Engle-Granger、Johansen、OU 半衰期、严格因果 Z-score、滚动稳定性评估及双腿归一化配对回测（`stat_arb_pairs/1`，含双腿 `funding_diagnostics`、DSR/块自助与 `adapt_stat_arb_result` 闭环投影）。
- **非冻结 Financial AI 统一评估与基线对照（Batch 6）**：在严格遵守 `FREEZE-2026-11-05` 拒绝全部冻结模型家族前提下，新增 `layer7_evolution/research/ai_model_benchmark.py` 统一对比非冻结周频 ML 因子、PyTorch 深度序列与 HAR-RV 波动率风险模型（严格分离 `RETURN_ALPHA_FORECAST` 与 `RISK_VOLATILITY_FORECAST`），并在 `deep_sequence_job.py` 补齐 `input_lineage.logical_dataset_hash` 与因果基线对照（`always_long`/`trailing_sign`/`zero_flat`）。
- **研究诊断、数据卫生与多范式收口能力**：在 `purged_cv.py` 补齐组合净化交叉验证（CPCV）；新增只读数据卫生层 `data_hygiene.py`（`tradable_mask` 显式剔除零量 bar、`ANTUSDT`/`NUUSDT` 及非加密合约）与 `funding_interval_source="inferred"` 诊断；在 `stat_arb_portfolio.py` / `stat_arb_portfolio_job.py` 补齐静态热身与滚动 Walk-Forward 再筛选、协整失效平仓与冷却期、全候选配对试次记账入 DSR，并接入人工审批一次性作者闭环（`/api/research/stat-arb-portfolios*`）；在 `ai_model_benchmark.py` 补齐非冻结 AI 概率校准（Brier/LogLoss/ECE）、截断不变性防泄漏校验、确定性 `artifact_sha256` 落盘验签与默认关闭的因果换手平滑；加固只读接口 `GET /api/research/diagnostics/{overview,pbo,stat-arb/screen}`（产物优先、受限缓存与截断披露）及前端 `ResearchDiagnosticsPanel.tsx`，真实离线基线归档于 `docs/research/2026-12-06-three-pillar-research-core-baseline.md`（严格探索只读，不授权下单）。

### 3.2 部分实现或存在明确限制的能力（`PARTIALLY_IMPLEMENTED`）
- **Funding 持久化表结构与 8h 历史合同**：历史 `derivatives.db` 样本中约 39% 同符号相邻观测间隔偏离 8h（含缺口可能，不能反推官方结算制度），但 `funding_rates` 表尚未持久化 `funding_interval_hours` 列且 `research_data/canonical.py` 维持 8h 规范（二者修改需走 Human Gate）；`weekly_backtest` 锚点公式内 `_funding_sum` 保持 `0.0` 返回以维护 `1e-9` 保护边界，仅通过外围只读 `funding_diagnostics` 显式披露缺失与混合周期。
- **PIT 多合约历史宇宙**：仅具备月度成员快照与部分已下架合约日线，缺少官方逐日可交易状态时间线、精确下架时刻与完整改名映射表（Binance 官方无历史逐日状态接口）；本地 1m K 线仅覆盖当前 20 个存续永续合约（存在幸存者偏差）。
- **实盘经济真相归因**：已有专项 `BinanceFundingIncomeAdapter`，通用运行时接线、实付资金费符号核验与逐笔成交基准覆盖仍不完整。

### 3.3 规划中的能力（`PLANNED`）
- **公共 DB Schema 与规范数据合同迁移（需 Human Gate）**：经人工审批后在 `derivatives.db` 引入 `funding_interval_hours` 元数据列、并在独立预注册流程中扩展非 8h `research_data/canonical.py` 数据构建规则。
- **外部数据源依赖项**：若未来引入具备逐日历史可交易状态与改名表的第三方交易所档案源，再补齐全市场逐日 PIT 状态契约。

### 3.4 已废弃或冻结待移除的能力（`DEPRECATED`）
依据 `FREEZE-2026-11-05`（`docs/governance/2026-11-05-evidence-freeze-decision.md`）与 `CHG-2026-12-006`，以下能力不再开发、不进入主线，排期至 `2027-01-31` 统一移除：
- **单币 AI 方向分析与多 Agent 辩论管线**（`layer3_*`、`layer4_decision`、`layer6_memory`、`intelligence`、`research_advisory`、`plugins`、`layer2_graph`）：LLM 对照试验（484 条 / 242 组配对）已结案认定无显著正向增量。
- **无资格外部/方向预测模型**（`kronos`、`chronos2`、`timesfm_runtime`、`timegpt`、`ml_direction`、`event_market`、`macro`、`regime_router`、`regime_engine_v3`）。
- **未评估在线自适应与 Bandit**（`layer7_evolution/bandit`、`online_governance`、`alpha/{optimizer_run,decision_service}`）。
- **Freqtrade 桥**（`freqtrade/`）及经典 Testnet（已退役）。
- **已撤回前瞻单元**：`H-LOWVOL-1W`、`H-OICONF-4H`、`H-FUND-4H`、`H-HLPOS-24H`（`UNIT-WITHDRAWAL-2026-12-03`）及早先撤回的 `H-XREV-4H`、`H-OFLOW-1H`、`H-TAKER-4H`、`H-EXITINFO-1`。

---

## 4. 当前产品限制与建议路线图

- **关键产品限制**：
  - 本地单机运行（非高可用托管集群），周一调仓与定时监控依赖本机接电源在线。
  - 实验实盘授权范围与 Evidence Freeze 均于 **`2027-01-31`** 到期，到期前须经所有者人工复核续签或退出。
  - 历史基线（`ccf7f9cb`）在本次文档治理任务中未重跑全量测试（测试基线状态为 `HISTORICAL_ONLY` / `NOT_RUN`）。
- **建议研究能力演进顺序**（仅为产品与研究路线建议，**不构成**代码开发、研究运行或交易授权）：
  1. 修复统计可比性与试次来源，按真实可见时间、资产池、成本和结算覆盖复核日内及既有日周频研究。
  2. 并行开展本地 Linux 离线复现、远程访问安全审查和只读工作台验收。通过部署门禁后再做海外只读浸泡、故障恢复和执行对账演练。
  3. 在独立审批下逐步验证受控执行与真实经济归因。非冻结 Financial AI 用共同样本外窗口评估，自动科研与加速以可追踪试次和增量证据为前提。

---

## 5. Evidence on Hand

All live data shown in the UI comes from the local backend at runtime. There are no external customers, testimonials, or unverified benchmark claims, and none may be invented.

## 日内研究与运行路线

2026-12-13，按依赖推进，前置条件和回退见[验收报告](docs/audits/2026-12-13-iteration.md)。

|状态|用户能做什么|下一道门|
|---|---|---|
|IMPLEMENTED|在交易台选「市场观察」查看可用合约行情、资金费、OI、定格图表、关注列表广度、收益分布及同期相关性。可切换市场结构、研究进程和账户流，或选择独立的本地文件回放。原交易台默认入口不变|浏览器隔离测试仅验证显示行为，实源延迟及长时间稳定性未验证|
|PARTIALLY_IMPLEMENTED|统计套利以统一训练日历选池，拒绝已选标的缺口。常规 KFold、CPCV 与三时钟隔离工具可离线验证。执行成交分组成经济样本前检查方向、时序、分量与可用持仓|优先验证独立数据版本、结算日历与跨引擎同口径成本，再做各研究方向的前推比较|
|PARTIALLY_IMPLEMENTED|开发者可在无交易权限时演练合成库快照、恢复和匿名 GET 中间件前检|Linux 部署、会话鉴权和连续运行尚未验收，保持本地单用户|
|PLANNED|长期连续公共深度与完整逐笔归档、具备来源时钟的事件情报、训练与搜索进度、可回查的预测校准和归因|先核实来源、授权和事件合同，缺数据保持不可用。AI 建议仍需研究审批和验证，不得获得授权|

研究与运维可并行。Trend/Momentum 先验证分钟到小时执行时钟及净成本，StatArb 先复验可见成员和缺失结算，再比较候选组合。Financial AI 以折外预测校准、成本后增量和失败试次完整性作为进入联合发现的条件。未批准引入新的自动决策者。

### 2026-12-13 日内研究与市场观察增量

- IMPLEMENTED · 在可配置技术规则选择双窗口动量（dual_tsmom），或从研究假设预填，核对快慢窗口及成本后沿原审批流程研究。5m、15m、1h、4h 已验证合成路径。没有新增正式研究结果。
- IMPLEMENTED · 市场观察可回放带快照和连续增量的本地文件，显示深度不平衡与价差基点。断链需从有效快照重建文件。隔离采集能力见下节。
- PARTIALLY_IMPLEMENTED · 配对资金费日历核对和 HAR-RV 超阈概率评价供研究函数调用。真实日历、历史折外优势、组合自动调仓和云端持续运行尚未验收。[验收与后续门禁](docs/audits/2026-12-13-intraday.md)。

### 本地运行能力 · 2026-12-13 · 66d1d642

- IMPLEMENTED · 交易台 → 市场观察 → 公共行情流。连接获准本机采集器的 live.json，在 BTCUSDT 和 ETHUSDT 间切换查看十档、价差、深度不平衡、聚合成交、资金费与 OI。可切换至 REST 逐笔并查看缺号，文件停止或过期时隐藏旧盘口。真实短窗已验证，浏览器原生授权流程和长期连续性未验收。
- PARTIALLY_IMPLEMENTED · 固定快照完成真实时钟核验，动量规格仍待逐项批准。独立账户日损益合并、共享模拟预算、Linux 本地 paper 重启及合成恢复均已做受限验证。无真实组合业绩、无人值守交易准入或云部署验收。详见[运行记录](docs/audits/2026-12-13-runtime.md)。

### V1 RC · 2026-12-14

沿用日内中低频、保留日周频的长期定位。当前可在交易 → 市场观察 → 研究进程检查历史探索结果和失败状态，在公共行情流连接受限快照。此批探索已结束，未产生资格。共享预算双资产回放和私有观察节点为 PARTIALLY_IMPLEMENTED，新闻、完整历史逐笔、生产自主调仓、海外持续运行均未验收。本节限定此前路线图的可用范围。[验证与限制](docs/audits/2026-12-14-rc.md)。

### V1 RC.2 · 2026-12-14

针对 RC.1 独立审计全部 P0/P1 缺陷完成集中修复与收口（详见 [RC.2 交付与验证记录](docs/audits/2026-12-14-rc2-delivery.md)）：
- **IMPLEMENTED**：Paper 全账户整账持仓/保护单/成本核账（关闭 P0 T01）；配对策略止损冷却与合法入场带合同（关闭 P1 R04）；日内全出口分笔止盈元数据保留、次柱开盘信号退出与分腿日现金流归因（关闭 P1 R02/R03）；多资产共享资金组合研究引擎（`shared_capital_portfolio/1`）与带生效时间戳的历史合约精度注册表（HG-4 已完成 `RC-20261214-01` 正式探索运行及 `2026-12-14` 前向精度快照，8 标的 2026-09..11 历史窗口维持诚实阻断、2026-12-14 起前向已就绪）；机器可验证预授权合同与自主执行协调器（`autonomous_preauth.py`，经 HG-3 `HG-RC2-AUTONOMOUS-1214-FZ` 已以默认关闭/fail-closed 方式接入 `live_preflight`、`approval_policy` 与 `ExecutionPipeline`，支持 `paper`/`demo`/`mainnet` 预授权校验、Kill Switch 只减仓降级与 ADR-0515 I6 保留）；私有观察节点只读启动隔离（`build_observer_app`，零模型训练/零 DB 写入，关闭 P1 D02）；历史锁 Git 原始来源与加性 AST 兼容校验（关闭 P1 G01）；公共行情自适应逐笔轮询、缺号与 `aggTrade` 区间对账（不伪造原始逐笔）及前端 `PublicFeed` 覆盖率/裁剪/重连/延迟可视化（关闭 P1 M01/M02）。
- **PARTIALLY_IMPLEMENTED / BLOCKED / SKIPPED**：HG-2（海外云主机部署与 72h 异机长稳）由所有者明确跳过，本机离线冷安装/升级/原子回滚/mTLS 冒烟已 PASS；HG-1 已在所有者批准下执行真实只读 Day-0 探测，Binance 主网真相与风控校验通过但受 ADR-0516（`current_readiness_verdict()` 空 R7 状态 + `CERTIFIED_CANDIDATE=NONE`）阻断，按 ADR-0516 不绕过 I4/R7，`P5` 诚实保持 `P5_FAIL_CLOSED`；S1/S2/S4 与 `small_live`/`soak_demo` 配置零改动，当前无统计显著正 Alpha 候选策略，不自动开启实盘新下单。

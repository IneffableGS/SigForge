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

### 实时金融动态可视化增量 · 2026-12-15

在现有工作台与 Light Grid 设计规范内新增四项由真实 Binance 公共行情与实时统计计算驱动的动态可视化能力（严格只读观测与非生产研究推断，不改动 Frozen Zone，不启用 `FREEZE-2026-11-05` 冻结模型，不授权实盘下单）：

- **IMPLEMENTED · 实时订单簿流动性热力图（Order Book Liquidity Heatmap）**：通过交易驾驶舱可视化切换栏及 `市场观察 → 流动性热力图` 访问；直连 Binance 永续合约 L2 快照与 `@depth@500ms` 增量流（严格 `pu === lastUpdateId` 校验）及 `@aggTrade` 成交叠层，支持标的切换、缩放、暂停与历史回看、悬停档位读数，并对断号/断流/过期显式标注而不做虚假补全。
- **IMPLEMENTED · 动态资产关系网络（Dynamic Asset Relationship Network）**：通过 `市场观察 → 资产关系网络` 及交易驾驶舱可视化切换栏访问；基于多资产对齐收盘 K 线实时计算滚动相关性、年化协方差、Mantegna 资产聚类、Engle-Granger 协整检验与统计套利候选关系，采用确定性 MDS 阻尼过渡布局并支持窗口、阈值、节点指标切换与节点详情分析。
- **IMPLEMENTED · 概率预测与不确定性演化（Probabilistic Forecast & Uncertainty Evolution）**：通过 `模型与计算` 工作台及交易驾驶舱可视化切换栏访问；接入非冻结 HAR-RV 波动率风险模型（`har_rv_v1`，明确区分为风险/波动率预测而非方向预测）及非生产条件收益分位数模型（`return_quantile_v1`），提供预测扇形图、KDE 密度演化、风险事件概率、Walk-Forward 样本外校准误差与历史轨迹版本对照，并将冻结模型明确隔离为 `FROZEN`。
- **IMPLEMENTED · 实时系统数据流拓扑（Live System Data Flow Topology）**：通过 `工作流总览（#/workflow）` 访问；由真实后端 `SystemTelemetryBus` SSE 事件流驱动，实时呈现行情接入、Data Hub 质量校验、环形缓冲与特征计算、量化推断、策略登记、隔离的 Policy/Risk/OMS 边界及前端推送的吞吐率、延迟与状态，严格禁止空闲、未接入或冻结节点播放虚假循环动画。
- **PARTIALLY_IMPLEMENTED / ISOLATED 边界说明**：独立实时可视化服务端（`server.ts`）未附着主网交易 OMS（`layer5_execution` 保持 Frozen Zone 隔离，`/api/governance/kill-switch/status` 如实返回 503 使安全态保持 `UNKNOWN`）；需通过 `SIGFORGE_API_TARGET` 显式连接完整 Python 守护进程方可获取私有执行与研究库持久化作业状态。

### Market Intelligence Workbench 重构增量 · 2026-12-15

「市场行情」页面（`#/trading/observe`）全面重构为六视图 **Market Intelligence Workbench**，打通 `市场观测 → 市场理解 → 概率推断 → 研究机会发现 → 只读研究桥接` 只读闭环，同时将交易驾驶舱（`ExecutionPanel`）收敛为专注执行与实时 L2 盘口：

- **IMPLEMENTED · 六大核心观测与分析视图**：
  1. **行情与盘口（`price_book`）**：支持上下分屏、左右分屏、纯 K 线、纯 L2 四种布局与全屏专注，集成实时主动买卖 CVD、Top-5 深度失衡、可折叠流质量对账诊断及右侧可折叠自选观察栏（支持收藏与多维排序）。
  2. **全市场筛选（`screener`）**：覆盖全市场 Binance USDⓈ-M 永续合约，结合可折叠可点击涨跌矩阵图，提供精确结算周期年化资金费率、实时盘口价差、核心量化池动量/低波/Carry 分位与异动标记。
  3. **资产关系（`network`）**：支持 Pearson/Spearman 切换、Lag-1 领先滞后、特征向量中心性与相关性断裂监测；点击任意连线或选择配对即可展开内嵌双资产统计下钻（对齐收盘收益散点、对数价差 Z-Score、Engle-Granger 协整检验与 13 分箱收益分布）。
  4. **市场状态（`regime`）**：基于确定性统计规则基线输出趋势、波动、流动性、广度、相关性、衍生品六维状态与会话演化轨迹，提供动态横截面因子监控与带滞回恢复机制的实时异常事件时间轴。
  5. **概率与风险（`probability`）**：解锁跟随工作台当前任意选定标的，维持 HAR-RV 波动率风险模型与条件收益分布的严格语义分离，并持续隔离 `FREEZE-2026-11-05` 冻结模型。
  6. **衍生品结构（`derivatives`）**：提供选定标的近 48 期资金费结算与近 48h 持仓量（区分资产数量与美元名义额）轨迹、全市场可点击费率表、动态标的多空情绪及统一数据源健康探针矩阵；未挂载的跨所爆仓与 Deribit 期权采集器默认自动折叠并诚实报告状态。
- **IMPLEMENTED · 历史时点无前视回溯与只读研究桥接**：头部提供零前视已收盘 K 线截面重建抽屉（支持导出证据 JSON，明确排除实时专有字段）与本地 JSONL 盘口回放，并支持将筛选、配对、因子、异常与预测上下文以只读方式带入因子发现、验证台与模型回测页面（零执行权限）。
- **IMPLEMENTED · 轻量化本地观测持久化与可信度加固（2026-12-15）**：
  - 市场状态会话轨迹、状态切换与异常事件时间轴已通过 `server/observationStore.ts` 原子持久化至 git-ignored 的 `data_runs/market_workbench_observations/workbench_observations_v1.json`（保留 7 天，带 `regime_rule_v1.1` 版本标记，已通过真实服务重启恢复验证）。
  - L2 实时逐笔成交已切换至真实活跃的 Binance `@trade` 流并实现全帧无损 CVD 统计；全市场筛选按 `/fapi/v1/exchangeInfo` 过滤活跃永续合约；协整分析已落地 I(1) 前置检验、AIC-ADF、MacKinnon 临界值、BH-FDR 校正与非均值回归空半衰期门控；概率预测已附带 Persistence/Rolling-24 朴素基准、多跨度 OOS（`h=1,4,8`）、PIT 卡方均匀性与 `qualificationStatus` 透明分层。
- **PARTIALLY_IMPLEMENTED / 诚实边界说明**：
  - `data/universe/binance_index20_v1.json` 在当前工作区不存在，`loadUniverseCatalog()` 按 fail-closed 原则显式标记 `index20PitContractStatus: 'BLOCKED_ABSENT'`，历史时点回溯明确声明 `HISTORICAL_RECONSTRUCTED` 与 `FIXED_OBSERVE_SUBSET_NON_PIT`，不以活跃观察池冒充月度 PIT 成员。
  - 独立 Node 服务端模式下，跨所爆仓聚合（`/api/market/liquidations`）与 Deribit 期权曲面（`/api/market/options`）无外部采集器挂载，如实返回结构化 `503 unavailable` 并在 UI 自动折叠；2 小时及 8–24 小时连续长稳压测需在正式宿主机或云端环境中单独执行。

### AI 驱动策略构建与回测工作台重构及可信度加固 · 2026-12-15 / 2026-12-16

本机「用自然语言形成策略」支持本地草案、版本、只读历史数据回测、快照复现及诊断，保留 Standalone Node 探索语义；Python 周频/日内/CS-MAPT 提案通过各自审批入口独立运行，大背离保持独立日内规格入口。

对「策略构建与回测（`#/models/backtests`）」页面顶部的「用自然语言形成策略」进行了彻底重构并完成回测引擎 v2（`sigforge.backtest_engine.v2`）独立研究可信度审计与全面增强，严格遵守 `OFFLINE_RESEARCH_ONLY` 研究与实盘隔离铁律：

- **IMPLEMENTED · 自然语言解析与透明化声明式 DSL v1**：支持趋势跟随、动量突破、横截面均值回归、波动率/ATR 动态调仓、趋势+动量+资金费率多因子与多周期过滤策略；系统显式呈现解析意图、经济假设、自动补全默认参数、模糊输入追问建议，并对超出引擎能力边界的请求（如舆情、链上监控、自动实盘下单）诚实标注并阻断回测。
- **IMPLEMENTED · 可视化规则编辑与独立回测前校验**：用户可直接编辑白名单指标（22 项）、嵌套 AND/OR 条件子句（含原文 `sourceQuote` 溯源）、横截面因子权重、标的池、回看窗口（最高 `2,400` 根已收盘 K 线）、仓位/风控/成本参数，并实时查看独立校验报告（前视偏差隔离、次周期风险、逻辑矛盾、无退出仓位、预热样本占比与参数越界拦截）。
- **IMPLEMENTED · 真实 Binance 长周期因果回测引擎 v2**：基于 Binance USDⓈ-M 分页拉取的已收盘历史 K 线（最高 `2,400` 根）与分页已结算资金费率（最高 `4,000` 条）执行严格无前视回测（6 时间戳可用性合同、严格因果移动止损、开盘跳空按 `bar.open` 成交、简化全仓解析强平含 `50 bps` 清算费、精确整点 `00:00/08:00/16:00 UTC` 资金费结算与动态 `8h/4h/1h` 覆盖率审计、资格分级门禁）；输出 `1× / 1.5× / 2×` 成本阶梯、Purged & Embargoed IS/OOS（含单侧 t/p 检验与 Holdout 治理提示）、4 折 Purged Walk-Forward、市场状态拆解、二维 `3×3` 参数稳定性热力图、水下回撤净值曲线及含资金费明细的逐笔成交台账。
- **IMPLEMENTED · 不可变快照一键比特级复现与版本对照**：每次回测落盘内容寻址不可变快照（`SHA-256` 数据指纹），界面支持一键「复现校验（Bit-Exact）」验证原结果与重放结果完全一致，并支持 `vA vs vB` 参数与绩效差值结构化对比与实证驱动定向迭代。
- **IMPLEMENTED · 统一研究合同、全量试次实验台账与回测引擎 v2.1（`sigforge.backtest_engine.v2.1`，2026-12-16 收敛）**：
  - 统一 `server/researchContracts.ts` 周期年化、执行保真度、5 轴独立研究资格矩阵（执行可行性 / 数据完整性 / 统计显著性 / 经济可行性 / 生产权限=`FORBIDDEN_OFFLINE_RESEARCH_ONLY`）及 `GET /api/research/contracts`；通过 `server/experimentRegistry.ts`（`GET /api/research/experiments`）全量持久化成功、校验阻断、资金费阻断与失败试次，为 DSR 多重检验修正提供真实累计试次数。
  - 回测结果升级包含 Newey-West HAC 稳健检验、平稳区块自助法 95% 置信区间、Deflated Sharpe Ratio、`+1 Bar` 延迟成交压力测试、棒内资金费/止损顺序歧义计数、永续资金费调整后买入持有基准以及显式 `FIXED_PARAM_ROLLING_EVALUATION` 标注。
  - 打通 `Market Intelligence Workbench（#/trading/observe） → AI Strategy Builder（#/models/backtests）` 单向只读研究桥接：筛选器、市场状态、衍生品结构、资产关系网络与概率预测均可一键带入只读观测假设卡，用户确认后再生成或编辑策略，严禁自动回测与自动执行。
- **IMPLEMENTED · 治理与审计中心 → 更新日志（`#/governance/changelog`）**：前端内置双语更新日志页面（支持主题/交付状态筛选、搜索与按需加载 `docs/development-log.md` 原始全文），与 `docs/development-log.md` 保持一致，清晰展示完整历史里程碑、本阶段全部改造、验证证据与本地迁移指南。
- **PARTIALLY_IMPLEMENTED / BLOCKED 诚实边界说明**：
  - 数据层级为已收盘 OHLCV K 线与已结算资金费率（不含 L2 订单簿、逐笔成交流与挂单排队模拟），保证金为简化全仓保守近似（未接入交易所分档维持保证金梯度表）。
  - 当前独立容器环境无 `.git` 元数据、无 `src/sigforge/` Python 包与 `.venv`/`pytest`、无本地多年度 `derivatives.db` 与 PIT `data/universe/binance_index20_v1.json`、无 Chromium/Playwright 二进制且无法单轮覆盖 2h/8–24h 连续长稳窗口；上述正式仓库合入、Python 全量回归与治理检查、多年度本地 PIT 回测及长时间宿主机压测状态为 `BLOCKED` / `NOT_VERIFIED`，须在完整宿主仓库环境中完成。
  - 未配置 `GEMINI_API_KEY` 时以确定性本地解析引擎运行；任何探索结果均不自动构成正式 `ResearchEvidence` 或实盘下单授权。


### 2026-12-21 · 截面动量和尾部风险的研究范围

隔离候选目前为 **PARTIALLY_IMPLEMENTED**。研究工作区默认保留大背离反转，集中展示截面多尺度动量与尾部风险（CS-MAPT-EVT）及其截面、日内两条独立子策略。其他历史策略保留原入口和历史证据，默认暂停主动研发。该筛选不会停止任务、改变交易授权或获得生产资格。

- **IMPLEMENTED**　市场观察可针对当前标的和周期显示已收盘收益分布。限域研究数据可以离线逐件复核。构造数据可检查配对输入、延迟成交和账户归因。
- **NOT_VERIFIED**　真实收益、样本外增量、概率校准、尾部风险改进及双策略效果。工作台分别列示恢复前核验与固定版本的恢复统计，完整历史成分的覆盖天数按重建名单计算。该快照不会随本机数据变化自动更新。研究资格以[分用途核查和配对提案](docs/audits/2026-12-21-cs-mapt-proposal.md)为准，草案不产生启动权限。
- **PARTIALLY_IMPLEMENTED**　[上一版隔离接口检查](docs/audits/2026-12-20-cs-mapt-regression.md)中的 20 条请求已有同源路由。环回服务提供市场观察、草案版本、历史诊断及实验登记读取。收益和复现动作显示待 Python 研究规格批准。核心工作台读取首项配对草案、审批状态、试次和未绑定证据项。


- **PARTIALLY_IMPLEMENTED**　核心工作台将登记草案与 Python 配对记录关联展示，支持读取已保存账本详情及探索性净损益差。正式启动依赖精确规格、隔离数据和所有者批准。后续日内、概率及风险资格仍按各自数据与研究门禁评估。
- **IMPLEMENTED（离线研究候选 / 待审批）**　核心工作台新增 `/api/research/cs-mapt/readiness` 与 `/api/research/cs-mapt/l1` 真实后端接线，展示 L1/L2/L3 就绪状态、17 项绑定分项计数（工程已就绪 5 / 外部证据阻塞 11 / 待签字 1）及 L1 首批固定规格指纹与运行列表；全部真实收益试次仍为 0，不授予交易或认证资格。
- **IMPLEMENTED（2026-12-22 三大策略独立研究工作台 · 离线研究专用）**　「策略构建与回测」（`#/models/backtests`）升级为四策略研究总台，完整保留大背离反转（`#/models/backtests/divergence_reversal`，默认折叠无关 NL 访谈直达策略面板）与经典研究工具箱（`view=history`），正式开放 `CS-MAPT-CS`、`CS-MAPT-INTRA`、`CS-MAPT-EVT` 三套独立六区工作台（原理与公式 / 参数与版本 / 数据与审批 / 任务与日志 / 结果与归因 / 敏感性与对比），支持 109 参数中 101 项真实可编辑参数化配置、因子启停权重归一化、0 试次草案与版本 Diff、有限 1D/2D 敏感性网格（≤9 点）、完整 64 位 SHA256 双确认审批、同步共享账户双账本对账与多实验横评；真实 L2 执行依赖所有者通过带外密钥（`SIGFORGE_OWNER_SIGNING_KEY`）运行 `scripts/governance/sign_cs_mapt_workbench_grant.py` 签发 `docs/governance/cs_mapt_workbench_l2_owner.json`（模板见 `config/research/cs_mapt_workbench_l2_grant_template.json`），L1 因子统计与 1h EVT 风险校准须另签独立授权，L3 维持 17 项外部证据门禁阻断，绝不开放模拟/实盘交易权限。
- **IMPLEMENTED（2026-12-23 策略研究终端 UI/UX 专项重构与最终精修 · 离线研究专用 · 专项已收口）**　四策略总台升级为紧凑策略资产矩阵、可交互悬停/直达的四策略融合关系架构图、明确区分 `L3 正式回放证据绑定` 与四维试次预算（计划 / 有效授权 / 已消耗 / 当前可用）以及带合成工程记录过滤开关的真实研究活动表；三大 CS-MAPT 工作台统一采用三栏 Sticky 研究终端（左参数分组导航 + 中策略专属画布 + 右三段式实时控制台：配置摘要 / 五项独立执行门禁 / 主要操作）及 4 主视图 + 4 滑出抽屉（审批 / 队列与日志 / 草案与 Diff / 新旧公式对照），支持中英双语切换与结构化 404/503 降级提示；`CS-MAPT-CS` 默认直入八因子实验室并严格隔离当前参数化口径（`cs_mapt_cs_runner/v1`）与归档 L1 口径（`multiscale_hourly/4`），未实证指标统一标注「未验证」并提供滑出抽屉公式对照与滞回重叠硬阻断；`CS-MAPT-INTRA` 按变体显示真实调用链阶段、支持点击阶段定位主参数并在结果页诚实披露逐 K 线价值区协议暂不可用；`CS-MAPT-EVT` 显式展示三步实际执行顺序、五类资金/风险口径与四态模块启用状态；全链路落地基于可信 `data_provenance` 元数据的权威 `data_origin` 来源隔离（不以 ID 字符串推断，合成数据显著警示并禁用正式收益排名），修复零回撤 Calmar、短样本 `<30d` 年化与零波动 Sharpe 的 `N/A` 诚实边界；结果页按 L1 因子统计 / L1 风险校准 / L2 经济回测三态分流并展示 CS 真实标的/因子归因与观测资金费占比；敏感性热力图采用符号感知连续色阶、显式图例方向及按指标语义精确命名的统计读数，并保留跨口径禁用经济排名守卫。
- **IMPLEMENTED（2026-12-25 腾讯云数据基础设施与 CS-MAPT 云端研究就绪 · 离线研究专用）**　腾讯云 Lighthouse（2C4G）完成默认观察资产池与最新价恢复（`/api/binance/tickers` 默认返回 10 核心永续合约实时价与资金费）、5 周期行情及衍生品/合约规则每日自动增量同步（`systemd timer`，`2026-12-01+` Holdout 物理分库隔离并完成历史遗留 3,452,988 行无损迁移，全部探索入口强制 `< 2026-12-01` 截止）、五周期质量覆盖清单、固定 20 币 CS-MAPT 研究数据迁移与全量 SHA256 校验、三大策略 334 天云端零收益预检与隔离合成验证（峰值内存 ~479–514 MB）、WAL 一致性在线备份与隔离恢复演练（13/13 SQLite `ok`）及加密 ACL 保护的 Windows 异机备份归档、默认 `nginx` 停用/`PermitRootLogin no` 与前端去内嵌长期 API Key（改用顶部状态栏 `sessionStorage` 会话密钥弹窗）安全收敛；正式云端代码统一切换、可选 Token 轮换及三大策略 334 天首次真实 L2 回测待所有者确认与带外签署 `config/research/cs_mapt_workbench_l2_grant_template_linux.json` 后执行（30 试次 / 30 天 / 禁止晋级 L3 / 禁止模拟及实盘下单）。
- **IMPLEMENTED（2026-12-26 全系统产品架构升级、冻结合同收敛与四大只读观测中心 · 本地隔离验收完成）**　在保留原六大一级工作台、Light Grid 精密仪器设计规范与既有 CS-MAPT 三栏策略研究终端的前提下，完成五项产品升级：① **前后端研究冻结授权合同收敛**：全前端工作台统一消费后端权威 `contract_status`、`budget_frozen`、`cumulative_used_trials`、`remaining_trials`、`effective_remaining_trials`，缺失字段 fail-closed 显示 `--`（永不默认 `0`/`ACTIVE`），并堵住独立 L1/EVT 绕过累计 15 次硬冻结的后端路径；② **PIT 数据观测中心（`#/research/pit`）**：只读呈现历史 PIT 动态资产池时间轴播放、因果排名迁移流图、五级证据合约生命周期与代码复用切分、带下钻及 253 vs 267 版本 SHA256 索引的质量覆盖矩阵，以及诚实标注正式执行接线缺口（`WIRING_GAP_BLOCKED`）的五层研究就绪度；③ **Live Market Observatory 精修与资源治理（`#/trading/observe`）**：新增全屏观测专注模式与默认关闭的主动轮播，修复盘口热力图暂停时点漂移、消除系统拓扑空闲 60fps 空转、解耦资产关系网络实时行情叠层并补充概率预测不可混比声明；④ **研究证据血缘与历史回放（`#/governance/evidence`）及组合风险观测（`#/models/risk`）**：提供真实血缘 DAG、9 态假设地图、明确标注 `HISTORICAL REPLAY` 的落盘回放播放器、风控状态机、外生 BTC 体制归因、多策略相关性与 `F3 × S2` 2× 尾部共现矩阵、1h EVT 校准与待验证风控假设隔离；⑤ **首页态势总览（`#/workflow`）**：通过轻量摘要接口统一呈现研究冻结态势、PIT 摘要、四大观测入口与近期研究事件。
- **PARTIALLY_IMPLEMENTED / NOT_VERIFIED 诚实边界说明（2026-12-26 RC 候选）**：本轮完成独立源码/安全审计（消除公共只读接口绝对路径泄漏、增加目录白名单与损坏库降级）、PIT 默认 `AS_OF` 严格因果模式与 `RETROSPECTIVE` 复盘分离、三环零重叠 PIT 星图、血缘时间轴展开、组合风控敞口演化及统一 `AmbientObservatoryOverlay` 沉浸观测模式；隔离环境完成 30 分钟连续长稳（`CURRENTLY_VERIFIED`，0 错误、JS Heap `Δ -2.44 MB`、卸载零残留、Python 单独 RSS `~107 MB`）及 71.1 分钟连续活跃采样（因宿主机休眠中断，完整不间断 2h/24h/72h、云端 2C4G 部署、冷重启、跨日 `systemd` 触发及未挂载云端 267 币完整快照均维持 `NOT_VERIFIED`）；PIT 正式执行链维持 `WIRING_GAP_BLOCKED`。

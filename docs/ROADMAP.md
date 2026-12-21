# SigForge 统一项目演进路线图（Roadmap）

> **权威基线**：`2026-12-14` · HEAD `6ffd2487`（`integrated` 分支，V1 RC.2 交付完成）
> **文档定位**：本文件为全项目唯一演进路线与未决事项跟踪入口（整合原 `PRODUCT.md` 分散路线、`docs/refactor/OPEN-ISSUES.md` 及历次阶段规划）。本路线图**不构成**代码开发、研究运行、参数调整或实盘下单授权；凡触及 Frozen Zone、Evidence Freeze、资金额度或受保护阈值的操作须单独走 Human Gate。

---

## 1. 当前系统基线（2026-12-14）

- **主线方向**：方向 A“组合孵化” + 日内中低频（分钟至小时）与日/周频定量研究并行。
  - **Research 主线**：`data → replay → run → measurement → evidence → claim → qualification → certification`
  - **Production 主线**：`authority → decision → intent → C06/C07/C08 → OMS → venue → truth`
- **V1 RC.2 已收口能力（`IMPLEMENTED`）**：
  - Paper 全账户整账持仓/保护单/成本核账（关闭 P0 T01）；
  - 多资产共享资金组合研究引擎（`shared_capital_portfolio/1`）与带生效时间戳的历史合约精度注册表（HG-4 已在 `D:/SigForge-V1/research-rc2/` 落地 `RC-20261214-01` 与 `2026-12-14` 前向精度快照）；
  - 机器可验证预授权合同与自主执行协调器（`autonomous_preauth.py`，经 HG-3 `HG-RC2-AUTONOMOUS-1214-FZ` 以默认关闭/fail-closed 方式接入 `live_preflight`/`approval_policy`/`ExecutionPipeline`，不改变 S1/S2/S4 与既有配置）；
  - 私有观察节点只读隔离（`build_observer_app` + `deploy/rc/serve.py`，离线冷安装/升级/回滚/mTLS 冒烟通过）；
  - 历史锁 Git 原始来源与加性 AST 兼容校验（`verify_lock_origins.py`）；
  - 公共行情自适应逐笔轮询、缺号与 `aggTrade` 区间对账及前端 `PublicFeed` 质量可视化；
  - 统计套利（静态热身/滚动 Walk-Forward/止损冷却）、CPCV/三时钟因果校验、非冻结 AI 基准（HAR-RV / 周频 ML / 深度序列）与研究诊断面板；
  - **2026-12-15 市场观测工作台与可信度收敛增量（`PARTIALLY_IMPLEMENTED` / 只读隔离，待回并正式 Git 仓库与长稳压测）**：`#/trading/observe` 升级为六视图 Market Intelligence Workbench，已完成 `@trade` 无损 CVD、`/fapi/v1/exchangeInfo` 活跃合约过滤、Engle-Granger I(1)/AIC-ADF/MacKinnon/BH-FDR 协整加固、资金费单复利与 OI 数量/美元拆分、HAR-RV/条件收益分布朴素基准与 PIT 校准、历史重构语义对齐及 `server/observationStore.ts` 原子本地持久化，严格隔离于 Frozen Zone 与 `FREEZE-2026-11-05`；正式 Git 仓库同步合入、Python 全量回归、`binance_index20_v1.json` 真实 PIT 合约挂载及 2h/8–24h 连续长稳压测待在完整宿主仓库环境执行。
  - **2026-12-15 / 2026-12-16 量化研究架构收敛与回测引擎 v2.1 增量（`IMPLEMENTED` / `OFFLINE_RESEARCH_ONLY`，正式宿主机集成待合入）**：在 `sigforge.backtest_engine.v2` 基础上收敛统一研究合同（`server/researchContracts.ts`、`GET /api/research/contracts`）与全量试次实验注册表（`server/experimentRegistry.ts`、`GET /api/research/experiments`，记录 `SUCCEEDED` / `VALIDATION_BLOCKED` / `FUNDING_BLOCKED` / `EXECUTION_FAILED` 并向 DSR 注入累计试次数）；升级 `sigforge.backtest_engine.v2.1` 补齐 Newey-West HAC 稳健检验、平稳区块自助法 95% CI、Deflated Sharpe Ratio、`+1 Bar` 延迟压力测试、棒内资金费/止损歧义计数、永续资金费调整后买入持有基准、5 轴独立研究资格矩阵与显式 `FIXED_PARAM_ROLLING_EVALUATION` 语义；闭环 `Market Intelligence Workbench → AI Strategy Builder` 单向只读研究桥接并修复 `binanceOrderBook.ts` 重同步定时器清理；通过 20 场景确定性审计套件、Python 3 独立数学参考对账与 568 天 / 1,704 期真实结算资金费长周期实测。正式宿主机后续前置项：Git 分支差异核对与受控合入、Python 全量 `pytest` 与 `python -m sigforge.governance check`、本地多年度 `derivatives.db` 与 PIT `binance_index20_v1.json` 挂载、无头浏览器 E2E 及 2h/8–24h 连续长稳压测。
- **当前生效实验实盘孵化策略（至 `2027-01-31`）**：`S1`（`S1-COUNCIL-LOWVOL-1W`）、`S2`（`S2-TSMOM-VT-1W`）、`S4`（`S4-NEWPERP-FADE`），受 `docs/governance/2026-11-05-experimental-live-unattended-scope.json` 与后端 Kill Switch 约束。
- **当前明确阻断 / 跳过项**：
  - `P5` 连续性链保持 `P5_FAIL_CLOSED`（HG-1 真实只读 Day-0 探测通过主网真相与风控校验，但按 ADR-0516 因缺认证候选与 R7 状态诚实阻断，不绕过）。
  - `HG-2`（海外云主机部署与 72h 异机长稳）由所有者明确跳过；当前维持本地单用户运行。
  - 当前无统计显著正 Alpha 认证候选，不自动开启新实盘下单。

---

## 2. 近期关键里程碑（2026-12 至 2027-02）

### M1 · 治理窗口到期复核与冻结模块清理（目标窗口：`2027-01-31` 前后，需 Human Gate）
1. **实验实盘范围复核**：复核 `S1`、`S2`、`S4` 孵化表现，由所有者决定续签、调级或退出 `2026-11-05-experimental-live-unattended-scope.json`。
2. **`FREEZE-2026-11-05` 到期待治理清单（到期≠自动授权，须经正式复核与 Human Gate）**：
   - **AI 决策与叙事管线**：`layer3_research/`、`layer3_scenario/`、`layer4_decision/`、`layer6_memory/`、`intelligence/`、`research_advisory/`、`plugins/`、`layer2_graph/`、`application/{decision_pipeline,profile_router,factory_cognitive}.py`、`application/strategy_engine/`。
   - **无资格预测模型、策略与依赖**：`layer2_forecast/models/{kronos,chronos2,timesfm_runtime,timegpt,ml_direction,event_market,macro}.py`、`regime_router.py`、`regime_engine_v3.py`，及 `pyproject.toml` 对应 optional 依赖组（`llm`/`forecast`/`timesfm`/`chronos`/`deep-forecast`/`memory`/`timegpt`）。
   - **未评估自适应与 Freqtrade 桥**：`layer7_evolution/bandit/`、`online_governance.py`、`alpha/{optimizer_run,decision_service}.py`、`freqtrade/` 及本地 `tradesv3.sqlite*`。
   - **关联测试、脚本与历史证据边界**：上述模块对应的测试文件、遗留 `scripts/` 历史脚本及 `vulture_whitelist.py` 条目在批准后同步清理；**受保护历史研究数据、预注册锁与审计证据（`docs/research/`、`docs/audits/`、`docs/registries/`、`D:\SigForge-archive`、`D:\sigforge_research`、`D:\SigForge-V1`）不得随冻结代码删除**，须逐项判定退役、保留或冷归档。
   - **准入与审批条件**：任何冻结模块若拟重新启用，必须提供新的预注册对照试验与统计显著正向证据并经所有者 Human Gate 批准；否则按批准范围分批退役。

### M2 · 日内与多策略研究可信度深化（研究主线）

#### 截面多尺度动量与尾部风险专项 · 2026-12-18

**工程集中实施交接 · 基线 `fc1dd93d`**

| 工作线 | 当前状态 | 恢复条件 |
|---|---|---|
| 增量历史数据 | DATA_BLOCKED | 前次复原证据继续有效。已核对 AVAX、FET 上市及本地小时档清单。档案没有所需分钟输入，成分为事后重建，FET 公告开盘时间与后存档 onboard 字段不同。待取得同期成分、永久合约映射、生效规则、手续费、保证金、结算日历及可用时钟。按 `eligibility_windows.json` 仅补所需资产和 UTC 时段。 |
| 同源接口 | IMPLEMENTED_UNVERIFIED | 已注册原 20 条请求，观察、草案、诊断及旧登记读取走可选环回 Node 服务。旧收益及复现操作明确返回 409，待 Python 授权入口。集中验收逐个核对市场源、鉴权、断线及流式负载。 |
| 配对研究 | PARTIAL / DATA_BLOCKED / AUTH_BLOCKED | 核心工作台可读登记和预检状态。四项候选指令共用封闭截面，独立接收各臂持仓。仍缺实际小时与分钟绑定、含时变成本及保证金的适配、联合审批与原子占用、失败状态和正式账本落盘。下一步按既有研究入口接线，整组只允一次，失败不重试。 |
| 因子、概率、风险及双 Alpha | PARTIAL / DEFERRED_VALIDATION | 复用多尺度截面、因果日内、八因子、EWMA/GPD 与组合场景。已增加可见 Funding/基差与双簿数量净额、部分成交归因的候选。OI/CVD 缺经登记的真实历史。联合逐事件账本、资金费分摊与共同风险预算仍待验证和接入。前置 Alpha、概率及风险门禁继续约束启用。 |

外部数据来源补充收据为 `D:\SigForge-cs-mapt-recovery-20261220\incremental-source-check-fc1dd93d.json`，SHA256 为 `aa18bb1f4f6a4285d50b5e624e35f503f5fab13ed0f2341620fb20b4aceff3d8`。只核目录和公告。新增行情 0，试次 0，草案保持 `BLOCKED_PROPOSAL_ONLY`。恢复时先核独立树 HEAD、外部收据与缺项，再复用 [实验草案](../config/research/cs_mapt_first_pair.json)及既有研究入口。

后续统一验收包含全量 Python、前端及 Node 回归，真实上游 HTTP 与 SSE，精度、费率和时钟负例，两臂两延迟同窗与批量占用中断恢复，高精度概率和尾部风险复算，双账本与资金费归因、资源性能及独立审计。真实收益仅在有效时点资料、逐规格审批和正式适配就绪后进行。四天观察缺证仍关闭 `P5`。

- 2026-12-21 10:15 UTC · [恢复与核心 Alpha 研究解阻报告](audits/2026-12-21-cs-mapt-recovery.md)和[实测索引](audits/2026-12-21-cs-mapt-validation.json)以 `26d883eb` 为验收对象。定向 1,025 过、3 未入选，字符化 16 过、1 败，前端 395 过，构建、类型、草稿和三种延迟切页核查通过。接口仍缺 20 条，治理 9 过、1 待定。恢复样本与三折证据复验一致，完整父池 0/90。未提交审批、真实收益试次 0。保持阶段 1–6 受阻、阶段 7 失败。中断恢复先核对两树、输入和 `D:\SigForge-cs-mapt-recovery-20261220\handoff-<文档交接提交前八位>.json`。若该收据尚未生成，先核实外部日志并完成交接提交的独立验证。所有者待决事项见报告末节，优先解决历史资格来源、限定取数与接口版本归属。

- 2026-12-21 10:05 UTC · `d46a27d5` 的三轮中最后一次全量复验 11,025 过、1 败、145 跳过、6 未入选。独立补充可选依赖后，三文件 17 过，未合并计数。极值积分切换附近最大绝对误差降至 7.64e−12 以内。隔离浏览器发现懒加载未完成时切离概览会触发错误。按冷启动、历史往返和大背离直达三条路径延迟脚本交付，修复后均可切页，未提交草稿可恢复。尚待固定最终提交、复验和登记交接。

- 2026-12-21 05:00 UTC · `15bf2f4e` 的隔离全量复验 11,009 过、1 败、145 跳过、6 未入选。仅余接口合同失败。`ef11a1a3` 的前端 394 项、类型、构建和 7 项隔离浏览器核查通过。真实 HTTP 复测 20 项仍缺，治理 9 过 1 待定。资金费 103 个日档候选地址仅查元数据，均为 404。独立积分识别预期损失的截断消减误差，3,564 个边界点原有 22 个超过 1e−10。已修复并增加有限端点、次正规形状及估计版本回归，提交前尾部与风险定向 211 过。下一步按新版本做统一回归、高精度复算、输入与用户工作树复核，保留未批准、未执行和受阻状态。

- 2026-12-21 04:43 UTC · 独立原件核对 `raw_crosscheck2` 对齐 25,527 个结算事件、51,054 个有向单位现金流和 338 个估值差异，对 1,020 个成交与估值分区抽查 6,282 行。工作台明确区分恢复前快照和恢复后统计，未新增入口。中英文与市场观察定向 14 项、类型及隔离构建通过。全量 Python 在 `15bf2f4e` 同树副本执行，后续复核前端变更、接口断言及治理。

- 2026-12-21 04:35 UTC · [逐折清单](audits/2026-12-21-cs-mapt-fold-coverage.json)和[审批前核对](audits/2026-12-21-cs-mapt-proposal.md)已归档。按重建名单，评价期 90 日缺 AVAXUSDT、FETUSDT 各 90 个合约日，不能以现有十八币选八。真实历史池、规则、结算日历和正式适配仍缺。`5db263e1` 治理 9 过 1 待定，保持 P5_FAIL_CLOSED。现阶段仅继续离线回归与交接，禁止扩充样本、提交审批或启动试次。

- 2026-12-21 04:29 UTC · `f11af6db` 在无主库的隔离副本首轮全量 10,999 过、10 败、145 跳过、6 未选（原三项显式排除及项目默认条件）。缺少副本本地解释器导致 6 个 Windows 检查失败，补真实隔离环境后复核通过。两项假成交在长套件中过期，另一个假授权测试硬编码过期日期。仅修测试夹具并补真的过期拒绝断言，定向 14 项通过。前端 393 项、类型及构建通过，保留大分块告警。20 条未注册路由仍阻断。下一步干净版本统一复验。

- 2026-12-20 23:54 UTC · [用途资格与数据缺项](audits/2026-12-20-cs-mapt-matrix.json)和[首个等权与截面动量配对草案](../config/research/cs_mapt_first_pair.json)待核准，规范 JSON 摘要为 `7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40`。双倍成本按已发生的逐日费用重算 `8d86292d`（19 项），合同和用途检查 5 项。独立复核后明确历史缺口、整组审批先于启动及严禁重试。无 record_id、run_id 或已批准散列，不启动。下一步在独立副本做不连交易所的统一回归、治理检查和证据交接。

- 2026-12-20 23:46 UTC · 用途矩阵 `2c40d782` 完成 66 格核验，仅四格有条件支持固定样本的输入诊断。配对账户 `a31f6db6`、`3429e38c`、`2d1b3bc3`、`3c82552c` 绑定共同决策、开仓清单、逐日权益、回执和延迟。复核修正 `a78862b8`、`8beecd1b` 阻止入场即强平、退出触发倒填和十进制同涨幅错排。外部 `root/execution_ties_green.log` 203 项、`book_clock_green.log` 18 项、`book_minute_chain.log` 11 项通过，覆盖两臂两延迟的构造数据正反例，各组选例有重叠。尚无真实收益试次。下一步归档逐规格草案，按隔离要求复验并记录余下门禁。

- 2026-12-20 15:10 UTC · [数据恢复与历史时点核验](audits/2026-12-20-cs-mapt-data.md)（R1）已固化，`32a8b762` 发现整日缺口，`58c294e8` 按日补齐，`475af287` 逐月核验资产池和规则。两类独立估值各 10,656,000 行。338 个结算价格超出同分钟高低区间，官方分钟接口全部复现，不做价格替换。未来快照覆盖 0/20，不能证明历史资格。下一步按用途拆分数据资格、固定成对基线草案和全量复验。尚无收益授权。

- 2026-12-20 14:16 UTC · [接口与周度证据](audits/2026-12-20-cs-mapt-regression.md)已核查，市场观察 `13b4a82d` 的定向 11 项及类型通过。隔离服务 20 条认证请求全部 404，保留全量合同失败。分钟对账 `2dd3c59d` 验证 10,656,000 行和 7,400 个合约日，2 分钟零成交。结算对账 `03e2317a` 验证 25,527 个事件、51,054 个单位方向核算。前五日无月档独立复核，6 月 24 日三个合约有 4 小时声明和 8 小时实际间隔差异，禁止补签。继续独立估值、时点资格和受控提案。

- 2026-12-20 13:59 UTC · 限域取数工具 `a50fe81d`。外部 `public_sources.json` 的 SHA256 为 `baca778a29163159afd2c5b1b7a6a4fd4cdf0b992522326efeb13fba8c28aa2c`，440 份原件已复核。官方 25,527 次结算，比旧费率表多 ZEC 15 次。原 268 次标记缺口另列。账户限额与毫秒结算 `520d5c75`、版本与结构时钟 `751ea186`、标签凭证与尾部稳定性 `4988bf40` 已隔离修正。提交前联合定向 455 项通过（外部 `root/resume1.log`），无正式收益试次。下一步只读对账、时点规则、资格与审批草案、回归及独立复核。

- 2026-12-20 UTC · [独立复核](audits/2026-12-20-cs-mapt-candidate-review.md)和[原始指纹](audits/2026-12-20-cs-mapt-candidate-review.json)已在 `d8847b87` 封存。开发分支起点 `795c4045`，主树与远端 integrated 为 `654305ea`（00:37 UTC），78 项 WIP 未混入。原候选数学及工程门禁失败。中断恢复先复核 HEAD、工作树、外部 `D:\SigForge-cs-mapt-recovery-20261220\seal.json`，核对未完成分区和测试收据。真实收益试次仍为 0。
- 本轮分开提交并可逆序回退数据工具、因果与账户修正、回归修正和审批草案，保留原始证据。先核实 20 合约 [2025-10-27, 2026-11-01) 的主动成交、精确结算、历史时点及规则（R1），并行验证原候选反例、20 路由、市场分布与周度观察（R4）。以逐源摘要、逐日对账、逐事件对账和独立回归为依据。按模型及用途拆分资格（R2），再固定 5 日截面动量对等权基准的待批合同（R3）。真实数据、执行、成本和审批任一不满足均不运行。首项有正式结论后再判断是否推进增量研究（R5）。冻结、已用计划、生产和主树不动。

- 2026-12-19 UTC · [研发交付与受阻条件](audits/2026-12-19-cs-mapt-delivery.md)和[验收索引](audits/2026-12-19-cs-mapt-verification.json)。验收对象 `3d075fb5`。阶段 0 有条件通过，1–6 受阻，7 回归失败。Python 589 过、1 败、3 排除，前端 391 过、1 败，均复现同一基线失败。治理 PENDING。当前只交付开发候选，未运行真实收益试次。恢复时先核对工作树与数据，独立处理两处 WIP 冲突和新会话复核。研究首项为合法数据、阈值和受控审批齐备后的简单基线，禁止重放旧计划。

- 2026-12-19 UTC · 共享日内路径 `aa6b10ab`、分钟证据页 `0c95d686` 已实测。第二人复核后，`88df1752` 按历史公布顺序还原连败条件，`cbbd0170` 分离固定持有与动态调仓，`5608b78a` 校验方向、退出与实际短缺。三组新增反例各先失败 3 项。缺参考价的旧成交只做净值，禁止据此计算双倍成本。`pair-contract-2` 124 项通过。准备统一验证和受阻交接。

- 2026-12-19 UTC · 结算复核 `b840db6d`、配对样本外诊断 `95481010`、共同风险 `eede1c5f`。同时间块、估计期限和方向须分别匹配。`pairs-1` 57 项、`dependence-1` 141 项、`minutes-2` 32 项通过，均为定向验证。[分钟字段审计](audits/2026-12-19-cs-mapt-minutes.json) 发现 2 根零量，19 币无主动买量，需阻止依赖字段被误用。真实收益研究仍待授权、有效期精度及结算等资料。下一项为两条日内基线与已有账本对账，随后统一复验。

- 2026-12-19 UTC · 概率与账本链 `49a1a7ff`、日内时钟 `22aa1244`、状态 `fee55b97`、双账本 `675ca39b`、工作台 `97a4d6a3`。离线浏览器证实可切换和重载，前端全量 390 过、1 项既有失败。独立执行复核定位结算、单腿风险、分组、跳空、滑点与尾差。新增反例先 9 败，纠正后仍有一个数量步长误差，改为十进制差额再验 `review-2` 共 109 过。真实试次仍为零。待同一候选的整体验证、证据交接。

- 2026-12-19 UTC · 主树 78 项 WIP 和 19 项保护输入复核未变。默认范围 `dd0b1f3a`、时钟 `27bbd247`、预留 `0d0088e4`、严格事件 `270fabc8`、结构 `293a8e7a`、尾部 `fee52ea6`、因子 `5c356e92` 均仅在隔离树。`domain-1` 合成 169 项、`factor-2` 25 项、`chain-1` 合成账本与概率 67 项通过，分组有重叠。治理仍因原周度连续性缺口 PENDING。缺 268 个对应结算标记价及历史精度，无新研究批准。下一项为多周期与状态、虚拟账本、统一复验和交接。

- 2026-12-19 · 初次审计提交 `ddca5e41`。范围配置与大背离入口 VERIFYING，类型、隔离构建、75 个前端用例和 83 个保护性用例通过，1 个真实锚点排除。基线失败为 20 个路由缺项及市场观察样本数断言，两者对应主树 WIP。时点与结算检查 24 项通过。下一项为截面复算、事件风险与净额对账。真实实验仍 BLOCKED，0 试次。

唯一新增主动研发方向为 CS-MAPT-EVT，保留大背离。下文其他方向只保留历史、保护性验证和必要对照。研究范围与运行、资格、生产签字分开。以[审计与交接](audits/2026-12-18-cs-mapt-evt.md)和[实验草案](../config/research/cs_mapt_experiments.json)的证据判断，旧批次不重放。

| 工作单元 | 前置和验收 | 文件归属及独立回退单位 |
|---|---|---|
| 环境与范围（0） | 核对六份规格、工作树、数据、策略身份、基线和默认清单（G0） | 范围配置及研究选择器。回退展示配置即可，禁止写运行注册表 |
| 公共底座（1） | 0 的隔离和数据合同。闭合与可用时钟、因子有效性、批量预留、真实成本和对账（G1/G2） | 因子、严格执行适配及合成用例单独提交，旧引擎默认行为保持 |
| 截面动量（2） | 1 的时点输入。先简单基线再评估增量（G1–G4） | 截面评分、残差、滞回、四种变体 |
| 日内择时（3） | 1 的时钟和执行。与截面独立，检验波段、成本、虚拟跟踪（G1–G4） | 结构、成交分布与虚拟追踪 |
| 状态与概率（4） | 2 或 3 对应特征和到期标签。只有合法折外校准及净增量才可启用（G1–G5） | 状态、时序切分、概率评估 |
| 尾部风险（5） | 1 的收益单位与时钟。数学可并行，校准须分方向、期限及联合场景（G1/G2/G6） | 条件尾部模型及经验场景 |
| 条件融合（6） | 2–5 的有效性证据。独立账本、净额和风险匹配比较（G7） | 无支持不启用。隔离技术对账不授予资格 |
| 工作台与验收（7） | 0 起可展示受限状态。按实际结果验收回归、性能、文档和独立审计（G8） | 前端只读投影、验证证据。真实数据未通过时交付阻塞报告 |

恢复时先复核 Git、规格和证据指纹，按交接记录继续首个就绪任务。独立提交只在获准后逐个回退，禁止触及主树用户工作。真实回测需逐规格批准、合法样本、结算 mark、同期精度和保证金合同。不得用已知窗口充当新留出。

1. **数据可见性与结算日历闭环**：
   - 在获得 Human Gate 批准后，推进 `derivatives.db` 持久化 `funding_interval_hours` 列及非 8h `research_data/canonical.py` 扩展；
   - 补齐 `index20` 月中下架/暂停事件剔除（原 `OI-53`）；
   - 持续积累 `2026-12-14` 起的前向合约精度快照，为多资产日内/波段研究提供无幸存者偏差与无精度回填污染的样本。
2. **三支柱研究范式前推验证**：
   - **Trend / Momentum**：在真实分钟至小时执行时钟、净成本与前向精度快照下复核双窗口动量及波段候选（含正在开发中的 Gianluca Wave 探索产品化）。
   - **StatArb**：基于统一训练日历、真实结算覆盖与滚动协整稳定性验证多配对组合。
   - **非冻结 Financial AI**：以共同样本外窗口、概率校准（Brier/LogLoss/ECE）、成本后增量与完整试次记账为唯一准入标准（HAR-RV 波动率风险模型与 return alpha 严格分离）。

### M3 · 认证、经济归因与受控自主执行（需独立审批）
1. **实盘经济真相归因完善**：补全通用运行时 `BinanceFundingIncomeAdapter` 接线、实付资金费符号核验与逐笔成交基准覆盖。
2. **首个认证候选与 `P5` 新链重启（原 `OI-55`）**：待出现满足 `cert-v2` 与统计验证门禁的候选策略后，先明确权威优势毛/净口径（原 `OI-52`），再经人工批准按 ADR-0516 初始化新 Day-0 连续性链。
3. **预授权自主执行试运行**：在 `paper` 平面验证完成后，视研究候选与所有者审批决定是否启用 `demo` 平面受控预授权演练。

### M4 · 海外 Linux 7×24 云端运行（长期，前置条件：通过远程部署安全门禁）
1. 在海外 Linux 云主机上完成 `deploy/rc/` 冷安装、会话/mTLS 鉴权与 `tools/ops/remote_preflight.py` 门禁验收（见 [docs/ops/deployment-security-checklist.md](ops/deployment-security-checklist.md)）。
2. 先开展只读观察节点 72h+ 异机长稳、离线恢复与断网重连演练，通过后再评估受控交易迁移。

---

## 3. 持续跟踪的遗留未决事项（原 `OPEN-ISSUES.md` 收敛保留）

| 编号 | 事项 | 当前状态 | 触发 / 解除条件 |
|---|---|---|---|
| `OI-51` | `bandit/prior.py` 启发式策略选择权重未评估 | **观察中（受测试守护）** | 维持 `audit_only`/`off`（`test_strategy_selection_stays_audit_only.py`）；待 `2027-01-31` 随冻结清单统一处置或由新预注册单元替换 |
| `OI-52` | Alpha 权威 `expected_edge_bps` 毛（22 bps）vs 净（5 bps 缓冲）口径 | **观察中** | 首个真实 `ENHANCE_ACTIVE` 权威生产方接入前必须显式声明口径并配测试 |
| `OI-53` | 月度 `index20` 缺少月中下架/暂停事件剔除 | **待实施** | 在采集侧按交易所实时状态跳过非 `TRADING` 标的并写入当月合同 flags |
| `OI-55` | `P5` 连续性链 `P5_FAIL_CLOSED` | **观察中（正常阻断）** | 出现认证候选并通过人工批准后按 `scripts/p5_continuity_supervisor.py init` 开启新链 |
| `TD-INDEX20-DATE` | Phase 4/5 本地实时库回归测试（`test_index20_fixed_trend.py::test_local_history_has_at_least_26_complete_sunday_weeks`、`test_index20_pit_trend.py::test_local_history_replays_every_week_from_that_months_members`）在本地持续增长库（截至 `2026-11-30`）上与硬编码 `2026-11-16` 断言冲突 | **已登记技术债（受 Phase 4/5 合同保护，不擅自修改）** | 按 `AGENTS.md` §5 隔离基线约定在 CI/无库环境显式 `--deselect` 或经所有者批准为 `READ_ONLY_ONLY` 用例冻结独立只读快照 |
| `EXT-DATA-ROOT` | 仓库外三大受保护外部资产目录分散存放（`D:\SigForge-V1`、`D:\SigForge-archive`、`D:\sigforge_research`，合计 1.07 GB，详见 [docs/ops/data-inventory.md](ops/data-inventory.md) §7） | **规划评估（未迁移）** | 建立统一外部只读数据根目录（如 `D:\SigForge-Data`）具有明确可维护性收益，但涉及历史证据路径与 `config/research/bbo_cd_collector.json` 等引用，须待 `2027-01-31` 治理窗口经所有者批准后采用“哈希校验 + 引用同步更新”方式执行，大运行数据与研究证据永不入 Git |

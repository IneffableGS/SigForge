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

**全系统产品架构升级、独立安全审计与四大观测体系发布候选交付 · 2026-12-26（`feat/observatory-product-hardening` Draft PR 候选，零新增真实试次，累计 `15 / 30` 维持硬冻结，未合并/未部署云端）**

- **已交付能力（`IMPLEMENTED` · 本地隔离验证通过）**：
  - **Phase 1（研究冻结与安全合同收敛）**：统一 `cs_mapt_workbench_auth.py` 跨分支输出字段，拆分 Layer 1 哨兵与 Layer 2 内在 15 次门禁（保留未来合法 `freeze_override_approved` 路径并阻断独立 L1/EVT 绕过）；前端全链 fail-closed 消费权威预算字段，消除假就绪与多年期 provenance 漏判；`pit_observatory_service.py` 与 `bridge_pit_observatory.py` 补齐允许目录白名单、软链穿越防护、绝对路径脱敏、422 参数校验与损坏 SQLite 降级。
  - **Phase 2–6（四大只读观测中心、PIT `AS_OF` 因果隔离与统一 Ambient 模式）**：新增 7 条只读 GET 路由（`mode=ro` + `< 2026-12-01` Holdout 隔离 + 默认严格因果 `AS_OF` / 显式 `RETROSPECTIVE` 双模式 + `FULL_SNAPSHOT_NOT_VERIFIED` 诚实标注），在不增加一级导航的前提下交付 PIT 三环星图与因果排名流图（`#/research/pit`）、Live Market Observatory 精修（`#/trading/observe`）、血缘逐步展开与 `HISTORICAL REPLAY`（`#/governance/evidence`）、组合风险敞口同步演化（`#/models/risk`）、首页态势总览（`#/workflow`）及统一 `AmbientObservatoryOverlay` 沉浸模式（默认关闭轮播、支持键盘与低动效）。
- **PIT 数据资产版本索引（严格隔离不同研究口径，不可混比）**：
  - `PIT-UM-253-PHASE2`（第二阶段 291 周含 TradFi 未过滤对照口径）：`pit_um_futures_2020_202611.db` 初版 `79.45 MB`（SHA256 `4c5da844dada5353daf4aa72cf769d2c5e52eb6dab276ad8be1d1540696a79fa`，`930` ASCII + `5` 非 ASCII 待补，253 币含 43 退市/迁移币，重合 `fixed_20` `48.95%`）。
  - `PIT-UM-935-FINAL`（第三阶段全宇宙 0 错补齐口径）：`pit_um_futures_2020_202611.db` 终版 `79.61 MB`（SHA256 `161d415d04e1debbcc7261aad6dfea289db04c5b8715df9085b5cf3c9f39c853`，`935/935` 永续 + `50` 交割，拆分 `676` 纯 Crypto 与 `248` TradFi 并记录 `ANT`/`MDT`/`NU` 3 项代码复用切分）。
  - `PIT-CRYPTO-267-SNAPSHOT-V1`（第三阶段 309 周纯 Crypto 不可变研究快照，权威最新口径）：`pit_crypto_klines_1h.db`（`216.97 MB`, `3,014,130` 行, `267` 币, SHA256 `5ed7dca490e16d32efed0c4403d2a15c082989a54bd5321fdd2dd4802171c776`）+ `pit_crypto_funding_mark.db`（`45.54 MB`, `500,848` 行, SHA256 `56732fa6bad54954a683b0e0d907b1c519720a484f25725726a0c87adfda6889`），绑定规则指纹 `c2b42c58c1de921aba254a63b3bdd2140c01cb43545ef5d96eb8b2c165091ce4`（与 `fixed_20` 重合 `51.42%`）。
- **明确未完成 / 已知基线与未验证事项**：
  - `PARTIALLY_IMPLEMENTED / BLOCKED`：`cs_mapt_cs_runner.py::run_cs_spec()` 与 `execute_workbench_record()` 尚未开放 PIT 正式执行接线（`WIRING_GAP_BLOCKED`）；Node API `M4-R 6` 确认为 `f9cecb89` 合入前即缺失的未入库历史归档（`data_runs/research_factors/pre_m4r_baseline/*`，保留真实失败不伪造）。
  - `PARTIALLY_VERIFIED / NOT_VERIFIED`：本地隔离 30 分钟连续长稳 `CURRENTLY_VERIFIED`（0 错、JS Heap `-2.44 MB`、卸载零残留），活跃连续运行至 71.1 分钟因宿主机休眠中断，完整不间断 2h / 24h / 72h 长稳、腾讯云 2C4G 宿主机实网部署、完整云端 267 币快照只读联调（`FULL_SNAPSHOT_NOT_VERIFIED`）、整机冷重启恢复及 `systemd` 跨日触发维持 `NOT_VERIFIED`。
  - **下一阶段待所有者明确批准**：① 审阅并合并 `feat/observatory-product-hardening` Draft PR（遵守 `ruleset 20755382`）；② 批准后方可执行云端部署、完整 PIT 只读联调与不间断 2h/24h 云端压测；③ 如未来重启 PIT 正式 L2 研究或单独放开独立 L1/EVT 授权范围，须另行审批并由所有者使用带外密钥重签授权（永久继承 15 次累计选择历史）。

**PIT 研究体系最终正确性收口与建设阶段正式封存 · 2026-12-26（零新增试次，累计 `15 / 30` 维持硬冻结 → 进入稳定运行、前向 PIT 积累与研究待命态）**

- **四项定向正确性收口完成**：① 修复 `cs_mapt_cs_runner.py` 因果短归档缺口状态机（`carried_gap_state`），严格区分 `2022-04-01/02` 48h 官方归档缺口（MTM 结转无假退市惩罚、无 `px=0` 幽灵单）与真实退市（`EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL` / `L2_ARCHIVE_PROXY` / 零后续 bar 显式标记）；② 实测 309 周 `6,180` 槽位完整输入依赖（`t_dec` `99.87%`、`F3 336h` `99.34%`、持仓周观测资金费 `99.74%`，透明量化 `16` 个缺资金费周、`2,899` 未解决标记价与 `1` 次真实盘中退市 `LUNAUSDT`）；③ 修正 [下一代风控与 PIT 协议](research/2026-12-26-nextgen-risk-model-and-pit-research-protocol.md) 中 `PIT-BASE-1` 三因素变化披露与 `PIT-RISK-3` 整体风险模型验证口径；④ 修复云端宿主机冻结哨兵权限缺陷（独立 `/etc/sigforge-governance/research_budget_frozen.json` `0o750/0o440 root:sf`，保留 `/etc/sigforge` `0o700 root:root` 保护密钥）并升级统一备份覆盖 `forward_aux/pit_roster/`、三份 PIT/多年期清单与冻结哨兵。
- **阶段正式封存与治理边界**：15 次历史真实实验、三层不可变快照、授权/冻结账本与下一代待批协议已封存（详见 [第三阶段总验收报告](research/2026-12-26-phase3-pit-snapshot-and-readiness-report.md)）。72h 连续长稳、systemd 定时自然触发与整机冷重启恢复诚实标注 `NOT_VERIFIED`；主分支后续变更遵守 GitHub PR 规则（`ruleset 20755382`）。**本建设专项正式结束，系统进入稳定运行、前向 PIT 证据积累与研究待命态**；仅在未来获得明确新研究目标及所有者实签新授权（含解冻或新预算合同）时重新启动主动研究。

**自主研究第三阶段完成：云端双层硬冻结门禁上线、纯 Crypto 267 币 PIT 全周期数据底座落盘与引擎退市适配就绪 · 2026-12-26（零新增试次，累计 15 / 30 维持硬冻结）**

- **P0（云端研究冻结硬门禁实网生效）**：在 `cs_mapt_workbench_auth.py` 与 `cs_mapt_workbench_service.py` 落地双层 fail-closed 硬冻结（宿主机只读 `/etc/sigforge/research_budget_frozen.json` + 工作区 `BUDGET_FROZEN.json` 均 `440 root:sf` 不可被 `sf` 修改 + 内在 15 次账本门禁抗哨兵删除），覆盖 `propose`/`dry_run`/`approve`/`reserve`/`execute_workbench_record` 全入口；云端 `/opt/sigforge` 升级至 `7055bec9`（备份 `3e86518b` 回滚资产并附防回滚放开守卫，仅重启 Python 研究服务，`sigforge-observation.service` PID `1753439` 零重启），实网验证 `propose`（`dry_run=True/False`）均直接返回 `409 WORKBENCH_BUDGET_FROZEN`、`effective_remaining_trials=0`、15 条历史实验 100% 可读。
- **P1（全宇宙 935/935 零错误与口径/代码复用治理）**：补齐全部 5 个非 ASCII 中文 Meme 合约（`0 / 24,050` 错，`pit_um_futures_2020_202611.db` `79.61 MB`, SHA256 `161d415d...`）；彻底对账 `764` vs `517` 差值（`515 COIN + 2 INDEX = 517`，余 `247` 为 2026 `TRADIFI_PERPETUAL`）；精确拆分 `676` 纯 `CRYPTO_PERPETUAL`、`248` TradFi、`6` 指数、`3` 稳定币、`2` 杠杆代币，并自动捕获 `ANTUSDT`/`MDTUSDT`/`NUUSDT` 三项加密→TradFi 代码复用时间切分点。
- **P2（纯 Crypto 多年期 PIT 不可变研究快照落盘，详见 [第三阶段总验收报告](research/2026-12-26-phase3-pit-snapshot-and-readiness-report.md)）**：在云端 `/data/sigforge/research/pit_um_crypto_snapshot/` 构建并锁定 `440 root:sf`（总计 `262.51 MB`，`< 2026-12-01` 严格隔离，0 错，零付费）：`pit_crypto_klines_1h.db`（`216.97 MB`, `3,014,130` 行, `267/267` 标的含 `43` 退市币，复用 `active_klines` `2,032` 币·月 + 下载 `2,160` 币·月）与 `pit_crypto_funding_mark.db`（`45.54 MB`, `500,848` 行, `266/267` 标的，三层标记价：`OBSERVED_SETTLEMENT_MARK 25,527` / `MARK_KLINE_1H_CAUSAL_PROXY 472,422` / `UNRESOLVED 2,899`）；零收益审计实证 `309` 周 `6,180/6,180 (100%)` 1h bar 与 14d 预热就绪、检出 `21` 个周内退市槽位并透明披露 `ICPUSDT` 等 `41` 个 `ARCHIVE_404` 币·月。
- **P3–P6（引擎适配、合成验证与全链路验收）**：`cs_mapt_cs_runner.py` 扩展 `v1.3_pit_ready` 独立分离成员资格与可交易资格、修复周内退市静默跳过漏洞（严格按末根闭合 bar 因果结算，退市惩罚显式标为候选压力假设）、支持恒定低杠杆（定位为待验证独立假设）与外生熊市缩减单因素对照；全套 `25 passed` 合成/隔离测试与 `sigforge.governance check` 零告警；SQLite 在线备份恢复演练与统一前向 PIT 幂等验证均 `PASS`，同步更新 `AGENTS.md` 第 9 节自主决策规则。

**自主研究第二阶段完成：冻结门禁代码加固、真实 Binance UM PIT 资产池建设、前向 PIT 积累与组合风险只读研究 · 2026-12-26（零新增试次，累计维持 15 / 30，剩余 15 次冻结）**

- **阶段 A（研究计划收口与安全门禁修复）**：三账核验云端 `audit.jsonl`（15 条 `RESERVE`）、`claims/`（15 文件）与 `exploration_ledger.jsonl`（15 行）100% 一致；发现原 `3e86518b` 缺少代码级 15 次冻结强拦截，已在本地 [cs_mapt_workbench_auth.py](../src/sigforge/application/cs_mapt_workbench_auth.py) 新增 `BUDGET_FROZEN.json` fail-closed 拦截（明确区分 `contract_status=ACTIVE` 与 `status=BUDGET_FROZEN` / `effective_remaining_trials=0`，`propose`/`dry_run`/`approve` 全部返回 `409 WORKBENCH_BUDGET_FROZEN`，隔离单测全通）并在云端落地只读 `BUDGET_FROZEN.json` 审计记录（零改动已签 `3e86518b` 代码束，云端代码是否部署待本人决策）；同步修正既有报告中事后边际 CI、历史样本独立性、15% 熔断证伪范围及 L3 完整条件表述。
- **阶段 B（真实 PIT 历史动态资产池重建，详见 [第二阶段实证报告](research/2026-12-26-phase2-pit-universe-and-portfolio-risk-audit.md)）**：新增 [pit_um_futures.py](../src/sigforge/layer0_universe/pit_um_futures.py) 与 [build_pit_um_futures_dataset.py](../scripts/research/build_pit_um_futures_dataset.py)，利用免费官方 Binance Data Vision S3 归档在云端构建并只读锁定 `/data/sigforge/research/pit_um_futures/pit_um_futures_2020_202611.db`（`79.45 MB`，SHA256 `4c5da844...`，`2020-01-01 → 2026-11-30` 严格 `< 2026-12-01` 隔离，含 `935` 个历史 USDT 永续 + `50` 个交割合约，恢复 `171` 个非在市/退市/迁移合约含 `LUNAUSDT`/`FTTUSDT`/`SRMUSDT`/`MATICUSDT`/`EOSUSDT`/`FTMUSDT`/`WAVESUSDT`）。实证 291 周 PIT Top-20 共纳入 `253` 个标的（含 **`43` 个退市/迁移币**），与 `fixed_20` 平均重合度仅 **`48.95%`**（2022 年低至 `42.5%`），暴露 2026 年 Binance TradFi 永续混入需分类过滤；全部 `253/253` 币在免费官方归档均有资金费与标记价（预估 1h+Funding+Mark 底座仅 `~972 MB`），同时明确列出 2026-12 前规则变更/分档保证金等 L3 商业缺口。
- **阶段 C（前向全市场 PIT 积累生效）**：加固 `scripts/research/sync_forward_aux.py` 并部署至独立 `/opt/sigforge-tools/sync_forward_aux.py`（更新 `sigforge-forward-aux-sync.service`，零改动 `/opt/sigforge`），每日冻结全市场 `983` 合约（`517` 在市 USDT 永续）+ 24h 流动性为不可变压缩快照 `pit_roster/roster-YYYY-MM-DD.json.gz`（`41 KB`）及 `universe_events.ndjson` 变更账本，实网首次捕获 + 二次幂等重跑验证通过（`immutable_reused=true`，SHA256 零漂移）。
- **阶段 D–F（只读组合风险分析与下一代研究协议，详见 [下一代风控与 PIT 协议](research/2026-12-26-nextgen-risk-model-and-pit-research-protocol.md)）**：只读对齐 `MC-11/12` 与 `S1`/`S2`/`S3`/`S4`/`LOWVOL`（`n=186–291w`）实证 `F3` 与 `S1` 月度相关 `-0.091` 且熊市强互补、`S4` 尾部近零共现（缺熊市事件），但与 `S2-TSMOM-VT` 存在显著周度正相关（`+0.214`，26w 滚动 `95.5%>0`）与 **2 倍最差 10% 尾部亏损共现**（同属动量反转风险簇）；揭示 `MC-11` 半仓 `SOFT_DERISK`（`12.9%` 年化波动，`SR 1.89`）vs 满仓（`30.5%` 波动，`SR 0.73`）的路径依赖机理，提出面向未来（严格待批、不解冻）的 PIT 253 币恒定低杠杆研究协议（永久继承 15 次选择记忆）。

**CS-MAPT 多年期跨市场体制实证验证完成并触发 15 次冻结门禁 · 2026-12-26（累计 15 / 30 试次，剩余 15 次正式冻结）**

- **数据与运行基线**：构建并只读锁定云端不可变多年期快照 `/data/sigforge/research/cs_mapt_multiyear/`（`122 MB`，`< 2026-12-01` Holdout 严格隔离：`klines_1h_fixed20_2020_202611.db` 0 缺口 + `funding_mark_fixed20_2021_202611.db` 20/20 币 `0` 个 `>16h` 缺口，三层标记价溯源明确区分 `OBSERVED_SETTLEMENT_MARK` 与因果 `MARK_KLINE_1H_CAUSAL_PROXY` 实证中位误差 `0.071 bps`）。云端研究服务升级至 `3e86518b`（`cs_mapt_cs_runner/v1.2_multiyear`、`cs_mapt_metrics/2` 修复重复锚点并补齐 AR(1)/NW HAC $T_{\text{eff}}$，Node 观察服务 PID `1753439` 零重启），所有者实签非重置变更合同 `CS-MAPT-WB-L2-20261225-CLOUD-01-AMEND-02`（保留 `12/30` 历史账本与 `2027-01-24` 原到期日）。
- **预注册条件决策树三项真实 L2 实测结果（`[2021-01-04, 2026-09-26)` UTC，周五零相位对齐 `291` 周，详见 [多年期实证报告](research/2026-12-26-multiyear-f3-cross-regime-results.md)）**：
  1. `MC-20261225-10`（`#13 M1-F3-5Y-FROZEN-DD15`，`b03952cb...`）：建仓仅 **28 天（活跃率 `1.38%`）** 即触发 15% 永久 `HARD_STOP`（终值 `$84,792.53`、`-15.21%`），实证证伪 15% 永久熔断下的长期生存能力，按预注册协议进入 Branch B。
  2. `MC-20261225-11`（`#14 M2b-F3-5Y-DD35-BASE`，`c68e9efc...`）：全 291 周 100% 活跃（`MaxDD 17.51%`，最长水下 `102` 周，`139/291` 周处于 8% `SOFT_DERISK` 半仓），净收益 **`+214.58%`**（CAGR `+22.87%`、`Sharpe 0.981`、`Sortino 1.827`、`95% HAC CI [+0.172, +1.784]`）；**未接触 242 周 `[2021-03-05, 2025-10-24]` 净收益 `+169.00%`（`Sharpe 0.977`）**；6 年中 5 年正收益、仅 2023 年负（`-8.07%`）；外生 BTC `TREND_BULL` (`SR +1.83`) 与 `RANGE_CHOP` (`SR +0.78`) 稳健，但 `TREND_BEAR` (`-11.47%`, `SR -0.61`) 承压；`15/20` 币盈利，2021 前 14 个老币贡献 `72.3%` 毛价损益、6 个事后新币贡献 `27.7%`。
  3. `MC-20261225-12`（`#15 M3b-F3-5Y-DD35-HIGH-10-7`，`bdbd89dd...`）：双倍费滑 `10+7 bps` 下全 291 周净收益 **`+200.72%`**（`Sharpe 0.966`、`MaxDD 18.33%`，未接触 242 周 `+151.60%` / `SR 0.937`，保守静态双倍费滑亦保留 `+183.13%`），证明周度换手对执行成本具备韧性。
- **治理裁定与冻结**：尽管单检验 95% HAC CI 下界首次跨过 0，但经 `N_cum = 15` 多重检验与厚尾（超额峰度 `6.87`）校正后，**全部口径 DSR（严格经验方差 `0.045`、零假设方差 `0.712`、宽松 `N_eff=6` `0.851`）均未达 `0.95` 硬门禁**；且 `fixed_20` 存在双向幸存者偏差。严格按既有停止规则**冻结剩余 15 次 L2 研究额度**，将 `F3 (DD35)` 保留为探索性正向信号储备（无 L3/实盘资格），继续暂停 INTRA/EVT/Kelly/BOCPD；后续优先零试次推进真实 PIT 历史资产池数据与 `S1`/`S2`/`S4` 组合分散度分析。

**CS-MAPT 多年期历史研究可行性、统计功效与跨体制验证协议评估完成 · 2026-12-26（零新增试次，累计维持 12 / 30，剩余 18）**

- **战略暂停与基线冻结**：按所有者路径 2 决策，暂停 40 周样本上的一切新增真实回测，冻结 `MC-20261225-09 (F3)` 为首要探索候选、`MC-05 (F6)`/`MC-03 (H2)` 为对照（累计试次严格保持 `12 / 30`，距 15 次无合格候选冻结门禁余 3 次）。
- **只读数据盘点与统计功效裁定（详见 [多年期评估与跨体制协议](research/2026-12-26-multiyear-feasibility-power-and-cross-regime-protocol.md)）**：
  - 云端 `klines_1h.db`（`212 MB`）已完整覆盖 `2020-01-01 → 2026-11-30`（`0` 缺口），`fixed_20` 自 `2021-01-01` 起即具备 `14 → 20` 币（满足 `min_symbols=10`）；本地 `universe100/derivatives.db`（`61.8 MB`）已含 `2020-08 → 2026-11` 全部 `20/20` 资金费率（仅需补 `ZECUSDT` 22 个月缺口 + 20 币 1h 标记价，增量 `< 30 MB`）。`binance_index20_v1.json` 确认不含退市永续（属半 PIT），真正无偏 PIT 仍仅能靠前向积累或付费源。
  - 独立核验 `MC-09 (F3)` 存在轻微正自相关（$\hat{\rho}_1 = +0.152$，AR(1) $T_{\text{eff}} = 29.4$、NW $T_{\text{eff}} = 38.1$、`SE_HAC = 1.168`）；即使按跨试次诊断 $N_{\text{eff}} \approx 5$ 其 DSR 仍仅 `0.597`（权威 `N=12` 为 `0.411`）。2 年/3 年样本在 `N=15` 下功效仅 `4.2% / 8.9%`（真实 SR=1.2），推荐采用 **5.7 年（`2021-01 → 2026-09`，拆出未接触 `2021-03 → 2025-10` 242 周覆盖 5 大牛熊体制）**，并提前提请所有者裁定 5 年期 `risk.drawdown_hard_pct`（`0.35` vs `0.15`）及后续 `AMEND-02`（不重置试次、不延期）与最多 3 次条件串行实验计划。

**CS-MAPT 第三批真实 L2 成本压力测试与 F3/F6 机制消融完成 · 2026-12-26（累计 12 / 30 试次，剩余 18）**

- **云端基线与零试次核验**：复用云端 `110b6a08` 与已生效变更合同（零代码改动、零重启、零重签）；确认 `F3` 源码严格等于 `F6` 去掉 RVOL 乘数后的纯 14d 对数收益（满足主实验 `H5a` 条件门槛，未跑备选）；发现内置 `cost.scenario="HIGH"` 实为 `8+7 bps`，故通过原生 `CUSTOM` 显式绑定生效 **`10.0 + 7.0 bps`**（精确 2× BASE）；归档 `H3a` 预热/相位路径依赖限制，不认定其单独证伪 20d 动量。
- **Batch 3 三项真实 L2 实测结果（统一 40 周 `[2025-12-26, 2026-09-26)` UTC、`cs_mapt_metrics/2`，详见 [batch3 报告](research/2026-12-26-batch3-cost-stress-and-f3-f6-ablation.md)）**：
  1. `MC-20261225-07`（`H4a-F6-HIGH-COST`，`10+7 bps`，`c0566bc3...`）：净收益 `+19.81%`（`+19,805 USD`，`Sharpe +1.219`、`Sortino +2.018`、`MaxDD 10.64%`、0 硬熔断、`DSR(N=12)=0.267`）；因 W17 提前触发 `SOFT_DERISK` 产生 `+1,067 USD` 偶然路径反馈差值（`Q1` 实际更深 `-10.00%`）。
  2. `MC-20261225-08`（`H4b-H2-HIGH-COST`，`10+7 bps`，`dcabf946...`）：净收益 `+7.08%`（`+7,079 USD`，`Sharpe +0.604`、`Sortino +0.839`、`MaxDD 8.62%`、0 硬熔断、`DSR(N=12)=0.123`），与静态 2× 成本预测（`+7,047 USD`）高度一致。
  3. `MC-20261225-09`（`H5a-F3-ONLY-BAND`，纯 14d 动量无 RVOL，BASE，`f75bfc93...`）：净收益 **`+30.39%`**（`+30,395 USD`，`Sharpe +1.658`、`Sortino +3.009`、`MaxDD 9.39%`、`Calmar +4.518`、仅 3 周软降仓，静态剔除 Top-1 `NEAR` 仍净赚 `+15,223 USD`），全面超越 `F6`（`+21.67%`、`Sharpe +1.304`），证明本样本内 24h RVOL 乘数实为净拖累；但 40 周样本下 **95% CI `[-0.59, +3.87]`、`DSR(N=12)=0.411 < 0.95` 不显著**，且距 15 次无合格候选冻结门禁仅余 3 次，停靠待所有者决定后续方向。

**CS-MAPT 第二批真实 L2 因子与选币机制消融完成 · 2026-12-26（累计 9 / 30 试次，剩余 21）**

- **云端基线与零试次核验**：复用云端 `110b6a08` 与已生效 `CS-MAPT-WB-L2-20261225-CLOUD-01-AMEND-01`（零代码变动、零重启、零重签）；确认 `metrics_v2.full_window` 多前置 1 个零收益锚点系只读投影伪影且零经济影响、确认 `F6` 源码精确定义为 `14d` 对数收益 × $\ln(1 + \text{24h/20d RVOL})$、确认全部 6 组 CS 现金守恒误差 `0.00 USD`。
- **Batch 2 三项真实 L2 实测结果（`cs_mapt_metrics/2` 真实锚定口径，详见 [batch2 消融报告](research/2026-12-26-batch2-cs-ablation-and-2x2-analysis.md)）**：
  1. `MC-20261225-04`（`H3c-CS-F1-ONLY-BAND`，`F1 100% 60d · 0.20/0.35`，`86029c32...`）：净收益 `+2.70%`（`+2,697 USD`，40 周 `Sharpe +0.292`、`Sortino +0.368`、`MaxDD 9.52%`、`DSR(N=9)=0.101`）；与 `MC-01/02/03` 组成 2×2 对照显示本样本内选币收窄主效应 `+7.62%`（`+0.596` Sharpe）、加入 F6 主效应 `+3.96%`（`+0.304` Sharpe）、正向交互效应 `+4.67%`（`+0.286` Sharpe）。
  2. `MC-20261225-05`（`H3b-CS-F6-ONLY-BAND`，`F6 100% · 0.20/0.35`，`c1cf19bc...`）：净收益 **`+21.67%`**（`+21,673 USD`，40 周 `Sharpe +1.304`、`Sortino +2.184`、`MaxDD 10.78%`、`Calmar +2.770`、换手 `34.84x`），盈利扩散度最高（12/20 盈利、正 HHI `0.113`、静态剔除 `ZECUSDT` 后仍净赚 `+13,463 USD`），但 **95% CI `[-0.98, +3.56]`、`DSR(N=9)=0.343 < 0.95` 不显著**且收益高度集中于 5–9 月（上半年 `-9.87%`），仅列为探索性正向候选。
  3. `MC-20261225-06`（`H3a-CS-F1-20D-BAND`，`F1 20d 65%/F6 35% · 0.20/0.35`，`a367c255...`）：因预热期缩至 30d 而提前于 `2025-11-26` 起跑，遭遇年末截面反转（`Pre-Dec26 -10.76%`）并在 `2026-01-07` 触及 `15% HARD_STOP` 永久停仓 38 周（全窗 `-15.68%`、`Sharpe -1.869`），暴露起始日与 Q1 反转崩溃风险。

**CS-MAPT 首批真实 L2 消融与 INTRA `v2_mtm_gap_fix` 复验完成 · 2026-12-26（累计 6 / 30 试次，剩余 24）**

- **云端版本与非重置授权**：云端运行版本升级至 `110b6a08`（12 模块 `code_bundle_sha256 = 13974ad6c0f9...`，`sigforge-observation.service` PID `1753439` 全程未重启，无内嵌密钥前端包 `live_key_hits=0`）；所有者实签变更合同 `CS-MAPT-WB-L2-20261225-CLOUD-01-AMEND-01`（`ACTIVE`，保留 `3` 次历史已耗、`27` 次剩余与原到期日 `2027-01-24T16:03:10.736291+00:00`，跨合同全账本上限锁定 `30` 且以 `code_bundle_sha256` 隔离抗重放）。
- **Batch 1 三项真实 L2 回测实测结果（`[2025-10-27, 2026-09-26)` 载入、固定 20 币、BASE 成本、`cs_mapt_metrics/2` 统一口径，详见 [batch1 归因报告](research/2026-12-26-batch1-real-l2-results-and-attribution.md)）**：
  1. `MI-20261225-02`（`INTRA_V2_BASELINE_REVERIFY`，`v2_mtm_gap_fix`，`ed1cf7eb...`）：修复 MTM 峰值、熔断锁定与 8 次跳空止损后，**5.47 天**触发 6% 永久熔断（停仓 327.27 天），80 笔成交费推换手 `45.64x`，**价格毛损益 `-50.80 USD`**、净损益 `-3,965.30 USD (-3.97%)`、全窗 Sharpe `-0.810`（活跃期 `-6.309`），**触发 `STRUCTURE` 分支软停止**，暂不开发 `intra_risk_fsm/v2`。
  2. `MC-20261225-02`（`H1-CS-F1-ONLY`，`v1.1_metrics2`，`6b87154f...`）：剔除 `F6` 换手降至 `16.97x` 但价格毛损益跌至 `-1,546.83 USD`，净收益 `-2.58%`、40 周 Sharpe `-0.161`、`DSR(N=6)=0.075`，证伪「`F6` 为纯拖累」假设。
  3. `MC-20261225-03`（`H2-CS-BAND`，`0.20/0.35`，`v1.1_metrics2`，`5876e696...`）：净收益升至 **`+9.00%`**（`+8,995.58 USD`，40 周 `Sharpe +0.739`、`Sortino +1.038`、`MaxDD 8.16%`、`Calmar +1.491`，`0` 代理资金费），但 40 周样本不确定性大（`95% CI [-1.61, +3.07]`、`DSR(N=6)=0.245` 不显著）且单币集中度高（`ZECUSDT +10,993 USD`），不宣称显著 Alpha；下一批优先围绕 `H2` 做 `F1 20d`、`F6-only` 及 `HIGH` 成本压力消融（停靠待所有者审批）。

**跨 Agent 接续工程收敛交接 · 2026-12-21（承接 `e582b634`）**

| 工作线 | 当前状态 | 说明与恢复条件 |
|---|---|---|
| L1 真实因子统计闭环 | `EXECUTED_NO_BY_FDR_SUPPORT`（`L1-20261221-01` `DONE`，试次 `8`） | 经所有者签署 [cs_mapt_l1_owner.json](governance/cs_mapt_l1_owner.json) 授权，于隔离工作区 `D:\SigForge-cs-mapt-l1-20261221\data` 严格单次执行 [CS-MAPT-L1-20261221-01](../config/research/cs_mapt_l1_first_batch.json)（规范 SHA256 `54870dde9ce444934ab926f25c0a87addc274e86b0f3ad54293c90546ef487cd`，绑定记录 SHA256 `c3d65d412e06fdb366776e7def878cec06f11914f2c929db0f2471ce8815f903`）。全样本 328 决策日 168h 主期限下 **8 因子无一通过 BY-FDR ≤ 0.10**（`F1`、`F7` 调整后 `p=0.5270`，其余 `1.0`）；`F1` 呈现最强名义单调性（Q1–Q4 单调性 `+1.000`，168h `IC=+0.0650`、`RankIC=+0.0453`）但 OOS 折间不稳（`val_f1`/`eval_f2`/`eval_f3` 为负）；`F1`/`F7` 高度共线（`Spearman=+0.869`，`VIF=11.38/13.14`）；`csmom_5d`、`F2`、`F3`、`F5`、`F6`、`F8` 缺统计支持，`F4` 保持 `MISSING_PIT_CLASSIFICATION`。不授权 L2/L3 收益运行或晋级。 |
| 正式配对链与 L2/L3 适配 | `ENGINEERING_READY / DATA_AUTH_BLOCKED` | 新增 `layer7_evolution/research/paired_execution_adapter.py` 并在 `paired_replay.py`、`cs_mapt_pair_job.py` 接通时变交易规则、逐币时变手续费、分档保证金与清算费、Train/Val/Eval 三段账本、`theta1`/`theta2`/`theta3` 移动区块自助法与 BY-FDR 主统计及 G3/G4/压力核查；同时补齐 L2 假设成本探索候选模式（需独立签署 `docs/governance/cs_mapt_l2_owner.json`，禁止晋级 L3）。原 17 项绑定正式签字仍为 `0/17`（5 项工程就绪，11 项受外部公开历史证据缺口阻塞，1 项待所有者签字），原提案 23 份 SHA 锁定文件 100% 保持 `MATCH`。 |
| 历史证据补证与分钟 CVD | `PARTIAL_VERIFIED / PUBLIC_API_EXHAUSTED` | 外部证据目录 `D:\SigForge-cs-mapt-evidence-20261221`：① 官方校验 `FETUSDT-trades-2023-01-17.zip` 确认 FET 首笔成交为 `trade_id=1`，`2023-01-17T02:30:14.970Z`（价格 `0.2255`，量 `44.0`），2023-01-15/16 确认 404，2024-06-28..07-08 永续连续交易；② 穷举核验 `data.binance.vision` S3 前缀与 FAPI 接口，确认 2025-10-27 至 2026-09-26 历史名册、历史交易规则、费率档、保证金档位、独立结算日历与接收时钟无免费公开官方存档，停止重复搜索；③ 基于已恢复 22 币真实 1m 数据构建 11,314,080 行分钟级 CVD（清单 SHA256 `2717884473842e2642bfefaf6bfbf5fb0faa9501b02174df03078cb9b9efa502`，明确仅分钟聚合、无分钟内成交顺序）。 |
| P1 策略、风控与前后端闭环 | `IMPLEMENTED_DEFAULTS_OFF` | 新增 `layer7_evolution/research/cs_mapt_suite.py` 统一接线 CS-MAPT-CS、CS-MAPT-INTRA、因果 NIG-BOCPD、概率净期望、EWMA-EVT-GPD 及 `DualAlphaCoordinator`（共同风险预算、内部过账、部分成交分摊、双账本资金费与整账对账），缺实证高级模型全部默认禁用；后端新增 `/api/research/cs-mapt/readiness`、`/api/research/cs-mapt/l1*` 并加固 SSE 流中断处理；前端 `ResearchScopeWorkbench` 接入真实就绪度与 L1 列表。 |

恢复入口：已整合至正式工作树 `D:\SigForge`（分支 `integrated`，提交 `61690f8c`，原隔离工作树 `D:\SigForge-cs-mapt-evt` 与分支 `codex/cs-mapt-evt-research` 已归档移除；归档索引见 `D:\SigForge-archive\cs-mapt-evt-20261222\archive-index.json`）。外部证据 `D:\SigForge-cs-mapt-evidence-20261221`、首轮 L1 隔离结果 `D:\SigForge-cs-mapt-l1-20261221\data` 保留原路径，保持 `P5_FAIL_CLOSED` 与 L2/L3 真实试次 `0`。

**CS-MAPT-EVT 专项最终关闭与 `integrated` 整合交付 · 2026-12-22（路径 A）**

- **三大策略研究工作台产品化交付（2026-12-22，Phase B `IMPLEMENTED` + 最终验收收口）**：在 `main` 上完成 `CS-MAPT-CS`、`CS-MAPT-INTRA`、`CS-MAPT-EVT` 全量 109 参数（101 可编辑 100% 后端真实消费）工作台后端、13 条 REST 路由、前端四策略总台及六区工作台（完整保留大背离与经典工具箱）；修复 `cs_mapt_suite.py` `GAP-01`–`GAP-06`；统一 L2 授权升级为带外密钥 `HMAC_SHA256_OWNER_KEY_V1` 密码学背书且严格限定 `L2`（独立 L1/EVT 须另签专用清单，签署工具 `scripts/governance/sign_cs_mapt_workbench_grant.py`）；生成三套真实历史零收益预检配置 `config/research/cs_mapt_workbench_acceptance_specs.json`（真实试次 0）；23 份配对锁文件与 3 份 EVT 锁文件 100% `MATCH`；登记 `M4-R 6` 历史基线 `data_runs/research_factors/pre_m4r_baseline/*` 离线归档缺失（不伪造不放宽断言）；`:8000` `SigForgeService` 维持原态待所有者提权重启加载新版。
- **策略研究终端 UI/UX 与交互架构专项重构（2026-12-23，Phase U3 `IMPLEMENTED`）**：完成 `#/models/backtests` 专属宽屏轨道（`.sf-backtests-track`）、紧凑四策略资产矩阵与融合关系图、三栏 Sticky 终端壳层（4 主视图 + 3 抽屉，100% 保留 109 参数与原六区能力）、CS 因子实验室严格版本隔离与服务端硬校验（`CS_R01_HYSTERESIS_OVERLAP`/`EMPTY_USABLE_FACTORS`/`INVALID_FACTOR_WEIGHT`）、INTRA 多周期信号链与诚实协议披露、EVT 五类风控口径隔离与四态模块矩阵、三态专属结果页、≤9 点热力图与跨口径对比守卫；在隔离临时环境完成 `1366×768` / `1440×900` / `1920×1080` / `2560×1440` 四分辨率真实浏览器验收（0 JS 异常、0 真实试次、0 锁定文件改动），详见 [cs-mapt-research-terminal-ux.md](design/cs-mapt-research-terminal-ux.md)。
- **独立研究技术债务登记 · `TD-CS-FACTOR-DRIFT-01..06`（待后续立项处置，当前版本已严格隔离）**：`cs_mapt_cs_runner/v1` 与归档 `L1-20261221-01` (`multiscale_hourly/4`) 存在 6 项因子定义/窗口/编号语义漂移（`F1` 60d 单窗 vs 24/72/120h 多尺度；`F2` 跳期动量 vs 24h 加速度；`F3` 短期涨幅 vs 60d 滞后 OLS 残差；`F5` 小时 BTC 残差 vs 30/90d 慢速背景；`F6` 价格×RVOL vs Taker 失衡×RVOL；`F7` 分钟 CVD 代理 vs 有符号路径效率比；`F8` 负波动比+资金费 vs 无符号波动漂移）。前端现已强制版本隔离并显示「未验证」，严禁混用旧版 L1 IC/RankIC/VIF/共线性结论；未获新研究审批前不修改既有算法及历史证据。剩余运行阻塞仍为所有者提权重启 `:8000` `SigForgeService` 及带外密钥签发 `docs/governance/cs_mapt_workbench_l2_owner.json`。

- **专项关闭裁定**：按独立只读审计报告与所有者路径 A 批准，将 CS-MAPT-EVT 作为**默认关闭的研究基础设施**与主工作树 78 项 M4R 多因子研究工作台/Node API 合法改动整合至 `integrated` 并正式关闭 CS-MAPT-EVT 主动研发线。全部未经证实的高级模型（`enable_eight_factors`/`enable_regime_switch`/`enable_probability_gate`/`enable_evt_sizing`/`enable_kelly`/`enable_serial_loss_filter`/`enable_dual_alpha_fusion`）默认 `False`；`≥24h` 递归 FHS 保持禁用；`P5_FAIL_CLOSED`、Frozen Zone、`FREEZE-2026-11-05`、`S1`/`S2`/`S4`、大背离策略及 23 份历史配对锁文件零改动。
- **审计缺陷收敛（D-01–D-05）**：
  - `D-01`：`registry.py::register_market_data_sources` 透传 `data_dir`、`factory.py` 三处调用补传 `data_dir`、修复 `test_data_market_mode.py`/`test_memory_chroma.py`/`test_research_engine.py` 并在 `tests/conftest.py` 增加 session 级 CWD `data/` 隔离守卫，消除测试期 `data/sigforge.db`/`orderbook_timeseries.db`/`trades_timeseries.db`/`sigforge_chroma` 污染；
  - `D-02`：完整备份主树 78 项 WIP（SHA256 清单归档于 `D:\SigForge-archive\cs-mapt-evt-20261222\main-wip-backup-20261222\`），逐项语义合并 14 个重叠文件（保留 `MarketObserver` `ClosedDistribution`、`ADR-0519` 路由边界与双方文档）；
  - `D-03`：`package.json` `test:api` 扩展为执行 `server/observationRoutes.test.ts` 与 `server/__tests__/*.test.ts` 全套 Node API 测试；
  - `D-04`：保留历史 `scripts/research/run_cs_mapt_evt_risk.py` 与 `docs/governance/cs_mapt_evt_risk_owner.json` 不变，新增 `scripts/research/run_cs_mapt_evt_risk_v2.py` 统一正式 `risk_fingerprint` 字节指纹语义并默认关闭 `≥24h` 递归 FHS；
  - `D-05`：完整保留空头 1h 超限聚集与 `≥24h` FHS 退化等真实研究限制，不继续研发新算法。

**最终核心独立实证研究收口 · 2026-12-22（等待最终独立只读审计）**

- **`CS-MAPT-NEXT-EVT-RISK-01`（`EV-20261221-01` `DONE`，试次 `3`，探索性风险校准）**：经所有者签署 [cs_mapt_evt_risk_owner.json](governance/cs_mapt_evt_risk_owner.json) 授权，于隔离工作区 `D:\SigForge-cs-mapt-evt-risk-20261222\data` 严格单次执行（脚本 `scripts/research/run_cs_mapt_evt_risk.py`，规范 SHA256 `39512f1dda4c8e4f68c73f895cbf7cf7e1d61fa7059ce163acbe6df013e62d72`，结果 SHA256 `e4586985023268da501d422bda91aa68a81e5eebb5b20202b77a5bd9e1f3b072`，4,995 小时样本外）。
  - **1h 方向性尾部校准**：`R03`（EWMA-EVT-GPD）在全部 4 组 `(alpha∈{0.975,0.99} × side∈{+1,-1})` 的 `FZ0` 适当评分上 **20/20 标的全面优于 `R02` 滚动历史 ES 与 `R00` 固定 10% 压力预算**（`Δ(R03-R02) = -0.1306 ~ -0.1673`，配对 `t = -7.16 ~ -10.49`，`p ≤ 8.31e-7`，Wilcoxon `p = 1.91e-6`）；Kupiec 覆盖通过 `17~20/20`（`R02` 为 `12~16/20`，`R00` 为 `0/20`）；多头 Christoffersen 独立性由 `R02` 的 `9~10/20` 显著改善至 `18~20/20`，但**空头侧仍存在超限聚集（`7~9/20` 通过）**；GPD 拟合成功率 `100.0%`，`OK` 率 `99.98%`（仅 21 币·小时因 `|z|≥12` 触发 `HIGH_RISK_REJECT:VOLATILITY_SHOCK`）。
  - **多期限联合场景（`4h/12h/24h/72h/168h` 非重叠窗口）**：`4h`（`n=1,248`）与 `12h`（`n=416`）`R03_FHS_JOINT` 在多数格优于 `R02_JOINT`；但 `24h`（`n=208`）及 `168h`（`n=29`，极稀疏）空头侧递归 EWMA 放大尾部方差导致 `FZ0` 明显劣于 `R02_JOINT`（`+0.253` / `+1.728`）；`72h/168h` 因样本稀疏判 `INCONCLUSIVE`，500 日线 EVT 维持 `BLOCKED_INSUFFICIENT_TAIL_SAMPLES`。
  - **判定**：`EWMA-EVT-GPD`（1h 方向性风险模块）**保留为研究候选**（非确认性、非 G6 认证、非实盘授权）；长周期（`≥24h`）空头递归 FHS 暂不采用，保留 `R02_JOINT` 历史场景作保守基线。
- **`CS-MAPT-NEXT-INTRA-01`（`NOT_EXECUTED / BLOCKED`，试次 `0`）**：严格按所有者 Fail-Closed 条件未执行且未消耗试次。原因：原提案（`15949188...`）仍缺固定的 L2 假设成本表与敏感性网格、完整绑定输入清单（15m/1m mark 缺失、无真实逐笔成交仅可作 `APPROX_VP`）、固定策略参数与精确折边界、以及所有者签字的 L2 不可晋级合同。
- **研究停止线与五套原始模型结论**：`CS-MAPT-NEXT-PROB-REGIME-01` 维持 `BLOCKED`（无通过 G3/G4 基础 Alpha 且无未污染样本）；完整 `CS-MAPT-EVT` 双策略融合**不具备继续研究或激活条件**（暂停/搁置）。已停止扩展功能开发，等待独立只读审计（参见 `05_MASTER_INSTRUCTION.md` 附录 C）。

**集中工程验收与研究状态收敛 · 2026-12-22**

- **研究状态收敛**：暂停完整截面多因子 L2 回测及 `CS-MAPT-EVT` 融合激活；完整保留 `CS-MAPT-L1-20261221-01` 原始证据（0/8 BY-FDR）；仅保留 `F1` 为优先研究候选、`F7` 为冗余对照、`F6` 为辅助特征候选、`F8` 为风险状态候选（均未激活为正式策略）。
- **下一轮最小独立研究规格（仅草案，未执行）**：见 [cs_mapt_next_round_specs.json](../config/research/cs_mapt_next_round_specs.json)，包含 `CS-MAPT-NEXT-INTRA-01`（日内动量及修正 Gianluca 对照）、`CS-MAPT-NEXT-PROB-REGIME-01`（概率与因果状态增量，当前因缺通过 G3/G4 基础 Alpha 及未污染样本标记 `BLOCKED`）、`CS-MAPT-NEXT-EVT-RISK-01`（1h EWMA-EVT-GPD 与经验历史 ES 探索性风险校准对照，日线 EVT 样本不足保持 `BLOCKED`）。明确禁止将已观察 L1 样本 `[2025-10-27, 2026-09-26)` 充当新假设的独立确认性证据。
- **L1 统计独立复核**：基于原始落盘 `factor_stats.json` 独立复算 Bartlett `n_eff`、`b=8` 移动区块 CI95、双侧 p 值与 BY-FDR `q` 值，最大绝对误差均为 `0.00e+00`；`F3`/`F5` 去预热尾部独立自举区间结论一致；168h 跨界 purging 与 `F1`/`F7` 共线性（`Spearman=+0.869`, `VIF=11.38/13.14`）核验一致。
- **缺陷修复**：修复 `cs_mapt_l1_job.py` 缺失 `collections.abc.Sequence` 导入（Ruff `F821`）；修复 `test_cs_mapt_l1_and_suite.py` 在仓库已存在历史所有者授权清单时的隔离态断言并补充未绑定工作区拒绝断言。

**最小研究链交接 · 基线 `751249a2`**

| 项目 | 状态与恢复条件 |
|---|---|
| 可复用行情 | AVAXUSDT [2025-10-27, 2026-09-26)、FETUSDT [2026-05-26, 2026-09-26) UTC。成交和标记行情分别各 658,080 行。六月月档缺 6 月 29 日，用同合约同日官方日档补齐。两币有 1,371 个费率与同期标记观测。FET 2026-08-14 05:18 UTC 零成交，若该币为父池成分，则 08-15 的完整截面受阻，入选回看另受影响。分钟 CVD 可由两倍主动买量减总量计算，无法还原逐笔顺序。 |
| 无资格数据 | FET 公告计划时间 2023-01-17 02:30 UTC，后存 onboard 字段 01-15 07:00 UTC。本地首根归档日柱为 01-17，官方分钟日档元数据 15 日及 16 日缺文件，17 日有文件。尚无首笔成交或元数据变更时点证据。两币行情暂存未提升为时点名单，已观测结算亦未提升为独立日历。 |
| 执行及结果 | PARTIAL。既有 Python 研究入口加入 `cs_mapt_pair` 类型。需授权文件、精确规格和用户确认三者一致。先持久化整组 4 Alpha + 1 风险试次，再排队。进程启动次数限定一次。四账户共享封闭截面和 1 分钟事件内核，独立持仓、风险及延迟。结果保存委托、成交、资金费、日权益、逐币归因与差值。只支持评价期账本和经证据证明的稳定同口径费用档。时变规则、逐档保证金、训练及验证段账本、三项主统计和压力签核待补。 |
| 接口和模型 | 工作台读取真实记录与保存结果。旧 Node 回测/复现应保留治理迁移响应，旧列表只读兼容。新增的双策略资金费和共同风险检查为候选组件。日内策略正式登记、双账本接线、市场状态、概率、EVT 启用须继续过数据和研究门禁。 |
| 17 项绑定 | 原草案 0/17，保持原件。内部已实现模型、评价窗执行器和一次性收据候选，因未予绑定仍不计完成。行情来源指纹可复验，正式快照不存在。真实收益试次 0。 |

**可批准事项与影响**

| 决策 | 推荐范围与备选 |
|---|---|
| 历史身份与成分证据 | 审批只读证据包或采购范围为固定指数 [2025-10-27, 2026-09-26) UTC 的当时发布成分、生效时间、合约永久身份、状态；FET 只补 2023-01-15 至 01-18 UTC 的上市及首成交事件与 2024 合并前后映射。推荐先取得原始发布记录。只有事后重建时，不放行 L3。 |
| 其他训练/验证成员 | 在真实名册确认后，按 外部逐币清单 的入选历史日期最小取数。候选小时上下界均为 UTC 左闭右开。1000BONK 2025-10-27 23:00 至 11-30 00:00，ARB 2025-10-27 23:00 至 12-31 00:00，PENGU 2025-10-27 23:00 至 2026-03-31 00:00，BCH 2026-01-26 23:00 至 05-31 00:00。WIF 只核 [2025-10-27, 2025-11-01) 成分和价格预热。实质执行窗口须另按持仓退出凭据核定。此项独立于已有 AVAX/FET 暂存。 |
| 历史规则 | 推荐交易所原时点快照或带来源摘要的档案，覆盖上述成分及精确生效区间。必含 tick、数量步长、上下限、最小名义、成交费用、始维保证金档位和清算费，资金费另附独立历史计划、发生时刻、发布和账户顺序。可接受公开公告与可查存档拼接且完整覆盖的版本。无持续证据时只允许另立 L2 假设成本规格。 |
| 模式治理 | 推荐授权 L1 只在事实输入可证后登记一个固定规格。L2 另签并接受明确的成本代理和敏感性范围。两者均逐规格确认，属于独立探索证据，禁止晋级或替代 L3。草案见 [模式合同](../config/research/cs_mapt_modes_draft.json)，当前未生效。 |
| L3 进程授权 | 推荐补齐原合同后再签。若选择更小的评价期账本试验，必须签 `ASSESSMENT_LEDGER_ONLY` 独立范围，并承认训练、验证和统计推断不在该次结果范围。固定执行评价 [2026-06-28, 2026-09-26) UTC，09-18 00:01 UTC 后禁增仓。仅 A00-LO-D1、A02-LS-D1、A00-LO-D2、A02-LS-D2 与一项风险配置。授权档为 `docs/governance/cs_mapt_first_pair_owner.json`，绑定隔离工作区绝对路径、时间窗、责任人、原提案、所有证据及执行代码摘要。审批时复输记录号及完整规格 SHA256。未生成真实快照或最终执行规格 SHA256 前不能批准运行。 |

原草案规范 SHA256 `7b9e15f95e2d3f2e0aad2866c5738f64f32f07bd1fb97fbfd8e35ecf89c30f40`。外部证据根为 `D:\SigForge-cs-mapt-pair-20261221`。档案、六月补档、结算清单摘要依次为 `f2011c4e38ee1123f64910948d4aaa1971259483df54c1376d7d4eb08cbf0a1e`、`b309148b0160f5b2c78987fb585047d24f728f8e4a0ca21f8ef1ca5fa1a4e74f`、`4cddba9228f4cb6e765105f8b3ff7b7c824ef97084ca8aafdee8e56c39056dfb`。该根下 `quality.json`、`identity-funding-observations.json` 记录范围和定向核查。原逐币范围文件见 `D:\SigForge-cs-mapt-recovery-20261220\eligibility_windows.json`。

统一验收保留全量回归、真实证据逐项入档和跨版本对账、时变费用和阶梯、独立结算归属、双账本、概率/EVT 数值复算、HTTP/SSE 长稳与断线、一次性领取和重启验证、性能和独立审计。生产连续性保持 `P5_FAIL_CLOSED`。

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

- 2026-12-23 · **策略研究终端 UI/UX 专项重构与最终产品精修正式收口**（见 [cs-mapt-research-terminal-ux.md](design/cs-mapt-research-terminal-ux.md) §7–§8）：完成四策略资产矩阵与交互式关系图、三大 CS-MAPT 三栏 Sticky 研究终端、`cs_mapt_cs_runner/v1` vs `multiscale_hourly/4` 因子版本严格隔离、基于可信 `data_provenance` 元数据的权威 `data_origin` 合成隔离、零回撤/短窗口绩效 `N/A` 诚实边界及符号感知连续色阶敏感性热力图；不再新增前端改造阶段，正式进入系统实际使用。6 项因子定义语义漂移保持登记为独立研究技术债（`TD-CS-FACTOR-DRIFT-01..06`），不擅自修改算法或历史锁文件；真实 L2 研究运行仍待所有者带外签署 `docs/governance/cs_mapt_workbench_l2_owner.json`，现网 `:8000` 服务待所有者择机重启以加载最新前端构建包。
- 2026-12-25 · **腾讯云 Lighthouse 数据基础设施与首次真实 L2 回测验收（专项正式结项 · `IMPLEMENTED / VERIFIED`）**：云端已统一升级至 `9002c049`（零内嵌 API Key 前端生产包、`SIGFORGE_API_KEY` 轮换且 401/200 与零明文暴露验证通过、逐事件结算标记价资金费修复、INTRA 30h 预热对齐、EVT 24h 近似融合标注）；所有者已带外签署统一 L2 授权合同（`CS-MAPT-WB-L2-20261225-CLOUD-01`，`IneffableGS`，`ACTIVE`，30 试次 / 30 天 / 禁止晋级 L3 / 禁止下单）；并通过云端权威 Python 研究管道串行完成固定 20 币、334 天（`[2025-10-27, 2026-09-26)` UTC，严格 `< 2026-12-01` Holdout 隔离）三套基线首次真实 L2 回测（合计消耗 **3 / 30** 试次，峰值子进程 RSS `378–458 MB`，常驻服务 `NRestarts=0`，前端研究总台与结果页已实测渲染 0 JS 错误）：
  - `MC-20261225-01`（`CS-MAPT-CS` · `cs_f1_f6_l2_baseline` · `0f7751de`）：累计净收益 `-0.96%`（锚定 40 期年化 `-1.27%`，Sharpe `0.00` / 原始 39 期 `0.181`，最大回撤 `8.16%` / 原始 `6.38%`，成交 690 笔，换手 `20.85×`，费用/滑点 `-$1,722.77`，逐事件标记价资金费 `+$130.91`，观测 `14,981` + 代理 `3`）；
  - `MI-20261225-01`（`CS-MAPT-INTRA` · `intra_structure_2r` · `ed1cf7eb`）：累计净收益 `-2.39%`（年化 `-2.62%`，Sharpe `-0.293`，Sortino `-0.417`，最大回撤 `6.07%`，135 笔交易，胜率 `33.33%`，盈亏比 `0.92`，平均 R `-0.306`，费用/滑点 `-$6,150.60`，资金费 `+$52.67`，观测 `104` / 代理 `0`；于 `2025-11-07` 触发 6% `INTRADAY_DD_STOP` 永久熔断，公共窗口 `[2025-12-26, 2026-09-26)` 零交易零收益）；
  - `ME-20261225-01`（`CS-MAPT-EVT` · `evt_dual_alpha_reconciliation` · `9fe8bbac` · **24h 近似融合对账探索**）：累计净收益 `+0.02%`（年化 `+0.02%`，锚定 274 期 Sharpe `0.044` / 原始 273 期 `0.145`，Sortino `0.058`，最大回撤 `4.84%`，2,391 笔外部单，双账本 `20/20` 标的完全守恒，`reconciled=true`，资金费 `+$129.44`，观测 `6,813` / 代理 `0`；因 INTRA 袖套在 `2025-11-07` 已触发永久熔断，融合评价期内 INTRA 权重恒为空、内部对敲为 `0`，本结果仅证明共享账户守恒，不构成多时钟融合或 EVT 风险模型有效性证明）。
  - 以上结果均属 `L2_HYPOTHETICAL_COST_EXPLORATION`（固定 20 币含幸存者偏差，不构成 L3 认证或实盘资格）；72h+ 连续长稳与整机重启恢复仍按事实标注 `NOT_VERIFIED`。云端系统建设专项正式关闭，转入日常自主量化研究阶段。
- 2026-12-26 · **首次真实 L2 回测深度归因、`cs_mapt_metrics/2` + `cs_mapt_intra_runner/v2_mtm_gap_fix` 正确性收敛与首批 3 项实验准备（0 新增试次 · 详归档于 [归因与设计](research/2026-12-26-cs-mapt-first-l2-attribution-and-27-trial-design.md) 及 [Z-02 与首批规格](research/2026-12-26-z02-diagnosis-intra-v2-and-batch1-specs.md)）**：完成 Z-02 归档 L1 复核与零收益信号结构诊断（证实 `F1_orig` vs `F1_60d` 秩相关仅 `0.199`、`F6_orig` vs `F6_param` 仅 `0.175`；新增前向 IC 检验严守独立 L1 授权门禁）；完成 `cs_mapt_metrics/2` 绩效口径修复与 `cs_mapt_intra_runner/v2_mtm_gap_fix`（MTM 统一回撤/日亏、锁定 `dd_halted`、跳空保守止损与资金守恒，19/19 定向单测 + 治理检查通过）；新增保留 3/30 不可重置账本、剩余 27 次额度与原到期时间 `2027-01-24T16:03:10Z` 的变更合同模板 `cs_mapt_workbench_l2_grant_template_linux_amendment_01.json`。云端仍保持 `9002c049` 未切，停靠于部署、变更合同签署与首批 3 项实验（INTRA 修复复验、`H1-CS-F1-ONLY`、`H2-CS-BAND`）所有者确认门禁。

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

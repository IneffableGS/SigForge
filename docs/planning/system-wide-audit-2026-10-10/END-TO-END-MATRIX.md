# 全周期节点与闭环矩阵

> **DRAFT — NOT APPROVED。状态描述是审计基线，不是功能承诺。**

审计日期：2026-10-10；分支 `master`；HEAD `139eef6ea6acc46680540503c587b11ab99b99c9`。审计开始时工作区有 28 个 tracked modifications、231 个 untracked 项；dirty/untracked WIP 不归入 HEAD 能力。证据来源为当前代码/合同/测试、CodeGraph 的限定调用图、远程 CI 日志和本地工件；逐项标出代码/测试与运行证据。`FACT` 指直接来源证据，`INFERENCE` 指显式推断，`HUMAN-DECISION-REQUIRED` 指需人工批准。未运行本地测试、服务、采集、ResearchRun、交易/testnet；未做全仓 dead-code 或全系统安全审计。未决项包括 H03 来源/授权、H04 DRAFT、CI 混合失败、真实 fill-to-research runtime 与 UI canonical status query。状态只针对表内可见范围；工作区 WIP 单独标出。

校准注记：上行 231 是 2026-10-10 15:12 的历史快照；16:11:11 重新捕获为 28 tracked modified paths / 240 untracked file paths，HEAD 与 origin/master 未变化。本轮未重新审计全体节点的 runtime；最新证据等级、日期、issue 映射及 blocker crosswalk 见 [AUDIT-CALIBRATION.md](AUDIT-CALIBRATION.md)。该 crosswalk 是当前节点状态索引，不能将本表的旧快照误读成当前 workspace count。

枚举：`VERIFIED_WORKING`、`IMPLEMENTED_NOT_INTEGRATED`、`IMPLEMENTED_NOT_RUN`、`PARTIAL`、`BLOCKED`、`MISSING`、`INSUFFICIENT_EVIDENCE`、`NOT_APPLICABLE`。本轮没有任何端到端节点被评为 `VERIFIED_WORKING`。

## 节点明细

1. **N01 — ResearchIntent / Hypothesis / Research Unit**  
   职责：明确提出待检验问题并绑定研究单位。入口：`application/canonical_research_entry.py` 的 `ResearchIntent` / `_validate_intent`（当前文件 tracked dirty；WIP 改变单位绑定语义）。输入：hypothesis、market/symbol、timeframe、bars、run root、单位引用；输出：校验后的研究启动请求。依赖：登记的 hypothesis、获批来源、合法 requirement；单测 `test_slice_a_canonical_entry.py`、`test_h03v1_run_binding.py`。运行证据：无本次获批 fresh run；H03 一次性请求因 `research_inference_ref` 不合法被拒。状态：**BLOCKED（H03 请求）/ PARTIAL（一般能力）**。闭合：未证明。下一步/出口：由人类批准一份来源可追溯的研究问题；clean HEAD 上通过 admission 与 provenance 校验并留存确定性 manifest。

2. **N02 — Requirement / Admission / Lock / Replay Manifest**  
   职责：研究范围、资格与身份在运行前锁定。入口：`l1_research_requirement.py`、`research_unit_admission_contract`、`l1_replay_manifest.py`、canonical entry `build_entry_run`。输入：requirement、lock、ResearchUnit、ReplayManifest；输出：AdmissionVerdict 与绑定 ResearchRun。测试：`test_research_admission_contract.py`、`test_slice_b_admission.py`。WIP：requirement JSONL 与 canonical entry 有修改；WIP `build_entry_run(requirement_id=...)` 有 exact selector，但 `canonical_research_entry(...)` 的 public signature / call 未透传此参数，因此该 selector 目前不是 standard entry 的可用入口。运行：无当前 run。状态：**PARTIAL**。风险：HEAD 与工作区 requirement 版本不能混用。出口：固定输入能证明 exact requirement/lock/dataset/replay/run 引用相互一致，拒绝缺失、歧义或身份变更。

3. **N03 — 来源 / 采集 / Dataset / 字节身份与缺口**  
   职责：取得真实输入并保存序列、时间窗口和字节身份。入口：Layer 1 OHLCV source、dataset manifest/identity、`canonical_research_entry.fetch_bars/persist_dataset`。输入：公开行情源与明确市场配置；输出：规范 dataset 与完整性事实。测试：`test_h03v1_dataset.py`；`test_h03_dataset_reproducibility.py`、`test_h03_closed_candle_acquisition.py` 是工作区 WIP（均未运行）。运行：无本次采集。WIP `closed_candle_acquisition.py` 未跟踪；本地数据工件不能代表 HEAD。状态：**IMPLEMENTED_NOT_RUN**。出口：在授权非保护样本上核对符号、市场、bar 数、closed candle、缺口、文件 hash 与 manifest。

4. **N04 — Replay 与 Measurement**  
   职责：由同一数据身份重放并测量预注册问题。入口：ReplayManifest、`ResearchRunStore`、Layer 7 research evaluator / H03 measurement pipeline。输入：锁定 hypothesis、dataset、成本与切分；输出：ResearchRun、trade records 与统计结果。测试：`test_research_evaluator.py`、`test_slice_c_measurement_evidence.py` 等。当前 evaluator 与 H03 pipeline 有 WIP；没有本次运行。状态：**IMPLEMENTED_NOT_RUN**。出口：固定输入可重放、身份不变，结果含样本/成本/区间并能诚实给 `INSUFFICIENT`。

5. **N05 — Event / Regime / PIT / Closed Candle**  
   职责：保持事件时序、因果窗口和 bar 完结语义。入口：Layer 2 regime、research closed-candle policy/acquisition。输入：带 UTC 时间戳的 bars 与事件；输出：无未来数据的 regime/有效样本掩码。测试：`test_pit_momentum_regime.py`、closed-candle 测试（部分为 WIP）。状态：**PARTIAL**。风险：本地改动扩展 market/closed-candle 参数，但不属于 HEAD。出口：时间边界、重复/缺口 bar、未闭合 bar 与 DST/时区条件在锁定数据上可复现。

6. **N06 — Evidence / Evidence Identity**  
   职责：把 measurement 汇总成有身份和来源的 evidence，而非策略授权。入口：AlphaEvidence、DatasetIdentity、HypothesisIdentity、EvidencePackage producers。输入：有效 ResearchRun 与 measurement；输出：证据 envelope 与 fingerprint。测试：`test_evidence_identity_materialization.py`、`test_evidence_binding.py`；`test_result_evidence_seam_slice.py` 是工作区 WIP（均未运行）。本地 SOL artifact 的 `economic_sample_ids` 为空。状态：**PARTIAL**。出口：验证内容 hash、时间范围、成本来源、样本集合与 run/unit/lock 全绑定。

7. **N07 — Qualification**  
   职责：依确定性合同判断研究证据是否满足资格门。入口：qualification evaluator/store/verifier。输入：canonical evidence/claim、evaluation contract；输出：`QUALIFIED` / `INSUFFICIENT` / 其他明示 verdict。测试：`test_evidence_qual_slice.py`、`test_req_eval_qual_wiring_slice.py`（后者为 WIP）。当前无合法 fresh 输出。状态：**IMPLEMENTED_NOT_RUN**。出口：缺字段、未知身份或不足样本不得归为 PASS；其结果可追溯且被下游 exact-consume。

8. **N08 — Candidate Formation**  
   职责：从允许的 Qualification 创建唯一、可追溯 Candidate。入口：`canonical_certification_path.qualify_to_candidate` → `candidate_formation.form_candidate` / registry。输入：`QUALIFIED`、EvidenceIdentity、StrategyDefinition；输出：Candidate 与 lifecycle record。测试：candidate formation 与 canonical path 单测（本轮未运行）。状态：**IMPLEMENTED_NOT_RUN**。出口：合法输入成功；缺资格、错误 identity、重复 candidate 被 fail-closed。

9. **N09 — Certification**  
   职责：对真实 EvidencePackage 产生 canonical certification decision。入口：`canonical_certification_path.package_to_certification[_gated]` → `research_certification`。输入：package、candidate、Research/Economic/Execution eligibility；输出：持久化/可核验 CertificationDecision。测试：`test_m05_certification_issuance.py`（工作区 untracked）、`test_certification_decision.py`。状态：**IMPLEMENTED_NOT_RUN**。出口：合法 package 的身份与 eligibility 可复核；legacy 或 UNKNOWN 不授予生产资格。

10. **N10 — Production Strategy Authority**  
    职责：授权具体 candidate/strategy/version 在明确有效期内进入生产决策。入口：`production_strategy_registry.py`（records/fingerprint/effective window）与 `production_strategy_authority.py`。输入：认证决定、evidence fingerprint、strategy identity、授予者；输出：活动 authority 记录。测试：策略 authority/registry tests；本轮未运行。状态：**IMPLEMENTED_NOT_RUN**。风险：生产准备还必须有 effective D7、canonical Decision、C06/C07/C08、attempt、venue readiness 与 human approval。出口：缺失、过期、撤销、tamper 均拒绝，合法 identity 全链一致。

11. **N11 — StrategyDecision**  
    职责：将策略执行判断持久化为 canonical decision，不代替 authority。入口：`strategy_engine/contract.py`、`strategy_decision_store.py`、`production_strategy_decision.py`。输入：策略结果及 authority/candidate/certification provenance；输出：不可冲突、可重建的 decision。测试：`test_strategy_engine.py`、`test_cli_strategy_decision_binding.py`。`production_strategy_decision.py` 有未提交的 evidence/confidence/economics producer 增量。状态：**PARTIAL**。出口：HEAD-only 数据与合法 provenance 通过；存储之前拒绝缺来源、字段不一致和错误 fingerprint。

12. **N12 — TradeIntent / C06**  
    职责：仅从可验证的 StrategyDecision 产生 canonical intent。入口：`strategy_decision_to_intent.py`、`authorized_trade_intent.py`（当前 untracked）、canonical adapter。输入：decision 与 D7/strategy binding；输出：canonical TradeIntent。测试：`test_mainline_seam_failclosed.py`、`test_vs01b_d7_to_intent.py`（WIP）。状态：**PARTIAL**。出口：consumer 侧反查绑定 decision/authority，拒绝裸 intent 和 identity drift。

13. **N13 — Policy / Risk / HITL / C07**  
    职责：将 intent 转成有授权参数的订单命令，并保留限额、风控和人工审批。入口：Layer 5 risk/policy/approval manager；C08 生产确认检查 mandatory intent types。测试：`test_risk_guard_integration.py`、`test_m08_policy_risk_hitl_oms_closure.py`（WIP）。状态：**IMPLEMENTED_NOT_RUN**。出口：政策拒绝、超限、未知风险和缺少人工审批均不能下发。

14. **N14 — OMS**  
    职责：唯一订单/成交/持仓真相源；适配器接受不等于 fill。入口：`layer5_execution/pipeline.py` → `oms.execute_command` / `execute_intent`。输入：authorized OrderCommand、RiskContext、TradeIntent；输出：order/fill/position truth。测试：OMS、Pipeline、`test_vs01c_spine_to_oms.py`。状态：**IMPLEMENTED_NOT_RUN**。出口：paper/sim 路径订单状态能恢复、对账；不存在旁路仓位/成交写入。

15. **N15 — Binance 与订单生命周期**  
    职责：提交、查询、取消、对账 venue orders 与 fills。入口：`ExchangeClient`、Binance adapter、Pipeline/OMS。输入：经审批的 authorized command 与 credential/config；输出：venue order/fill responses。测试：`test_exchange_binance.py`、`test_exchange_fake.py`。本轮未连接外部服务/交易所。状态：**IMPLEMENTED_NOT_RUN**。出口：先经独立批准的 testnet 验收完整 partial-fill/reject/cancel/timeouts/idempotency；绝不以审计运行验证真实账户。

16. **N16 — Execution Truth**  
    职责：以持久化成交和 venue 事实确认订单生命周期、账户/风险状态。入口：OMS repository、reconciliation、`ExperimentRuntimeTruth` / startup recovery。输入：fill stream、账户、位置和订单状态；输出：ExecutionTruth/UNKNOWN/FAIL reasons。测试：reconciliation 与 runtime truth tests。状态：**PARTIAL**。出口：venue 与本地事实一致、缺证据仍 UNKNOWN、恢复后不重复执行。

17. **N17 — EconomicSample**  
   职责：把一个 position lifecycle 的实际 entry/exit/fill/cost 聚合成经济样本；不混淆研究估值。入口：`economic_lifecycle.py` → `contracts/economic_sample.py`。输入：同一来源的完整生命周期及费用/滑点/资金费；输出：具 identity 的 COMPLETE/FAIL/EXCLUDE 等状态。测试：`test_hg13_contracts.py`、`test_economic_evaluation_boundary.py`。只有有疑点的本地研究工件，不是核验过的 actual fill。状态：**IMPLEMENTED_NOT_RUN**。出口：fill provenance、三项成本、lifecycle、lock/dataset/hypothesis identity 一致且可重放。

18. **N18 — Evaluation / Evolution**  
    职责：分别评估真实经济结果，并产生受治理的演进提议。入口：`economic_evaluation_boundary.py`、Layer 7 evaluator/reflection/registry。输入：可引用的完整 EconomicSample；输出：Finding/Evaluation/Evolution proposal。测试：`test_m24_evaluation_evolution_research_intent.py`、`test_research_evaluator.py`。边界模块明确不读写 EvaluationLedger、不调用 Evolution/optimizer/OMS；研究 evaluator 当前文件有 dirty WIP。状态：**PARTIAL**。出口：Economic truth 与 Research truth 分离，UNKNOWN/INSUFFICIENT 原样传播，提议不自动激活生产版本。

19. **N19 — ResearchIntent 回流**  
    职责：把 finding 转成下一条研究问题并重新过 canonical admission。入口：`research_intent_for_finding`（`economic_evaluation_boundary.py:181-191`）与 `canonical_research_entry`。输入：显式 hypothesis/symbol/timeframe/bars、来源 identity/decision；输出：新的 ResearchIntent，随后仅由 canonical entry 接纳。测试 M24 检查返回类型和状态，不验证实际 `canonical_research_entry` 消费。本轮 CodeGraph 调用图仍仅列出 M24 tests 的 caller，未显示生产 caller。状态：**IMPLEMENTED_NOT_INTEGRATED**。风险：默认 H03/BTC/USDT 并非可信业务选择。出口：显式、可追溯来源被审查批准；非默认身份输入能走一次非保护、授权闭环。

20. **N20 — API / UI 可观测性**  
    职责：通过权限正确的读 API 展示业务状态。入口：`api/app.py` 和 `ui/static/app.js`。UI 当前请求 `/ui/config`、`/analysis/profiles`、`/symbols`、`/universe/*`、`/factor/*`、`/ohlcv`、`/alpha/*`、`/pnl/summary`、`/positions`、`/trade*`、`/analyze`。输出：分析图表、alpha、交易/仓位与 API 错误；没有 canonical research/certification/authority timeline 页面。UI bundle 未见专属测试。状态：**PARTIAL**。出口：在只读 API 上展示由 canonical owner 返回的 ID/status/source/拒绝原因，并验证权限、未知态及错误。

21. **N21 — 配置 / 依赖 / 部署 / CI / 运维**  
    职责：构建可重复运行环境和故障检测。入口：`pyproject.toml`、`.github/workflows/ci.yml`、governance workflow、runtime health/metrics。输入：Python `>=3.11`、pyproject extras 与外部服务配置；输出：test/build/scans/health。无锁文件；依赖范围较宽。远程 current master run 中 test 3.11/3.12、dependency-audit 和 governance 失败；Windows 与部分安全门通过。状态：**BLOCKED**（CI）/**PARTIAL**（部署证据）。出口：干净 checkout 可解析锁定依赖，CI 根因分组有回归测试并且远程同 SHA 再验通过。

22. **N22 — 日志 / 审计追踪 / 错误恢复 / 安全控制**  
    职责：失败可诊断、权限边界 fail-closed、可恢复且不重复执行。入口：API auth、attempt ledger、runtime health、OMS reconciliation、production authority。输入：trace/correlation IDs、canonical records、账户/venue truth；输出：错误、审计记录、恢复状态。测试分布于 `tests/test_api_auth.py`、`tests/test_c08_execution_governance.py` 等。未做全系统安全/恢复演练。状态：**PARTIAL**。出口：拒绝/故障路径都有可追溯 reason、attempt 幂等、恢复可验证，未完成状态保持 UNKNOWN。

校准：当前 CodeGraph 对 `economic_evaluation_boundary.py` 的调用图仍只显示 `research_intent_for_finding` 由 M24 测试调用，没有本轮确认的生产 caller；适配器本身要求 caller 再走 canonical entry。因此 H4 只关系 N19 的研究回流语义，不阻止 N18 在取得合法 EconomicSample 后独立做 Evaluation 引用判定。N18 实际运行仍依赖 Phase 5 可对账 fill 的经济事实。H03 未批准只针对该 one-time request，不等于所有研究 intent 全局禁止。

## 闭环截面

| 闭环 | 起点 → 终点 / 前置 | 最远证据与最早断点 | 后续断点 / 独立运行 | 最小后续出口 |
|---|---|---|---|---|
| Research | 获批 ResearchIntent → ResearchRun/Evidence/Qualification；需 requirement、lock、dataset identity、admission。 | 有静态入口与测试；没有当前授权新运行。H03 首断为 inference source/授权不足。 | Evidence/qualification 的 exact identity consume 无当前真实数据证据；无法证明独立闭环。 | 获批非保护切片完整留存 input→manifest→run→evidence→verdict。 |
| 资格至生产策略授权 | Qualified → Candidate → Certification → Authority；需资格和 evidence lineage。 | canonical producer 与测试存在，无当前合法输出。 | effective D7 与 persisted Decision、C06/C07/C08、attempt、venue readiness、人审均需组合验收。 | 不发单地验证每个拒绝边界及合法授权持久化。 |
| 决策至执行 | Authority/Decision → Intent/Policy/Risk/HITL → OMS/Venue → Truth。 | 代码调用边静态可到 Pipeline/OMS；C08 验证 fail-closed。 | 测试网 lifecycle、部分成交/恢复/对账都未运行；真实资金不适用本审计。 | 单独授权纸面/模拟集成验收；testnet 另审批准。 |
| 执行经济事实至回流 | Actual fill lifecycle → EconomicSample → Finding → ResearchIntent → canonical entry。 | 合同与 M24 adapter/单测存在。 | adapter 无生产 caller；缺实际 fill 链接与 canonical entry run。 | 显式身份来源、获批 caller、保持 UNKNOWN/INSUFFICIENT 后验证非保护样本。 |
| UI / 运维 | canonical state → read API → 前端呈现/诊断。 | 现有 UI 查询分析、市场、交易/持仓等。 | 没有 canonical research/certification/authority status API 展示证据；没运行服务。 | 只读垂直切片显示身份、阶段、来源、错误/权限且有 API/UI 测试。 |

## 可运行性层级

- **开发环境**：环境声明存在；未验证 clean install，且依赖没有锁定文件。远程 Linux 3.11/3.12 测试失败，两个 job 各 89 failed / 7802 passed / 35 skipped / 11 deselected，失败 node ID 集合相同。
- **单层**：有测试/CI 成功项，但本次未重跑；不得称为全单层通过。
- **离线模拟**：`live-mvp-hard-gate` 成功是局部安全证据，不是端到端模拟闭环证据。
- **测试网**：代码配置与 adapter 可见；本次没有网络运行证据，状态 `IMPLEMENTED_NOT_RUN`。
- **真实生产资金**：本次未尝试。**没有生产授权**；任何 future run 必须满足正式合同前提和人工审批。

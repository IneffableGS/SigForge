# Milestone and Gate Registry

> **统计口径：**仅统计下列 `MS-xx` 标题为里程碑、`G-xx` 条目为 Gate；当前 9 个 milestone、21 个 Gate。DEV 节点仅按唯一 primary milestone 计数。所有阶段均是路线图提议，非批准执行。Revision 2 扩展 DEV-11/12/16 交付归属并新增 Gate-to-Evidence 可关闭性对照；数量不变。Revision 3：G-18 决策契约登记为 `HD-19`（主 HD 18→19）；新增 D8 八项谓词→权威映射表。

## Milestones

| ID | 目标 / primary DEV nodes | Supporting DEV nodes | 进入条件 | 必须关闭的 Gate | 可审计退出条件 | 当前状态 / 未通过处理 |
|---|---|---|---|---|---|---|
| `MS-00` | 可重复工程与 WIP 边界；`DEV-00, DEV-24` | none | 当前 HEAD/WIP 路径清单；目标文件归属可辨 | `G-00,G-01` | same-SHA required CI、dependency audit、Governance 有结果；无弱化 assertion；受影响 WIP 有 owner/scope | `PARTIAL/BLOCKED`；保留旧 WIP，CI/Gov 失败簇及 owner 未解决时不宣称 green |
| `MS-01` | 离线 Research→Evidence→Qualification；`DEV-01..05` | none | `HD-06` 批准非保护 slice、source、scope、output root；相关验证环境可用 | `G-02,G-03` | ResearchRun 至 Qualification 共用可复算 identity；UNKNOWN/INSUFFICIENT 如实落盘 | `PARTIAL`；H03只对原请求阻塞；无合法输入不运行 |
| `MS-02` | Qualification→Candidate→Certification→Authority；`DEV-06..08` | none | MS-01 产出满足既有规则的精确资格/证据包 | `G-04,G-05` | exact candidate/cert/evidence/definition/grant lineage；Phase E Certification 人类决策可回读；active窗口/撤销按原契约验证 | `IMPLEMENTED_NOT_RUN/BLOCKED`；无合格上游输入或 grant 保持关闭 |
| `MS-03` | StrategyContext→canonical StrategyDecision→persisted ID；`DEV-09..11` | none | MS-02 authority；Market/Risk source与owner决策；授权的 WIP 边界 | `G-06,G-07,G-19` | 独立 orchestration 调真实 producer/resolver/store；exact-one authority；Decision读回稳定；Phase H handoff 通过后方可启用生产 caller；TradeService只消费ID路径 | `BLOCKED`；缺 provider/context/handoff 不连生产入口 |
| `MS-04` | TradeIntent→Policy/Risk/HITL→OMS simulation；`DEV-12..13` | none | 已持久化 canonical Decision 与对该隔离环境明确授权 | `G-08,G-09` | no-bypass、D8 fail-closed、风险/人审拒绝、attempt/idempotency/recovery，以及获准的OMS模拟E2E | `IMPLEMENTED_NOT_RUN`；不访问 venue、不自动确认 |
| `MS-05` | venue lifecycle→Execution Truth；`DEV-14..15` | none | MS-04 隔离准备；`HD-15` 对具体环境单独批准；Phase F/G 顺序满足 | `G-10,G-11,G-17,G-18` | Phase F pilot/TCA 和 Phase G production qualification 分别留痕；venue/OMS order-fill/position reconciliation；partial/cancel/reject/timeout/restart 可追溯 | `HUMAN_DECISION_REQUIRED/BLOCKED`；无批准或阶段路径不兼容时不运行 |
| `MS-06` | fill-backed EconomicSample→Evaluation/Evolution finding；`DEV-16, DEV-17, DEV-19` | `DEV-18` | 可核验 Execution Truth与fill source；明确 evaluation owner | `G-20,G-12` | 先独立验证真实 fill 来源，再核验同一 fill lineage/sample content、cost/state/reason；finding有policy/version | `PARTIAL`（仅合同/WIP）；无 G-20 证据不得形成生产样本/评估证据 |
| `MS-07` | human-reviewed Feedback Intent→下一Research admission；`DEV-18, DEV-20..21` | `DEV-19` | MS-06 finding；reviewer与mapping/scheduler授权契约 | `G-13,G-14` | append-only review/release；显式目标source；每条释放只经canonical entry | `PARTIAL/HUMAN_DECISION_REQUIRED`；当前无release/自动调度 |
| `MS-08` | read-only lifecycle view与独立模型评估；`DEV-22..23` | none | 稳定canonical read DTO；对应UI或model scope批准 | `G-15,G-16` | auth正确的read-only ID/status/reason projection；如批准模型则共享合法快照且有可复现baseline | `PARTIAL/DEFERRED`；UI授权和模型许可/数据仍未知 |

## Gates

所有 Gate 必须逐项出示证据；`NOT_RUN`/`UNKNOWN` 不计通过。`OWNER UNKNOWN` 表示审计没有确认具名 owner。Gate 是路线图验收条件，不代表当前已关闭。

| ID | 通过标准 | 失败/拒绝标准 | 当前证据状态 / 所需 owner/decision |
|---|---|---|---|
| `G-00` Snapshot & WIP scope | branch/HEAD/status/staged/frozen manifest记录；切片相关WIP有来源/归属 | 变更归属不清、保护路径非预期变化则停止相应写入 | `PARTIAL`：本路线图复核有快照；owner未知（`HD-01`） |
| `G-01` Reproducible CI / Dependency / Governance | 批准的解析在支持矩阵稳定；required tests、scanner、Governance同SHA通过 | failures、advisory、architecture BLOCK或未经许可改skip均失败 | `BLOCKED/AUDIT_REPORTED`；CI/依赖/架构owner决策 `HD-02..04` |
| `G-02` Research scope authorization | 非保护 intent/hypothesis、数据源/窗口/output root、授权人显式同意 | H03原请求未批准、H04 DRAFT、输入/授权缺失 | `HUMAN_DECISION_REQUIRED`；Research/data approver `HD-06` |
| `G-03` Run→Evidence→Qualification identity | run/unit/requirement/lock/dataset/replay/evidence/criterion精确绑定，可重建 | missing/mismatch/tamper/insufficient被提升为PASS | `NOT_PASSED`；依赖 `DEV-01..05` |
| `G-04` Phase E Certification human gate + exact lineage | valid qualification、Candidate、EvidencePackage、Certification身份完全一致；显式 Certification 人类决定及 decision artifact 可回读 | 缺人类决定、wrong/stale/missing evidence、资格未通过 | `NOT_PASSED`；无当前合法输入/有效人类决定 |
| `G-05` Human-granted Production Strategy Authority | authority引用精确Candidate/Certification/definition，granted_by/window有效 | 缺grant、歧义、过期、撤销、错绑 | `NOT_PASSED`；authority owner/record需批准；不得自动创建 |
| `G-06` Market/Risk snapshot contract | provider/source identity/as-of/freshness/scope由owner批准；missing/stale/conflict fail closed | request字段/当前时间/默认regime/临时账户数值冒充来源 | `HUMAN_DECISION_REQUIRED`；Market `HD-07`、Risk `HD-08`、orchestrator owner `HD-09` |
| `G-07` canonical StrategyDecision persist / Phase I production activation | exact-one active authority+candidate/cert/evidence/definition/context；engine result一致；真实producer/resolver/store集成、read-back/idempotency/collision通过；**生产启用前** Phase H `G-19` 已通过 | 0或多个有效项、内容/来源不一致、store错误仍返回可执行ID、或无Handoff而启用生产 caller | `BLOCKED`；无生产caller/provider/Handoff；隔离集成测试不能关闭生产激活条件 |
| `G-08` D7/C06/C07/C08 + D8 execution admission | persisted ID、effective D7、C06/C07/C08、attempt、risk、HITL均满足；`REAL_TRADING_ELIGIBLE` 是八项合取派生值，且实际执行调用者在OMS前消费该 verdict；false/missing/stale/conflict 一律阻断 | 仅因D8类型/函数/单测存在而判通过；任一条件false仍进入OMS；用D8代替授权或人工批准 | `BLOCKED`：`production_execution_eligibility.py` 定义/evaluator有源，bounded `src/sigforge` 搜索未发现生产调用者；不授予交易权。**实现归属（Revision 2）：`DEV-12` 交付 D8 执行准入接线与可审计 pre-OMS 拒绝点（`SP-A4`）；接线边界批准 `HD-04`，运行时范围 `HD-15`；owner 未决 |
| `G-09` Isolated paper/simulation E2E | 获批且无venue隔离；测试覆盖 TradeService persisted-ID 原样传递、ID缺失/无效/不可解析/状态不合法 fail-closed；断言拒绝在OMS/venue前结束 | 仅测 legacy `StrategyIntentResolver`、mock核心链冒充E2E、外连venue、无授权或副作用不明 | `NOT_RUN/BLOCKED`；paper现有legacy分支须按A决策收敛；runtime范围需 owner确认。**实现归属（Revision 2）：`DEV-11` 交付 paper/candidate persisted-ID 收敛（`SP-A3`）；收敛前 legacy 分支为显式未合规残余，legacy-only 测试不计数 |
| `G-10` Venue scope / mainnet explicit confirmation | 环境逐项书面批准；mainnet `serve-trading --env mainnet` 必须显式 `--confirm-live`，该值经CLI→live preflight→factory环境一致性校验；测试须证无flag阻断启动。另须 D8/授权/venue readiness；flag本身不构成许可 | 把paper批准外推testnet/live；缺`--confirm-live`仍启动mainnet；把flag等同D8或order-level HITL | `HUMAN_DECISION_REQUIRED`：源码存在启动传递/环境校验，未有获准主网运行证据；`HD-15` |
| `G-11` ExecutionTruth / reconciliation / recovery | venue真实反馈与OMS/attempt/order/fill identity对账；恢复不重复执行 | adapter ACK当fill，sample来源不确定或重启重发 | `NOT_RUN`；依赖已批准 `DEV-14/15` |
| `G-12` EconomicSample content + Evaluation finding | **先通过G-20**；来源已验证的确切fill lineage与完整sample content fingerprint可重读；cost/state/reason、evaluation policy/source identity明确 | 数值相同冒充身份、snapshot tamper、只靠结构boundary/store成功宣称真实fill、evaluation来源不明 | `BLOCKED/PARTIAL`：untracked store WIP与结构测试不含权威来源验证；source/evaluation owners `HD-10/11` |
| `G-13` Human review / release authorization | reviewer身份/权限、逐条决定、reason/time、append-only release记录有效 | pending被默认释放、无权reviewer或身份不能复验 | `HUMAN_DECISION_REQUIRED`；`HD-13` |
| `G-14` Target resolution / Research dispatch | 显式mapping权威可复验；release授权；owner确定；只走canonical Research entry | registry顺序/default scope/自动调度/绕过审核 | `HUMAN_DECISION_REQUIRED`；`HD-12/14` |
| `G-15` Read-only API/UI authorization | read DTO仅投影canonical owner数据；auth/scope/UNKNOWN/error经过API与UI验证 | UI自算资格、越权读取或交易/释放入口混入只读slice | `HUMAN_DECISION_REQUIRED`；API/security owner `HD-16` |
| `G-16` Model/data/license authorization | 目标、合法数据、license/privacy/cost、baseline/time-split与记录方案先批准 | 仅凭adapter/论文性能集成、未经批准推理或数据外发 | `DEFERRED/HUMAN_DECISION_REQUIRED`；`HD-17` |
| `G-17` Phase F Human Pilot Mainnet + TCA | 在 Phase E `G-04` 后；pilot scope及逐单人类授权/HITL可审计；主网须通过 `G-10`；真实执行 caller、D8/文档41全前置与 TCA/fill reconciliation 均经独立证据核验；TCA仅证明venue成本/执行质量 | 以pilot P&L证明alpha；以历史手动round-trip证明策略资格；绕过D8/confirm-live/HITL；无法证明适用执行路径 | `BLOCKED/HUMAN_DECISION_REQUIRED`：未找到Phase F与当前canonical Decision/D8前置条件兼容的获准调用链；不得推断例外；`HD-15`。**Revision 2 解决机制要求：**正式解除须经可审计 superseding/exception decision artifact，至少载明：签发主体与授权范围、被批准的 Phase-F 执行调用路径及其与文档 41 各前置（persisted Decision/D7/C06/C07/C08/attempt/venue readiness/人类批准/`--confirm-live`/D8）的关系、生效窗口与撤销语义、对 `G-17` 下游（`G-18/G-19/G-07/G-08`）的约束。artifact schema、签发流程与批准主体尚无权威定义，登记为 `HD-15c`；其关闭前 `G-17` 与任何 Phase-F 主网执行保持阻断，文档映射、历史 round-trip 或口头授权均不得替代 |
| `G-18` Phase G Production Qualification | `G-04`与`G-17`关闭后，对readiness/operational evidence逐项核验并由人类显式 grant/refuse；决策与范围持久化可回读 | 仅凭认证或pilot表现启用生产；缺项被忽略/默认为通过 | `BLOCKED/HUMAN_DECISION_REQUIRED`：前置pilot/TCA证据和production qualification决策均未核验；`HD-15`。**Revision 3：决策契约登记于 `HD-19`（与 Phase H `HD-18` 为不同决策，不得合并）；owner/artifact schema 待人类定义，未决前 `G-18` 保持 BLOCKED** |
| `G-19` Phase H Strategy Handoff approval | `G-18`后，显式人类handoff approval绑定精确strategy definition/version、evidence、Candidate/Certification/Authority并可审计；之后才启用Phase I生产Decision caller | 把Certification、Authority grant或生产qualification自动等同handoff；定义/version drift | `HUMAN_DECISION_REQUIRED`：批准者角色/授权记录契约未登记，新增 `HD-18`；不阻塞隔离代码准备 |
| `G-20` Authoritative ExecutionTruth→RealFill source verifier | 独立权威契约将每个fill identity绑定OMS order/attempt与venue truth/reconciliation，并验证费用/资金费来源和完整性；测试与另行获准真实fill证据分层；之后方可给G-12提供生产样本 | `source_kind="test-only"`/synthetic ID、枚举 `REAL_EXCHANGE_FILL`、结构boundary或store持久化被当成source verification | `BLOCKED`：未核验独立source verifier/实际fill；需`HD-10`和单独venue授权；B1仅可验证isolated内容身份/存储。**实现归属（Revision 2）：`DEV-16` 交付权威 fill-source verifier 及其独立测试；契约/权威设计决策在 `HD-10`；G-20 关闭前 `G-12` 持续阻塞 |


## Gate-to-Evidence closability（Revision 2）

仅覆盖关键执行/经济 Gate 及其直接前置；`OWNER UNKNOWN` 表示尚无具名 owner。本表不改变上表通过标准。证据等级（工程可排期 / 隔离测试 / 生产调用链 / 获准真实环境 / 真实交易资格）不得互相替代。

| Gate | 判定契约 | 实现/证据生产者 | 验证方式 | 证据存储/绑定 | 失败/未知处理 | 关闭所需证据 | 下游消费者 | 独立人类批准 |
|---|---|---|---|---|---|---|---|---|
| `G-08` | D8 八项合取 + D7/C06/C07/C08/attempt/HITL 前置 | `DEV-12`（D8 接线 + pre-OMS 拒绝点；evaluator 已存在） | 接线集成测试 + 拒绝点审计；evaluator 单测不计数 | 执行决策 audit/ledger 绑定 decision ID 与 verdict payload | 任一谓词 false/missing/stale/conflict → OMS 前阻断，Gate 保持 BLOCKED | 真实执行路径消费 D8 verdict 的调用链证据 + 获准环境的拒绝/通过行为证据 | `DEV-13`、`MS-04` 退出、Phase I | 是（`HD-15`；接线边界 `HD-04`） |
| `G-09` | persisted-ID 原样传递 + 缺失/无效/不可解析/状态不合法 fail-closed + 无 legacy 绕过 | `DEV-11`（paper 收敛）+ `DEV-13`（隔离 E2E） | 隔离仿真 E2E + 负向 ID 测试；legacy-only 测试不计数 | 测试结果绑定 HEAD/路径；E2E 产物含 intent/decision ID | 缺失/无效 ID → OMS/venue 前拒绝；无授权 runtime 不运行 | 获准隔离环境 E2E 原始结果 + 收敛后无绕过断言 | `MS-04`、Phase I 准备 | 是（隔离 scope，`HD-15`） |
| `G-10` | 环境/凭据/`--confirm-live` 一致性 + readiness | `DEV-14`（readiness 证据）+ 现有 startup guard | startup 拒绝测试 + 获准环境预检记录 | preflight 报告绑定 environment/时间/操作者 | 缺 flag/凭据错配 → 启动阻断；无获准运行证据则保持未关闭 | 环境逐项书面批准 + 获准 preflight 记录 | `DEV-14/15`、`G-17` | 是（`HD-15`） |
| `G-17` | Phase F pilot/TCA + 文档 41 全前置 + superseding 机制（`HD-15c`） | `DEV-14/15` 执行与对账；调用路径取决于 `HD-15` | 独立证据核验（逐单 HITL、TCA、reconciliation） | pilot scope artifact + 逐单授权记录 + TCA/对账证据，绑定 pilot 窗口 | 冲突未决/无 artifact → `G-17` 保持 BLOCKED，Phase-F 主网执行全阻断 | 获准调用链 + 完整 pilot 证据 + 冲突的正式解除 artifact（如需） | `G-18`、Phase G | 是（`HD-15`，含 `HD-15c` 签发主体） |
| `G-18` | readiness/operational evidence 逐项 + 显式 grant/refuse | readiness 证据来自 `DEV-14/15`；决策契约 `HD-19`（Revision 3；owner/artifact schema 待人类定义） | 逐项核验 + 决策 artifact 回读 | qualification decision artifact 绑定 scope/时间/签发者 | 任一项未满足 → 默认 refuse，保持 BLOCKED | 显式 grant/refuse 决策 artifact（可回读） | `G-19`、Phase H | 是（`HD-19`，Phase G production enablement 决策） |
| `G-19` | 独立 handoff approval 绑定精确 definition/version/evidence/lineage | 审批契约待 `HD-18`；注册由 Phase H 执行 | approval artifact 与被绑定实体回读比对 | approval artifact 绑定 strategy definition/version/evidence/Candidate/Certification/Authority | 缺批准者/记录契约（`HD-18` 未决）→ 保持 HUMAN_DECISION_REQUIRED | 具名 approver 的可回读 approval artifact | `G-07` 生产激活、`DEV-10/11` | 是（`HD-18`） |
| `G-20` | 权威 fill-source verifier 绑定 fill↔OMS order/attempt↔venue truth + 费用/资金费完整性 | `DEV-16`（verifier 实现 + 独立测试；契约决策 `HD-10`） | verifier 独立测试 + 另行获准的真实 fill 证据（分层） | verifier 证据绑定 fill/order/attempt ID 与 verifier 版本 | 来源缺失/不可归因 → fail-closed，`G-20` 保持 BLOCKED、`G-12` 阻塞 | verifier 实现/测试证据 + 获准真实 fill 来源验证证据 | `G-12`、`DEV-17/18/19` | 是（venue 授权 `HD-15`；契约 `HD-10`） |


### D8 predicate → authority mapping（Revision 3）

依据当前源码（本轮只读核验）逐项登记；evaluator 输入布尔值本身不是事实权威；verdict 由 `production_execution_eligibility.py:82-99` 派生，不是权威。禁止第二套重算、隐式默认值、caller 自行声明或 override。`HD-04b/c/d` 分别承载接线边界、`venue_valid` 权威与 readiness 组装者的批准（Revision 3 验收拆分）。

| # | 谓词 | evaluator 位置 | 唯一权威来源（当前源码） | 权威产出/证据 | 允许的适配 | fail-closed 行为 | 验收测试要点 | UNKNOWN/缺口 |
|---|---|---|---|---|---|---|---|---|
| 1 | `authorization_valid` | `production_execution_eligibility.py:55,135` | `production_execution_authorization_verifier.py::verify_production_execution_authorization`(:81) + `AuthorizationExpectation`(:37)；模块 docstring :29-31 禁止 `first_order_authorization`/`ProductionExecutionAuthority` | AuthorizationVerdict `ok` + reasons | 仅传递 `verdict.ok`，不重算 | store 缺失→`AUTHORIZATION_STORE_MISSING`；verifier 不通过→invalid | wiring 测试：合法/缺失/过期/错配 | 无 |
| 2 | `runtime_readiness_valid` | :120-124（evaluator 内部派生） | `readiness/small_live_readiness.py::current_readiness_verdict`(:72)；契约字段 :14-51 | `SmallLiveReadinessVerdict.eligible` + blockers | 仅消费派生值 | 任何 blocker→False | wiring 测试：blocker 枚举阻断 | **UNKNOWN：`current_readiness_verdict()` 现返回全 False 默认态(:74)，真实 `SmallLiveReadinessState` 组装者未实现/未确认——不得伪造**（权威归属登记为 `HD-04d`） |
| 3 | `canonical_production_provenance_valid` | :105（caller-supplied） | C06 `StrategyDecisionToTradeIntentAdapter`（`strategy_decision_to_intent.py:31-32` "sole canonical owner"；`_validate_decision/_validate_foundation` :141/:62-74） | `adapt()` 无 `CanonicalTradeIntentError` 成功返回 | 消费 adapter 的 fail-closed 结果；禁止第二套 provenance 重算 | 任何 C06 错误→False | wiring 测试：provenance 错配阻断 | 无 |
| 4 | `trade_intent_valid` | :106（caller-supplied） | C06 `_build_intent` + TradeIntent canonical contract；`trade_service.py:76-77` isinstance 检查 | canonical `TradeIntent`（canonical_payload 一致） | 消费 C06 产物 | 非法→`TRADE_INTENT_NON_CANONICAL` | wiring 测试：非 canonical 阻断 | 无 |
| 5 | `risk_valid` | :107（caller-supplied） | Pipeline RiskGuard gate（`layer5_execution/pipeline.py:1211-1231`，`ProposalResult.risk_passed` :60）；消费点 `trade_service.py:402-407` | `proposal.risk_passed` + risk_reasons | 消费 proposal verdict；禁止独立重算 | 未通过→OMS 前拒绝 | wiring 测试：risk 拒绝阻断 | 无（RiskGuard 属 Frozen Zone，接线不得改语义） |
| 6 | `hitl_valid` | :108（caller-supplied） | C07/C08 HITL 链：`PendingApproval` 创建（`pipeline.py:1232-1240`）+ `production_auto_confirm_forbidden`（`production_execution_authority.py`；消费 `trade_service.py:408-417` `C08_HITL_REQUIRED`） | approval 存在且 auto-confirm 未被禁止 | 消费审批状态 | 缺 approval 或禁止自动确认→阻断 | wiring 测试：缺 approval/自动确认禁止阻断 | 无 |
| 7 | `cross_state_invariant_valid` | :126-132（evaluator 内部派生） | `application/cross_state_invariant.py::evaluate_cross_state_invariants`(:63)；D8 路径用 `snapshot_from_app`(:106)；pipeline I6 live gate 用 pipeline snapshot（:196-198，同一底层 evaluator） | `InvariantVerdict.ok` + violated | 消费派生值；快照入口须与执行路径一致 | 任一 violated→False | wiring 测试：invariant 违规阻断 | 快照入口选择为接线工程决策（归 `HD-04b`），非第二权威 |
| 8 | `venue_valid` | :109（caller-supplied） | **UNKNOWN**——bounded 搜索无单一权威：候选为 `venue_gate.py::evaluate_intent_venue_gate`（live 单笔最小单量过滤，非 readiness 权威）、`SmallLiveReadinessState.venue_*` 字段（默认 False）、DEV-14 readiness 证据（UNSCHEDULED） | 无当前权威产出 | 权威确定前禁止传 True | 缺权威→保持 False | wiring 测试：venue 权威缺失阻断 | **UNKNOWN：venue readiness 权威归属待 `HD-04c` 决策；未决前 `G-08` 不可关闭** |

## Count check

里程碑表 `MS-00..MS-08` = **9**；Gate 表 `G-00..G-20` = **21**。新增 `G-17..G-19` 明确表示已采纳 Phase F/G/H 的退出 Gate；`G-20` 将真实 fill source verifier 与 EconomicSample 内容/边界校验分离。Gate 复用既有 DEV/MS，不增加开发节点。

# Human Decision Register

> 19 个具有路线图阻塞/授权影响的独立 decision entry；均不是 Codex 可代签事项。HD-18 是本轮依据已采纳 Phase H `Human Gates: Handoff approval` 新增的缺项。**具名 owner 未从仓库证据确认，故标 `UNKNOWN`。** Revision 2 为 HD-06、HD-15 建立显式子项（a/b/…）；子项可独立准备与关闭，整条 ID 仅在全部子项关闭时关闭。Revision 3：新增 `HD-19`（Phase G Production Qualification 决策契约）；`HD-04` 建立子项 `HD-04a`（governance BLOCK 边，原范围）与 `HD-04b`（D8 执行准入集成边界及未决谓词权威的批准）。主条目 18→19；`HD-19` 为待人类决定事项，非已授权。Revision 3 独立验收（B1，2026-10-12）：因审批责任不同，原 `HD-04b` 拆分为 `HD-04b`（D8 执行准入集成边界与 verdict 消费点）、`HD-04c`（`venue_valid` 唯一权威归属）、`HD-04d`（readiness 真实状态组装者归属）；三者均为待人类决定事项。

## 已批准、不是开放问题的约束

1. **A:** 独立策略协调入口创建并持久化 canonical StrategyDecision；TradeService 消费已持久化 Decision ID。
2. **B:** Economic feedback 逐条人工审核释放；当前阶段只建立身份/lineage/幂等/恢复，不自动启动研究。

以上来自本会话用户明确决策；本轮没有找到单独仓库 ADR 可证明额外 provider/scheduler/reviewer 选择。以下决定不得被误读为重新打开 A/B 方向。

## 类型分类口径

`HUMAN_DECISION` = 需要人类选择/授权，且本条未识别独立外部先决条件；`EXTERNAL_CONDITION` = 纯客观外部前提，无待选人类策略；`MIXED` = 两者均存在；`UNKNOWN` = 现有证据不足以分类。类别互斥。

复算：**19 条 = 5 HUMAN_DECISION（HD-01/02/09/18/19）+ 0 EXTERNAL_CONDITION + 14 MIXED + 0 UNKNOWN**。MIXED 含外部 source/runtime/identity 证据条件，不把它们等同批准。

## Decisions

| ID / 状态 | 类型 | 问题与已知选项（不替人扩展） | 已批准约束 | 影响节点 | 决定前可做 / 禁止 | 所需证据与关闭条件 | Owner |
|---|---|---|---|---|---|---|---|
| `HD-01` `OPEN` | `HUMAN_DECISION` | 哪些 tracked/untracked WIP 属于谁、获准纳入何种工程？选项：逐路径保留并由维护者/作者认领；其他处理由 owner 另行指示。 | WIP 必须保留；不可把 WIP冒充HEAD。 | `DEV-00,08,10,17..19` | 可继续只读核对；禁止覆盖/移动/清理/stage WIP。 | 受影响路径的作者、任务来源、允许修改/测试范围与受保护路径清单。 | `UNKNOWN` |
| `HD-02` `OPEN` | `HUMAN_DECISION` | 唯一依赖lock/constraints格式、更新策略与支持OS/Python矩阵是什么？ | 不得用忽略advisory或一次性override消红。 | `DEV-00` | 可分组CI原因；禁止增锁文件/依赖策略猜测。 | 维护者批准单一解析方式，同一lock供安装与审计使用。 | `UNKNOWN` |
| `HD-03` `OPEN` | `MIXED` | 普通CI如何区分固定fixture与依赖公网的Binance metadata integration tests；universe数据权威来源是什么？ | 不得全局mock真实集成能力、不造fingerprint、不静默skip。 | `DEV-00,02` | 可盘点测试输入；禁止在线采集或替换正式来源。 | 测试owner确认哪些用例离线化、哪些留integration lane，以及universe合法版本来源。 | `UNKNOWN` |
| `HD-04` `OPEN` | `MIXED` | 架构与权威边界决策。子项：`HD-04a` `contracts -> layer7_evolution` Governance BLOCK 的具体源文件、owner和正确依赖方向（原范围）；`HD-04b` D8 执行准入集成边界批准——D8 verdict 在真实执行路径中的消费位置与 invariant 快照入口（Revision 3，待人类决定）；`HD-04c` `venue_valid` 谓词的唯一权威归属（Revision 3 验收拆分，待人类决定）；`HD-04d` `runtime_readiness_valid` 真实状态组装者与权威归属（Revision 3 验收拆分，待人类决定）。子项独立关闭；任一未决即整体 `OPEN`。 | 不得删除/放宽治理规则来通过；不得以架构批准替代人类执行授权；权威归属不得以文档映射代替实现。 | `DEV-00,24`；`HD-04b/c/d` → `DEV-12` | 可读取审计日志与本地路径；禁止未经owner批准的层向重构或接线。 | `HD-04a`：精确违规边、合同owner、受影响调用者和治理复验通过；`HD-04b`：D8 消费位置与快照入口决策、接线验收标准确认；`HD-04c`：venue readiness 唯一权威及其产出契约；`HD-04d`：readiness 状态组装者及其事实来源。 | `UNKNOWN` |
| `HD-05` `OPEN / external condition` | `MIXED` | P5缺失的2026-08-31至09-03连续链是否建立一个新的人类批准day-0？ | 既有历史不回填、不改写。 | `DEV-00,24` | 可保持`FAIL_CLOSED`；禁止补造日期或证据。 | Continuity owner/审批人的书面新链起点和可审计证明。 | `UNKNOWN` |
| `HD-06` `OPEN` | `MIXED` | 选哪一个非保护 hypothesis、市场/时间范围、data/source与output root作为首个新 Research slice？子项：`HD-06a` hypothesis 选择；`HD-06b` data source 与市场/时间范围；`HD-06c` unit/requirement/lock 绑定；`HD-06d` output root 与产物边界；`HD-06e` 一次性运行授权与授权人记录。子项可独立准备、独立关闭；任一子项未决即整体 `OPEN`。 | H03原请求`NOT APPROVED — BLOCKED`；H04 DRAFT不构成授权。 | `DEV-01..05` | 可完善静态接口/CI；禁止研究、采集或运行H03/RG-05/RG-06/WP-2。 | 明确hypothesis、合法source、window、unit/requirement/lock、output root与一次性授权（按子项分别留证）。 | `UNKNOWN` |
| `HD-07` `OPEN` | `MIXED` | StrategyContext的权威Market snapshot provider与source identity/as-of/version/scope契约是什么？ | 不以request symbol/当前时间/默认regime冒充权威上下文。 | `DEV-09/10` | 可列出现有候选输入，不得接入未批准来源。 | provider owner、typed DTO、时间/新鲜度、symbol/timeframe/horizon范围、拒绝条件。 | `UNKNOWN` |
| `HD-08` `OPEN` | `MIXED` | StrategyContext的权威Risk snapshot provider及账户/risk provenance、as-of/scope如何定义？ | 不用临时账户数值或默认risk budget授权策略。 | `DEV-09/10/12` | 可核对现有Risk契约，不得以mock/默认值进入生产composition。 | risk owner、snapshot source/version/as-of、账户scope、期限、freshness与冲突拒绝规则。 | `UNKNOWN` |
| `HD-09` `OPEN` | `HUMAN_DECISION` | 哪个独立composition root负责协调StrategyEngine、权威inputs、canonical producer与DecisionStore？ | A方向已批准：独立策略协调入口创建/持久化；不由TradeService临时生成。 | `DEV-09..11` | 可测试纯编排边界；禁止接默认交易入口或发明策略选择顺序。 | 具名owner/层级、依赖注入点、调用边、错误与幂等责任。 | `UNKNOWN` |
| `HD-10` `OPEN` | `MIXED` | 哪个权威verifier证明EconomicSample所含REAL_EXCHANGE_FILL确由OMS/venue truth产生？ | Research numeric result不等于fill truth；不得合成真实fill。 | `DEV-16..19` | 可用明确标识的synthetic sample验证类型/存储；禁止生成生产经济证据。 | Fill source contract、order/fill ID关联、reconciliation、费用/资金费来源及拒绝条件；verifier 实现归属的批准亦属本条关闭条件（实现与独立测试交付在 `DEV-16`，Revision 2）。 | `UNKNOWN` |
| `HD-11` `OPEN` | `MIXED` | Economic EvaluationFinding、旧Evaluation/Reflection与Evolution proposal分别由谁生产/持久化，唯一source of truth是什么？ | B方向仅允许持久化待审核lineage；不得自动释放研究。 | `DEV-18/19` | 可隔离分析现有owner与stores；禁止合并/删除legacy路径。 | Finding identity、boundary/policy version、store owner、caller、副作用边界书面一致。 | `UNKNOWN` |
| `HD-12` `OPEN` | `MIXED` | Finding到hypothesis/unit/symbol/timeframe/bars/source的权威target resolver/mapping是哪一个？ | 不能按registry顺序、默认值或任意参数选择。 | `DEV-21` | 可持久化`UNRESOLVED/UNVERIFIED`；禁止将basis标成verified或生成runnable intent。 | mapping registry/schema、稳定fingerprint、适用范围和owner。 | `UNKNOWN` |
| `HD-13` `OPEN` | `MIXED` | 谁可以审核/拒绝/释放每一条EconomicFeedbackIntent，如何认证reviewer并记录状态？ | B明确逐条人工审核，不允许自动释放。 | `DEV-20/21` | 可留pending record与审计字段草案；禁止伪造reviewer或释放。 | reviewer identity/role、审批凭证、reason/time、append-only transition、replay protection与撤回语义。 | `UNKNOWN` |
| `HD-14` `OPEN` | `MIXED` | 谁拥有ResearchIntent到canonical research admission的scheduler/caller，什么授权允许每条释放？ | 释放不得直调研究；须再次通过canonical admission。 | `DEV-21` | 可验证静态adapter；禁止调用`run_foundation()`、canonical entry、collector或inference。 | scheduler owner、目标输入契约、逐条release token/authorization、幂等/失败恢复和停止控制。 | `UNKNOWN` |
| `HD-15` `OPEN` | `MIXED` | Phase F Human Pilot Mainnet、paper/simulation、testnet、mainnet各自如何获准，且 Phase F 在 Phase H/I 之前如何满足当前 document-41 的 canonical Decision/D7/C06/C07/C08/D8 执行前置？现有路线是否有可核验的适用路径；若无，谁可签发正式 superseding decision？子项：`HD-15a` 各环境（paper/simulation、testnet、mainnet）的批准方式、隔离与凭据/限额；`HD-15b` Phase-F 执行调用路径裁定（现有链适配、专用 pilot 路径或需 superseding decision）；`HD-15c` superseding/exception decision 的签发主体、流程与 artifact schema（至少：签发者/授权范围、被批准路径与文档 41 各前置的关系、生效窗口与撤销语义、对 `G-17` 及下游 `G-18/G-19/G-07/G-08` 的约束）。子项独立关闭；任一未决即整体 `OPEN`，且 `G-17` 与任何 Phase-F 主网执行保持阻断。 | 每阶段独立人类授权；`--confirm-live`、D8与逐单HITL不得相互替代；不得凭历史手动 round-trip 建立策略资格。 | `DEV-12..16` | 可核验的Phase-F调用路径、environment/profile/credential scope、live preflight、D8 caller、风险限额、rollback/recovery与明确人类批准记录；若顺序冲突须有正式 superseding artifact。 | 每阶段隔离方式、凭据权限、限额、rollback/recovery、批准者和明确验证窗口；`HD-15c` 另需可回读 artifact 及其对下游 Gate 的约束记录。 | `UNKNOWN` |
| `HD-16` `OPEN` | `MIXED` | canonical lifecycle read API/UI的用户、数据scope、认证/授权、UNKNOWN/errors如何定义？ | UI不能成为第二状态owner或交易旁路。 | `DEV-22/24` | 可只读盘点route/UI；禁止拓宽API权限或新增副作用endpoint。 | API/security/domain owners批准read DTO、资源scope、auth tests与审计要求。 | `UNKNOWN` |
| `HD-17` `OPEN` | `MIXED` | 是否评估Kronos、TimesFM-3或Jev，使用哪些任务/数据/许可/预算？ | model输出不取得Research/Production authority。 | `DEV-23` | 可保留2026-10-10来源快照；禁止下载、推理、数据外发或费用。 | 当前许可/隐私审查、可用真实data snapshot、baseline/metrics/time split、硬件/服务cost审批。 | `UNKNOWN` |
| `HD-18` `OPEN` | `HUMAN_DECISION` | 谁可签发 Phase H Strategy Handoff approval，授权范围与不可变审计记录如何定义？ | 已采纳路线图明确 Phase H 有独立 Handoff approval；是否与 Certification/Authority grant 共用人员或 artifact 未证实，先按独立 gate 处理。 | `DEV-10/11`, `G-19` | 可做隔离 producer/resolver/store 集成准备；禁止因 G-04/G-05/G-18 通过而自动视为 handoff，或启用生产 caller。 | 具名 approver/role、授权范围、approval artifact、时间/reason、被批准 strategy definition/version/evidence/Candidate/Certification/Authority 的精确绑定及撤销/替代语义。 | `UNKNOWN` |
| `HD-19` `OPEN` | `HUMAN_DECISION` | 谁可签发 Phase G Production Qualification（grant/refuse），决策流程与可回读 artifact schema 如何定义，grant 的适用范围与撤销/失效语义是什么？ | Phase G 与 Phase H Handoff approval（`HD-18`）是不同决策，不得合并；pilot 表现不构成批准；缺项默认 refuse。 | `G-18`；下游 `G-19`/`G-07`/`G-08` | 可整理 readiness/operational evidence 清单与候选 artifact 结构草案；禁止在 `G-04`/`G-17` 关闭前启动任何 qualification 流程。 | 具名 approver/role、决策流程、可回读 artifact（绑定 scope/时间/签发者/被评估 evidence）、grant/refuse 与撤销/失效语义；前置 `G-04`+`G-17` 关闭证据。 | `UNKNOWN` |

## 决策顺序建议

1. `HD-01..04` 先限定可改WIP与可靠CI边界；`HD-05` 独立处理continuity，不回填历史。
2. `HD-06` 选择合法研究输入后才执行新研究主线；其不以重跑H03为前提。
3. `HD-07..09` 是 canonical StrategyContext/orchestrator接线的共同先决项；单纯Decision producer测试不替代这些决定。
4. `HD-10..14` 分别关闭真实fill、finding owner、target、审核、调度的契约；在此之前只允许隔离pending persistence。
5. `HD-15..19` 独立覆盖执行环境/Phase F路径、UI读取权限、候选模型范围、Phase G production qualification 决策契约（`HD-19`）与Phase H handoff approver contract。

所有个体/owner均维持 `UNKNOWN`，除非后续出现签署的权威decision/contract。此登记册不是审批表。

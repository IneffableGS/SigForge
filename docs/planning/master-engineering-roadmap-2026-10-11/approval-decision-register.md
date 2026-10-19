# Approval Decision Register — Master Engineering Roadmap

> 审批材料（C2）。所有 `APPROVER`/`DECISION_TIME`/`RESULT`/`ARTIFACT` 字段在有权主体实际作出决定前一律 `UNKNOWN`。本登记册是待填写结构，不构成批准。每项决策独立记录；不得合并推定。
>
> 审计收敛修订（2026-10-12）：按独立审计发现新增 `PAD-13..PAD-24`（覆盖 HD-03/05/07/08/09/10/11/12/13/14/16/17），修正 SP-B2 错误交叉引用；PAD 总数 12→24。历史计数（如 271 untracked）为包生成时点值，签署任何审批时必须绑定当时实测 Git 基线。

| decision ID | 决策事项与适用范围 | 所需授权角色 | APPROVER（实际身份+授权依据） | 允许的决策选项 | 前置证据 | DECISION_TIME | RESULT | artifact 位置及完整性验证 | 撤销/失效/重新审批条件 | 下游 Gate / Sprint 影响 |
|---|---|---|---|---|---|---|---|---|---|---|
| `PAD-01` | 批准 Master Engineering Roadmap（Revision 3 + 验收记录）为工程规划基线；不授权执行 | 路线图治理有权主体（具名，`UNKNOWN`） | `UNKNOWN` | 批准 / 有条件批准（条件列明）/ 拒绝 | 本目录 Revision 1–3 全部文档 + 验收记录 + Git 基线 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN`（建议：本目录 `human-approval-record.md` 填写件 + 指纹） | 新 Revision/重大缺口/撤回声明触发重新审批 | 全部 Sprint 授权申请与后续治理 |
| `PAD-02` | Phase F 路径裁定与 superseding/exception artifact 签发机制（`HD-15a/b/c`） | 文档 41 与生产边界有权主体（`UNKNOWN`） | `UNKNOWN` | 现有链适配 / 专用 pilot 路径 / 签发 superseding decision / 维持阻断 | `docs/system-knowledge/41-…`、2026-09 路线图 Phase F、当前调用链证据 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN`（须可回读、绑定签发者/范围/窗口） | 范围外执行、撤回、超窗 | `G-17`→`G-18`→`G-19`→`G-07`/`G-08`；`DEV-14/15/16` |
| `PAD-03` | Phase G production qualification 决策契约（`HD-19`） | 生产 enablement 有权主体（`UNKNOWN`） | `UNKNOWN` | 批准契约（approver/流程/artifact schema）/ 修改后批准 / 拒绝 | `G-04`+`G-17` 关闭证据（当前均未关闭） | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 撤销/失效语义由契约定义 | `G-18`→`G-19` |
| `PAD-04` | Phase H Strategy Handoff approval 契约（`HD-18`） | Handoff 有权主体（`UNKNOWN`） | `UNKNOWN` | 批准契约 / 修改后批准 / 拒绝 | Phase G 退出证据 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 定义变更/撤销 | `G-19`→`G-07` 生产激活 |
| `PAD-05` | D8 执行准入集成边界（消费位置、invariant 快照入口）（`HD-04b`） | 架构边界 owner（`UNKNOWN`） | `UNKNOWN` | 批准接线边界 / 修改 / 拒绝 | D8 映射表 + evaluator/执行路径源码 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 架构变更 | `G-08` 实现关闭（DEV-12 接线） |
| `PAD-06` | `venue_valid` 谓词唯一权威归属（`HD-04c`） | venue readiness 权威 owner（`UNKNOWN`） | `UNKNOWN` | 指定权威与产出契约 / 拒绝现有候选 | D8 映射表第 8 行候选清单 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 权威变更 | `G-08`（未决前 fail-closed） |
| `PAD-07` | `runtime_readiness_valid` 真实状态组装者归属（`HD-04d`） | readiness/ops 权威 owner（`UNKNOWN`） | `UNKNOWN` | 指定组装者与事实来源 / 拒绝 | D8 映射表第 2 行；`small_live_readiness.py` 现状 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 权威变更 | `G-08`（未决前 fail-closed） |
| `PAD-08` | 各 Sprint 执行范围授权（逐 Sprint 独立） | 每项范围对应 owner（见矩阵） | `UNKNOWN` | 按矩阵授权 / 修改范围 / 拒绝 | `PAD-01` 结果 + 该 Sprint 前置 Gate | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 范围变更/前置失效 | 对应 DEV 节点与 Gate |
| `PAD-09` | testnet/venue/真实交易相关授权（paper/testnet/mainnet 各自独立） | 环境/资金有权主体（`UNKNOWN`） | `UNKNOWN` | 按环境授权 / 拒绝 | 环境批准框架（`HD-15a`）+ readiness 证据 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 随时撤回；任何违规即失效 | `G-10`/`G-17`/`DEV-14..16` |
| `PAD-10` | 首个研究 slice 授权（`HD-06a..e`） | Research/data approver（`UNKNOWN`） | `UNKNOWN` | 批准输入/窗口/root / 拒绝 | 非保护输入清单 + 授权记录 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 一次性授权，重复运行需重新批准 | `SP-A1`、`DEV-01..05` |
| `PAD-11` | WIP 归属与可改范围（`HD-01`） | 维护者（`UNKNOWN`） | `UNKNOWN` | 逐路径认领 / 指示处理 | 批准时实测 `git status` 清单（包生成时点 36 dirty + 271 untracked 为历史值，签署时以实测为准） | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 新 WIP 需追加认领 | `SP-00`、全部工程工作 |
| `PAD-12` | CI/依赖/治理策略（`HD-02`、`HD-04a`） | CI/test/architecture owner（`UNKNOWN`） | `UNKNOWN` | 批准策略 / 修改 / 拒绝 | CI 失败簇、治理违规边证据 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 策略变更 | `G-01`、`MS-00`、`SP-00` |
| `PAD-13` | 测试 fixture/公网集成测试分界与 universe 数据权威来源（`HD-03`） | CI/test owner + data source owner（`UNKNOWN`） | `UNKNOWN` | 离线化清单+integration lane 划分+universe 来源指定 / 修改 / 拒绝 | CI 失败簇与测试输入盘点 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN`（书面决定+范围清单+指纹） | 测试策略变更 | `G-01`、`DEV-00/02`、`SP-00` |
| `PAD-14` | P5 缺失链（2026-08-31..09-03）是否建立新的人类批准 day-0（`HD-05`） | Continuity owner/审批人（`UNKNOWN`） | `UNKNOWN` | 建立新 day-0（附可审计证明）/ 维持 FAIL_CLOSED / 拒绝 | P5 缺失链证据；不回填历史 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 新链证明缺陷即失效 | `G-01`、`DEV-00/24`、`SP-00` |
| `PAD-15` | StrategyContext 权威 Market snapshot provider 及 source/as-of/scope 契约（`HD-07`） | Market 数据 owner（`UNKNOWN`） | `UNKNOWN` | 指定 provider 与契约 / 修改 / 拒绝 | 现有候选输入盘点 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | provider/契约变更 | `G-06`、`DEV-09/10`、`SP-A3` |
| `PAD-16` | 权威 Risk snapshot provider 及账户/risk provenance 契约（`HD-08`） | Risk owner（`UNKNOWN`） | `UNKNOWN` | 指定 provider 与契约 / 修改 / 拒绝 | 现有 Risk 契约核对 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 契约变更 | `G-06`、`DEV-09/10/12`、`SP-A3/A4` |
| `PAD-17` | StrategyContext composition owner（协调 engine/producer/store 的独立入口）（`HD-09`） | 架构 owner（`UNKNOWN`） | `UNKNOWN` | 指定 composition root / 修改 / 拒绝 | A 方向已批准范围 + 现有组件清单 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 架构变更 | `G-06/G-07`、`DEV-09/10`、`SP-A3` |
| `PAD-18` | G-20 fill-source verifier 契约与权威设计（`HD-10`） | fill/ExecutionTruth 契约 owner（`UNKNOWN`） | `UNKNOWN` | 批准 verifier 契约 / 修改 / 拒绝 | D8 映射无涉；`economic_lifecycle`/boundary/store 现状证据 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 契约变更 | `G-20`→`G-12`、`DEV-16`、`SP-B2` |
| `PAD-19` | Economic EvaluationFinding/旧 Evaluation/Evolution 的 owner 与唯一 source of truth（`HD-11`） | Evaluation/数据 owner（`UNKNOWN`） | `UNKNOWN` | 指定 owner/stores/边界 / 修改 / 拒绝 | boundary/store 现状与 legacy 路径清单 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | owner 变更 | `G-12`、`DEV-18/19`、`SP-B2/B3` |
| `PAD-20` | Finding→hypothesis/unit/symbol/timeframe/bars/source 的权威 target resolver（`HD-12`） | Research mapping owner（`UNKNOWN`） | `UNKNOWN` | 指定 mapping 权威与 fingerprint / 修改 / 拒绝 | target basis 现状（UNVERIFIED） | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | mapping 变更 | `G-14`、`DEV-21`、`SP-B3` |
| `PAD-21` | EconomicFeedbackIntent 审核人身份/权限/记录契约（`HD-13`） | 治理/审批 owner（`UNKNOWN`） | `UNKNOWN` | 指定 reviewer 角色与记录 schema / 修改 / 拒绝 | B 方向逐条审核原则 + store 现状 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 角色变更 | `G-13`、`DEV-20/21`、`SP-B3` |
| `PAD-22` | ResearchIntent→canonical admission 的 scheduler/caller 归属与逐条释放授权（`HD-14`） | Research dispatch owner（`UNKNOWN`） | `UNKNOWN` | 指定 scheduler owner 与释放 token 语义 / 修改 / 拒绝 | scheduler 现状（无生产 caller） | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 调度变更 | `G-14`、`DEV-21`、`SP-B3` |
| `PAD-23` | canonical lifecycle read API/UI 的用户/scope/认证授权（`HD-16`） | API/security owner（`UNKNOWN`） | `UNKNOWN` | 批准 read DTO/scope/auth / 修改 / 拒绝 | 只读盘点 + UI 审计 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 权限扩大需重新批准 | `G-15`、`DEV-22/24`、`SP-UI1` |
| `PAD-24` | 模型评估范围/数据/许可/预算（`HD-17`） | 研究/法务/预算 owner（`UNKNOWN`） | `UNKNOWN` | 批准评估范围 / 修改 / 拒绝 | 外部参考快照 + 许可审查 | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | 范围/许可变更 | `G-16`、`DEV-23`、`SP-MODEL1` |


## 审批权限模型（Phase B，2026-10-12）

七类决策权相互独立；除非正式证据明确证明同一主体拥有相应全部权限，禁止将路线图批准、Sprint 范围授权与生产权限交给同一个默认审批角色。具体身份在有权主体自证前一律 `UNKNOWN`。

| 决策权类别 | 覆盖 PAD | 所需审批角色（类型） | 权限来源要求 | 允许批准 | 明确不包含 | 正式 artifact | 生效/撤销/失效 |
|---|---|---|---|---|---|---|---|
| 1. 工程规划基线批准权 | `PAD-01` | 路线图治理有权主体 | 书面治理授权/职位依据，须可核验 | 批准规划基线（含条件） | Sprint 执行、生产权限、Gate 关闭 | 填写件+SHA-256 | 即时生效；新 Revision/撤回失效 |
| 2. 架构与技术权威归属决定权 | `PAD-05/06/07/15/16/17/18/19/13` | 对应域 owner（架构/市场/风控/fill/评估） | 域所有权书面依据 | 指定唯一权威/契约 | 实现授权（另批）、生产权限 | 决定记录+契约文档 | 权威/契约变更即失效 |
| 3. Phase F 环境/路径/superseding 决策权 | `PAD-02/09` | 文档 41 与生产边界有权主体 | 生产边界治理授权 | 环境框架、路径裁定、签发 superseding artifact | alpha 解释、认证豁免、自动交易权限 | 可回读 decision artifact | 超窗/撤回/违规失效 |
| 4. Phase G Production Qualification 决策权 | `PAD-03` | 生产 enablement 有权主体 | 生产治理授权 | 批准 G-18 决策契约（非资格本身） | 绕过 `G-04`+`G-17` 证据 | qualification 契约 artifact | 按 `HD-19` 契约 |
| 5. Phase H Strategy Handoff 批准权 | `PAD-04` | Handoff 有权主体 | 生产治理授权 | 批准 handoff 契约（非 handoff 本身） | 与 Certification/Authority 自动等同 | approval artifact | 按 `HD-18` 契约 |
| 6. Sprint 执行范围授权权 | `PAD-08` 及各 Sprint 所需 PAD | 每项范围对应 owner | 范围对应域授权 | `AUTHORIZED_CONDITIONAL/READY`（逐 Sprint） | 前置 Gate 豁免、Frozen Zone 写入 | 范围授权记录 | 前置失效/范围变更失效 |
| 7. 生产相关行为独立授权权 | `PAD-09`（+`PAD-14` 连续性） | 环境/资金/连续性有权主体 | 资金与风控治理授权 | 按环境/行为逐项授权 | mainnet 自动交易（无逐单 HITL 框架前） | 环境授权 artifact | 随时撤回；违规即失效 |
完整性验证方式（所有未来 artifact 通用）：文件 SHA-256 记录于审批记录；读取时与记录比对；任何不一致即失效并触发重新审批。

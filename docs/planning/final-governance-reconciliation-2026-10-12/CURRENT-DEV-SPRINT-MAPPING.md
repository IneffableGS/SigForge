# Current DEV → Sprint Mapping — 全量节点映射与下一步（2026-10-12）

> 数据源：`development-node-registry.md`（25 节点）、`milestone-and-gate-registry.md`（Gate 状态）、`execution-scope-authorization-matrix.md`（授权状态）、`approval-decision-register.md`（HD→PAD）。Gate 状态为当前注册表值；授权状态全部 `NOT_AUTHORIZED`（无任何已签 PAD）。前置 DEV 列为注册表原样引用（含下游说明截断）。

## 1. 全量映射表（DEV → 前置 → HD/PAD → Gate → Sprint → 授权）

| DEV | 标题 | 状态 | MS | 前置 DEV | HD/PAD | Gate(状态) | 主Sprint | 授权 | HD 未决摘要 |
|---|---|---|---|---|---|---|---|---|---|
| DEV-00 | — CI / dependency / governance reproducibili | BLOCKED | MS-00 | HD-01..05 (scope only) → DEV-01..24 integration/release evid | PAD-11 | G-01[`BLOCKED/AUDIT_REPORTED`；CI/依赖/架构owner决策 `HD-02..0] | SP-00 | `NOT_AUTHORIZED` | `HD-01..05` for paths/CI decisions used |
| DEV-01 | — ResearchIntent / ResearchUnit / requiremen | PARTIAL | MS-01 | HD-06 → DEV-02 | PAD-10 | G-02[`HUMAN_DECISION_REQUIRED`；Research/data approver `] | SP-A1 | `NOT_AUTHORIZED` | `HD-06` |
| DEV-02 | — Data source / Dataset / closed-candle / PI | PARTIAL | MS-01 | DEV-01 → DEV-03/04/05 | PAD-10、PAD-13 | G-02[`HUMAN_DECISION_REQUIRED`；Research/data approver `]; G-03[`NOT_PASSED`；依赖 `DEV-01..05`] | SP-A1 | `NOT_AUTHORIZED` | `HD-03`, `HD-06` |
| DEV-03 | — Replay / measurement reproducibility | IMPLEMENTED_NOT_RUN | MS-01 | DEV-01/02 → DEV-04/05 | PAD-10 | G-03[`NOT_PASSED`；依赖 `DEV-01..05`] | SP-A1 | `NOT_AUTHORIZED` | `HD-06` for any new run |
| DEV-04 | — Evidence / EvidenceIdentity / AlphaEvidenc | PARTIAL | MS-01 | DEV-03 → DEV-05/06/07/10 | PAD-10、PAD-11 | G-03[`NOT_PASSED`；依赖 `DEV-01..05`]; G-04[`NOT_PASSED`；无当前合法输入/有效人类决定] | SP-A1 | `NOT_AUTHORIZED` | `HD-01`, `HD-06` for WIP/input |
| DEV-05 | — Claim / Qualification / verdict propagatio | IMPLEMENTED_NOT_RUN | MS-01 | DEV-04 → DEV-06 | PAD-10 | G-03[`NOT_PASSED`；依赖 `DEV-01..05`] | SP-A1 | `NOT_AUTHORIZED` | `HD-06` for new research |
| DEV-06 | — Qualification → Candidate / EvidencePackag | IMPLEMENTED_NOT_RUN | MS-02 | DEV-05 → DEV-07/08/10 | — | G-04[`NOT_PASSED`；无当前合法输入/有效人类决定] | SP-A2 | `NOT_AUTHORIZED` | None beyond the approved upstream qualification |
| DEV-07 | — Candidate → CertificationDecision | IMPLEMENTED_NOT_RUN | MS-02 | DEV-06 → DEV-08/10 | — | G-04[`NOT_PASSED`；无当前合法输入/有效人类决定] | SP-A2 | `NOT_AUTHORIZED` | None beyond the existing certification gate and upstream evidence |
| DEV-08 | — Production Strategy Authority grant and li | BLOCKED | MS-02 | DEV-06/07 + HD-01 → DEV-10/11 | PAD-11 | G-05[`NOT_PASSED`；authority owner/record需批准；不得自动创建] | SP-A2 | `NOT_AUTHORIZED` | `HD-01`; human Authority grant remains required by contract |
| DEV-09 | — Authoritative Market snapshot provider and | HUMAN_DECISION_REQUIRED | MS-03 | DEV-08 + HD-07/08/09 → DEV-10/11 | PAD-15、PAD-17 | G-06[`HUMAN_DECISION_REQUIRED`；Market `HD-07`、Risk `HD-] | SP-A3 | `NOT_AUTHORIZED` | `HD-07`, `HD-09` |
| DEV-10 | — Independent canonical StrategyDecision orc | BLOCKED | MS-03 | DEV-04/08/09 + HD-01/07/08/09 → DEV-11/12 | PAD-04、PAD-11、PAD-15、PAD-16、PAD-17 | G-07[`BLOCKED`；无生产caller/provider/Handoff；隔离集成测试不能关闭生产激]; G-19[approval artifact 与被绑定实体回读比对] | SP-A3 | `NOT_AUTHORIZED` | `HD-01`, `HD-07`, `HD-08`, `HD-09`, `HD-18` |
| DEV-11 | — Persisted Decision ID → canonical TradeInt | PARTIAL | MS-03 | DEV-10 → DEV-12/13 | PAD-02、PAD-02/09、PAD-04、PAD-09 | G-07[`BLOCKED`；无生产caller/provider/Handoff；隔离集成测试不能关闭生产激]; G-08[接线集成测试 + 拒绝点审计；evaluator 单测不计数]; G-09[隔离仿真 E2E + 负向 ID 测试；legacy-only 测试不计数] | SP-A3 | `NOT_AUTHORIZED` | Persisted Decision ID compatibility is fixed (user-approved A directio |
| DEV-12 | — Policy / Risk / HITL / C07-C08 / attempt a | PARTIAL | MS-04 | DEV-11 → DEV-13/14 | PAD-02、PAD-02/09、PAD-05、PAD-06、PAD-07、PAD-09 | G-08[接线集成测试 + 拒绝点审计；evaluator 单测不计数] | SP-A4 | `NOT_AUTHORIZED` | `HD-15` for any runtime execution scenario; integration-boundary appro |
| DEV-13 | — Unique OMS path and isolated paper/simulat | IMPLEMENTED_NOT_RUN | MS-04 | DEV-10/11/12 → DEV-14 | PAD-02、PAD-02/09、PAD-09 | G-09[隔离仿真 E2E + 负向 ID 测试；legacy-only 测试不计数] | SP-A4 | `NOT_AUTHORIZED` | `HD-15` for the isolated simulation scope |
| DEV-14 | — Venue readiness / Binance lifecycle / test | HUMAN_DECISION_REQUIRED | MS-05 | DEV-12/13 + HD-15 → DEV-15/16 | PAD-02、PAD-02/09、PAD-09 | G-10[startup 拒绝测试 + 获准环境预检记录]; G-17[独立证据核验（逐单 HITL、TCA、reconciliation）] | UNSCHEDULED | NOT_AUTHORIZED | `HD-15` |
| DEV-15 | — Execution Truth / OMS-to-venue reconciliat | PARTIAL | MS-05 | DEV-14 → DEV-16 | PAD-02、PAD-02/09、PAD-09、PAD-18 | G-11[`NOT_RUN`；依赖已批准 `DEV-14/15`]; G-17[独立证据核验（逐单 HITL、TCA、reconciliation）]; G-18[逐项核验 + 决策 artifact 回读] | UNSCHEDULED | NOT_AUTHORIZED | `HD-10`, `HD-15` |
| DEV-16 | — Authoritative fill-source verification + f | IMPLEMENTED_NOT_RUN | MS-06 | DEV-15 + HD-10 → DEV-17/18/19 | PAD-02、PAD-02/09、PAD-09、PAD-18 | G-11[`NOT_RUN`；依赖已批准 `DEV-14/15`]; G-20[verifier 独立测试 + 另行获准的真实 fill 证据（分层）]; G-12[`BLOCKED/PARTIAL`：untracked store WIP与结构测试不含权威来源验证] | UNSCHEDULED | NOT_AUTHORIZED | `HD-10` (verifier contract, authority design and implementation-owners |
| DEV-17 | — Exact EconomicSample content snapshot iden | PARTIAL | MS-06 | Existing EconomicSample contract + HD-01 (WIP scope) → DEV-18 | PAD-11、PAD-18 | G-12[`BLOCKED/PARTIAL`：untracked store WIP与结构测试不含权威来源验证] | SP-B1 | `NOT_AUTHORIZED` | `HD-01` for WIP acceptance; `HD-10` before production sample use |
| DEV-18 | — Finding / pending Intent typed persistence | PARTIAL | MS-07 | DEV-17 → DEV-19/20 | PAD-11、PAD-18 | G-12[`BLOCKED/PARTIAL`：untracked store WIP与结构测试不含权威来源验证] | SP-B1 | `NOT_AUTHORIZED` | `HD-01` for WIP/test scope; `HD-10/11` before production integration |
| DEV-19 | — EvaluationFinding owner and canonical sour | PARTIAL | MS-06 | DEV-16/18 + HD-11 → DEV-20 | PAD-19 | G-12[`BLOCKED/PARTIAL`：untracked store WIP与结构测试不含权威来源验证] | UNSCHEDULED | NOT_AUTHORIZED | `HD-11` |
| DEV-20 | — Human review identity, authorization and r | HUMAN_DECISION_REQUIRED | MS-07 | DEV-18 + HD-13 → DEV-21 | PAD-21 | G-13[`HUMAN_DECISION_REQUIRED`；`HD-13`] | UNSCHEDULED | NOT_AUTHORIZED | `HD-13` |
| DEV-21 | — Explicit target resolution → canonical Res | HUMAN_DECISION_REQUIRED | MS-07 | DEV-19/20 + HD-12/14 → DEV-01 of next authorized generation | PAD-20、PAD-22 | G-14[`HUMAN_DECISION_REQUIRED`；`HD-12/14`] | UNSCHEDULED | NOT_AUTHORIZED | `HD-12`, `HD-14` |
| DEV-22 | — Canonical read-only lifecycle API/UI | PARTIAL | MS-08 | DEV-05/08/11/15 + HD-16 → read-only status projection | PAD-23 | G-15[`HUMAN_DECISION_REQUIRED`；API/security owner `HD-1] | SP-UI1 | `NOT_AUTHORIZED` | `HD-16` |
| DEV-23 | — Offline model/product-reference evaluation | DEFERRED | MS-08 | DEV-01..04 + HD-17 → research-only model evaluation | PAD-24 | G-16[`DEFERRED/HUMAN_DECISION_REQUIRED`；`HD-17`] | UNSCHEDULED | NOT_AUTHORIZED | `HD-17` |
| DEV-24 | — Cross-cutting auditability, API security a | PARTIAL | MS-00 | Cross-cutting control for DEV-00/11..23; no implicit prerequ | PAD-02、PAD-02/09、PAD-09 | G-01[`BLOCKED/AUDIT_REPORTED`；CI/依赖/架构owner决策 `HD-02..0]; G-08[接线集成测试 + 拒绝点审计；evaluator 单测不计数]; G-11[`NOT_RUN`；依赖已批准 `DEV-14/15`]; G-15[`HUMAN_DECISION_REQUIRED`；API/security owner `HD-1] | SP-00 | `NOT_AUTHORIZED` | `HD-04` and applicable API/execution decisions `HD-15/16` |

## 2. 结构一致性核验结果

- **无 Sprint 映射的节点：0**（25/25 均有 primary Sprint）。
- **无对应 DEV 的 Sprint：0**（10/10 Sprint 均由 DEV 节点构成，含跨 Sprint 支撑 DEV-18/19 的主/支撑区分）。
- **Sprint 映射与依赖图不一致：0**（SP-00 首位；SP-A1→A4 与 DAG 顺序一致；SP-B1 独立前置；SP-B2/B3 与 UNSCHEDULED 语义一致）。
- **未完成前置却被排为可执行：0**（无任何 Sprint 处于 AUTHORIZED 状态）。
- **一个决策被多个 PAD 重复覆盖：0**（F1 修正后：HD-03→PAD-13 唯一、HD-05→PAD-14 唯一；HD-15a 的框架裁定 PAD-02 与环境实际授权 PAD-09 为有意多对一，权限模型已定义边界）。
- **路线图排序被解释为执行授权：0**（全部 NOT_AUTHORIZED）。

## 3. Gate 状态速览（当前注册表值，本轮未关闭任何 Gate）

G-00 PARTIAL；G-01 BLOCKED；G-02 HD_REQ；G-03 NOT_PASSED；G-04 NOT_PASSED（Phase E）；G-05 NOT_PASSED；G-06 HD_REQ；G-07 BLOCKED（Phase I 激活，须 G-19 先过）；G-08 BLOCKED（D8 caller 未实现 + HD-04b/c/d 未决）；G-09 NOT_RUN/BLOCKED；G-10 HD_REQ；G-11 NOT_RUN；G-12 BLOCKED/PARTIAL（先 G-20）；G-13/14 HD_REQ；G-15 HD_REQ；G-16 DEFERRED/HD_REQ；G-17 BLOCKED/HD_REQ（Phase F）；G-18 BLOCKED/HD_REQ（HD-19 未决）；G-19 HD_REQ（HD-18 未决）；G-20 BLOCKED（fill verifier 未实现，先于 G-12）。

## 4. 下一步结论

**A. 下一项治理动作：** 有权主体填写 `human-decision-packet.md`（D-01..D-33）。最先解除阻塞的是 D-01（路线图批准）与 D-09（HD-01 WIP 归属）及 D-10/D-11/D-12/D-13（HD-02/03/04a/05，PAD-12/13/14）——它们直接解锁 `SP-00`。依据：SP-00 是唯一无代码前置、仅缺人类决定与 CI 复跑证据的 Sprint。

**B. 下一候选开发节点：** `DEV-00` + `DEV-24`（Sprint `SP-00`）。前置：仅 HD-01..05（PAD-11/12/13/14）+ 同 SHA CI/依赖审计/Governance 证据产出；无代码前置依赖。尚缺：4 个 PAD 的有权主体决定；CI 远端最新状态 UNKNOWN（历史失败为 2026-10-10 AUDIT_REPORTED）。

**C. 下一获授权实施节点：**

`NO_AUTHORIZED_IMPLEMENTATION_NODE`

（无任何已签 PAD；全部 10 个 Sprint NOT_AUTHORIZED；该结论在 PAD-11..14 等获得真实签署前持续成立。）

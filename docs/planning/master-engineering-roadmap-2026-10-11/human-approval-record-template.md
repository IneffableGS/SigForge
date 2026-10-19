# Human Approval Record — TEMPLATE（未填写不构成批准）

> 本模板供有权主体填写。任何字段未被有权主体实际填写并确认前，本文件及其副本均不构成批准证据。填写完成后建议以不可变方式归档并记录 SHA-256。

```
ROADMAP_APPROVAL_STATUS:            [ APPROVED / APPROVED_WITH_CONDITIONS / REJECTED — 勾选其一 ]
APPROVER_IDENTITY:                  [ 姓名/角色/账户标识 ]
AUTHORITY_BASIS:                    [ 授权来源：职位/委托/治理决议编号 ]
APPROVED_REVISION:                  [ Master Engineering Roadmap Revision 3（含验收记录），HEAD 139eef6ea6acc46680540503c587b11ab99b99c9 或实际基线 ]
APPROVED_SCOPE:                     [ 逐项列出：如“仅批准为工程规划基线” ]
EXCLUDED_SCOPE:                     [ 逐项列出：如“一切 Sprint 执行、一切 venue/交易、Frozen Zone” ]
SPRINTS_AUTHORIZED:                 [ 逐 Sprint 列出或 NONE — 路线图批准不自动授权 Sprint ]
GATES_REQUIRED_BEFORE_EXECUTION:    [ 逐项列出：如 SP-A4 前须 G-08 证据 + PAD-05/06/07 ]
PRODUCTION_ACTIONS_EXPLICITLY_ALLOWED:   [ 默认 NONE；逐项列出方有效 ]
PRODUCTION_ACTIONS_EXPLICITLY_FORBIDDEN: [ 逐项列出：如一切真实订单、一切 venue 写操作 ]
APPROVAL_TIMESTAMP:                 [ UTC 时间戳 ]
REVOCATION_OR_EXPIRY:               [ 撤销方式/有效期/重新审批条件 ]
AUDIT_ARTIFACT_REFERENCE:           [ 本记录存储位置 + SHA-256 + 关联登记册条目（PAD-xx） ]
```

## 填写与验证规则

1. 每个字段必须由 `APPROVER_IDENTITY` 所指主体或其书面委托人填写；代理填写须附委托凭据。
2. `APPROVED_SCOPE`/`SPRINTS_AUTHORIZED`/`PRODUCTION_ACTIONS_EXPLICITLY_ALLOWED` 采用枚举制：未列明即未授权。
3. 本记录与 `approval-decision-register.md` 的对应 `PAD-xx` 条目互相引用；登记册中相应 `RESULT` 由有权主体回填。
4. 撤销：按 `REVOCATION_OR_EXPIRY` 执行；撤销后本记录失效，但作为历史工件保留。
5. 未满足以上任何一条的记录，验收时按 `UNKNOWN`/无效处理，不得计入批准凭据。

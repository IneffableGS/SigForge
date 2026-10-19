# Human Decision Packet — 统一人类决策包（待有权主体填写）

> 本包是唯一的一次性决策入口。以下所有决定均未作出：`APPROVER`/`RESULT` 全部 `UNKNOWN`；默认安全状态 = 不授权、不关闭 Gate、不解除阻断。
>
> 当前治理状态：`PENDING_HUMAN_AUTHORIZATION`；路线图：`DRAFT — NOT APPROVED FOR EXECUTION`。本包未被有权主体填写并确认前不构成任何批准。填写方式：对每行 DECISION 列填入选项编号（或拒绝），并在文末身份区填写审批人身份与权限依据。逐项证据见 `human-decision-register.md`、`approval-decision-register.md`、`milestone-and-gate-registry.md`。

## 0. 审批人身份区（必须先填）

```
审批人身份/角色：
权限依据（职位/委托/治理决议编号）：
可签署的 PAD 范围（如：仅 PAD-01；或全部）：
基线确认（签署时实测 HEAD）：
```

## 1. 路线图整体批准

| 编号 | 事项 | 选项 | 不决定时的安全状态 |
|---|---|---|---|
| D-01 | 批准 Master Engineering Roadmap（Revision 3+验收记录）为工程规划基线 | 1 批准 / 2 有条件批准（列条件）/ 3 拒绝 | `DRAFT — NOT APPROVED FOR EXECUTION` 保持 |

## 2. 阻断性架构与治理决策（未决则对应 Gate 持续 BLOCKED）

| 编号 | PAD | HD | 决策问题 | 选项 | 影响（Gate/Sprint） |
|---|---|---|---|---|---|
| D-02 | PAD-02 | HD-15a/b/c | Phase F 环境批准、执行路径裁定、superseding 签发机制 | 现有链适配 / 专用 pilot 路径 / 签发 superseding / 维持阻断 | G-17 及 F/G/H/I 全链 |
| D-03 | PAD-03 | HD-19 | G-18 决策 owner/流程/artifact schema | 批准契约 / 修改 / 拒绝 | G-18→G-19 |
| D-04 | PAD-04 | HD-18 | Phase H handoff 审批主体与审计契约 | 批准 / 修改 / 拒绝 | G-19→G-07 |
| D-05 | PAD-05 | HD-04b | D8 集成边界与 verdict 消费位置 | 批准 / 修改 / 拒绝 | G-08（DEV-12 接线） |
| D-06 | PAD-06 | HD-04c | `venue_valid` 唯一权威归属 | 指定权威 / 拒绝候选 | G-08（fail-closed 保持） |
| D-07 | PAD-07 | HD-04d | readiness 真实状态组装者归属 | 指定组装者 / 拒绝 | G-08（fail-closed 保持） |

## 3. 其余治理与架构决策（未决时默认安全状态）

| 编号 | PAD | HD | 决策问题 | 影响 |
|---|---|---|---|---|
| D-08 | PAD-10 | HD-06a..e | 首个研究 slice 授权 | SP-A1 / G-02/03 |
| D-09 | PAD-11 | HD-01 | WIP 归属与可改范围 | 全部工程工作 |
| D-10 | PAD-12 | HD-02 | 依赖 lock/更新策略 | G-01/MS-00 |
| D-11 | PAD-13 | HD-03 | fixture/公网测试分界 + universe 来源 | G-01/DEV-00/02 |
| D-12 | PAD-14 | HD-05 | P5 day-0 是否建立 | G-01/DEV-00/24 |
| D-13 | PAD-12 | HD-04a | governance BLOCK 违规边 owner | G-01 |
| D-14 | PAD-15 | HD-07 | Market snapshot provider | G-06/SP-A3 |
| D-15 | PAD-16 | HD-08 | Risk snapshot provider | G-06/SP-A3/A4 |
| D-16 | PAD-17 | HD-09 | StrategyContext composition owner | G-06/07/SP-A3 |
| D-17 | PAD-18 | HD-10 | G-20 fill-source verifier 契约 | G-20→G-12/SP-B2 |
| D-18 | PAD-19 | HD-11 | EvaluationFinding owner | G-12/SP-B2/B3 |
| D-19 | PAD-20 | HD-12 | target resolver 权威 | G-14/SP-B3 |
| D-20 | PAD-21 | HD-13 | 审核人身份/记录契约 | G-13/SP-B3 |
| D-21 | PAD-22 | HD-14 | scheduler/caller 归属 | G-14/SP-B3 |
| D-22 | PAD-23 | HD-16 | read API/UI 认证授权 | G-15/SP-UI1 |
| D-23 | PAD-24 | HD-17 | 模型评估范围/许可/预算 | G-16/SP-MODEL1 |

## 4. 全部 10 个 Sprint 的范围授权选项

每项独立决定；`AUTHORIZED_CONDITIONAL`/`AUTHORIZED_READY` 不等于立即启动，启动须后续明确执行指令。当前全部 `NOT_AUTHORIZED`。

| 编号 | Sprint | 当前状态 | 选项 | 授权后仍须满足的启动前置 |
|---|---|---|---|---|
| D-24 | SP-00 | NOT_AUTHORIZED | 1 AUTHORIZED_CONDITIONAL / 2 READY / 3 NOT_AUTHORIZED / 4 BLOCKED | PAD-11/12(13/14) 决定 |
| D-25 | SP-A1 | NOT_AUTHORIZED | 同上 | D-08 决定 + 合格输入 |
| D-26 | SP-A2 | NOT_AUTHORIZED | 同上 | SP-A1 合格输出 + WIP 边界批准 |
| D-27 | SP-A3 | NOT_AUTHORIZED | 同上 | D-14/15/16 决定 |
| D-28 | SP-A4 | NOT_AUTHORIZED | 同上 | D-05/06/07 + 隔离范围批准（G-08 证据） |
| D-29 | SP-B1 | NOT_AUTHORIZED | 同上 | D-09 WIP 认领 |
| D-30 | SP-B2 | NOT_AUTHORIZED | 同上 | D-17/18 + PAD-09 环境 + 独立 venue 授权 |
| D-31 | SP-B3 | NOT_AUTHORIZED | 同上 | D-19/20/21 + B2 Finding |
| D-32 | SP-UI1 | NOT_AUTHORIZED | 同上 | D-22 |
| D-33 | SP-MODEL1 | NOT_AUTHORIZED | 同上 | D-23 |

## 5. 全局明确排除项（任何决定均不改变）

- 本决策包不含：research run、采集、推理、服务启动、testnet/venue 访问、真实交易、Frozen Zone 写入、历史工件改写。
- 批准规划基线不关闭任何 Gate；Sprint 授权不等于生产权限；TCA/pilot 不是 alpha 证据。
- 生产相关行为须 PAD-09 及相应独立授权逐项签署。

## 6. 决定的影响映射（摘要）

- D-02 未决 → Phase F 及其后全部生产阶段无法启动（治理线终止于 G-17 前）。
- D-03/D-04 未决 → 即使 G-17 解决，G-18/G-19 仍无法关闭。
- D-05/06/07 未决 → D8 接线不可实现，G-08 永久 fail-closed。
- D-08..D-23 未决 → 对应 Sprint 保持 NOT_AUTHORIZED。
- 拒绝任何项 → 该项保持默认安全状态；不影响其他独立项。

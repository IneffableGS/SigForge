> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Human Decision Package — 集中审批包(2026-10-13)

> 全部状态 = NEEDS HUMAN DECISION。签署载体:`hd-07-08-09-signoff-and-semantics-2026-10-13/FORMAL-SIGNOFF-DRAFTS.md`。

## P0(可能破坏核心权威边界)

| ID | 决策 | 当前证据 | 候选 | 推荐 | 解锁 | 不决定后果 | 状态 |
|---|---|---|---|---|---|---|---|
| P0-1 | HD-07/08/09 签署 | 实现完成,153 测试 | 批准/有条件/拒绝 | 批准 | DEV-09/10 | 主线停滞 | NEEDS HUMAN DECISION |
| P0-2 | HD-04b/c/d D8 权威归属 | D8 消费点已接线;venue_valid/run_venue_readiness 已识别 | 指定权威 | 指定 | DEV-12 | G-08 永久 BLOCKED | NEEDS HUMAN DECISION |

## P1(阻塞关键路径)

| ID | 决策 | 解锁 | 状态 |
|---|---|---|---|
| P1-1 | HD-01 WIP 归属 | 全部工程 | NEEDS HUMAN DECISION |
| P1-2 | HD-06 研究 slice | SP-A1 | NEEDS HUMAN DECISION |
| P1-3 | HD-10 G-20 verifier 契约 | DEV-16 | NEEDS HUMAN DECISION |
| P1-4 | HD-15 隔离仿真范围 | DEV-13 | NEEDS HUMAN DECISION |
| P1-5 | HD-18 Handoff 契约 | G-19 | NEEDS HUMAN DECISION |

## P2

| ID | 决策 | 解锁 |
|---|---|---|
| P2-1 | HD-02/03/04a/05 CI/治理策略 | DEV-00/SP-00 |
| P2-2 | HD-11 Evaluation owner | DEV-19 |
| P2-3 | HD-12/13/14 target/review/scheduler | DEV-20/21 |
| P2-4 | HD-16 UI auth | DEV-22 |

## P3

| ID | 决策 | 解锁 |
|---|---|---|
| P3-1 | HD-17 模型评估 | DEV-23 |

## 每项批准后仍保留的门槛

- 签署≠Gate 关闭:各 Gate 依自身验收证据独立关闭;
- HD-07/08/09 签署≠production caller 激活;
- E2 批准≠真实交易授权;
- HD-06 批准≠研究运行(需单独执行指令)。

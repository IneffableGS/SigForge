> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Complete DEV Dependency Review — 25 项决策级审计(2026-10-13)

图例:🔒 CONFIRMED HARD BLOCKER / 🔶 PARTIAL BLOCKER / ⏳ POSSIBLY STALE / ❓ UNKNOWN / ⚪ POTENTIALLY UNNECESSARY

## 1. DEV-00..08 与 HD-01..06 的依赖合理性

| DEV | 依赖 | 分类 | 判定 |
|---|---|---|---|
| DEV-00 | HD-01(WIP 归属)、HD-02(lock)、HD-03(fixture/网络)、HD-04a(governance 边)、HD-05(P5 day-0) | 🔒×5 均为签署型 | **合理**:CI 修复需知道可改范围与依赖策略;HD-05 独立可延 |
| DEV-01..05 | HD-06(研究 slice 一次性授权) | 🔒 | **合理**:研究运行需显式范围;HD-06 内部可拆分(hypothesis/source/lock/root/授权五子项——HD-06a..e 已在决策包建议) |
| DEV-06/07 | 上游合格输入(G-03/04) | 🔒 | 合理:认证链不可跳过 |
| DEV-08 | HD-01 + 上游 grant 人类过程 | 🔒 | 合理:grant 属 Human Gate |

**上游影响最大的决策:HD-06(解锁 DEV-01..05 全链)+ HD-01(解锁全部工程工作)+ HD-04a(治理边界)。**

## 2. DEV-09..11 差距分析

| 维度 | 已达成 | 差距 |
|---|---|---|
| 隔离集成 | 正向全通 + 拒绝路径 153 套件 | 真实 provider 数据流(HD-07/08 签署) |
| 正式授权 | A 方向授权(实现层) | HD-07/08/09 正式签署(意向已表达) |
| 真实来源 | 无(C 级需真实研究证据) | 研究线(≥50 样本) |
| Gate | 实现增强 | G-06(Risk 半边 HD-08)、G-08(D8)、G-09(运行时) |

**DEV-12 合同决策需求(P1):** ① D8 消费点位置(HD-04b);② venue_valid 权威(HD-04c);③ readiness 组装者(HD-04d);④ Policy/Risk/HITL 均已实现且 fail-closed(production_auto_confirm_forbidden/_PRODUCTION_MODES/C07 gate)——**缺的是 D8 verdict 的生产消费与三权威指定**。

## 3. DEV-13..15 分阶段准备(按安全边界)

- 阶段 1(现在可做):HD-15 范围裁决材料;隔离 OMS 仿真设计(不执行);
- 阶段 2(批准后):隔离仿真执行(G-09 证据);
- 阶段 3(venue 授权后):DEV-14/15 真实 lifecycle;
- **不可合并:** 模拟与真实执行必须分 Gate。

## 4. DEV-16..21 真实依赖链

G-20(verifier,HD-10 契约)→ G-12(EconomicSample)→ DEV-19(Evaluation owner,HD-11)→ DEV-20(reviewer,HD-13)→ DEV-21(mapping/scheduler,HD-12/14)→ Research[n+1]。**全部为签署型阻塞,无技术硬阻塞**(SP-B1 已验证持久化层)。

## 5. DEV-22/23

- DEV-22:需 HD-16(API auth/scope)——合同须先稳定:read DTO 与状态权威;
- DEV-23:需 HD-17(许可/数据/baseline)——baseline 依赖研究线。

## 6. DEV-24

横切复验(审计/恢复/可观测/无绕过);范围与责任在登记表清晰;随各里程碑执行。

## 7. 依赖分类总表(依赖标记)

- CONFIRMED HARD:DEV-01..08←HD-01..06;DEV-09/10←HD-07/08/09 签署;DEV-12←HD-04b/c/d;DEV-16←HD-10;DEV-19..21←HD-11..14;DEV-22←HD-16;DEV-23←HD-17;G-19←HD-18+G-18;
- PARTIAL:DEV-13(HD-15 范围可先裁)、DEV-14(venue 授权可先行)、DEV-22(DTO 可先设计);
- POSSIBLY STALE:**DEV-09 对"真实 provider 未定"的阻塞在 R1/total 语义裁决后仅剩数据接入(非设计阻塞)**;
- POTENTIALLY UNNECESSARY:**DEV-08 的 HD-01 依赖在 grant 流程层面可部分拆分**(grant 语义实现已完成,仅授权记录待签);
- UNKNOWN:CI 远端现状;真实研究证据可用性。

## 8. 可拆分的非阻塞工作

- HD-06 五子项可独立预研(不运行);
- DEV-12 的 D8 接线**设计**可先行(实现待裁决);
- DEV-22 read DTO 设计可先行;
- DEV-16 verifier 契约设计(HD-10 签署的前置材料)可先行。

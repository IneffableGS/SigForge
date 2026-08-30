# SigForge Current Technical Direction v2（Post-M2 Re-baseline）

* 日期：2026-08-30（UTC）
* 状态：**DRAFT（本轮创建；经人工 review/批准后生效为 Current Direction）**
* 性质：**Current Technical Direction / North Star（v2）**。不是 Master
  Execution Guide 的替代或扩写；不是 Roadmap/Sprint Plan；不是 backlog；不是
  implementation plan；不是历史决策日志。
* Supersession：本文件 **supersedes** `2026-08-30-sigforge-current-technical-direction.md`
  的 **Current Direction / North Star role**；旧 CTD 作为 **historical decision
  record** 保留（不修改、不删除、不重写）。
* 生效边界：不构成任何 acquisition / canonical / prereg / Discovery / OOS /
  真实交易 / live drill / push/PR / 新 Research Unit 授权。

---

## 1. Executive Direction

* **当前阶段**：Production Readiness 主线（P5 连续性收口 + Post-P5 Readiness）；
  Research Plane 休眠（无 active Research Unit，11 个已关闭，含 M2）；
  Evidence Plane 已建成（Track 3 COMPLETE）作为横切使能。
* **Production Mainline**：P5 日检 → 独立 verifier → Post-P5 Production
  Readiness Audit → Production Readiness Decision →（无候选：Handoff 休眠；
  有候选：M4/R4–R7）→ Human Live Authorization。
* **Research Plane**：休眠；任何新 Research Unit 必须经 Research Capability
  Admission Gate（Proposal → Feasibility → Contract → Contract Gate →
  Preregistration → Discovery → Robustness → Replication → Certification →
  Candidate / Close / Reject / Block）。M2 为 precedent，不是继续对象。
* **Evidence Plane**：共享 evidence 工具、独立 verifier、L0–L5 模型、
  provenance/fingerprint（Track 3 COMPLETE）；横切服务于 Production 与
  Research。
* **当前 North Star**：状态 + Gate 驱动（非阶段编号驱动）；Research failure
  MUST NOT block Production；`CERTIFIED_CANDIDATE` 是 Production Handoff 的
  唯一上游资格。

## 2. Current System Reality（2026-08-30 快照）

| 项 | 状态 | 证据 |
| --- | --- | --- |
| P5 | `P5_IN_PROGRESS`；day-0 `2026-08-28T14:43:25Z`；qualifying [08-28,08-29]；pending [08-30..09-03]；target 09-04 | `docs/audits/2026-08-28-p5-continuity/p5_continuity_state.json` |
| Production Hardening | COMPLETE（TCA close-fee、restart/recovery、alerting、preflight 覆盖、credential isolation） | `docs/audits/2026-08-30-track1-execution-checkpoint/` |
| Post-P5 Readiness | `INCOMPLETE`（2/7 qualifying） | `docs/audits/2026-08-30-post-p5-production-readiness-audit/audit.json` |
| Track 3 / Evidence Platform | COMPLETE（shared evidence、independent verifier、L0–L5、OI/basis infra-only） | `docs/audits/2026-08-30-track3-execution-checkpoint/` |
| Research Units | 11 个 CLOSED/REJECTED（R3、R4、wave2c、SOL-6h、H-XSEC×2、H-FUNDREV、H-VOLX、H-LIQX、H-OFLOW、M2） | Master Guide §1 + `m2-approved-closure` |
| M2 | `BLOCKED / FAIL-CLOSED`（正式收口）；M2' 未创建 | `docs/audits/2026-08-30-m2-approved-closure/` |
| Candidate | `CERTIFIED_CANDIDATE = NONE`（合法状态，非 failure） | Master Guide §1 |
| Production eligibility | `REAL_TRADING_ELIGIBLE = FALSE` | Master Guide §1 |
| Live | 无真实交易；live 授权未发生 | 治理链 |

## 3. Architectural Principles

1. **Research capability failure MUST NOT block Production Mainline**（除非
   Master Guide 明确硬依赖）。
2. **`CERTIFIED_CANDIDATE` 是 Production Handoff 的唯一上游资格**。
3. **Research Plane 与 Production Plane 解耦**（P5 与 Research 互相隔离）。
4. **Evidence / Contract / Gate 是横切治理能力**（Evidence Plane 横切）。
5. **Fail-closed**：任何无法证明/无法调和 → `UNKNOWN / UNRESOLVED /
   FAIL-CLOSED`。
6. **L0–L5 不可越级**：L2 ≠ L3 ≠ L4；基本不变量不是完整性证据。
7. **Frozen Governance 优先**：Master Guide / Frozen Zone 不随 re-baseline
   修改。
8. **Stage existence ≠ execution authorization**：存在 M3/M4 不等于可执行。
9. **Human Gate 不可自动跨越**。
10. **不允许为满足路线图创造不存在的能力或证据**。

## 4. System Architecture / Planes

```text
Governance Plane：Master Guide（frozen skeleton）+ Gates + Frozen Zone
        │（授权/约束）
        ▼
Production Plane：P5 连续性 → 执行脊柱（OMS/truth/recovery/flat/safety）→
                 Post-P5 Readiness → [Candidate 出现后] Handoff/R4–R7 → Live
        ▲（Evidence 证明）
Research Plane：Research Unit lifecycle（当前休眠；Admission Gate 进入）
        ▲（Evidence 证明）
Evidence Plane：shared tools / independent verifier / L0–L5 / provenance
```

* ownership：Governance 由人工批准；Production/Research 由既有 Gate 授权；
  Evidence Plane 为共享工程能力。
* dependency：Production 不依赖 Research；Research 不依赖 Production；
  Evidence Plane 独立可复用；Governance 约束全部。
* handoff：唯一 Research→Production 交接点 = `CERTIFIED_CANDIDATE`。
* failure isolation：Research/Capability 失败 → Research closure；Production
  不受影响。

## 5. Production Mainline

```text
P5 Continuity（ACTIVE：08-30..09-03 日检）
→ Independent Verifier（PENDING：P5 满 7 日后）
→ Post-P5 Production Readiness Audit（PENDING）
→ Production Readiness Decision（PENDING：人工）
→ [CERTIFIED_CANDIDATE = NONE：Handoff DORMANT（合法，非 failure）]
→ [CERTIFIED_CANDIDATE 存在：M4 / R4–R7（DEFERRED）]
→ Human Live Authorization（DEFERRED）
```

`CERTIFIED_CANDIDATE = NONE` 是当前合法状态，不是 failure、不是 blocker。

## 6. Research Plane & Research Capability Admission

未来任何 BBO / OI / basis / liquidation / cross-venue / 新 alpha family 研究
能力，一律：

```text
Proposal → Feasibility → Contract → Contract Gate → Preregistration →
Discovery → Robustness → Replication → Certification →
Candidate / Close / Reject / Block
```

* Capability failure → Research closure → **Production unaffected**。
* 新 Research Unit 必须：独立 budget + 明确失败终点 + 独立 prereg；Master
  Guide §8 默认 `RESEARCH STOP`。
* M2 是 precedent（capability 失败收口），不是继续执行对象。

## 7. Research Unit Lifecycle

状态：`PROPOSED → FEASIBILITY → CONTRACT_FROZEN → ACTIVE（Discovery…） →
CLOSED / REJECTED / BLOCKED / CERTIFIED_CANDIDATE`。

* 进入 Production Handoff 的唯一状态：`CERTIFIED_CANDIDATE`。
* `CLOSED / REJECTED / BLOCKED` 均不进入 Handoff；不复活、不调参、不挑 cell。

## 8. Candidate Lifecycle & Production Handoff

```text
Research Unit → Certification → CERTIFIED_CANDIDATE → M4 / Handoff →
R4–R7 → Human Live Authorization
```

* Candidate-less 状态：`CERTIFIED_CANDIDATE = NONE → Handoff dormant →
  NOT A FAILURE → NOT A BLOCKER`。

## 9. Evidence / Gate / Governance Model

* **Master Guide** = frozen governance skeleton（阶段 M1–M4、Gate、Stop
  Policy、Approval Gates、DoD、Frozen Zone）。
* **CTD** = current technical direction（本文件；可在 re-baseline 时更新）。
* **Roadmap** = what/when；**Workstream Plan** = implementation detail；
  **Evidence** = proof；**Gate** = authorization。
* L0–L5 与 Gate 的关系：Gate 判定必须由已声明 Evidence Level 支撑；L3/L4
  未证明时不得作完整性声明；Research Gate / Certification 阈值不变。

## 10. Current Roadmap & Global State

分类：A NOW / B NEXT / C LATER / D CLOSED / E BLOCKED / F DEFERRED。

| 项 | 分类 |
| --- | --- |
| P5 日检（08-30..09-03） | **A NOW** |
| 独立 P5 verifier + Post-P5 Readiness | **A NOW（P5 满 7 日后）** |
| Track 3 / Evidence Platform | **D CLOSED（plan 完成）；作为横切能力 A/B 复用** |
| M2 | **D CLOSED** |
| M2' | **F DEFERRED（未创建）** |
| 新 Research Unit | **E BLOCKED（需 Admission Gate）** |
| Candidate | **E BLOCKED（休眠）** |
| M4 / R4–R7 | **F DEFERRED（candidate-dependent）** |
| Live | **F DEFERRED（human authorization dependent）** |
| OI/basis infra | **B NEXT（infra 已就绪；research 使用需 Gate）** |
| liquidation / cross-venue | **C LATER（DATA_MISSING）** |

## 11. Decision Log / Supersession

* M2 closure（`BLOCKED / FAIL-CLOSED`；approved closure `2593b32`）。
* M2' = NOT CREATED。
* bookTicker BBO 线 SUPERSEDED（`d9ab514` 起）。
* Track 3 COMPLETE。
* 旧 CTD（2026-08-30）被本 v2 supersede（direction role）；旧文件保留为历史。
* Candidate-less production 状态 = 合法。
* 历史 evidence 不修改。

## 12. Definition of Done

* Research capability DoD：feasibility + contract + gate + prereg 全部真实闭环。
* Production readiness DoD：P5 7 日 + verifier `problems=[]` + Post-P5 audit。
* Candidate DoD：Certification machinery 真实输出 `CERTIFIED_CANDIDATE`。
* Handoff DoD：R4–R7 逐 Gate evidence + readiness 审计（仍需 Live 授权）。
* Evidence DoD：machine-readable + human-readable + 可复现 + 不越级。
* Gate DoD：满足前置条件才开；输出明确 verdict；fail-closed。

## 13. Immediate Next Actions

```text
P5 daily continuity checks（08-30..09-03，独立机制，每 UTC 日一次）
→ Independent verifier
→ Post-P5 Production Readiness Audit
```

* CTD v2 本身不阻断 P5；P5 时间窗口优先级高于 CTD 文档工作。
* 无新 Research Unit；无 M2'；无 M4；无 M5。

## 14. Future / Deferred Work

* M2' = NOT CREATED（未来需新 contract + 新 Gate）。
* Future research = admission required。
* M4 / R4–R7 = candidate-dependent。
* Live = human authorization dependent。
* **M5 = NOT DEFINED / DO NOT INVENT**。

---

## Appendix A — 旧 CTD → v2 一致性审计（10 项）

1. 旧 M2 active 状态残留：无（旧 CTD 文本保留为历史；v2 §2/§10 显式 CLOSED）。
2. “等待 M2 外部回复”描述残留：仅存在于旧 CTD 历史文本；v2 无 current-state
   等待描述（M2 已 FAIL-CLOSED 终结）。
3. M2 被误当 Production dependency：无（v2 §5/§10；Master Guide §6 亦隔离）。
4. Research failure 被误当 Production blocker：无（v2 原则 1 显式否定）。
5. Candidate-less 被误当 Production failure：无（v2 §5/§8 显式合法）。
6. M4 被误当 NOW：无（v2 §10 F DEFERRED）。
7. 创造 M5：无（v2 §14 显式 DO NOT INVENT）。
8. CTD 与 Master Guide 冲突：无（v2 不复制/不修改 Guide；§9 定义职责边界）。
9. CTD 与 P5 state 冲突：无（v2 §2 与 `p5_continuity_state.json` 一致）。
10. Roadmap/Sprint 与 CTD 角色混淆：无（v2 §9 明确边界；Roadmap 归
    Global Execution Map / workstream plans）。

* 结论：旧 CTD 仍为有效历史决策记录；v2 为当前方向；无需要修改的历史证据；
  Master Guide / Frozen Zone 未触碰。

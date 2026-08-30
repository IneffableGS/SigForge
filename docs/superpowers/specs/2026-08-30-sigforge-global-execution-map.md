# SigForge Global Execution Map（Post-M2，2026-08-30）

* 性质：**执行/状态地图**（what is left / what now / what waits / what ended）。
  不是治理文件；不覆盖 Master Guide；不是 backlog。
* 关联：Master Guide（frozen governance skeleton）+ CTD v2（current
  direction）+ 本 Map（execution state & gate sequencing）。
* HEAD 快照：`f6da38f`（master，未 push）。

---

## A. Current State（全局状态表）

| 项 | 状态 | 分类 |
| --- | --- | --- |
| P5 Continuity | `P5_IN_PROGRESS`；day-0 `2026-08-28T14:43:25Z`；qualifying [08-28,08-29]；pending [08-30..09-03] | **A NOW** |
| 独立 P5 verifier | PENDING（P5 满 7 日后运行） | **A NOW（时间门控）** |
| Post-P5 Production Readiness Audit | `INCOMPLETE`（2/7） | **A NOW（时间门控）** |
| Production Hardening | COMPLETE（TCA/restart/alerting/preflight/credential） | **D CLOSED** |
| Track 3 / Evidence Platform | COMPLETE（31 tests；shared evidence/verifier/L0–L5/OI-basis infra） | **D CLOSED（plan）；B NEXT（复用）** |
| M2 | `BLOCKED / FAIL-CLOSED`（approved closure） | **D CLOSED** |
| M2' | NOT CREATED | **F DEFERRED** |
| Research Units | 11 个 CLOSED/REJECTED | **D CLOSED** |
| 新 Research Unit | 无 active；需 Admission Gate | **E BLOCKED** |
| Candidate | `CERTIFIED_CANDIDATE = NONE`（合法） | **E BLOCKED（休眠）** |
| Production eligibility | `REAL_TRADING_ELIGIBLE = FALSE` | **F DEFERRED** |
| M4 / R4–R7 | NOT REACHED（candidate-dependent） | **F DEFERRED** |
| Live | 无授权 | **F DEFERRED** |
| OI/basis | infra-only 就绪；research 使用需 Gate | **B NEXT（gated）** |
| liquidation / cross-venue | DATA_MISSING | **C LATER** |

## B. Stage Map（仅 Master Guide 实际定义的 Stage）

| Stage | Master Guide 定义 | 当前状态 | 是否可执行 | 前置 Gate | 下一状态 |
| --- | --- | --- | --- | --- | --- |
| M1 | P5 Continuity Soak 收口 | ACTIVE（日检窗口 08-30..09-03） | **YES（时间门控）** | 既有 P5 机制 | verifier → Post-P5 Readiness |
| M2 | BBO/bookTicker Research Unit（唯一） | CLOSED（FAIL-CLOSED，2026-08-30 批准收口） | **NO** | — | D CLOSED |
| M3 | （条件）Robustness → Replication → Certification | NOT REACHED | **NO（M2 未 PASS，无 eligible 结果）** | M2/Research Gate PASS + 冻结 prereg 认证链 | DEFERRED（无候选） |
| M4 | （条件）Candidate → Handoff / R4–R7 | NOT REACHED | **NO（无 CERTIFIED_CANDIDATE）** | `CERTIFIED_CANDIDATE` 由 governance 真实产生 | DEFERRED |
| M5 | **NOT DEFINED / DO NOT INVENT** | — | — | — | — |

> Stage exists ≠ Stage executable。M3/M4 存在但不满足前置 Gate → 当前仅
> `DEFERRED`；不得因 M2 关闭自动启动 M3。

## C. Gate Dependency Graph

```text
Production chain:
  P5 (7 qualifying days)
    ↓
  Independent Verifier (problems=[])
    ↓
  Post-P5 Production Readiness Audit
    ↓
  Production Readiness Decision (HUMAN)
    ↓
  [CERTIFIED_CANDIDATE = NONE → Handoff dormant (legal)]
  [CERTIFIED_CANDIDATE present → M4 / R4–R7]
    ↓
  Human Live Authorization

Research chain (dormant):
  Research Capability Admission (Proposal→Feasibility→Contract→Contract Gate)
    ↓
  Preregistration → Discovery → Research Gate → Robustness → Replication
    → Certification → CERTIFIED_CANDIDATE / Close / Reject / Block
```

## D. Current Execution Queue

* **NOW**：P5 日检（08-30..09-03，每 UTC 日一次）；P5 满 7 日后 verifier +
  Post-P5 Readiness。
* **NEXT**：Track 3 能力按需复用（evidence/verifier/L0–L5）；OI/basis infra
  仅在有批准的研究/工程使用时。
* **WAIT**：P5 日检窗口推进（时间门控）；官方/外部条件（无 active 外部等待）。
* **DEFERRED**：M2'、M4/R4–R7、Live、REAL_TRADING_ELIGIBLE。
* **CLOSED**：M2、11 个 Research Units、Production Hardening、Track 3 plan。
* **BLOCKED**：新 Research Unit（需 Admission Gate）；Candidate（无来源）。

## E. Human Gates（必须人工批准）

1. **P5 closure**：7 qualifying days + verifier `problems=[]` 后人工确认
   （含 Post-P5 Readiness 判定）。
2. **Production Readiness Decision**：P5 PASS 后的就绪判定。
3. **Future Research Admission**：任何新 Research Unit / M2' / 新数据源研究。
4. **Candidate certification / handoff**：`CERTIFIED_CANDIDATE` 出现后
   M4/R4–R7 路径。
5. **Live authorization**：任何真实交易 / live drill / sanctioned live
   execution。
6. **CTD v2 生效**：本方向文件经人工 review 批准后成为 Current Direction。

## F. Automatic Stop Rules

Codex 后续每次执行必须遵守：

```text
如果当前 Gate 不满足：
    STOP
    不绕过
    不创造替代路径
    不修改 Gate
    输出 blocker + evidence + next human decision
```

另：不伪造完成；不升级 Evidence Level；不创建 M5 / M2'；不复活 CLOSED
Research；不因“项目应该继续”创造不存在的工作；不修改 Frozen Zone。

## G. Continuous Execution Protocol

以后每次进入仓库的标准流程：

```text
1.  Read Global Execution Map
2.  Read CTD v2
3.  Read Master Guide
4.  Verify repository reality（git/Frozen/P5/USER WIP）
5.  Identify current Gate
6.  Determine highest-priority executable work
7.  Execute only authorized scope
8.  Verify
9.  Evidence
10. Commit
11. Re-baseline
12. Re-evaluate next Gate
13. Continue only if automatically authorized
14. Stop at Human Gate
```

---

* 本 Map 不授权任何新工程/研究；仅记录“现在可执行什么、等什么、已结束什么”。
* P5 日检属于既有独立机制；CTD v2 / 本 Map 均为 planning baselines，不阻断
  P5。

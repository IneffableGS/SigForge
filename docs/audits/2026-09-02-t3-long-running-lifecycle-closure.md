# T3 — Long-Running Lifecycle Reliability（CLOSURE Evidence）

> Date: 2026-09-02 · T3 commit chain:
> `8217fb5`（T3-A）→ `5fff618`（T3-B）→ `7e9b82a`（T3-C）→ `4fb5dd0`（T3-D）
> → `f6c9d0c`（本文件，T3-E）

## 阶段与 commit

| Stage | Commit | 内容 |
| --- | --- | --- |
| T3-A | `8217fb5` | storage lifecycle registry / capacity observability / archive-trim（fail-safe） |
| T3-B | `5fff618` | task registry / R2 interval 修复 / stopping-heartbeat shutdown evidence |
| T3-C | `7e9b82a` | accelerated long-run drill + silent-death（正常返回 → dead）检测 |
| T3-D | `4fb5dd0` | restart/recovery lifecycle 验证（docs，既有覆盖 55 passed） |
| T3-E | `f6c9d0c` | closure evidence（本文件） |

## 逐项 evidence（对照 23 条成功标准）

1. storage disposition：registry 8 store 分类（3 治理 + 5 暂不治理并记录原因）✓
2. retention/archive fail-safe：archive→trim 同事务；异常 rollback；测试锁定“archive 失败零删除”✓
3. DB/WAL capacity 可观测：storage_snapshot（db/wal/shm bytes + row_count）+ CLI ✓
4. serve task lifecycle/liveness evidence：TaskRegistry（7 tasks）✓
5. task failure 不再完全 silent：exception/failed_at_start/failed/**dead**（正常返回型）✓
6. R2 interval bug 修复 + 四 gate 组合测试 ✓
7. shutdown evidence：stopping-heartbeat 先于 cancel（源码顺序守卫）；PARTIAL（无显式 DB flush）✓记录
8. restart/recovery 可重复 drill：既有套件 + crash drills + f2b（T3-D 验证 55 passed）✓
   ——范围限定：机制层/故障演练覆盖；完整生产进程 E2E 仍 NOT VERIFIED
9. long-running accelerated evidence：400 合成日 bounded storage + 1000 cache + 120 tick ✓
10. restart 后 truth/safety 保持（既有测试覆盖范围）：live_startup_truth_risk /
    truth reconciliation / safety suites ✓（同第 8 项范围限定）
11. 无 duplicate side effects：single-flight + fill_immutable + position recompute ✓
12. R3 verdict：**NOT VERIFIED / DEFERRED**（periodic exit-checks 无 serve caller；event/bridge
    链是否完整未证实）✓记录
13–18. Frozen/P5/safety/Gate/threshold/wave2a/governance 全约束 ✓（0 diff / 8-8 PASS）
19. USER WIP untouched ✓
20–21. 每阶段独立 commit；无 staged residue ✓
22. 无未解释测试失败 ✓
23. PARTIAL/NOT VERIFIED 全部明确记录（下节），不伪造 ✓

## Remaining PARTIAL / NOT VERIFIED（不阻塞本 wave 收口，明确记录）

- **Deferred stores（T3-A）**：execution truth（sigforge.db）、submission_ledger（Frozen）、
  event_store（replay 保真）、forecasts（EVIDENCE MISSING）、regime_labels（historical
  immutable）——需各自 Human Gate / replay-archive 支持。
- **PARTIAL tick 观测**：alert watch / fill ingest 内部循环吞异常，tick 计数仅死亡可观测。
- **NOT VERIFIED flush→cancel**：无显式 DB flush 步骤；WAL 保证崩溃一致性（不伪造优雅语义）。
- **R3**：periodic lifecycle exit checks 无 serve caller → NOT VERIFIED/DEFERRED；
  watchdog launcher 未部署证据。

## Residual Risks

1. 未治理 store（event/execution truth）长期增长仍无界——deferred，需 replay-archive /
   reconciliation-converged archive 支持（Frozen Human Gate）。
2. 优雅停机“flush→cancel”未证明；若未来要求零丢失需补 DB flush 步骤测试。
3. exit-checks 周期驱动缺口未证实覆盖——若事件链不完整，退出语义可能延迟。
4. watchdogs/alert tick 计数 PARTIAL——依赖外部 launcher 部署后完善。

## 最终裁决

**T3 = CLOSED**（long-running lifecycle reliability wave：storage lifecycle + task
lifecycle + accelerated drill + restart/recovery 验证收口），在明确记录上述
PARTIAL/NOT VERIFIED/deferred 项且不伪造证据的前提下。

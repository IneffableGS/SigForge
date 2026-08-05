# EP1 Phase 11 Issue Breakdown — Alpha Validity Claim Gate（ADR-0514）

> **Status: Draft for Review – v0.1（待评审批准）**
> **Freeze:** `docs/adr/0514-alpha-validity-claim-gate.md` v0.3 Approved（Frozen Decisions + Decision Closure Record）· 15 项 Boundary Assertions（CLAIM-2 / A2-REAL-1 / NO-SCHED-1 / PARITY-2 / PERSIST-3 / OOS-FREEZE / GATE-AND / CLAIM-ALL / CLAIM-FALSIFIED / CPOL-V1 / HYP-LEVEL / EVENT-RISK / EVID-CONTRACT / GROSS-ONLY / ZERO-WRITE）
> **Scope:** ClaimPolicy v1 · 只读 claim 评估器 · OOS 切分与证据聚合 · `sf alpha claim` CLI · exit gate · 文档。**不含** News PIT / 真实 regime 切片 / XREG / 真实 signal 验收 / scheduler / Economic Validity。

## Objective

实现 ADR-0514 定义的**只读 Alpha Validity Claim Gate**：`ClaimPolicy` v1（独立 claim plane）→ 真实市场 measured evidence 读取与 provenance 校验 → OOS 周期切分（时间不相交 + research freeze）→ 统计判定（单侧 95% CI + HAC/自相关修正，AND hard gates）→ `ClaimVerdict`（CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED）→ `sf alpha claim` CLI 与可审计报告。本阶段**不产生任何有效性主张**，不改任何既有判定语义。

## Scope / Non-Scope

**Scope（本阶段 8 个 Issue）**

- I1 `ClaimPolicy` v1 数据对象（默认值冻结：sample_n ≥ 200/cycle；IC-IR ≥ 0.30；hit_rate > 0.52；stability ≥ 0.60；单侧 95% CI lower bound > 0；不按 ic_method 分设门槛）。
- I2 claim 证据读取 + 真实市场 provenance 校验（trace_id → ledger → panel + universe fingerprint）。
- I3 OOS 周期切分 + research freeze + 证据聚合（比例/日期/walk-forward 在本 Breakdown 裁决）。
- I4 统计判定（方向归一化、block-bootstrap 单侧 95% CI、HAC 自相关修正、AND hard gates、FALSIFIED 判定）。
- I5 `ClaimVerdict` 输出与报告（JSON + Markdown，可审计、可追溯；零写入）。
- I6 `sf alpha claim` CLI（只读）。
- I7 退出门脚本 + 验收报告（含 Phase 10 真实证据只读 dry-run）。
- I8 文档（Implementation Log + ADR-0514 状态同步）。

**Non-Scope（明确不做）**

- 不修改 scorecard / governance / policy / lifecycle / validation_runner / measure / memory.py（ValidationEvidence 字段）/ regime_label / news_archive / knowledge_graph 的判定语义或结构。
- 不实现 News PIT（后续 ADR）、真实 regime 切片测量（后续 ADR）、XREG 跨 regime 聚合（后续 ADR）、真实 signal 测量验收（后续阶段）。
- 不引入 scheduler / realtime / 新 Factor Engine；不执行 backfill 扩展。
- 不定义或主张 Economic Validity / Profitability / Trading Value。
- 不把 injected / synthetic / fixture 证据作为 claim 证据；不把 Acceptance / gate / cycle check PASS 自动转化为 Alpha Validity。
- 不创建 Implementation Plan / 不 commit / 不 push（本文件仅为 Issue Breakdown）。

## Current Code Facts（master@4d9a542 只读核验）

- ADR-0514 v0.3 Approved：Frozen Decisions（6 项）+ Decision Closure Record（7 项 CLOSED/DEFERRED）。
- Phase 10 真实证据（`docs/audit/phase10_i6_r2_acceptance_evidence.json`）：3 hypotheses（H-R1/2/3）`measurement_source=measured`、`sample_n=210`、`measured_regime="all"`、verdict 全为 `killed/falsified`；持久化于 `data/phase10_r1/`（sigforge_evaluation.db + alpha_lifecycle.db）。
- `ValidationEvidence` 携带 `ic_mean / ic_ir / sample_n / normalized_ic_mean / falsifiable_ic_range / declared_regime / measured_regime / measurement_source / ic_series / timestamp`（`memory.py`）；`load_validation_evidence` 可只读复用。
- `measurement_source` 由 `ics is None` 系统派生；**不携带面板真实市场标识**——claim 层必须用 universe/panel provenance 独立校验（本 Breakdown 新增 REAL-PROV 校验，不改既有代码）。
- `is_oos` 仅为标签且不落入 ValidationEvidence——claim 层独立执行 OOS 窗口过滤（OOS-FREEZE）。
- `data/universe/binance_spot_v1.json`：fingerprint `973815b94920`、19 symbols；`data/factor_panel_phase10.db`（3.9 MB）为 Phase 10 真实 backfill 面板；`data/factor_panel.db`（36 KB，1 ts 旧面板）。
- `sf alpha` 现有子命令：draft/list/approve/reject/validate/agent/experiment/regime/cycle/graph/outcome；**`claim` 子命令名可用**。
- 依赖：`pandas>=2.0`（base）；numpy 经 pandas 传递可用；**无 scipy / statsmodels**——CI 采用纯 numpy 实现的 circular block bootstrap（不新增依赖）。
- 可复用只读原语：`canonical_ic_value`（方向归一化）、`information_ratio`（`layer2_factor/ic.py`）、`rolling_ic_stability`（`decay.py`）、`build_memory_view` / `load_validation_evidence`。

## 本 Breakdown 冻结的 OOS 实现裁决（ADR-0514 Decision Closure #3 的执行）

1. **data_cutoff**：由 claim 提交时由 operator 显式提供 ISO 日期并冻结（research freeze）；`IS = (−∞, data_cutoff]`、`OOS = (data_cutoff, window_end]`。
2. **窗口划分**：OOS 区间按日历日切分为**连续、不重叠**的窗口；每个窗口必须独立达到 `sample_n ≥ 200`（4h 有效 IC ts）；claim 要求可用完整窗口数 **≥ 3**（PERSIST-3）；窗口数多于 3 时全部参与判定（AND gates 跨窗口成立）。
3. **walk-forward**：v1 不引入（DEFERRED）；本阶段只实现固定 data_cutoff 的连续切分。
4. **research freeze 执行**：`sf alpha claim assess --record-submission` 将 claim 提交物写入 `data/claim_submissions/<hypothesis_id>-<utc>.json`（claim-plane 产物，非 Ledger）；评估器检测同 hypothesis 先前提交的 OOS 窗口与本次重叠 → `NOT_CLAIMED(oos_freeze_conflict)`。
5. **统计实现**：per-window 方向归一化 IC 的**单侧 95% CI 下界**用 circular block bootstrap（block length = max(1, int(sqrt(n)))，R = 5000，RNG 由提交物 seed 派生，确定性可复现）；"必须做自相关修正"冻结，block bootstrap 即本 v1 实现方式。

## Issue Dependency Graph

```
I1 ClaimPolicy ──────────────▶ I4 统计判定 ──▶ I5 ClaimVerdict ──▶ I6 CLI ──▶ I7 退出门
I2 证据读取 + provenance ──▶ I3 OOS 聚合 ──▶ I4
I8 文档 ◀──────────────────────────────────────────────────────── I7
```

- 串行主链：I1 → I4 → I5 → I6 → I7。
- I2（独立于 I1）→ I3 → I4；I8 依赖 I7 产物。

## Issues

### I1 — `ClaimPolicy` v1 数据对象（独立 claim plane）

- **Goal**：新增冻结默认值、版本化的 `ClaimPolicy`；与 `ValidationPolicy` 并存且互不影响（CPOL-V1）。
- **Files / modules**：新增 `src/sigforge/layer7_evolution/alpha/claim_policy.py`；测试 `tests/test_claim_policy.py`。
- **Implementation boundary**：纯数据对象（frozen dataclass + `__post_init__` 边界校验 + `version="claim_policy_v1"`）；**禁止 import 或修改 `ValidationPolicy`**。
- **DoD**
  - 默认值：`sample_n_min=200`、`ic_ir_min=0.30`、`hit_rate_min=0.52`、`stability_min=0.60`、`ci_level=0.95`、`ci_lower_bound_min=0.0`（单侧）、`min_oos_cycles=3`、`bootstrap_r=5000`。
  - 不按 `ic_method` 分设门槛（无 ic_method 参数）。
  - 越界值（负样本、IR/稳定性越界、cycles<3、ci_level 不在 (0,1)）→ `ValueError`。
- **Dependencies**：无。
- **Boundary assertions**：CPOL-V1、GATE-AND。

### I2 — claim 证据读取 + 真实市场 provenance 校验（REAL-PROV）

- **Goal**：从 EvaluationLedger 读取指定 hypothesis 的全部 `ValidationEvidence`，过滤 `measurement_source == "measured"`，并按 claim 提交物校验真实市场 provenance；无法校验 → `INSUFFICIENT`（EVID-CONTRACT）。
- **Files / modules**：新增 `src/sigforge/layer7_evolution/alpha/claim_evidence.py`；测试 `tests/test_claim_evidence.py`；复用 `memory.load_validation_evidence`（只读）。
- **Implementation boundary**：只读；不修改 `memory.py` / `ledger.py`。
- **ClaimSubmission 契约**：`hypothesis_id`、`claim_type`（per_regime / all / cross_regime / falsified）、`data_cutoff`、`window_end`、`universe_version`、`fingerprint`、`panel_db`、`label_version`（可空）、`seed`。
- **REAL-PROV 判定**：
  - 1. evidence.trace_id 在 EvaluationLedger 可解析（否则 `INSUFFICIENT(evidence_trace_unresolvable)`）；
  - 2. `data/universe/<universe_version>.json` 存在且 `fingerprint` 与提交物一致（否则 `INSUFFICIENT(universe_fingerprint_mismatch)`）；
  - 3. `panel_db` 存在且可读（`list_timestamps` / `load_panel` 成功），且覆盖 ≥10 symbols × ≥210 有效 ts（否则 `INSUFFICIENT(panel_unavailable)`）；
  - 4. 面板为测试/synthetic fixture（无对应 universe 契约）→ `INSUFFICIENT(real_provenance_missing)`。
- **DoD**：注入证据被拒；synthetic 面板证据被判 `real_provenance_missing`；Phase 10 面板（universe `binance_spot_v1` + fingerprint 973815b94920）可通过 REAL-PROV。
- **Dependencies**：无（可与 I1 并行）。
- **Boundary assertions**：EVID-CONTRACT、REAL-PROV-1（本 Issue 定义，归属 ADR-0514 Evidence Contract 执行）、ZERO-WRITE。

### I3 — OOS 周期切分 + research freeze + 证据聚合

- **Goal**：按本 Breakdown 冻结的 OOS 裁决，将 claim 证据集划分为 ≥3 个连续不重叠 OOS 窗口；执行 research freeze 冲突检测；聚合 per-window 证据（OOS-FREEZE / PERSIST-3）。
- **Files / modules**：新增 `src/sigforge/layer7_evolution/alpha/oos_split.py`；测试 `tests/test_oos_split.py`；提交物落盘 `data/claim_submissions/`。
- **Implementation boundary**：只读 EvaluationLedger；`data/claim_submissions/` 为 claim-plane 产物（允许写入，非 Ledger）；不修改 lifecycle/registry。
- **DoD**
  - 窗口严格不重叠（`[w_i_start, w_i_end]` 连续且两两不相交）；重叠 → 断言失败。
  - `sample_n < 200` 的窗口视为不完整；完整窗口数 < 3 → `INSUFFICIENT(insufficient_oos_cycles)`。
  - 检测先前提交物窗口与本次重叠 → `NOT_CLAIMED(oos_freeze_conflict)`。
  - `--record-submission` 幂等：同 hypothesis + 同 data_cutoff 重复提交零重复记录（或显式拒绝）。
- **Dependencies**：I2。
- **Boundary assertions**：OOS-FREEZE、PERSIST-3、ZERO-WRITE。

### I4 — 统计判定（AND hard gates / FALSIFIED）

- **Goal**：per-window 计算方向归一化 IC 统计量；单侧 95% CI（circular block bootstrap）判定；全部正向条件 AND 成立才 CLAIMED（GATE-AND）。
- **Files / modules**：新增 `src/sigforge/layer7_evolution/alpha/claim_stats.py`；测试 `tests/test_claim_stats.py`；复用 `canonical_ic_value`、`information_ratio`、`rolling_ic_stability`。
- **Implementation boundary**：纯计算；无 IO；不修改既有判定函数。
- **统计量（per window）**：`normalized_ic_mean`、`ic_ir`（复用）、`hit_rate`（normalized IC > 0 比例）、`stability`（复用）、单侧 95% CI lower bound（block bootstrap，block length = max(1, int(sqrt(n)))，R=5000，RNG seed 派生自提交物）。
- **AND hard gates**：全部满足 → 该窗口通过：`sample_n ≥ 200`；`ic_ir ≥ 0.30`；`hit_rate > 0.52`；`stability ≥ 0.60`；`CI lower bound > 0`；归一化 IC 位于 `falsifiable_ic_range` 期望侧之外。任一窗口任一条件不满足 → 不 CLAIMED。
- **FALSIFIED 判定（CLAIM-FALSIFIED）**：证据充分（≥3 完整窗口）且归一化 IC 的 CI upper bound < 0，或归一化均值落入 `falsifiable_ic_range` → `FALSIFIED`。
- **DoD**：确定性测试（固定 seed 结果可复现）；每个 AND 条件单独翻转测试；CI 正确性 sanity（已知分布 bootstrap 覆盖）。
- **Dependencies**：I1、I3。
- **Boundary assertions**：GATE-AND、CPOL-V1、CLAIM-FALSIFIED、PERSIST-3。

### I5 — ClaimVerdict 输出与报告（零写入）

- **Goal**：聚合 per-window 判定为 hypothesis-level `ClaimVerdict`（CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED），输出 JSON + Markdown 报告（可审计、可追溯；格式按本 Breakdown 冻结）。
- **Files / modules**：新增 `src/sigforge/layer7_evolution/alpha/claim_verdict.py`；测试 `tests/test_claim_verdict.py`；报告落盘 `docs/audit/claim/<hypothesis_id>-<utc>.json|.md`。
- **Implementation boundary**：只读所有 Ledger/Registry/lifecycle；报告为 claim-plane 产物；不产生 verdict 事件（ZERO-WRITE）。
- **报告内容**：提交物、REAL-PROV 结果、窗口划分、per-window 统计、AND gate 明细、最终判定 + 理由码、HR-C2 声明（"ClaimVerdict ≠ Alpha Validity CLAIMED 之外的任何运行层结论"）。
- **DoD**：报告字段完整；零写入断言（评估前后 EvaluationLedger / LifecycleLedger / Registry 行数不变）；`INSUFFICIENT` 与 `FALSIFIED` 报告可独立生成。
- **Dependencies**：I4。
- **Boundary assertions**：ZERO-WRITE、EVID-CONTRACT、CLAIM-2、GROSS-ONLY。

### I6 — `sf alpha claim` CLI（只读）

- **Goal**：人类可触发的只读 claim 评估入口；`sf alpha claim` 子命令名冻结。
- **Files / modules**：修改 `src/sigforge/cli/alpha.py`（仅新增 claim 子命令注册与 dispatch，其余零改动）；`main.py` 经既有 alpha 模块注册自动可见；测试 `tests/test_cli_claim.py`。
- **接口**：`sf alpha claim assess --hypothesis <id> --type all|per_regime|cross_regime|falsified --data-dir <dir> --panel-db <path> --universe <version> --fingerprint <fp> --data-cutoff <ISO> [--window-end <ISO>] [--label-db <path>] [--record-submission] [--json|--md] [--seed <int>]`。
- **语义**：
  - `per_regime`：证据 `measured_regime` 须等于 hypothesis `effective_regime` 且 ≠ "all"；当前无真实切片证据 → `INSUFFICIENT(regime_slice_evidence_missing)`（LABEL-REAL 后续 ADR 前保持）。
  - `cross_regime`：`INSUFFICIENT(cross_regime_evidence_missing)`（XREG 后续 ADR 前保持）。
  - `all`：Global Baseline Claim（CLAIM-ALL），可评估。
  - `falsified`：反证 claim，可评估。
  - event_risk 假设（effective_regime="event_risk"）：`INSUFFICIENT(news_pit_missing)`（EVENT-RISK）。
  - 退出码：0 = 成功产出判定（含 NOT_CLAIMED / INSUFFICIENT / FALSIFIED）；1 = 参数/加载错误；`--dry-run` 零写入。
- **DoD**：冒烟/参数/退出码/json/md/零写入/event_risk 与 cross_regime 短路语义测试。
- **Dependencies**：I2、I5。
- **Boundary assertions**：CLAIM-2、CLAIM-ALL、EVENT-RISK、ZERO-WRITE、NO-SCHED-1（CLI 非 scheduler）。

### I7 — 退出门脚本 + 验收报告（含 Phase 10 真实 dry-run）

- **Goal**：`scripts/phase11_claim_exit_gate.py` 全绿 + `docs/audit/EP1_Phase11_exit_gate_report.md`；证明 claim 链在真实数据上只读成立且**不会产生 CLAIMED**。
- **Files / modules**：新增 `scripts/phase11_claim_exit_gate.py` + 报告；测试复用 `tests/`。
- **退出门断言（10 项）**：
  - 1. ClaimPolicy v1 默认值冻结且 `ValidationPolicy` / scorecard / governance / lifecycle / validation_runner / measure 零 diff（`git diff --name-only` 检查）；
  - 2. AND hard gates 语义（单条件翻转测试全绿）；
  - 3. 零写入（ledger/registry/lifecycle 行数不变）；
  - 4. REAL-PROV：Phase 10 面板 + universe `binance_spot_v1`/fingerprint 通过；synthetic 面板拒绝；
  - 5. Phase 10 真实证据 dry-run：3 假设全部 **INSUFFICIENT(insufficient_oos_cycles)**（1 窗口 < 3），**无 CLAIMED**；
  - 6. injected 证据永不入 claim（构造注入 evidence → 拒绝）；
  - 7. `sf alpha claim --help` 与实现一致；
  - 8. 既有 B1/B2/B3/B4/B5/EP1 退出门回归仍 PASS（PARITY-2）；
  - 9. A2-REAL-1 只读核验：对 `data/phase10_r1/` 执行 `sf alpha cycle check`，结果仅记录观测（不得写入 verdict / 不得作为 Alpha Validity）；
  - 10. 报告含 HR-C2 声明（ClaimVerdict ≠ 自动转化）。
- **Dependencies**：I6、I8（报告）。
- **Boundary assertions**：全部 15 项中本阶段适用项。

### I8 — 文档（Implementation Log + ADR 状态同步）

- **Goal**：`docs/implementation/EP1_Phase11_Implementation_Log.md`；ADR-0514 标注 Implemented（Approval Record 追加实施记录，不改既有冻结语义）。
- **Files / modules**：新增 Log；`docs/adr/0514-alpha-validity-claim-gate.md` 仅追加实施状态行（不改任何冻结条款）。
- **DoD**：Log 覆盖 I1–I7 产物与验收；ADR-0514 状态行更新为 Implemented（若评审通过）。
- **Dependencies**：I7。
- **Boundary assertions**：无新增。

## Exit Gate 判定（对应 ADR-0514 Exit Criteria）

1. 8 个 Issue DoD 全绿；退出门 10 项断言全 PASS。
2. 真实数据 dry-run 明确记录：Alpha Validity 仍 NOT CLAIMED；无任何 CLAIMED 输出。
3. 判定语义零修改审计通过（SCOPE 检查）。
4. 报告双结论：`phase11_claim_gate`（PASS/FAIL）+ `real_market_claim_dry_run`（观测值，非验收通过项）。

## Test Strategy

- I1/I4：纯单测（frozen 数据对象 + 统计/CI 确定性，固定 seed）。
- I2/I3/I5：EvaluationLedger 只读装配测试（内存/临时 SQLite）+ 零写入行数断言。
- I6：CLI 冒烟/退出码/json/md/dry-run。
- I7：退出门脚本 + Phase 10 真实证据 dry-run（复用 `data/phase10_r1/`，不联网）。
- **不跑完整 pytest**（网络/LLM/ccxt 挂起约束）；按定向文件集执行。

## Change-surface Freeze

**允许新增**：`claim_policy.py` / `claim_evidence.py` / `oos_split.py` / `claim_stats.py` / `claim_verdict.py` / `scripts/phase11_claim_exit_gate.py` / 对应测试 / `docs/audit/claim/` / `data/claim_submissions/` / Log 与报告。
**允许最小接线**：`cli/alpha.py` 仅新增 `claim` 子命令。
**禁止触碰**：`scorecard.py` / `governance.py` / `policy.py` / `lifecycle.py` / `validation_runner.py` / `measure.py` / `memory.py`（ValidationEvidence 结构）/ `regime_label.py` / `news_archive.py` / `knowledge_graph.py` / `experiment.py` / `loop.py` / 既有退出门。

## Risks

| 风险 | 等级 | 缓解 |
|---|---|---|
| 真实数据不足 3 个完整 OOS 窗口（当前仅 1 窗口） | 高 | 退出门以 INSUFFICIENT 为预期，不降门槛；数据增长后重跑 dry-run |
| 面板真实市场标识缺失（measured 不保证真实市场） | 高 | REAL-PROV universe+fingerprint+panel 三重校验 |
| bootstrap CI 确定性 | 中 | 固定 seed + 固定 block length + R=5000 |
| research freeze 被绕过 | 中 | 提交物落盘 + 窗口重叠检测 → NOT_CLAIMED(oos_freeze_conflict) |
| 范围膨胀（吸收 News PIT / XREG / slice / signal） | 高 | Non-Scope 显式清单 + 退出门 scope 审计 |
| 触碰既有判定语义 | 高 | Change-surface 禁触清单 + `git diff --name-only` 审计 |

## Explicitly Deferred Items（后续独立 ADR / 阶段）

- News PIT（event_risk claim 前置；事件风险 claim 保持 INSUFFICIENT）。
- 真实 regime 切片测量（per_regime claim 前置）。
- XREG 跨 regime 只读聚合（cross_regime claim 前置）。
- 真实 signal 测量验收。
- walk-forward OOS（v1 不引入）。
- Economic Validity / Profitability / Trading Value（独立 ADR）。
- scheduler / realtime 连续 claim（NO-SCHED-1 保持）。

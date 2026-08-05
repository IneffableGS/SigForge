# EP1 Phase 11 Implementation Log — Alpha Validity Claim Gate（ADR-0514）

> **Status: Implemented（定向验证通过，退出门 14/14 PASS，已提交）** · 2026-08-05
> **Basis:** `docs/adr/0514-alpha-validity-claim-gate.md` v0.3 Approved（Frozen Decisions + Decision Closure Record + HG-1..HG-4）· `docs/implementation/EP1_Phase11_Issue_Breakdown.md` v0.1 Approved · `docs/implementation/EP1_Phase11_Implementation_Plan.md` v0.1 Approved
> **Branch:** `codex/ep1-phase11-claim-gate`

## 范围

I1 `ClaimPolicy` v1 · I2 claim 证据读取 + REAL-PROV + HG-1 label provenance · I3 OOS 切分 + research freeze（HG-2）· I4 per-window 统计 + 独立 bootstrap（HG-3）· I5 ClaimVerdict + 报告 · I6 `sf alpha claim` CLI · I7 退出门（HG-4 dry-run）· I8 文档。**不含** News PIT / 真实 regime 切片 / XREG / 真实 signal 验收 / scheduler / Economic Validity。

## 实现项

- **P1-I1** `src/sigforge/layer7_evolution/alpha/claim_policy.py`：`ClaimPolicy` v1（frozen dataclass，独立 claim plane，默认值冻结：sample_n≥200/cycle、IC-IR≥0.30、hit_rate>0.52、stability≥0.60、单侧 95% CI lower bound>0、min_oos_cycles=3）；不 import / 不修改 ValidationPolicy；无 ic_method 维度。
- **P1-I2** `claim_evidence.py`：`ClaimSubmission` / `ClaimEvidenceSet` / `ClaimInsufficiency`；`load_claim_evidence` 过滤 `measurement_source=="measured"`；REAL-PROV（evidence_trace_unresolvable / real_provenance_missing / universe_fingerprint_mismatch / panel_unavailable）；HG-1（regime claim 缺 label_version/coverage/source → `label_provenance_incomplete`，无 fallback）。
- **P2-I3** `oos_split.py`：35 天连续不重叠日历窗口；窗口完整性按窗口内 IC 点数（`sample_counts`）判定；`partition_oos` 完整窗口 <3 → `INSUFFICIENT(insufficient_oos_cycles)`；research freeze（提交物 + 窗口重叠 → `NOT_CLAIMED(oos_freeze_conflict)`）；**从不读取 is_oos**（HG-2，静态 + 动态守卫）。
- **P2-I4** `claim_stats.py`：per-window 统计（ic_mean / ic_ir / hit_rate / stability / circular block bootstrap 单侧 95% CI，block length=max(1,sqrt(n))，R=5000）；per-window 独立 seed 流 `derive_window_seed`（HG-3，无 pooling API）；AND hard gates；FALSIFIED 判定。
- **P3-I5** `claim_verdict.py`：`evaluate_claim` 编排（短路：per_regime→`regime_slice_evidence_missing`、cross_regime→`cross_regime_evidence_missing`、event_risk→`news_pit_missing`）；`ClaimVerdict`（CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED）；JSON + Markdown 报告（含 HR-C2 声明）；零写入。
- **P3-I6** `src/sigforge/cli/alpha.py`：新增 `claim assess` 子命令（`--dry-run` 零产物；退出码 0=产出判定，1=错误）。
- **P4-I7** `scripts/phase11_claim_exit_gate.py`：14 项断言全 PASS（含 HG-1..4）。
- **P4-I8** 本 Log + ADR-0514 状态行。

## 关键实现事实

- OOS 窗口完整性 = 窗口内 IC 序列点数之和（`sample_counts`），非 run 次数。
- 方向归一化复用 `canonical.canonicalize_ic_series`；`ic_ir` / `stability` 复用 `information_ratio` / `rolling_ic_stability`。
- research freeze 产物：`data/claim_submissions/<hyp>-<data_cutoff>-<window_end>.json`（claim-plane 产物，非 Ledger）。
- Phase 10 真实 dry-run：H-R1 / H-R2 / H-R3 均 `INSUFFICIENT(insufficient_oos_cycles)`；**无任何 CLAIMED 输出**；`data/phase10_r1/*.db` 与 `data/factor_panel_phase10.db` sha256 零变更（HG-4）。

## 验证汇总

- claim 定向测试：6 文件 **46 passed**（claim_policy 4 / claim_evidence 7 / oos_split 6 / claim_stats 6 / claim_verdict 8 / cli_claim 9）。
- 退出门：`scripts/phase11_claim_exit_gate.py` **14/14 PASS**（报告见 `docs/audit/EP1_Phase11_exit_gate_report.md|json`）。
- 既有门回归：`scripts/ep1_production_wiring_exit_gate.py` PASS（E-1/E-2/E-3/E-4 + A2/B1-B5/EP1 six gates subprocess 全绿）。
- A2-REAL-1：对 `data/phase10_r1` 副本执行 `run_cycle_validation`，观测 `passed=true / cycle2_total=5`；原件零变更；结果仅观测，不构成 Alpha Validity。
- 判定语义零修改：`git diff --name-only 4d9a542..HEAD` 校验 scorecard / governance / policy / lifecycle / validation_runner / measure / memory / regime_label / news_archive / knowledge_graph / experiment / loop **零命中**。

## 变更面

- 新增：5 个 claim 模块、退出门脚本、6 个测试文件、`docs/audit/EP1_Phase11_exit_gate_report.*`、本 Log。
- 最小接线：`cli/alpha.py` 仅新增 `claim` 子命令。
- 未触碰任何禁触模块与 Phase 10 历史证据。

## 后续（不属本期，按 ADR-0514 Non-Goals 转交）

- News PIT（event_risk claim 前置，保持 INSUFFICIENT）。
- 真实 regime 切片测量（per_regime claim 前置）。
- XREG 跨 regime 只读聚合（cross_regime claim 前置）。
- 真实 signal 测量验收。
- walk-forward OOS、Economic Validity / Profitability / Trading Value、scheduler。

## Review Findings Resolution（2026-08-05，随 PR #4 更新）

按 receiving-code-review 工作流逐项验证并修复 Phase 11 Final Review 发现：

- **P1-1（成立，已修复）**：`claim_verdict.evaluate_claim` 新增 `lifecycle_db` 只读参数与 terminal 守卫——killed / DECAY / IC_BELOW_RANGE terminal 与 killed evidence 一律 `NOT_CLAIMED(terminal_hypothesis / terminal_evidence)`，顺序在 cycle sufficiency 之后（保持 Phase 10 dry-run `INSUFFICIENT(insufficient_oos_cycles)`）。**周期边界对齐（CycleLedger ADVANCED / terminal）超出当前可无冲突实现范围：Phase 10 假设无 CycleLedger ADVANCED 边界，强制对齐会改变 HG-4 冻结的 dry-run 结果；已作为 ADR follow-up 记录，未擅自宣称日历窗口符合 ADR 冻结语义。**
- **P2-1（成立，已修复）**：`claim_evidence` 增加 evidence↔panel 绑定：`factor_id` 必须存在于 panel（`factor_mismatch`）、`sample_n` 不得超出 panel ts 数（`sample_mismatch`）。
- **P2-2（成立，已修复）**：CLI 默认 `data/claim_submissions/`、freeze 默认开启、`CLAIMED` 必须携带 lifecycle + submission 记录（否则 `NOT_CLAIMED(missing_claim_evidence)`）；`--dry-run` 零产物。
- **P2-3（成立，已修复）**：`ClaimSubmission.label_db` + `_label_version_exists` 真实解析 RegimeLabelStore（label_version 必须存在于 store）；claim evidence 校验层可独立执行 HG-1。
- **P2-4（成立，已修复）**：每个 OOS 窗口只允许一个独立测量 run，多 run → `NOT_CLAIMED(duplicate_runs_in_window)`，杜绝 sample 重复计数。
- **P3-1（成立，已修复）**：trace 检查改为空/重复 trace_id 拒绝（不再恒真 no-op）。
- **P3-2（成立，已修复）**：panel 校验增加 4h timeframe（`panel_timeframe_mismatch`）与 symbol ⊆ universe（`panel_symbol_mismatch`）。

验证：claim 定向测试 **58 passed**；退出门断言扩展至 16 项；Phase 10 证据零变更。

## PERSIST-3 Cycle Boundary Implementation（2026-08-05，随 PR #4 更新）

- **`src/sigforge/layer7_evolution/alpha/cycle_boundary.py`（新增）**：`CycleBoundary` / `CycleResolution` / `resolve_cycle_boundaries(...)`（pure / read-only / deterministic / ZERO-WRITE）。
  - ADVANCED 主路径：只读 CycleLedger ADVANCED events → 有序、不重叠、`start < end`、`end_i == start_{i+1}` 相接；首区间 `cycle_start=None → data_cutoff+1d`；evidence-driven 唯一映射；per-cycle 独立 sample_n。
  - TERMINAL_FALLBACK：仅当无 ADVANCED 数据；读当前 hypothesis killed terminal 时间戳，单 hypothesis 至多 1 个边界 → 无法伪造 ≥3。
  - 结果语义：`insufficient_oos_cycles` / `missing_cycle_provenance` / `cycle_mapping_failed`。
- **`oos_split.partition_by_boundaries(...)`**：boundary 驱动分组（ordered / non-overlapping / run 唯一归属 / per-cycle sample_n 独立 / 无跨 cycle pooling）；`split_oos_windows` / `partition_oos` 保留为 legacy sampling utility，**不再承担 cycle identity**。
- **`claim_verdict`**：接入 `resolve_cycle_boundaries` + `partition_by_boundaries`；`ClaimVerdict.cycles`（boundary provenance：cycle_id/start/end/source/event_id/timestamp）；`CLAIMED` 必须真实 cycle provenance（无 provenance → `NOT_CLAIMED(missing_cycle_provenance)`；<3 → `INSUFFICIENT(insufficient_oos_cycles)`）。
- **`claim_evidence` / `cli/alpha.py`**：`ClaimSubmission.cycle_db` + `--cycle-db`（默认空 → terminal fallback）。
- **验证**：claim 定向测试 **78 passed**（新增 cycle_boundary 17 + partition 3）；退出门 **16/16 PASS**（HG-4 dry-run 保持 `INSUFFICIENT(insufficient_oos_cycles)`）；EP1 production wiring PASS；Phase 10 不可变（3 rows / measured / 210 / all / killed / falsified，SHA256 MATCH）；禁触模块零 diff；`is_oos` 0 命中；ZERO-WRITE 通过。

## Phase 12 Claim Correctness Guards（2026-08-05）

- **`src/sigforge/layer7_evolution/alpha/claim_guards.py`（新增，pure/read-only/deterministic）**：
  - `selection_timestamp(lifecycle_events)`：canonical creation event（events[0].timestamp）；
  - `selection_before_cutoff(lifecycle_events, data_cutoff)`：≤ cutoff pass；`> cutoff` → `selection_after_cutoff`；无 events → `missing_selection_provenance`；
  - `derive_measurement_window(panel_ts, run_ts, window_days)`：run 时刻 panel 中 ≤ run_ts 的最近 `window_days` 个 distinct ts（与 `list_timestamps` DESC-limit 语义一致）；
  - `cross_cycle_windows_independent(windows_by_cycle)`：跨 cycle 窗口两两不相交（同 cycle 多 run 不参与）。
- **`claim_evidence.py`**：`ClaimSubmission.window_days=210`；`read_panel_timestamps_readonly`（URI mode=ro + query_only，ZERO-WRITE）。
- **`claim_verdict.py` 接线顺序（冻结）**：cycle resolution → **selection-before-cutoff** → **measurement-window independence** → terminal guard → 既有统计 gates。Phase 10 dry-run 因 cycle sufficiency 先行而保持 `INSUFFICIENT(insufficient_oos_cycles)`。
- **失败语义**：`selection_after_cutoff` / `missing_selection_provenance` / `overlapping_measurement_windows`（均 `NOT_CLAIMED`）；malformed/不可推导窗口 → `cycle_mapping_failed`（conservative）。
- **验证**：Phase 12 定向 **21 passed**；claim 全量 **108 passed**；全量 pytest **2472 passed**（唯一失败为 `test_ccxt_registry` 网络快照瞬时抖动，独立运行 PASS，CI PASS）；Phase 10 不可变（SHA256 MATCH）；ZERO-WRITE 静态/对抗复验通过；禁触模块零 diff。

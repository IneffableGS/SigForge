# EP1 Phase 11 Implementation Plan — Alpha Validity Claim Gate（ADR-0514）

> **Status: Draft for Review – v0.1（待评审批准）**
> **For agentic workers:** 实施时 REQUIRED SUB-SKILL: superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans；任务按 checkbox（`- [ ]`）跟踪。
> **Freeze:** `docs/adr/0514-alpha-validity-claim-gate.md` v0.3 Approved · `docs/implementation/EP1_Phase11_Issue_Breakdown.md` v0.1 Approved（I1..I8）· **§0 四项不可绕过实现约束（HG-1..HG-4）**
> **Scope:** I1 `ClaimPolicy` v1 · I2 claim 证据读取 + REAL-PROV + label provenance · I3 OOS 切分 + research freeze · I4 统计判定（per-cycle 独立 bootstrap）· I5 ClaimVerdict · I6 `sf alpha claim` CLI · I7 退出门（Phase 10 dry-run）· I8 文档

**Goal:** 落地 ADR-0514 的只读 Alpha Validity Claim Gate，使真实市场 measured evidence 能经 ClaimPolicy v1 → OOS 重新判定 → per-cycle 统计 → ClaimVerdict 的完整可审计链路运行，且 Phase 10 真实证据 dry-run 必须保持 INSUFFICIENT。

**Architecture:** 五个新只读模块（claim_policy / claim_evidence / oos_split / claim_stats / claim_verdict）+ `sf alpha claim` CLI 薄接线 + 退出门脚本；全部复用既有只读原语（`load_validation_evidence`、`canonical_ic_value`、`information_ratio`、`rolling_ic_stability`），零修改既有判定语义。

**Tech Stack:** Python 3.x / pandas / numpy（block bootstrap，不新增 scipy/statsmodels 依赖）/ SQLite（只读 EvaluationLedger）/ pytest。

## 0. 不可绕过实现约束（HARD GATES，违反任一即阶段失败）

### HG-1 — EVID-CONTRACT 的 label_version provenance 完整性

- `ClaimSubmission` 必须携带 `label_version`（如 `pit_v1`）+ `label_coverage`（RegimeLabelStore 中匹配 label 的 ts 数 / 窗口内 ts 总数）+ `label_source`。
- regime 相关 claim（`per_regime` / `cross_regime`）在证据契约校验阶段执行：`label_version` 非空、可从 `RegimeLabelStore` 解析、覆盖统计可复核；缺失 / 覆盖不足 / 不可复核 → `INSUFFICIENT(label_provenance_incomplete)`。
- **禁止**任何默认值 / fallback / unknown 补全（延续 ADR-0510 D7）；`claim_evidence.py` 中 label 缺失路径必须显式短路 INSUFFICIENT。
- 落实点：I2 DoD + 退出断言 #11；静态守卫：新增 claim 模块中 `rg "label.*fallback|fallback.*label"` 为 0 命中。

### HG-2 — I3 OOS 必须由 research freeze + 时间窗口重新判定，禁止信任 is_oos

- OOS 窗口划分**只**使用 `ClaimSubmission.data_cutoff` 与 `ValidationEvidence.timestamp` 对应的测量时间；评估器任何代码路径**不得读取 `is_oos`**（即使未来 evidence 增加该字段）。
- 静态守卫：新增 claim 模块中 `rg "is_oos"` 为 0 命中（仅允许注释说明"禁用"）。
- 落实点：I3 DoD + 退出断言 #12；动态测试：构造带 `is_oos="IS"` 标签的证据，窗口划分结果必须与标签无关。

### HG-3 — I4 每个 OOS cycle 独立 bootstrap，禁止跨 cycle 采样

- 单侧 95% CI 的 block bootstrap 重采样**只在该窗口（cycle）的 IC 序列内进行**；禁止跨窗口 / 跨 cycle 合并样本。
- 每窗口 RNG 使用独立 seed 流（`window_seed = base_seed ^ (0x9E3779B97F4A7C15 * (window_index + 1))`，确定性且互不相关）。
- `claim_stats` 只暴露单窗口输入 API `(normalized_ics, policy, window_seed)`；不提供批量合并入口。
- 落实点：I4 DoD + 退出断言 #13；测试：两窗口序列差异显著时各窗口 CI 只反映本窗口；API 形态断言（无 pooling 入口）。

### HG-4 — Phase 10 dry-run 必须保持 INSUFFICIENT(insufficient_oos_cycles)

- 退出门对 H-R1 / H-R2 / H-R3 的真实 dry-run 判定**必须**为 `INSUFFICIENT(insufficient_oos_cycles)`（当前仅 1 个完整 OOS 窗口 < 3）。
- **禁止**为产生 CLAIMED 而：扩展 OOS 窗口、放宽 `sample_n`、合并周期、修改历史 evidence payload、重跑 `run_validation`、降低任何门槛。
- 执行前后对 `data/phase10_r1/sigforge_evaluation.db` + `alpha_lifecycle.db` 做行数 + sha256 零变更断言。
- 落实点：I7 退出断言 #5 + #14；dry-run 中出现任何 CLAIMED 或任何证据变更 → 退出码 1（FAIL）。

## 1. 执行阶段总览（P0 → P4）

```
P0 基线核验（只读，零变更）                 → 前置门
P1 I1 ClaimPolicy + I2 evidence/provenance （HG-1）
P2 I3 oos_split（HG-2）+ I4 claim_stats（HG-3）
P3 I5 claim_verdict + I6 CLI
P4 I7 exit gate（HG-4 dry-run）+ I8 文档
```

## 2. 变更面

**允许新增**：`src/sigforge/layer7_evolution/alpha/claim_policy.py` / `claim_evidence.py` / `oos_split.py` / `claim_stats.py` / `claim_verdict.py` / `scripts/phase11_claim_exit_gate.py` / `tests/test_claim_*.py` / `tests/test_cli_claim.py` / `docs/audit/claim/` / `data/claim_submissions/` / Log 与报告。
**允许最小接线**：`src/sigforge/cli/alpha.py` 仅新增 `claim` 子命令（注册 + dispatch）。
**禁止触碰**：`scorecard.py` / `governance.py` / `policy.py` / `lifecycle.py` / `validation_runner.py` / `measure.py` / `memory.py`（ValidationEvidence 结构）/ `regime_label.py` / `news_archive.py` / `knowledge_graph.py` / `experiment.py` / `loop.py` / 既有退出门 / Phase 10 证据库。

## 3. 阶段与 Issue 明细

### P0 — 基线核验（只读，零代码变更）

- **Objective**：锁定基线数字，确认前置条件（ADR-0514 v0.3、IB v0.1、master@4d9a542、Phase 10 证据存在）。
- **Implementation steps**
  - 1. 记录 `rtk git status`（允许未跟踪：ADR-0514 + IB 两份文档）与 `rtk git log -1`（4d9a542）。
  - 2. 核验 `data/phase10_r1/sigforge_evaluation.db` 存在且含 3 条 `kind='alpha_validation'` 证据（H-R1/2/3）。
  - 3. 跑定向基线：既有 B1/B2/B3/B4/B5/EP1 退出门（subprocess 全绿）与 269 定向集代表子集，记录数字。
- **Tests**：无新增；基线记录于 `docs/audit/EP1_Phase11_p0_baseline.md`。
- **Boundary Assertions**：PARITY-2。
- **DoD**：基线数字落盘；无任何代码变更；任一既有门 FAIL → BLOCK（先修复既有，不进 P1）。

### P1 — I1 `ClaimPolicy` v1 + I2 证据读取 / REAL-PROV / label provenance（HG-1）

#### P1-I1 `ClaimPolicy` v1 数据对象

- **Objective**：冻结默认值、版本化、独立 claim plane 的纯数据对象（CPOL-V1）。
- **Implementation steps（TDD）**
  - 1. 先写失败测试 `tests/test_claim_policy.py`：
    - `test_defaults_frozen`（sample_n_min=200 / ic_ir_min=0.30 / hit_rate_min=0.52 / stability_min=0.60 / ci_level=0.95 / ci_lower_bound_min=0.0 / min_oos_cycles=3 / bootstrap_r=5000 / version="claim_policy_v1"）；
    - `test_no_ic_method_dimension`（构造/访问 ic_method 字段 → AttributeError）；
    - `test_invalid_bounds_raise`（sample_n_min<1、ic_ir_min<0、cycles<3、ci_level∉(0,1) → ValueError）；
    - `test_does_not_import_validation_policy`（模块源码不含 `from ...policy import ValidationPolicy`）。
  - 2. 运行 `rtk pytest tests/test_claim_policy.py -v`，预期 FAIL（模块不存在）。
  - 3. 实现 `src/sigforge/layer7_evolution/alpha/claim_policy.py`：`@dataclass(frozen=True) class ClaimPolicy` + `__post_init__` 边界校验。
  - 4. 运行上述测试，预期 PASS。
- **Tests**：`tests/test_claim_policy.py`（4 用例）。
- **Boundary Assertions**：CPOL-V1、GATE-AND。
- **DoD**：4 用例全绿；`git diff --name-only` 仅含新增文件。

#### P1-I2 claim 证据读取 + REAL-PROV + label provenance（HG-1）

- **Objective**：读取并过滤真实 measured evidence；按 ClaimSubmission 校验 universe/panel/label 三重 provenance；违反 → INSUFFICIENT（EVID-CONTRACT / REAL-PROV / HG-1）。
- **Implementation steps（TDD）**
  - 1. 先写失败测试 `tests/test_claim_evidence.py`：
    - `test_injected_evidence_rejected`（ics 注入 evidence 被过滤，不得入 claim 证据集）；
    - `test_real_provenance_missing_for_synthetic_panel`（无 universe 契约的面板 → `INSUFFICIENT(real_provenance_missing)`）；
    - `test_universe_fingerprint_mismatch`（提交物 fingerprint ≠ `data/universe/<version>.json` → `INSUFFICIENT(universe_fingerprint_mismatch)`）；
    - `test_panel_unavailable`（panel_db 缺失/不可读 → `INSUFFICIENT(panel_unavailable)`）；
    - `test_label_provenance_complete` / `test_label_provenance_incomplete`（HG-1：per_regime claim 缺 label_version 或覆盖不足 → `INSUFFICIENT(label_provenance_incomplete)`）；
    - `test_phase10_panel_passes_real_prov`（universe `binance_spot_v1` + fingerprint `973815b94920` + `data/factor_panel_phase10.db` → REAL-PROV 通过）。
  - 2. 运行 `rtk pytest tests/test_claim_evidence.py -v`，预期 FAIL。
  - 3. 实现 `src/sigforge/layer7_evolution/alpha/claim_evidence.py`：
    - `ClaimSubmission`（frozen dataclass：hypothesis_id / claim_type / data_cutoff / window_end / universe_version / fingerprint / panel_db / label_version / label_coverage / label_source / seed）；
    - `load_claim_evidence(submission, evaluation_ledger) -> ClaimEvidenceSet | ClaimInsufficiency`（复用 `load_validation_evidence`，过滤 `measurement_source=="measured"`，执行 REAL-PROV 1–4 与 HG-1 label 校验；无 fallback）。
  - 4. 运行上述测试，预期 PASS。
- **Tests**：`tests/test_claim_evidence.py`（7 用例）。
- **Boundary Assertions**：EVID-CONTRACT、REAL-PROV-1、HG-1、ZERO-WRITE。
- **DoD**：7 用例全绿；静态守卫 `rg "fallback" src/sigforge/layer7_evolution/alpha/claim_evidence.py` 仅允许注释性提及。

### P2 — I3 OOS 切分（HG-2）+ I4 统计判定（HG-3）

#### P2-I3 OOS 周期切分 + research freeze

- **Objective**：按 data_cutoff 与证据时间重新划分 ≥3 个连续不重叠窗口；检测 research freeze 冲突；聚合 per-window 证据（OOS-FREEZE / PERSIST-3 / HG-2）。
- **Implementation steps（TDD）**
  - 1. 先写失败测试 `tests/test_oos_split.py`：
    - `test_windows_non_overlapping_contiguous`；
    - `test_window_requires_200_samples`（窗口内 IC ts < 200 → 视为不完整）；
    - `test_insufficient_cycles_insufficient`（完整窗口 < 3 → `INSUFFICIENT(insufficient_oos_cycles)`）；
    - `test_never_reads_is_oos`（HG-2：构造带 `is_oos="IS"` 的证据，窗口划分结果与标签无关；同时 `rg "is_oos" src/sigforge/layer7_evolution/alpha/oos_split.py` 为 0 命中）；
    - `test_freeze_conflict_not_claimed`（先前提交物窗口与本次重叠 → `NOT_CLAIMED(oos_freeze_conflict)`）；
    - `test_submission_record_idempotent`（同 hypothesis + 同 data_cutoff 重复 `--record-submission` 零重复）。
  - 2. 运行 `rtk pytest tests/test_oos_split.py -v`，预期 FAIL。
  - 3. 实现 `src/sigforge/layer7_evolution/alpha/oos_split.py`：
    - `split_oos_windows(evidence_timestamps, data_cutoff, window_end, min_samples) -> list[OosWindow]`（连续不重叠；窗口边界为日历日）；
    - `check_freeze_conflict(submission, submissions_dir) -> FreezeCheck`（重叠 → NOT_CLAIMED）；
    - `record_submission(submission, submissions_dir) -> Path`（幂等）。
  - 4. 运行上述测试，预期 PASS。
- **Tests**：`tests/test_oos_split.py`（6 用例）。
- **Boundary Assertions**：OOS-FREEZE、PERSIST-3、HG-2、ZERO-WRITE。
- **DoD**：6 用例全绿；`is_oos` 静态守卫 0 命中。

#### P2-I4 per-window 统计判定（AND hard gates / FALSIFIED / HG-3）

- **Objective**：per-window 方向归一化统计 + 独立 block bootstrap 单侧 95% CI；AND gates；FALSIFIED 判定（GATE-AND / CLAIM-FALSIFIED / CPOL-V1 / HG-3）。
- **Implementation steps（TDD）**
  - 1. 先写失败测试 `tests/test_claim_stats.py`：
    - `test_window_gate_all_conditions_and`（每个 AND 条件单独翻转 → 该窗口不通过；全部满足 → 通过）；
    - `test_ci_per_window_isolated`（HG-3：两窗口序列显著不同时，各窗口 CI 只反映本窗口；合并采样会改变 CI → 断言 API 只接受单窗口输入）；
    - `test_no_cross_cycle_pooling_api`（`claim_stats` 无批量合并函数/参数）；
    - `test_ci_deterministic_same_seed`（同窗口同 seed 两次结果一致）；
    - `test_falsified_when_ci_upper_below_zero_or_in_noise_band`；
    - `test_direction_normalization_via_canonical`（复用 `canonicalize_ic_series`，short 方向取负）。
  - 2. 运行 `rtk pytest tests/test_claim_stats.py -v`，预期 FAIL。
  - 3. 实现 `src/sigforge/layer7_evolution/alpha/claim_stats.py`：
    - `window_claim_stats(normalized_ics, policy, window_seed) -> WindowClaimStats`（ic_mean / ic_ir（复用 `information_ratio`）/ hit_rate / stability（复用 `rolling_ic_stability`）/ ci_lower（circular block bootstrap：block length = max(1, int(sqrt(n)))，R=5000，window_seed 派生 RNG）/ ci_upper）；
    - `evaluate_window(window_stats, normalized_ic_mean, falsifiable_ic_range, policy) -> bool`（AND gates）；
    - `decide_falsified(window_stats, normalized_ic_mean, falsifiable_ic_range) -> bool`。
  - 4. 运行上述测试，预期 PASS。
- **Tests**：`tests/test_claim_stats.py`（6 用例）。
- **Boundary Assertions**：GATE-AND、CPOL-V1、CLAIM-FALSIFIED、PERSIST-3、HG-3。
- **DoD**：6 用例全绿；无跨窗口合并入口；bootstrap 确定性测试通过。

### P3 — I5 ClaimVerdict + I6 `sf alpha claim` CLI

#### P3-I5 ClaimVerdict 输出与报告（零写入）

- **Objective**：聚合窗口判定为 hypothesis-level `ClaimVerdict`，输出 JSON + Markdown（ZERO-WRITE / CLAIM-2 / GROSS-ONLY）。
- **Implementation steps（TDD）**
  - 1. 先写失败测试 `tests/test_claim_verdict.py`：
    - `test_verdict_states`（CLAIMED / NOT_CLAIMED / INSUFFICIENT / FALSIFIED 枚举与理由码）；
    - `test_zero_write`（评估前后 EvaluationLedger / LifecycleLedger / Registry 行数不变）；
    - `test_report_json_and_md`（字段完整：提交物 / REAL-PROV 结果 / 窗口划分 / per-window 统计 / AND gate 明细 / 判定 + 理由码 / HR-C2 声明）；
    - `test_insufficient_and_falsified_reports_independent`。
  - 2. 运行 `rtk pytest tests/test_claim_verdict.py -v`，预期 FAIL。
  - 3. 实现 `src/sigforge/layer7_evolution/alpha/claim_verdict.py`：`ClaimVerdict`（frozen dataclass）+ `evaluate_claim(...) -> ClaimVerdict` + `write_report(verdict, out_dir) -> (json_path, md_path)`。
  - 4. 运行上述测试，预期 PASS。
- **Tests**：`tests/test_claim_verdict.py`（4 用例）。
- **Boundary Assertions**：ZERO-WRITE、EVID-CONTRACT、CLAIM-2、GROSS-ONLY。
- **DoD**：4 用例全绿；报告含 HR-C2 声明。

#### P3-I6 `sf alpha claim` CLI（只读）

- **Objective**：人类可触发的只读 claim 评估入口（CLAIM-2 / CLAIM-ALL / EVENT-RISK / NO-SCHED-1）。
- **Implementation steps（TDD）**
  - 1. 先写失败测试 `tests/test_cli_claim.py`：
    - `test_assess_all_help` / `test_assess_json` / `test_assess_md`；
    - `test_exit_codes`（成功产出判定=0，含 INSUFFICIENT/FALSIFIED；参数/加载错误=1）；
    - `test_dry_run_zero_write`；
    - `test_per_regime_short_circuit`（`INSUFFICIENT(regime_slice_evidence_missing)`）；
    - `test_cross_regime_short_circuit`（`INSUFFICIENT(cross_regime_evidence_missing)`）；
    - `test_event_risk_short_circuit`（effective_regime="event_risk" → `INSUFFICIENT(news_pit_missing)`）；
    - `test_all_global_baseline_evaluable`（CLAIM-ALL：all 类型不短路，走完整评估）。
  - 2. 运行 `rtk pytest tests/test_cli_claim.py -v`，预期 FAIL。
  - 3. 实现：在 `src/sigforge/cli/alpha.py` 的 subparser 注册函数内新增 `claim = alpha_sub.add_parser("claim", ...)` + `claim_assess = claim_sub.add_parser("assess", ...)` 与 dispatch；`cmd_alpha_claim_assess(args)` 装配 ClaimSubmission → I2/I3/I4/I5 链路 → 输出/退出码；不触碰其他子命令。
  - 4. 运行上述测试 + `rtk pytest tests/test_cli_alpha_validate.py -q`（回归），预期 PASS。
- **Tests**：`tests/test_cli_claim.py`（7 用例）。
- **Boundary Assertions**：CLAIM-2、CLAIM-ALL、EVENT-RISK、ZERO-WRITE、NO-SCHED-1。
- **DoD**：7 用例全绿；`sf alpha claim --help` 与实现一致。

### P4 — I7 退出门（HG-4 dry-run）+ I8 文档

#### P4-I7 退出门脚本 + 验收报告

- **Objective**：`scripts/phase11_claim_exit_gate.py` 全绿；Phase 10 真实 dry-run 强制 `INSUFFICIENT(insufficient_oos_cycles)`（HG-4）。
- **Implementation steps**
  - 1. 实现 `scripts/phase11_claim_exit_gate.py`，固定输出 `docs/audit/EP1_Phase11_exit_gate_report.md` + JSON；含 14 项断言：
    1. ClaimPolicy v1 默认值冻结；
    2. AND hard gates 语义；
    3. 零写入（行数不变）；
    4. REAL-PROV：Phase 10 面板通过 / synthetic 拒绝；
    5. **HG-4**：H-R1/2/3 dry-run 判定 == `INSUFFICIENT(insufficient_oos_cycles)`；出现 CLAIMED → FAIL；
    6. injected 证据永不入 claim；
    7. `sf alpha claim --help` 一致；
    8. 既有 B1/B2/B3/B4/B5/EP1 门回归 PASS（PARITY-2）；
    9. A2-REAL-1：`sf alpha cycle check`（`data/phase10_r1/`）只读观测记录，不写入 verdict；
    10. 报告含 HR-C2 声明；
    11. **HG-1**：label provenance 完整性测试全绿 + 静态扫描零 fallback；
    12. **HG-2**：`rg "is_oos"` 新增 claim 模块 0 命中 + 动态测试全绿；
    13. **HG-3**：per-cycle 独立 bootstrap 测试全绿 + 无 pooling API；
    14. **HG-4 零变更**：dry-run 前后 `data/phase10_r1/*.db` 行数 + sha256 一致。
  - 2. 运行 `rtk python scripts/phase11_claim_exit_gate.py`，预期全部 PASS、退出码 0；任一 FAIL → 修复（不改历史证据、不降门槛）。
- **Tests**：退出门自检 + 定向 pytest 复用。
- **Boundary Assertions**：全部 15 项 + HG-1..HG-4。
- **DoD**：14 项断言全 PASS；报告双结论（`phase11_claim_gate` + `real_market_claim_dry_run` 观测）。

#### P4-I8 文档

- **Objective**：`docs/implementation/EP1_Phase11_Implementation_Log.md`；ADR-0514 追加 Implemented 状态行（不改任何冻结条款）。
- **Implementation steps**：Log 覆盖 P0–P4 产物、测试与验收数字；ADR-0514 文件仅追加一行实施状态（Approval Record 区）。
- **DoD**：Log 完整；ADR-0514 冻结条款零 diff（除新增状态行）。

## 4. 测试执行顺序

1. P0 基线先行（既有门全绿为前置）。
2. 每 Issue TDD：失败测试 → 实现 → 定向全绿。
3. 每阶段收尾：`git diff --name-only` 变更面审计 + 定向回归（`test_validation_runner.py` / `test_cli_alpha_validate.py` / `test_alpha_memory_view.py`）。
4. P4 全量定向：claim 6 个测试文件 + 既有 269 定向代表集。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束）。

## 5. 失败矩阵

| 失败模式 | 处置 |
|---|---|
| P0 既有门 FAIL | BLOCK：先修既有，不进 P1 |
| 任一 HG 违反（HG-1..4） | 阶段 FAIL：修复实现或测试，禁止改历史证据 / 降门槛 |
| dry-run 出现 CLAIMED 或证据变更 | HG-4 FAIL → 退出码 1；如实记录 |
| bootstrap 不确定性 | 固定 seed 流；失败即修 RNG 派生 |
| 范围膨胀（吸收 News PIT / XREG / slice / signal） | 拒绝；Non-Scope 清单 + 变更面审计 |
| 触碰既有判定模块 | `git diff --name-only` 审计失败 → 回退该改动 |

## 6. DoD（阶段级）

- [ ] P0：基线记录，零变更。
- [ ] P1：I1（4 用例）+ I2（7 用例）全绿；HG-1 落实。
- [ ] P2：I3（6 用例）+ I4（6 用例）全绿；HG-2 / HG-3 落实。
- [ ] P3：I5（4 用例）+ I6（7 用例）全绿；CLI 冒烟。
- [ ] P4：退出门 14 项断言全 PASS；dry-run 保持 INSUFFICIENT；Log + ADR 状态行。
- [ ] 全程：SCOPE 零违例；判定语义零修改；无 CLAIMED 输出；不执行 backfill / scheduler / 新引擎。

## 7. 最终验收程序

1. 退出门 14 项断言全 PASS → `phase11_claim_gate = PASS`。
2. `real_market_claim_dry_run` 记录：3 假设均 `INSUFFICIENT(insufficient_oos_cycles)`，无 CLAIMED，证据零变更（HG-4）。
3. 报告明确：Alpha Validity 仍 **NOT CLAIMED**；ClaimVerdict ≠ Alpha Validity 自动转化（HR-C2）。
4. 判定语义零修改审计 + 全量定向回归全绿。
5. 任一 Gate 未过 → 如实记录，不宣称完成；不修改历史证据、不降门槛。

## 8. Git / Commit 边界

- 分阶段提交：P1（claim_policy + claim_evidence）→ P2（oos_split + claim_stats）→ P3（claim_verdict + CLI）→ P4（退出门 + 文档）。
- **本 Plan 创建阶段（本轮）**：不修改生产代码、不创建 branch、不 commit、不 push。

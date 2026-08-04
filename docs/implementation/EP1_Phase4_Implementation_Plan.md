# EP1 Phase 4 Implementation Plan — measure_ic_series 性能优化（factor 单遍测量）

> **Status: Draft for Review — v0.1**
> **Freeze:** `docs/audit/migration-impact-measure-ic-series-performance.md`（D1..D4 全部 A，已确认）· `docs/implementation/EP1_Phase4_Issue_Breakdown.md` v0.1（5 issues, approved；评审建议 3 条已吸收）
> **评审点（本计划冻结三项实现决策）：**
> ① **oracle-first（评审建议 1）**：I1 先锁定旧实现输出（parity 测试先落、先绿），任何调用路径切换（I2/I3）不得先于 oracle 锁定启动。
> ② **正确性优先（评审建议 2）**：parity 零 diff + 判定不变 + save_ic 语义不变是成功首要标准；计时 ≥3× 是 D4 必要性能门（bench 门禁），不是"优化成功"的唯一标准。
> ③ **oracle 保留（评审建议 3）**：`factor_window_returns` 保留为 legacy/reference implementation 兼 P4 parity oracle，本阶段仅解除 `_measure` 对它的生产调用；不删不改语义。
> **范围:** `measure.py` 新增 `factor_ic_series_with_returns`；`measure_ic_series` factor 分支与 `validation_runner._measure` factor 分支改用；保留 save_ic（D2/D5）；`build_factor_report` / `layer2_factor/ic.py` / `layer2_factor/store.py` / signal 路径 / 引擎判定（scorecard/governance/memory/lifecycle/experiment）零改动。

## 1. 实施总则
- **oracle-first（评审建议 1）**：oracle = `build_factor_report(include_ic_series=True).ic_series`（IC 点）+ `factor_window_returns(...)`（wr 派生，评审建议 3 参考实现）。I1-a 先以 oracle 断言新函数输出并全绿（= 锁定旧实现输出），I2/I3 仅在锁定完成后切换调用路径。
- **正确性优先（评审建议 2）**：优化成功的首要标准 = parity 零 diff + 判定不变 + save_ic 语义不变；计时 ≥3× 是 D4 必要性能门（bench 低于阈值退出码 1），不是唯一标准。计时不达标 → 记录并评估后续优化（如 store 批量查询），不得为提速修改测量语义。
- **零删除纪律（评审建议 3）**：`factor_window_returns` 保留为 legacy/reference implementation + P4 parity oracle；本阶段仅解除 `_measure` 对它的生产调用，不删不改语义（docstring 标注 oracle 地位）。
- **零引擎改动**：`build_factor_report` / `layer2_factor/ic.py` / `layer2_factor/store.py` / scorecard / governance / memory / lifecycle / hypothesis_registry / experiment 全部零改动；Phase 4 只改 `measure.py` / `validation_runner.py`（仅 `_measure` factor 分支）+ 新测试 + 新脚本 + 文档。
- **零公式复制**：复用 `layer2_factor.ic.cross_sectional_ic_at_ts` + `information_ratio`；跳过规则（`len(forward) < 3`、pearson None）与 `_ic_series` 逐点一致。
- **D5 延续（D2）**：lean 路径非空序列时 `store.save_ic(...)`，`factor_ic` 表写行为与 `compute_ic_from_store` 同源一致。

## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认：parity / validation_runner / cli_alpha_validate / factor_research 定向全绿 | — | S | 基线全绿，`test_generic_ic_measurement.py` 未修改 |
| P1 | oracle-first 实施：I1（锁定 + lean 函数）→ I2（measure_ic_series 切换）→ I3（_measure 切换） | I1, I2, I3 | M | oracle 测试全绿；`test_generic_ic_measurement.py` 零 diff 全绿；`test_validation_runner.py` 全绿 |
| P2 | 计时基准 + parity 补强 + 文档合入 | I4, I5 | M | bench ≥3×（门禁）；parity 补强全绿；A2/B1 门全绿 |

## 3. 相位实施明细
### P0 — 基线确认
- **动作:** 跑定向基线：`tests/test_generic_ic_measurement.py`（parity 冻结基线，确认 diff 为空）、`tests/test_validation_runner.py`、`tests/test_cli_alpha_validate.py`、factor_research 相关定向；记录通过数。
- **验收:** 基线全绿；`test_generic_ic_measurement.py` 未修改。

### P1 — oracle-first（I1 → I2 → I3；I2/I3 依赖 I1 全绿）
- **I1 (M)：锁定 oracle + 新增 `factor_ic_series_with_returns`**
  - **I1-a（oracle 锁定，评审建议 1）**：新增 parity 测试，先于任何调用路径切换落盘并全绿：
    - `factor_ic_series_with_returns(...).points` == `build_factor_report(include_ic_series=True).ic_series`（逐点 ts/ic）；
    - wr == `factor_window_returns(factor_store, exchange=..., horizon=..., ics_ts=[p.ts ...])`（评审建议 3：oracle 即 reference implementation，含 ics_ts 对齐断言）。
  - **I1-b（实现）**：`factor_ic_series_with_returns(factor_store, *, exchange, factor_id, horizon, window_days) -> tuple[list[IcPoint], list[float]]`：
    - 单遍：`list_timestamps(limit=max(window_days, 10))` → per-ts `load_panel` + `load_forward_returns`；`len(forward) < 3` continue；`cross_sectional_ic_at_ts` 返回 None → 跳过（与 `_ic_series` 逐点一致）；
    - 同遍产出对齐 wr（per-ts 等权 forward 均值，与 IC 点位置对齐；ADR-0506 AD-2）；
    - 聚合（ic_mean / ic_ir / hit_rate / sample_n=len(points)）由序列重算，非空时 `store.save_ic(...)`（D2）；空序列返回 `([], [])` 且零写；
    - 复用 `cross_sectional_ic_at_ts` + `information_ratio`（零公式复制）。
  - **验收:** I1-a 测试全绿（oracle 锁定完成）；lean 与旧输出逐点一致；save_ic 行内容（ic_mean/ic_ir/hit_rate/sample_n）与 `compute_ic_from_store` 同源一致。
  - **测试:** `tests/test_factor_ic_series_with_returns.py`（parity oracle + 对齐 + 空序列零写 + save_ic 落行）。
  - **依赖:** 无。
- **I2 (S)：`measure_ic_series` factor 分支改用 lean**
  - factor 分支改调 `factor_ic_series_with_returns` 并只返回 `points`（行为面 = IC 点 + save_ic 副作用，与现状一致）。
  - **验收:** `tests/test_generic_ic_measurement.py` 零 diff 且全绿（`test_matches_build_factor_report_series` 自动断言 parity）。
  - **依赖:** I1 全绿（oracle 锁定完成）。
- **I3 (S)：`validation_runner._measure` factor 分支改用 lean（同遍取 wr）**
  - `_measure` factor 分支：`points, returns = factor_ic_series_with_returns(...)`，返回 `(ics, returns, WINDOW_RETURNS_FACTOR)`；
  - `factor_window_returns` 保留为 legacy/reference implementation + P4 parity oracle（评审建议 3），docstring 标注 oracle 地位，**不再被 `_measure` 生产调用**，不删不改；
  - `build_ics` / `provider_for` 经 `measure_ic_series` 自动获益（零改动）。
  - **验收:** `run_validation` 判定不变（IC/wr 同 → scorecard/gate 同）；`tests/test_validation_runner.py` 全绿（含 `test_provider_is_pure_measurement`：仅断言 ledger/evidence 零写，save_ic 兼容）。
  - **依赖:** I1 全绿。

### P2 — 计时基准 + parity 补强 + 文档（I4 → I5）
- **I4 (M)：`scripts/bench_measure_ic_series.py` + parity 补强**
  - bench：固定 seed 面板（220ts×10sym，seed=42 同 ep1 fixture 模式），对比 `build_factor_report(include_ic_series=True)` vs lean 单遍，输出计时与加速比；`--threshold 3.0`（D4 性能门），低于阈值退出码 1；
  - **门禁语义（评审建议 2）**：bench 是必要不充分验收门——加速比 ≥3× 必须通过，但成功判定以 P1 正确性验收为准；bench 失败只代表性能门未过，不代表 parity 失败，不得为提速改语义；
  - parity 补强测试：lean IC 点 == `measure_ic_series` factor 分支 == `build_factor_report.ic_series`；wr == `factor_window_returns`（oracle，含 ics_ts 对齐断言）。
  - **依赖:** P4-I1 ~ I3。
- **I5 (S)：文档 + 回归 + 合入**
  - `docs/implementation/EP1_Phase4_Implementation_Log.md`；`docs/audit/migration-impact-measure-ic-series-performance.md` §S3 遗留行标记完成；
  - 回归：定向（validation_runner / generic_ic_measurement / cli_alpha_validate / factor_research）+ A2/B1 退出门；
  - **验收:** `git diff --name-only` 仅 `measure.py` / `validation_runner.py` / 新测试 / 新脚本 / 文档；`test_generic_ic_measurement.py` 零 diff；A2/B1 门全绿。
  - **依赖:** P4-I1 ~ I4。

## 4. 测试执行顺序
1. **P0 基线**（先于一切实现）：`test_generic_ic_measurement.py`（记录零 diff）/ `test_validation_runner.py` / `test_cli_alpha_validate.py` / factor_research 定向。
2. **P1**：I1-a oracle parity 先落并全绿 → I1-b 实现 → I2 切换（`test_generic_ic_measurement.py` 零 diff 全绿）→ I3 切换（`test_validation_runner.py` 全绿）。
3. **P2**：bench（≥3× 门禁）→ parity 补强全绿 → I5 回归 + A2/B1 退出门。
4. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| lean 与旧实现数值漂移（聚合/hit_rate/save_ic 偏差） | 高 | I1-a oracle 先锁定（评审建议 1）；逐点 parity 断言；save_ic 行内容与 `compute_ic_from_store` 同源断言 |
| 切换后 parity 测试被"顺手修改"掩盖回归 | 高 | `test_generic_ic_measurement.py` 零改动断言（I2 验收硬约束） |
| 性能门不达标时诱惑改语义/降正确性 | 中 | 评审建议 2 冻结：≥3× 是必要门非唯一标准；不达标记录并评估后续优化（store 批量查询），不改测量语义 |
| `factor_window_returns` 被后续维护误删 | 中 | 评审建议 3 冻结：docstring 标注 oracle 地位；测试引用即保护；零删除纪律记录 |
| 退出门重写已跟踪产物（时间戳） | 中 | 跑完 `git checkout --` 还原（沿用既有纪律） |
| 范围膨胀（store 批量查询/信号路径/引擎改动被引入） | 高 | 选项 C 拒绝记录；DoD 零引擎改动断言 |

## 6. 定义完成（EP1 Phase 4 DoD）
- [ ] P0 基线确认：parity / validation_runner / cli_alpha_validate / factor_research 定向全绿
- [ ] I1：`factor_ic_series_with_returns` 实现 + oracle 锁定测试全绿（先于任何调用路径切换）
- [ ] I2：`measure_ic_series` factor 分支改用 lean；`test_generic_ic_measurement.py` 零 diff 全绿
- [ ] I3：`_measure` factor 分支改用 lean；`factor_window_returns` 保留为 oracle，不再被生产调用；`test_validation_runner.py` 全绿
- [ ] I4：bench ≥3×（门禁）；parity 补强全绿
- [ ] I5：Implementation Log + S3 遗留行标记完成；A2/B1 门全绿
- [ ] 正确性优先验收（首要）：parity 零 diff + 判定不变 + save_ic 语义不变
- [ ] 零引擎改动：`git diff --name-only` 仅 `measure.py` / `validation_runner.py` / 新测试 / 新脚本 / 文档

## 7. Phase 4 之后（记录，不在本期）
- store 批量查询优化（选项 C）：若 bench 达 3× 仍不够，下一步降低 per-ts SQLite 连接开销，独立工作项。
- 信号路径性能对标：`signal_ic_series_with_returns` 已单遍，无需同优化。
- legacy adapter 清理评估：`build_factor_report` 内部 4 遍扫描的其余消费方（quintile/decay）是否移除，EP1 之外独立评审。

# EP1 Phase 4 Issue Breakdown — measure_ic_series 性能优化（factor 单遍测量）

> **Status: Draft for Granularity Review**
> **Freeze:** `docs/audit/migration-impact-measure-ic-series-performance.md`（四项决策 D1..D4 全部 A，已确认）
> **前置材料:** `docs/audit/migration-impact-measure-ic-series-performance.md`、`docs/implementation/EP1_Phase2_Implementation_Log.md` §遗留 S3、ADR-0506 v0.2（AD-2 wr 对齐语义）
> **范围:** factor 测量路径单遍化：`measure.py` 新增 `factor_ic_series_with_returns`，`measure_ic_series` factor 分支与 `validation_runner._measure` factor 分支改用；保留 save_ic（D5）；`build_factor_report` 与 `layer2_factor/store.py` **零改动**；signal 路径零改动；引擎判定（scorecard/governance/memory/lifecycle）零改动。

## 0. 已冻结决策（承接影响分析 §4，全部 A）
- **D1（A）**：落点 = `measure.py` 新函数 + `_measure` factor 分支改用；与 signal 侧 `signal_ic_series_with_returns` 对称。
- **D2（A）**：lean 路径保留 save_ic（D5 延续；`factor_ic` 表写行为不变，消费方 API/CLI 无感知）。
- **D3（A）**：`build_factor_report` 零改动（其余消费方隔离）。
- **D4（A）**：验收 = parity 零 diff + 判定不变 + 计时 ≥3x。

## 1. 目标
把 factor 测量从 **5 遍全窗口扫描**（`build_factor_report` 4 遍 + wr 1 遍，~1.07s/假设）降到 **1 遍**（~0.21s，实测 ~5x），消除 harness 不消费的 quintile/decay 死重量，同时保持：
- IC 序列逐点 parity（`measure_ic_series == build_factor_report.ic_series`）；
- wr 派生语义不变（ADR-0506 AD-2：per-ts 等权 forward 均值，与 ics_ts 对齐）；
- save_ic 副作用不变（D5）。

## 2. Issue 列表

### P4-I1: `measure.py` 新增 `factor_ic_series_with_returns`
- **契约:** 影响分析 §3 选项 A + ADR-0506 AD-2（对齐规则）。
- **范围:**
  - `factor_ic_series_with_returns(factor_store, *, exchange, factor_id, horizon, window_days) -> tuple[list[IcPoint], list[float]]`；
  - 单遍：`list_timestamps(limit=max(window_days, 10))` → per-ts `load_panel` + `load_forward_returns`；跳过规则与 `_ic_series` 逐点一致（`len(forward) < 3` continue；pearson None → 跳过）；
  - 同遍产出对齐 wr（per-ts forward 均值，位置对齐 IC 点）；
  - 聚合（ic_mean / ic_ir=information_ratio / hit_rate / sample_n=len(ics)）由序列重算，非空时 `store.save_ic(...)`（D2）；空序列返回 `([], [])` 且不写；
  - 复用 `layer2_factor.ic.cross_sectional_ic_at_ts` + `information_ratio`（零公式复制）。
- **验收:** 输出与 `build_factor_report(include_ic_series=True).ic_series` + 现 `factor_window_returns` 逐点一致；save_ic 行内容与 `compute_ic_from_store` 同源一致（ic_mean/ic_ir/hit_rate/sample_n）。
- **测试:** 新增 `test_factor_ic_series_with_returns`（parity + 对齐 + 空序列零写 + save_ic 落行）。
- **依赖:** 无。**风险:** 低（同公式同输入）。

### P4-I2: `measure_ic_series` factor 分支改用 lean
- **契约:** 影响分析 §3 选项 A；M1 parity 冻结。
- **范围:** factor 分支改为调 `factor_ic_series_with_returns` 并只返回 `points`（行为面 = 只消费 IC 点 + save_ic 副作用，与现状一致）。
- **验收:** `tests/test_generic_ic_measurement.py` **零 diff 且全绿**（`test_matches_build_factor_report_series` 自动断言 parity）。
- **测试:** 既有测试零改动。**依赖:** P4-I1。

### P4-I3: `validation_runner._measure` factor 分支改用 lean（同遍取 wr）
- **契约:** ADR-0506 AD-2（factor 分支 wr = 等权截面 forward 均值，与 IC ts 对齐）。
- **范围:** `_measure` factor 分支：`points, returns = factor_ic_series_with_returns(...)`，返回 `(ics, returns, WINDOW_RETURNS_FACTOR)`；`factor_window_returns` 函数保留（零删除纪律），不再被 `_measure` 调用；`build_ics` / `provider_for` 经 `measure_ic_series` 自动获益。
- **验收:** `run_validation` 判定不变（IC/wr 同 → scorecard/gate 同）；`test_validation_runner.py` 全绿（含 `test_provider_is_pure_measurement`：仅断言 ledger/evidence 零写，save_ic 兼容）。
- **测试:** 既有测试零改动。**依赖:** P4-I1。

### P4-I4: 计时基准 + parity 补强测试
- **契约:** D4（计时 ≥3x 验收）。
- **范围:**
  - 新增 `scripts/bench_measure_ic_series.py`：固定 seed 面板（220ts×10sym），对比 `build_factor_report(include_ic_series=True)` vs lean 单遍，输出计时与加速比；`--threshold 3.0` 可调，低于阈值退出码 1；
  - 新增 parity 测试：`factor_ic_series_with_returns` 的 IC 点 == `measure_ic_series` factor 分支 == `build_factor_report.ic_series`；wr == 现 `factor_window_returns`（含 ics_ts 对齐断言）。
- **验收:** bench 实测 ≥3x（实证 ~4.3x）；parity 测试全绿。
- **测试:** `tests/test_factor_ic_series_parity.py`（并入 I1 测试文件亦可）。**依赖:** P4-I1 ~ I3。

### P4-I5: 文档 + 回归 + 合入
- **契约:** 全部。
- **范围:** `docs/implementation/EP1_Phase4_Implementation_Log.md`；迁移影响分析 S3 遗留行标记完成；回归 = 定向测试（validation_runner / generic_ic_measurement / cli_alpha_validate / factor_research）+ A2/B1 退出门。
- **验收:** `git diff --name-only` 仅 `measure.py` / `validation_runner.py` / 新测试 / 新脚本 / 文档；`test_generic_ic_measurement.py` 零 diff；A2/B1 门全绿。
- **依赖:** P4-I1 ~ I4。

## 3. 依赖与执行顺序

    P1（I1 → I2 → I3，同步补 parity 测试）→ P2（I4 bench → I5 文档 + 回归）→ 合入

## 4. 合入前验收（对齐 D4）
1. parity 零 diff：`test_generic_ic_measurement.py` 未修改且全绿。
2. 判定不变：`test_validation_runner.py` + `test_cli_alpha_validate.py` + A2/B1 退出门全绿。
3. 计时：`scripts/bench_measure_ic_series.py` 加速比 ≥3x（实证 ~4.3x）。
4. 零引擎改动：scorecard/governance/memory/lifecycle/experiment/layer2_factor 均未触碰。

## 5. 粒度决策（无新增决策点；D1~D4 已冻结）
- 不引入 store 批量查询（选项 C 拒绝，超出边界）；不扩展 `build_factor_report` API（D3）；不删除 `factor_window_returns`（零删除纪律）；不修改 signal 路径。

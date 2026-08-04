# measure_ic_series 性能影响分析（factor 路径：build_factor_report 连带 quintile/decay）

> 用途：`docs/implementation/EP1_Phase2_Implementation_Log.md` §遗留（S3：测量性能值）与 EP1 Phase 3 收尾后唯一未动项的落地前置分析。
> 日期：2026-08-04。范围：**只读调研**（未修改 `src/`、`tests/`）。方法：codegraph + rg + 定向源码阅读 + 实证计时（固定 seed 面板）。
> 结论摘要：harness 的 factor 测量路径（`_measure`）当前执行 **5 遍全窗口扫描**（`build_factor_report` 内部 4 遍 + wr 派生 1 遍），而 harness 实际只消费 IC 序列 + window_returns；单遍 lean 路径实测 **~4.3-4.7x 加速**（220ts×10sym 与 500ts×30sym 两种规模一致）。
> **状态：已实施（EP1 Phase 4）** —— D1..D4 全部 A 已确认并落地：`measure.py` 新增 `factor_ic_series_with_returns` 单遍路径，`measure_ic_series` 与 `_measure` factor 分支已切换；parity 由 oracle 测试锁定（`test_generic_ic_measurement.py` 零 diff）；bench 实测 **4.93x**（≥3x 门禁通过）。见 `docs/implementation/EP1_Phase4_Implementation_Log.md`。

## 1. 现状链路（代码事实）

### 1.1 调用链

    run_validation / build_ics
        └─ measure_ic_series (factor 分支, measure.py:48)
            └─ build_factor_report(include_ic_series=True) (research.py:220)
                ├─ compute_ic_from_store      (ic.py:55)  —— 第 1 遍 + save_ic 副作用
                ├─ aggregate_quintile_summary (research.py:52) —— 第 2 遍（quintile 桶均值）
                ├─ compute_ic_decay           (research.py:111) —— 第 3 遍（内部再调 _ic_series）
                └─ _ic_series                 (research.py:91) —— 第 4 遍（report.ic_series）
        └─ factor_window_returns (validation_runner.py:136) —— 第 5 遍（仅 forward，逐 ics_ts）

### 1.2 关键事实
- **F1**：`build_factor_report(include_ic_series=True)` 计算 IC 序列 **3 次**（`compute_ic_from_store` 内部逐 ts pearson、`compute_ic_decay` 经 `_ic_series`、显式 `_ic_series`）。
- **F2**：validation harness（`_measure` / `run_validation`）**只消费** `report.ic_series`（ts+ic）+ 派生 wr；`quintiles`、`decay`、report 内 ic 聚合（ic_mean/ic_ir/hit_rate）均不消费——纯死重量。
- **F3**：ic 聚合可由序列直接重算（`compute_ic_from_store` 的 mean_ic = sum(ics)/n、IR = `information_ratio(ics)`、hit_rate = 正数占比），公式同源、输入同源 → 数值一致。
- **F4**：wr 派生（`factor_window_returns` 逐 ts forward 均值）与 IC 遍读取**同一份 forward 数据**，可合并到同一遍。
- **F5**：`save_ic` 是 D5 冻结的既有写入副作用（`compute_ic_from_store` 内）；`factor_ic` 表消费方 = `api/app.py`（factor_ic_api / summary / heatmap）+ `cli/factor.py`（ingest 计数）。
- **F6**：`build_factor_report` 的其余消费方（`api/app.py:448`、`cli/factor.py:102`、`layer3_research/hypothesis.py:133` legacy 生成器、`ep1_capture_baseline.py`、`ep1_validate_migration.py`、`test_factor_research.py`）与 validation harness **解耦**——lean 路径只替换 harness 侧调用，其余零改动。
- **F7**：store 的 `load_panel` / `load_forward_returns` 每个 per-ts 调用都**新建 sqlite 连接 + 查询**（`store.py:125/145`）；220ts 窗口 × 5 遍 ≈ 1100+ 次连接/查询，是主导成本（数据行量影响小，见 §2）。

## 2. 实证数据（固定 seed=42，funding_rate，window_days=210）

| 路径 | 220ts × 10sym | 500ts × 30sym | 说明 |
|---|---|---|---|
| `build_factor_report(include_ic_series=True)`（当前） | 873.9 ms | 991.8 ms | 4 遍全扫描 |
| `build_factor_report(include_ic_series=False)` | 728.8 ms | 662.6 ms | 3 遍（quintile/decay 仍在） |
| lean 单遍（IC 序列 + wr，同遍） | 205.1 ms | 213.0 ms | 420 次连接（2/ts × 210ts） |
| **加速比（当前 vs lean）** | **~4.3x** | **~4.7x** | 行量翻 3 倍仅 +8ms → 瓶颈是遍数/连接数 |

harness 完整测量（`_measure`）= 当前 4 遍 + wr 1 遍 ≈ **1.07s/假设**；lean = 1 遍 ≈ **0.21s/假设** → **~5x**。

## 3. 方案选项

- **选项 A（推荐）**：`measure.py` 新增 `factor_ic_series_with_returns(factor_store, exchange, factor_id, horizon, window_days) -> (list[IcPoint], list[float])`——单遍读取 panel+forward，同遍产出 IC 点 + 对齐 wr；`measure_ic_series` factor 分支与 `validation_runner._measure` factor 分支改用；**保留 save_ic**（D5 延续）；`build_factor_report` 零改动。
  - 收益：~4.3-4.7x（实测）；与 signal 侧 `signal_ic_series_with_returns` **对称**（ADR-0506 AD-2 同构）。
  - parity 自动保障：`test_generic_ic_measurement.py::test_matches_build_factor_report_series` 逐点断言 `measure_ic_series == build_factor_report.ic_series`。
- **选项 B（保守）**：仅把 `measure_ic_series` factor 分支换成单遍 IC 序列（wr 仍独立一遍）→ ~4x，保留当前函数形状，改动最小；wr 遍仍多 420 次连接。
- **选项 C（更激进）**：store 层批量化（单连接 + 全窗口一次查询 / `load_panel` 批量）→ 收益更大（连接数降为个位数），但**触碰 `layer2_factor/store.py` API**，影响 API/CLI 全部调用方，超出本工作项边界。
- **选项 D**：不做（保留现状 ~1s/假设；B 阶段批量验证/连续验证时成为放大成本）。

## 4. 决策点（已确认，全部 A，EP1 Phase 4 已实施）

1. **D1 落点**：A = `measure.py` 新函数 + `_measure` 改用（推荐）；B = 只换 `measure_ic_series` 内部（选项 B）。
2. **D2 save_ic**：A = lean 路径保留 save_ic（D5 延续，factor_ic 写行为不变，推荐）；B = 移除（validation 不再写 factor_ic——行为变更，需改 D5 冻结）。
3. **D3 build_factor_report**：A = 零改动（推荐，其他消费方隔离）；B = 加 `include_quintiles/decay` 开关（扩展 API，非必要）。
4. **D4 验收基准**：A = parity 零 diff（`test_generic_ic_measurement` 原断言不修改）+ 判定不变（ep1 parity / run_validation 回归）+ 计时 ≥3x（推荐）；B = 只做 parity 不做计时门槛。

## 5. 风险与边界
- **parity 风险**：IC 序列必须逐点一致（pearson 同公式同输入、跳过规则同：`len(forward)<3` 与 ic=None）；由既有 parity 测试自动覆盖；wr 与 ics_ts 对齐规则（ADR-0506 AD-2）不变。
- **save_ic 行为**：若选 D2=B，`factor_ic` 表将不再由 validation 写入（API 消费方可见差异）——需显式改 D5。
- **范围纪律**：不触碰 `layer2_factor/store.py` API、不碰 `build_factor_report`、不碰 signal 路径、不改引擎判定（scorecard/governance/memory/lifecycle）。
- **规模效应**：连续验证 / B3 轮内自动验证（D-4 defer 项）落地后，测量成本被反复放大——本项是前置降本。

## 6. 建议验收（若批准）
1. `test_generic_ic_measurement.py` **零 diff** 且全绿（measure_ic_series parity 自动断言）。
2. `run_validation` / ep1 parity 判定不变（IC 序列一致 → scorecard/gate 一致）。
3. 计时基准（固定 seed，220ts×10sym）：`_measure` factor 路径 ≥3x 加速（实证 ~4.3x）。
4. A2/B1 退出门 + `test_validation_runner.py` + `test_cli_alpha_validate.py` 全绿。

## 附录：计时方法
- 固定 seed=42 种子面板（funding_rate + noise_factor，tier=fast），`window_days=210`；三态计时：`build_factor_report`（True/False）、lean 单遍（手写同构逻辑：list_timestamps → per-ts load_panel + load_forward_returns → pearson + wr 均值）。
- 500ts×30sym 面板仅用于验证行量不敏感；lean 路径查询数恒为 2×210。

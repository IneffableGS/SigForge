# EP1 Phase 3 Implementation Log — Production Wiring 收尾（CLI + 退出门）

> **Status: Implemented（定向验证通过，待合入评审）**
> **Date:** 2026-08-04
> **Basis:** `docs/audit/migration-impact-ep1-production-wiring.md` §4 Phase 3 + `docs/implementation/EP1_Phase3_Issue_Breakdown.md` v0.2（四项粒度决策 D-1..D-4 已确认）
> **Related:** `docs/audit/EP1_Phase1_review.md`、`docs/implementation/EP1_Phase2_Implementation_Log.md`、`docs/adr/0506-ep1-phase2-signal-ic-window-returns.md`

## 范围
Phase 3 收尾（薄接线，零引擎改动）：
1. **`sf alpha validate` CLI 入口（I1/I2/I3）**：人类触发的生产验证（W2），factor + signal 双路径，走 `run_validation`。
2. **生产 wiring 退出门（I4）**：`scripts/ep1_production_wiring_exit_gate.py`，真实 store fixture 断言闭环 + parity + 零引擎回归。
3. **测试与文档（I5）**：`tests/test_cli_alpha_validate.py`（13 用例）+ Implementation Log + 迁移影响分析状态行。

## 实现项（引擎零改动：仅 `cli/alpha.py` + 新脚本/测试/文档）
- **`src/sigforge/cli/alpha.py`**（新增 `validate` 子命令）：
  - 参数：`--hypothesis`（必填）/ `--source <factor:<id>|signal:<spec>>`（默认 factor:<hypothesis.source>）/ `--symbol`（signal 必填）/ `--data-dir` / `--factor-db` / `--signal-db` / `--json` / `--dry-run`；
  - `cmd_alpha_validate`：装配（`_load_registry` + `EvaluationLedger` + store helper）→ `can_auto_validate` 预检（terminal / regime≠all 零副作用跳过）→ `run_validation` → 文本/JSON 输出；退出码 0 成功（含显式 skip），1 参数/加载错误；
  - dry-run（D-3）：临时目录复制 4 个 db（alpha_lifecycle / sigforge_evaluation / factor_panel / sigforge_signals），完整链跑副本，生产 db 字节级一致（sha256 断言）；
  - store 路径（F2）：`<data_dir>/factor_panel.db` + `<data_dir>/sigforge_signals.db`，`--factor-db`/`--signal-db` 覆盖；
  - guardrails 延续：terminal / regime≠all / no_ic_points / no_window_returns 均显式打印，零隐藏写入。
- **`scripts/ep1_production_wiring_exit_gate.py`**（I4）：
  - E-1 factor 闭环：trending seed panel（复用 ep1_capture_baseline 形状）+ 参考 window_returns（parity 契约输入）→ F01 funding long → passed/validated（ic_mean≈0.1848 与 baseline_v0.json 一致）；F02 noise → killed/falsified；证据落 EvaluationLedger + 状态迁移 passed/killed；
  - E-2 signal 闭环：seed SignalStore（200 日桶 × 2/3 信号 = 500 条）→ per-bucket IC → sample_n=200 → passed（非 backlog），wr_source=signal_bucket_mean_v0.1，证据链完整；
  - E-3 零引擎改动：A2/B1/B2/B3/B4/B5 六退出门 subprocess 全绿 + EP1 定向 pytest 集全绿；
  - E-4 确定性：两次全新组装断言字典一致；输出 `docs/audit/EP1_Phase3_exit_gate_report.md` + JSON。
- **`tests/test_cli_alpha_validate.py`**（13 用例）：
  - factor 路径：stationary seed panel（有界振荡 + 每 5 ts 恒定偏移，Pearson 不变但派生 wrs 产生负日 → max_dd/calmar 可算）→ funding passed / noise killed；
  - signal 路径：passed（sample_n=200）+ `--symbol` 必填 + 空 store `no_ic_points` 显式 skip 零写；
  - guardrails：terminal / regime≠all skip 零副作用（`can_auto_validate` 预检前置，eval ledger 不再被创建）；
  - dry-run：生产 4 db 字节级一致（sha256）；真实 run 写入证据与状态；--json 输出与 `ValidationRun.to_dict` 一致；退出码语义。

## 关键实现决策（承接 Issue Breakdown §6 确认）
- D-1：仅 `sf alpha validate`；`experiment run --production` 不做（CLI 无批准通道，触碰 B3 冻结边界）。
- D-2：signal 仅走 validate CLI；`provider_for` / `run_round` / `validate_step` 零改动。
- D-3：dry-run 临时副本完整链，生产零写入。
- D-4：触发时机冻结 CLI 手动；B3 轮内 / 定时 defer。
- 引擎文件（`measure.py` / `validation_runner.py` / `memory.py` / `scorecard.py` / `governance.py` / `experiment.py` / `lifecycle.py` / `hypothesis_registry.py`）零改动。

## 验证
- `tests/test_cli_alpha_validate.py`：**13 passed**（19s）。
- P1 回归：`test_validation_runner.py` + `test_generic_ic_measurement.py` + `test_experiment_validate_parity.py` + `test_alpha_memory_view.py` + `test_loop_wiring.py` → **53 passed**。
- 完整退出门：`scripts/ep1_production_wiring_exit_gate.py` → **PASS**（E-1 ~ E-4 + 六门 subprocess + EP1 定向 pytest；146s）。
- `test_generic_ic_measurement.py` 零 diff（未在变更集内）。

## 已知记录（defer，非本期）
- B3 轮内 / 定时连续验证触发（D-4 defer；需先解 `run_round` 验证步骤与 production harness 的接入契约）。
- signal outcome 结算 bar 对齐（D3 决策 B 后续，独立工作项）。
- `measure_ic_series` 性能优化（仅 IC 测量路径，去掉 quintile/decay 连带计算）。
- signal_store 路径无专属 CLI 单测（`sf alpha validate` 已覆盖 signal 注入路径；store 读取路径经退出门 E-2 覆盖）。

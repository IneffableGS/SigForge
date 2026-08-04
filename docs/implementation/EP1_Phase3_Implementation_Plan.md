# EP1 Phase 3 Implementation Plan — Production Wiring 收尾

> **Status: Draft for Review — v0.1**
> **Freeze:** 迁移分析 §4 Phase 3 · Issue Breakdown v0.2（5 issues, approved；四项粒度决策 D-1..D-4 已确认）
> **范围:** `sf alpha validate` CLI 薄层（factor + signal 双路径）+ `scripts/ep1_production_wiring_exit_gate.py` 退出门 + 测试/文档。`experiment run --production` 不做；`provider_for` / `run_round` / `validate_step` 零改动；引擎（scorecard/governance/memory/lifecycle）零改动。
> **评审点（本计划冻结四项实现决策）：** ① validate 只做真实验证，dry-run 用临时 ledger/registry（D-3）；② signal 路径 symbol 必填 + since 窗口 = now-210d（D-2/D-4）；③ 退出门 fixture 复用 `ep1_capture_baseline` seed 模式（seed=42，factor）并新建 seed signal fixture；④ 范围纪律：不触碰 B3 冻结边界，`git diff --name-only` 引擎文件零改动断言。
## 1. 实施总则
- **Thin-layer**：CLI 只做 装配（registry/ledger/store 打开）→ 调用 `run_validation` → 输出；不复刻任何测量/gate/evidence 逻辑。
- **零引擎改动**：`scorecard.py` / `governance.py` / `memory.py` / `lifecycle.py` / `hypothesis_registry.py` / `experiment.py` / `measure.py` / `validation_runner.py` 全部零改动；Phase 3 只新增 `cli/alpha.py` 子命令 + 新测试 + 新脚本 + 文档。
- **dry-run 零写入**（D-3）：`--dry-run` 用临时目录下的 EvaluationLedger / LifecycleLedger 重建 registry，跑完整链后丢弃；生产 `alpha_lifecycle.db` / `sigforge_evaluation.db` 字节级零变化。
- **确定性**（E-4）：退出门固定 seed（factor=42，signal=固定 seed），重跑断言一致，产物仅时间戳漂移。
- **范围纪律**：`experiment run --production` 不做（D-1）；`provider_for` 不扩展（D-2）；B3 轮内/定时触发 defer（D-4）；regime 切片、horizon bar 对齐、性能优化均不在本期。
## 2. 里程碑与相位
| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | 基线确认：A2/B1/B2/B3/B4/B5 六退出门全绿 + 定向回归基线 | — | S | 六门仍绿；`test_validation_runner.py` 等基线全绿 |
| P1 | CLI validate 薄层（含 store helper + symbol 解析） | I1, I2, I3 | M | `test_cli_alpha_validate.py` 全绿；factor+signal 双路径判定正确；dry-run 零写入断言 |
| P2 | 生产 wiring 退出门 | I4 | M | `ep1_production_wiring_exit_gate.py` 全绿（E-1~E-4）+ 报告落盘 |
| P3 | 测试贯通 + 文档 | I5 | S | 零引擎改动断言 + 定向回归全绿 + Implementation Log 落盘 |
## 3. 相位实施明细
### P0 — 基线确认（不新建基线文件）
- **动作:** 跑 `scripts/a2_exit_gate.py` / `b1_exit_gate.py` / `b2_exit_gate.py` / `b3_exit_gate.py` / `b4_exit_gate.py` / `b5_exit_gate.py`（均带 `--data-dir data/<name>_exit_gate`）；记录基线；还原时间戳漂移产物。
- **验收:** 六门 PASS；基线记录。
### P1 — CLI validate 薄层（I1 → I2 → I3）
- **I1 (M):** `src/sigforge/cli/alpha.py`：
  - `register_parsers` 挂 `validate` 子命令：`--hypothesis`（必填）/ `--source`（可选 `factor:<id>|signal:<spec>`）/ `--symbol` / `--data-dir` / `--factor-db` / `--signal-db` / `--json` / `--dry-run`；
  - `cmd_alpha_validate(args) -> int`：装配 → `run_validation` → 输出；退出码 0 成功（含显式 skip），1 参数/加载错误；
  - 输出：文本摘要（gate_status / judgment / ic_mean / normalized_ic_mean / sample_n / status_after / reason_primary / window_returns_source / skipped_reason）或 `--json`（`ValidationRun.to_dict`）。
- **I2 (S):** store 打开 helper：factor = `<data_dir>/factor_panel.db`（`--factor-db` 覆盖），signal = `<data_dir>/sigforge_signals.db`（`--signal-db` 覆盖）；打开失败 → 可读错误 + 退出码 1；dry-run 用临时目录 ledger/registry。
- **I3 (S):** signal source 时 `--symbol` 必填校验；`since_iso = now - window_days(210)` UTC；空数据 → `no_ic_points` 显式 skip 零写入。
- **验收:** factor 路径（seed panel）：funding long → passed，noise → killed，skip 原因打印；signal 路径：sample_n=桶数 判定非 backlog；dry-run 后生产 db 字节级一致。
### P2 — 生产 wiring 退出门（I4）
- **动作:** 新建 `scripts/ep1_production_wiring_exit_gate.py`（仿 `b5_exit_gate.py` 结构）：
  - fixture A（factor）：复用 `ep1_capture_baseline.seed_panel` 模式（seed=42，220ts×10sym）写临时 `FactorPanelStore`；
  - fixture B（signal）：固定 seed 向临时 `SignalStore` 写入 bias/return_pct/created_at（跨 ≥200 个日桶，达到 `judgment_min_samples`）；
  - 组装：registry（临时 ledger）+ EvaluationLedger（临时 db）→ `run_validation` 跑 H01 类（funding long）/ 噪声类（noise）/ signal 类假设；
  - **E-1** factor 判定与 ep1 parity baseline 一致（仅 ADR-EP1 F2 已知翻转）；**E-2** signal 判定非 backlog + 证据链完整（evidence 携带 window_returns_source）；**E-3** 六退出门 subprocess 全绿 + 定向测试；**E-4** 两次全新组装断言一致；
  - 输出 `docs/audit/EP1_Phase3_exit_gate_report.md` + `data/ep1_phase3_exit_gate/exit_report.json`；
  - 幂等：重复运行仅时间戳漂移。
- **验收:** E-1~E-4 全 PASS；退出码 0/1。
### P3 — 测试贯通 + 文档（I5）
- **动作:** `tests/test_cli_alpha_validate.py`（冒烟/路径/退出码/dry-run 零写入/json）；`docs/implementation/EP1_Phase3_Implementation_Log.md`（仿 Phase 2 风格）；CLI help 文案；迁移影响分析 Phase 3 状态行更新。
- **验收:** `git diff --name-only` 无 engine 文件；定向回归（113 + 新增）全绿。
## 4. 测试执行顺序
1. **P0 先跑六门基线**（a2/b1/b2/b3/b4/b5 exit gate）——任何实现前的硬前置。
2. P1 定向：`test_cli_alpha_validate.py`（新增）→ `test_validation_runner.py` 回归。
3. P2 跑 `ep1_production_wiring_exit_gate.py` + 六门 subprocess 回归（E-3）。
4. P3 收尾：定向回归 113 + 新增全绿；`test_generic_ic_measurement.py` 零 diff 确认。
5. **不跑完整 pytest**（网络/LLM/ccxt 挂起约束——手选定向文件）。
## 5. 风险与缓解
| 风险 | 等级 | 缓解 |
|---|---|---|
| signal fixture 桶数不足导致永远 backlog（E-2 不达标） | 高 | fixture 设计为 ≥200 个日桶（210 天窗口，与 window_days 对齐）；先本地验证桶数再冻结 fixture |
| CLI dry-run 泄漏写入 | 高 | 临时目录隔离；测试断言生产 db 字节级一致（读前后 sha256） |
| 退出门重写已跟踪产物（时间戳） | 中 | 跑完 `git checkout --` 还原非本期产物（沿用 Phase 2 纪律） |
| store 打开路径漂移（data_dir 组合） | 中 | helper 单点封装 + 路径组合单测；缺库报可读错误 |
| 范围膨胀（experiment/production 接线被重新引入） | 高 | D-1/D-2 冻结记录；DoD 明确零引擎改动断言 |
## 6. 定义完成（EP1 Phase 3 DoD）
- [ ] P0 基线确认：六退出门仍绿
- [ ] `sf alpha validate` CLI（I1）：factor+signal 双路径、--json、--dry-run、退出码语义
- [ ] store helper + 路径解析（I2）：缺库可读报错；dry-run 生产零写入
- [ ] signal symbol 解析 + since 窗口（I3）：空数据显式 skip 零写
- [ ] `scripts/ep1_production_wiring_exit_gate.py`（I4）：E-1~E-4 全 PASS + 报告落盘
- [ ] 测试贯通 + 文档（I5）：`test_cli_alpha_validate.py` 全绿；Implementation Log；CLI help
- [ ] 零引擎改动：`git diff --name-only` 无 scorecard/governance/memory/lifecycle/experiment/measure/validation_runner 文件
- [ ] 定向回归全绿；`test_generic_ic_measurement.py` 零 diff
## 7. Phase 3 之后（记录，不在本期）
- `measure_ic_series` 性能优化（仅 IC 测量路径，去掉 quintile/decay 连带计算）。
- signal outcome 结算 bar 对齐（D3 决策 B 后续，独立工作项）。
- regime 切片进 factor 面板（D2 决策 B 后续）。
- B3 轮内 / 定时连续验证触发（D-4 defer；需先解 `run_round` 验证步骤与 production harness 的接入契约）。

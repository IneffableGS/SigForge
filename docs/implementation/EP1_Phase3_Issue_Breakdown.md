# EP1 Phase 3 Issue Breakdown — Production Wiring 收尾（CLI + 退出门）

> **Status: Approved for Planning — v0.2（四项粒度决策已确认，见 §6）**
> **Freeze:** `docs/audit/migration-impact-ep1-production-wiring.md` §4 Phase 3 + ADR-0506 v0.2（AD-1 ~ AD-4 已冻结）
> **前置材料:** `docs/adr/0506-ep1-phase2-signal-ic-window-returns.md`、`docs/implementation/EP1_Phase2_Implementation_Log.md`、`docs/audit/EP1_Phase1_review.md`
> **范围:** `sf alpha validate` CLI 薄层（factor + signal 双路径）+ 生产 wiring 退出门。`experiment run --production` 与连续验证触发时机已按**决策点确认结果**冻结（§6）。完整 Strategy/Execution、regime 切片、horizon bar 对齐、`measure_ic_series` 性能优化均不在本期。

## 0. 已冻结决策（承接上游，Phase 3 不复审）
- ADR-0506 AD-1 ~ AD-4：signal per-bucket IC 序列化 / window_returns 派生（factor 等权截面均值 + signal 桶均值）/ Gate 零改动 / trace_id 轮次唯一化 —— Phase 3 全部复用 `run_validation`，不改 harness 语义。
- 迁移分析 D1（signal 序列化）、D2（regime="all" 守卫）、D3（latest-close 文档化，bar 对齐独立工作项）、D4（harness 落 `alpha/` 模块 + CLI 薄封装）、D5（复用 `build_factor_report` 保留 save_ic）。
- W2（ADR-0501）：机器不批准；CLI 永不批准；人类治理入口 = `sf alpha approve`。Phase 3 的 `validate` 是**人类触发的生产验证**，不是自动批准通道。
- **F1（代码事实）**：`AlphaHypothesis` 无 symbol 字段 → signal 路径的 symbol 必须由 CLI 显式提供（v0.1 单 symbol 时序 IC 语义，ADR-0506 AD-1）。
- **F2（代码事实）**：store 路径约定 —— factor = `data/factor_panel.db`（`settings.factor_lab.db_path`），signal = `data/sigforge_signals.db`（`settings.signal_bridge`）；alpha CLI 已用 `--data-dir`（默认 `data`）+ `_load_registry` / `EvaluationLedger` helper。

## 1. 目标
把 EP1 production harness（`run_validation`）接到人类可用的 CLI 入口，并用真实 store fixture 退出门锁定闭环：

    SourceSpec → measure → scorecard → spec gate → evidence → 状态迁移

引擎语义（scorecard / governance / memory / lifecycle）零改动冻结延续；B3 冻结（`experiment.validate_step` / `run_round` 签名）不触碰。

## 2. 决策点（已确认，见 §6）
- **D-1** CLI 入口范围：A = 仅 `sf alpha validate`（推荐）—— **已确认**；`experiment run --production` 不做。
- **D-2** signal 接线位置：A = signal 仅走 `validate` CLI（`provider_for` 不动，推荐）—— **已确认**。
- **D-3** `--dry-run` 语义：A = 临时 ledger/registry 跑完整链，零生产写入（推荐）—— **已确认**。
- **D-4** 触发时机：冻结 CLI 手动触发（推荐）—— **已确认**；B3 轮内 / 定时调度 defer（记录，非本期）。

## 3. Issue 列表

### P3-I1: `sf alpha validate` CLI 薄层
- **契约:** 迁移分析 §4 Phase 3.1；D4（CLI 薄封装，装配 → 调用 → 输出）。
- **范围:**
  - `src/sigforge/cli/alpha.py` 新增子命令 `validate`（挂到 `alpha_sub`）：
    - 必填 `--hypothesis <id>`（registry 中必须存在，否则报错退出码 1）；
    - `--source <factor:<id>|signal:<spec>>` 可选覆盖（默认由 hypothesis.source 解析）；
    - `--symbol <SYM>`（signal 路径必填，factor 路径忽略）；
    - `--data-dir`（默认 `data`）+ `--factor-db` / `--signal-db` 路径覆盖；
    - `--json` 结构化输出（`ValidationRun.to_dict`）；`--dry-run`（D-3）。
  - 加载：`_load_registry(db_path)` + `EvaluationLedger(data/sigforge_evaluation.db)` + store（P3-I2）；
  - 解析：hypothesis.source → `SourceSpec.for_factor(source)` / `SourceSpec.for_signal(source)`（horizon="4h", window_days=210 默认）；
  - 调用 `run_validation(registry, evaluation, hypothesis_id, source_spec, factor_store | signal_store+symbol)`；
  - 输出文本摘要（gate_status / judgment / ic_mean / normalized_ic_mean / sample_n / status_after / skipped_reason）或 JSON；退出码 0 成功（含显式 skip），1 参数/加载错误。
  - guardrails 延续：terminal 跳过 / regime≠all 跳过 / no_ic_points / no_window_returns 均显式打印，零隐藏写入。
- **验收:** factor 路径（seed panel）：funding long → passed/validated，noise → killed/falsified，skip 原因正确；signal 路径（signal fixture）：per-bucket IC → sample_n=桶数，判定非 backlog；`--json` 与 `ValidationRun.to_dict` 一致；`sf alpha` 既有子命令零回归。
- **测试:** `tests/test_cli_alpha_validate.py`。
- **依赖:** 无（harness 已就绪）。**风险:** 低（CLI 薄层）。

### P3-I2: store 打开与路径解析 helper
- **契约:** D4 薄层 + F2 路径约定。
- **范围:** `cli/alpha.py` 内新增 store 打开 helper：
  - factor：`<data_dir>/factor_panel.db`，`--factor-db` 覆盖；signal：`<data_dir>/sigforge_signals.db`，`--signal-db` 覆盖；
  - 打开失败（路径不存在 / SQLite 错误）→ 明确错误信息 + 退出码 1，不产生部分写入；
  - dry-run（D-3）时用临时文件 ledger / registry 重建，跑完整链后丢弃，生产零写入。
- **验收:** 路径组合正确；缺失 db 报可读错误；dry-run 后生产 ledger 零新增行。
- **测试:** 并入 `test_cli_alpha_validate.py`。**依赖:** P3-I1。

### P3-I3: signal 假设 symbol 解析与 since 窗口
- **契约:** ADR-0506 AD-1（单 symbol 时序 IC）+ AD-2（signal 桶均值 wr）。
- **范围:**
  - `--symbol` 必填校验（signal source 时缺失 → 报错退出码 1）；
  - `since_iso` = now - window_days(210) UTC，传入 `run_validation` signal 分支（`_measure` 已支持 `signal_store+symbol`）；
  - 空 signal store / 无 IC 点 → `no_ic_points` 显式 skip，零写入。
- **验收:** 空 store → skip 且零写；`<2` 有效信号桶跳过语义与 AD-1 一致；sample_n=桶数。
- **测试:** 并入 I1。**依赖:** P3-I1。

### P3-I4: 生产 wiring 退出门 `scripts/ep1_production_wiring_exit_gate.py`
- **契约:** 迁移分析 §4 Phase 3.2（真实 store fixture 断言闭环 + ep1 parity + 零引擎改动回归）。
- **范围:**
  - 真实 fixture：seed 版 `FactorPanelStore`（复用 `ep1_capture_baseline.seed_panel` 模式，固定 seed=42）+ seed 版 `SignalStore`（固定 seed 写入 bias/return_pct/created_at）；
  - **E-1 factor 闭环**：funding long → passed/validated，noise → killed/falsified，判定与 ep1 parity baseline 一致（仅 ADR-EP1 F2 已知翻转，无未解释 FLIP）；
  - **E-2 signal 闭环**：signal 假设 sample_n=桶数 达到门槛时判定非 backlog，证据链（IC → scorecard → verdict → evidence → 状态迁移）完整；
  - **E-3 零引擎改动回归**：既有 A2/B1/B2/B3/B4/B5 退出门 subprocess 全绿 + 定向测试集；
  - **E-4 确定性**：固定 seed 重跑一致（仅时间戳漂移）；输出 `docs/audit/EP1_Phase3_exit_gate_report.md` + JSON。
- **测试:** 脚本自检（固定 fixture）。**依赖:** P3-I1 ~ I3。**风险:** fixture 漂移（复用既有 seed 模式）。

### P3-I5: 测试贯通 + 文档
- **契约:** 全部。
- **范围:** `test_cli_alpha_validate.py` 全量；`docs/implementation/EP1_Phase3_Implementation_Log.md`；CLI help 文案；迁移影响分析 Phase 3 状态行更新。
- **验收:** `git diff --name-only` 无 engine 文件（scorecard/governance/memory/lifecycle/experiment 零改动断言）；定向回归全绿。
- **依赖:** P3-I1 ~ I4。

## 4. 依赖与执行顺序

    P1（I1 + I2 + I3）→ P2（I4）→ P3（I5）→ EP1 Phase 3 退出门

## 5. 退出门判定（对齐迁移分析 §4 Phase 3.2）
1. **E-1** factor 闭环：seed panel → SourceSpec → 证据 → 状态迁移，判定与 ep1 parity 一致（无未解释 FLIP）。
2. **E-2** signal 闭环：seed signal → per-bucket IC 序列化 → 非 backlog 判定可达，证据链完整。
3. **E-3** 零引擎改动：A2~B5 退出门 subprocess 全绿 + 定向回归全绿。
4. **E-4** 确定性：固定 seed 重跑一致（仅时间戳漂移）。

## 6. 粒度决策（2026-08-04 已确认，冻结）
1. **D-1（确认）** CLI 入口范围：仅 `sf alpha validate`；`experiment run --production` 不做（CLI 无批准通道故无可观察效果，且会触碰 B3 冻结边界）。
2. **D-2（确认）** signal 接线：signal 仅走 `validate` CLI；`provider_for` / `run_round` 零改动（`run_validation` 已支持 signal）。
3. **D-3（确认）** `--dry-run`：临时 ledger/registry 完整链，生产零写入。
4. **D-4（确认）** 触发时机：冻结 CLI 手动触发；B3 轮内自动 / 定时调度 defer（记录于日志，不实施）。

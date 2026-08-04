# B4 Code Review 处置记录（合入前）

> **Review:** 2026-08-04（工作区 B4 变更集，无固定点 commit；两轴并行评审——Standards / Spec，B4 变更 = `cycle.py` advance 编排 + `cycle_ledger.py` 独立 DB + CLI `cycle advance` + B 豁免 / helper 提升 + 退出门 + 4 个测试文件）
> **处置:** 三层 —— 必须修复（block merge）/ 应该修复（低风险改进）/ 记录即可（不改代码）
> **复验:** 修复后 B4 定向 64 passed（4 文件）+ B3 定向 43 passed（7 文件）+ `b4_exit_gate.py` 9/9 PASS（含 a2/b1/b2/b3 四退出门 subprocess + M1/B3/B4 定向）。

## 必须修复（2 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| M1 | Spec（I5）：`b4_exit_gate.py` 报告段中文在生成时被损坏为 ASCII `?`（PowerShell GBK 管道写入所致），导致 `docs/audit/B4_exit_gate_report.md` 标题 / Basis 行不可读——违反 I5"报告完整"验收 | UTF-8 重写 10 处报告字符串（含完整 Python 行语法），重跑退出门（--skip-pytest + 完整两次）全绿；报告 CJK 完整、`?` 序列 0 | `scripts/b4_exit_gate.py` 报告 `lines` 块；`docs/audit/B4_exit_gate_report.md` |
| M2 | Standards：`cycle.py` docstring（`?` → `—`）、`cycle_ledger.py` docstring（`DraftStore-??` → 同型）、`test_cycle_correlation.py` docstring（`?` → `—`）三处含损坏占位符，破坏代码可读性 | UTF-8 按行重写；AST 编译通过 | `cycle.py:223` · `cycle_ledger.py:14` · `test_cycle_correlation.py:572` |

## 应该修复（3 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| S1 | Spec（I2）：`cycle_ledger._validate` 重复实现 `B3C-<n>` 格式校验（自建 `_CYCLE_RE` + 边界判断），而 Breakdown I2 冻结措辞是"写入前校验 `B3C-<n>`（**复用** `validate_cycle_id`）"——重复实现有漂移风险 | `_validate` 改为函数内导入并调用 `experiment.validate_cycle_id`（与 `cycle.py` 同型延迟导入模式）；删除 `_CYCLE_RE` / `re` 导入；无循环导入（`experiment.py` 不引用 `cycle_ledger`） | `src/sigforge/layer7_evolution/alpha/cycle_ledger.py` `_validate` |
| S2 | Standards：`b4_exit_gate.py` 启动 `shutil.rmtree(data_dir)` 无路径保护——误传 `--data-dir .` / 盘根会递归删除任意目录 | rmtree 前对 `data_dir.resolve()` 做守卫（盘根 / cwd / home 拒绝并退出 1）；冒烟验证 `--data-dir .` 拒绝且不删文件 | `scripts/b4_exit_gate.py` main() |
| S3 | Standards：`advance_cycle` 对最新 ADVANCED 事件查询两次（`cursor()` + `latest_by_status(ADVANCED)`），重复查询 + 微小 TOCTOU 窗口 | 顶部一次 `latest_by_status(ADVANCED)`，`cursor_before` 由 `latest.cycle_id` 派生（语义等价：cursor = 最新 ADVANCED）；REJECTED 路径零额外查询 | `src/sigforge/layer7_evolution/alpha/cycle.py` `advance_cycle` |

## 记录即可（7 项，不改代码）

| # | 发现 | 处置 | 说明 |
|---|---|---|---|
| R1 | Spec：`shutil.rmtree(data_dir)` 无保护是 a2/b1/b2/b3 退出门共有模式（B4 本次已单独加守卫） | 记录 | 建议后续统一治理四门（抽取同一守卫函数或文档警告）；B4 不扩散该模式 |
| R2 | Standards：`advance_cycle` 对 `cursor_before` 调 `validate_cycle_id`（派生 `cursor_n`），若库内 cursor 损坏会抛异常而非 REJECTED | 记录 | 写入侧已强制校验（append 前 `_validate`），实际不可达；防御性 try/except 留待后续 |
| R3 | Standards：`cmd_alpha_cycle_advance` 打开的 `EvaluationLedger` 未 close | 记录 | 与 `cycle check` 同型（只读查询路径）；SQLite 连接随进程回收 |
| R4 | Standards：`advance_cycle` 在 A 判定后为派生 boundary 二次构建 memory view（`run_cycle_validation` 内已构建一次） | 记录 | 性能微损非正确性；两处参数（pruning/decay 默认）一致，无语义偏差 |
| R5 | Spec：空系统 / 空周期可 advance（`test_empty_registry_b3c1_advances`、`test_empty_cycle_vacuous_pass_boundary_unchanged`） | 记录 | 颗粒度决议③冻结（vacuous pass，无"必须有新活动"门槛） |
| R6 | Spec：dry-run 且判定 BLOCKED 时 CLI 退出码 1 | 记录 | 与计划"退出码 0 成功 / 1 REJECTED 或 BLOCKED"一致；dry-run 输出注明零写入 |
| R7 | Spec：`--json` 输出 `AdvanceOutcome` 含完整 `report`（A-D 检查 + 周期摘要） | 记录 | 信息冗余但无损；便于审计，保持 |

## 双路径审查清单（I6 显式产物）

- [x] **唯一新存储**：`alpha_cycle.db`（CycleLedger append-only）；advance 写路径只有 `cycle_ledger.append`（静态审查：cycle.py advance 段 + CLI）；dry-run 懒加载零副作用（无 `alpha_cycle.db`，含 CLI 子进程断言）。
- [x] **零复制**：`advance_cycle` 复用 `validate_cycle_id` / `run_cycle_validation` / `cycle_start_from_memories`（提升后）；A/C/D parity 由退出门 E4 直连对比锁定；B 豁免一行守卫 + 既有 5 个 TestExitB 用例全绿。
- [x] **无平行权威**：cursor = CycleLedger 最新 ADVANCED 事件派生（零 UPDATE）；boundary persisted 优先（BC-5）；B3 advisory（`check_cycle_monotonic`）保留为 run 内提示，未触碰。
- [x] **W2 保持**：advance / CLI 无 `approve_draft` 调用（研究治理归人，延续 B3 静态守卫）。

## 复验结果

- B4 定向测试：**64 passed**（4 文件：cycle_correlation 26 / cycle_ledger 18 / cycle_advance 14 / cli_cycle_advance 6）。
- B3 定向回归：**43 passed**（7 文件，S1 复用 `validate_cycle_id` 无导入 / 行为回归）。
- `scripts/b4_exit_gate.py`：**9/9 PASS**（修复后完整重跑）。
  - E1 推进可用（advance → ADVANCED + cursor 前进；CLI 子进程 dry-run 零写入）/ E2 单调硬门写前拒绝 / E3 无解释重复 → BLOCKED + 暂停 + 解决重跑 + EXTENDS_PRIOR 放行 / E4 A-D parity + B 豁免 + a2/b1/b2/b3 四退出门 subprocess / E5 确定性 / M1 定向 56 / B3 定向 43 / B4 定向 64。
- 中文编码复验：`b4_exit_gate.py` / `B4_exit_gate_report.md` / `cycle.py` / `cycle_ledger.py` / `test_cycle_correlation.py` CJK 完整、`?` 序列为 0（SQL 占位符除外）。
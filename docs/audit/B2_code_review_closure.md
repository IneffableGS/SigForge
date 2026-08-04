# B2 Code Review 处置记录（合入前）

> **Review:** 2026-08-04（工作区 B2 变更集，无固定点 commit；两轴并行评审——Standards 7 项 / Spec 10 项）
> **处置:** 三层 —— 必须修复（block merge）/ 应该修复（低风险改进）/ 记录即可（不改代码）
> **复验:** 修复后 B2 定向 58 passed + A2/B1 定向回归 284 passed + `b2_exit_gate.py` 10/10 PASS（含完整 a2/b1 退出门 subprocess）。

## 必须修复（3 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| M1 | Standards：`b2_exit_gate.py` 报告模板与 `B2_Implementation_Log.md`、ADR Approval Record 追加段中文字符在 heredoc 管道中被控制台 ASCII 破坏为 `?`（104 处），生成报告即 mojibake | 全部改为 PowerShell `[IO.File]::WriteAllText`（UTF-8 无 BOM）重写；重新生成报告；验证 4 文件 cjk>0 且 `??` 序列为 0 | `scripts/b2_exit_gate.py` / `docs/implementation/B2_Implementation_Log.md` / `docs/adr/0502-alpha-knowledge-graph.md` / `docs/audit/B2_exit_gate_report.md` |
| M2 | Spec：P0 基线前提未断言——`b2_exit_gate.py` 只跑 7 个 M1 文件，从不执行完整 `a2_exit_gate.py` / `b1_exit_gate.py`（B1 S1 同型问题） | 新增 check 10 `check_a2_b1_gates`：以 subprocess 运行两个完整退出门并断言退出码 0（`--skip-pytest` 时跳过） | `scripts/b2_exit_gate.py` `check_a2_b1_gates` |
| M3 | Spec：ADR BD-4 正文（第 45 行）写"四类 lineage basis 分别映射四类边"且无 `ref_hypothesis_id` 限定词，与实现（CONDITIONING / OVERRIDE_PRIOR 仅在带 ref 时建 hypothesis 边）及 Approval Record 矛盾 | 修订 BD-4 正文：明确"CONDITIONING / OVERRIDE_PRIOR 仅在携带 `ref_hypothesis_id` 时建 hypothesis→hypothesis 边（G3 不要求带 ref），无 ref 时经 VALID_IN context 边表达" | `docs/adr/0502-alpha-knowledge-graph.md` BD-4 |
| M4 | Standards：`scripts/b2_exit_gate.py` Step-A 修复时 here-string 末尾缺换行，`]` 与 `report_path` 粘连成语法错误 | 修正换行；`ast.parse` + 全量重跑通过 | `scripts/b2_exit_gate.py` |

## 应该修复（4 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| S1 | Spec：reconciliation 覆盖不完整——Approval Record 同时点名 CONDITIONING 与 OVERRIDE_PRIOR，但仅有 `test_conditioning_edge_rule`（CONDITIONING 无 ref），无 OVERRIDE_PRIOR 无 ref 用例 | 新增 `test_override_prior_without_ref_no_hypothesis_edge`（无 ref 仍可经 evidence 批准，但不建 OVERRIDES 边） | `tests/test_knowledge_graph_edges.py` |
| S2 | Spec：I10 双路径审查清单无落盘产物 | 本记录新增 §双路径审查清单 作为显式产物 | `docs/audit/B2_code_review_closure.md` |
| S3 | Standards：`deaths()` 三分支 cascade 与 argparse choices 重复枚举（Repeated Switches） | 收敛为 `_DEATH_GROUPERS` 字典分发（与 `_EDGE_BY_BASIS` 同型）；保留 ValueError | `src/sigforge/layer7_evolution/alpha/knowledge_graph.py` `deaths` |
| S4 | Standards：`sources_exhausted` 从 `graph.hypotheses` 取 source、从 `graph.memories` 分组，双投影不一致 | 统一只遍历 `graph.memories`（语义等价，memories 覆盖全部假设） | 同上 `sources_exhausted` |

## 记录即可（8 项，不改代码）

| # | 发现 | 处置 | 说明 |
|---|---|---|---|
| R1 | Spec：plan I8 "`--json`（默认机器可读）"被读作"默认输出 JSON" | 记录（既有 CLI 风格为准） | "与既有 alpha CLI 风格一致"是冻结句：全部既有命令（draft/list/approve/cycle check）均 `--json` opt-in（store_true），默认人读表格；JSON 即机器可读形态。翻转默认会破坏人读表格可达性且无 `--table` 旗标 |
| R2 | Spec：I9 确定性只在进程内验证（同 ledger 两次装配），跨运行 `run_at`/时间戳不同 | 记录 | 确定性契约 = 同输入（同一 ledger 状态）→ 同输出；报告含 `run_at` 跨运行不同是设计使然（b1 同构）。edge provenance 的 `ledger_ref` 含时间戳，跨运行不可能字节相同 |
| R3 | Spec：`sources_exhausted` 返回 `killed_count/survivor_count/killed_hypothesis_ids/survivor_hypothesis_ids` 超出 BD-7 布尔 | 记录 | 结果形状已被 `test_result_sorted_and_shaped` 逐字段冻结（6 键集合断言），非未冻结面；诊断字段供 CLI 人读表格 |
| R4 | Spec：`cmd_alpha_graph_collisions` 对 M5 violation 返回退出码 1，被指把 advisory 查询变成 Gate | 记录 | 与既有 `cmd_alpha_cycle_check`（FAIL→rc=1）一致；只读、不写、不改队列；退出码仅供脚本编排，非机器审批 |
| R5 | Spec：`collision_view(graph, *, cycle_start)` 与 plan/breakdown 简写 `collision_view(cycle)` 不符 | 记录 | Issue Breakdown 验收以 "与 `check_exit_a` 逐条一致（parity）+ `split_cycles` 一致" 为准（已满足）；签名与 `deaths(graph, group_by)` / `lineage_trace(graph, id)` 同族，"cycle" 指图的记忆/周期状态 |
| R6 | Standards：`_ALIVE_STATUSES` 重编码 `lifecycle._STATUS_VALUES` | 记录 | BD-7 的"存活"是语义化子集（passed/shadow/small_capital/production），非通用状态表；显式 frozenset 固化契约，避免反向推导脆弱 |
| R7 | Standards：`_build_edges` flat 回退分支与 `check_exit_a/b` 的形状相似（BD-9 相邻） | 记录 | BD-9 硬约束（deaths/collision_view 委托、lineage helper 复用）已满足；flat 分支仅 4 行 `evidence.get`，抽 helper 需改 A2-frozen `cycle.py`，行为已由 parity 断言锁定，为最小合入风险不改 |
| R8 | Standards：`lineage_trace` 内 `is_up = adjacency is by_source` 依赖闭包同一性，可读性一般 | 记录 | 纯内部实现细节，行为正确且有环检测测试钉扎 |

## 双路径审查清单（I10 显式产物）

- [x] **无新存储文件**：`build_graph` / 5 基元 / CLI 均为纯投影；零写入断言覆盖装配（`test_build_graph_zero_write`）、exhausted（`test_zero_write`）、CLI 5 命令（`test_cli_queries_zero_write`）、退出门 check 5（ledger + evaluation 行数前后一致）。
- [x] **无复制实现**：`deaths` 委托 `death_ledger_by_*`；`collision_view` 委托 `split_cycles + check_exit_a`；lineage 重建复用 `cycle._lineage_from_evidence / _approval_evidence`；token 规范化/停用词表为模块常量（无跨模块副本）。
- [x] **无新增平行权威**：Graph 不产生新权威（BD-2）；`sources_exhausted` 派生不持久化（BD-7）；semantic_neighbors 不写 GateVerdict（BD-5）。

## 复验结果

- B2 定向测试：**58 passed**（8 文件，含新增 OVERRIDE 无 ref 用例）。
- A2/B1 定向回归：**284 passed**（27 文件，零回归；S3/S4 重构行为保持）。
- `scripts/b2_exit_gate.py`：**10/10 PASS**。
  - 1–7 基元/零写入/parity/确定性全绿；8 M1 定向 green；9 B2 定向 58 passed。
  - 10_a2_b1_gates：完整 `a2_exit_gate.py` 与 `b1_exit_gate.py` subprocess 均退出码 0（P0 基线前提恢复断言）。
- 中文编码复验：`b2_exit_gate.py` / `B2_exit_gate_report.md` / `B2_Implementation_Log.md` / ADR-0502 四文件 CJK 完整、`??` 序列为 0。
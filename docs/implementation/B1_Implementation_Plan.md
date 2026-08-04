# B1 Implementation Plan

> **Status: Approved (with amendments) — v0.2（审阅修正：种子固定 / 序列化兼容 / P1 措辞 / P3 前置 / parity harness 精确化，2026-08-03）**
> **Freeze:** B v0.1 · ADR-0501 v0.2（Approved with amendments）· Issue Breakdown v0.2（14 issues, approved for planning）
> **范围:** B1（Research Agent 骨架 + Draft Approval Model + lineage v0.1）。Validation 引擎零改动；B2 图谱 / B3 排程 / B4 学习循环 / B5 Outcome Wiring 明确不在本计划内。

## 1. 实施总则

- **TDD**：每个 issue 先写失败测试，再实现，再绿（仓库既有强测试文化，延续）。
- **Parity-first**：Validation 零改动基线（I12a）必须先于 I6（draft store 行为变更）落地；任何与 A2 行为差异（approve/reject store、死因执行时点）必须记录并解释。**基线脚本用固定种子**（不沿用 `a2_exit_gate` 的 `hash()` 种子——Python 字符串 hash 跨进程随机化，"同一输入两次运行一致"要求固定种子）。
- **范围纪律**：不升级 V1 契约；不引入 embedding；不建时间点 Memory 快照（只用 cycle 级引用）；机器路径零 Ledger 写入；不改 M1 引擎。
- **契约级确定性（Q6）**：生成器只承诺契约输出（V1 + lineage）；测试不断言 LLM 文本；每次生成记录 `generator_version + directive_hash + seed` 进 provenance。
- **复用不新增存储**：DraftQueue 是投影（查询 `review_state == PENDING`）；draft store 复用现有 `alpha_drafts.json` 设施（加状态字段）；不引入消息队列 / 任务框架。
- 测试命令统一 `rtk pytest <target>`；**不跑完整 pytest**（LLM / 网络 / ccxt 挂起约束）——只跑定向文件 + 独立进程退出脚本。

## 2. 里程碑与相位

| Phase | 内容 | Issues | 规模 | 退出 Gate |
|---|---|---|---|---|
| P0 | Validation 零改动基线快照 | I12a | S | 基线数据落盘（approve→registry→validate 判决 + M1 定向） |
| P1 | 契约锚点（纯增量） | I1, I2, I3 | M | 新测试绿；存量 alpha 测试零改动仍绿 |
| P2 | Draft 层状态 + verdict schema | I6, I7 | M | ReviewState 终端态 + GateVerdict 版本化绿；与 P0 基线对账无 diff |
| P3 | Generator 骨架（规则先于 LLM） | I4a, I4b | M | 规则确定性 + provenance 三要素；LLM mock / fallback 绿 |
| P4 | 机器预筛 + 去重 + Batch/Queue | I8, I9, I10 | L | 队列只收 PASS；approve 双保险；dedup 边界 |
| P5 | CLI 端到端 | I11 | M | directive → 批量生成 → 队列 → 批量批准 → Ledger creation event |
| P6 | M5 迁移 + 退出验收 | I5, I12b | M | `a2_exit_gate.py` 回归全绿；`b1_exit_gate.py` 全绿 + parity 报告 |

## 3. 相位实施明细

### P0 — Validation 零改动基线快照（I12a）

- **动作:** 基线对象 = **验证引擎判决链**（`ValidationSpec → build_scorecard → evaluate_hypothesis_gate → ValidationEvidence`；"approve→registry→validate" 是概念链——approve 不触发验证，验证由循环驱动 backlog）；复用 `a2_exit_gate` 的**同一组函数**与 H01/H02/H05 输入，但 **IC 种子固定**（H01=101 / H02=202 / H05=505）；同时记录 draft store 现状（approve/reject remove 行为 + 当前 `to_dict` 序列化形状，供 I2 对账）。产物：`scripts/b1_p0_baseline.py` + `docs/audit/parity_baseline/b1_validation_baseline.json` + `docs/audit/b1_validation_parity_baseline.md`。
- **验收:** 基线含原始 IC 序列哈希 + 摘要与 verdict；脚本内置自校验（同一输入重跑一次逐字段相等）；固定种子保证跨进程可复现。
- **风险点:** 基线必须是"当前系统真实输出"，不得手工修正。

### P1 — 契约锚点（I1 → I2 → I3；存量输入行为不变，新输入走新豁免）

- **I1 (S):** `ResearchDirective` frozen dataclass + CLI / config 序列化 + `directive_hash`（规范序列化 → hash 稳定）。
  - 测试: `test_research_directive`。
- **I2 (S):** `DraftHypothesis` 增加 `lineage: ResearchLineage | None` + `context: str`；序列化往返；**`to_dict` omit-None**（`lineage=None` / 空 `context` 不输出 key），保持 A2 输出字节稳定；V1 五要素校验零改动。
  - 测试: 更新 `test_draft_*` 序列化用例。
- **I3 (M):** `LineageBasis`（6 code）+ 联动校验 + M4 死因豁免（EXTENDS / COUNTER / OVERRIDE）+ **Memory 查询扩展**（`known_sources()` 全集 / `known_contexts()`）。
  - 测试: `test_lineage_validator`（6 code × 规则矩阵）、`test_memory_known_sources`、更新 `test_draft_memory_collision`。
- **退出 Gate:** 新增测试绿；**存量测试文件零改动且全绿**。注：I3 的 COUNTER 豁免只对 `lineage` 非 None 的新草稿生效；`lineage=None` 旧草稿路径零变化——"存量行为不变"以输入为单位，不是以函数为单位。

### P2 — Draft 层状态与 verdict schema（I6 → I7）

- **I6 (M):** `ReviewState`（PENDING / APPROVED / REJECTED / ELIMINATED）+ store 终端态；APPROVED 行为与 A2 一致（可 remove，Ledger 已带证据）；REJECTED / ELIMINATED 保留 + reason。涉及 `draft.py`（DraftStore）+ `cli/alpha.py`。
  - 测试: `test_draft_review_state`；更新 approve / reject 用例。
- **I7 (S):** `GateVerdict`（含 `gate_version` / `created_at` / `memory_snapshot_ref`）；快照 = cycle 级引用（`reference_cycle`），不做快照子系统。
  - 测试: `test_gate_verdict`、`test_memory_snapshot_ref`。
- **退出 Gate:** 新测试绿；**与 P0 基线同输入对账——approve→registry→validate 判决无 diff**。

### P3 — Generator 骨架（I4a → I4b）

- **I4a (M):** `research_agent` 模块 + 规则生成器 + 注入（directive / death ledger / known_sources / known_contexts / bounded 面板列子集）+ provenance 三要素。
  - 测试: `test_generator_rule`、`test_generator_provenance`、`test_generator_data_injection_bound`。
- **I4b (S):** LLM 生成路径（`create_chat_client` / `llm_configured`）+ 无配置回退规则；mock 下契约输出；LLM 输出不绕过 G1–G3。
  - 测试: `test_generator_llm_mock`、`test_generator_llm_fallback`。
- **退出 Gate:** 规则路径确定性 + provenance 三要素；LLM mock / fallback 绿；无网络依赖断言（规则路径）。

### P4 — 机器预筛 + 去重 + Batch/Queue（I8 → I9 → I10）

- **I8 (L):** G1 V1 Contract → G2 Falsifiability（4 硬规则）→ G3 Lineage Valid → G4 Memory Collision（cycle 引用 + lineage 豁免）；淘汰写 verdict；**队列只收 GateStatus=PASS**；**approve 双保险**（gate 先淘汰 + `approve_draft` 仍 block）；机器零 Ledger 写入。
  - 测试: `test_machine_gates`、`test_queue_invariant`、`test_approve_defense_in_depth`。
- **I9 (S):** G5 去重——L1 claim key hash（`source + direction + regime|context`，不含包络）+ L2 同 parent + 同 modification。
  - 测试: `test_dedup_l1`、`test_dedup_l2`。
- **I10 (S):** `DraftBatch`（无 status 字段，状态派生）+ DraftQueue 投影（不新增存储）。
  - 测试: `test_draft_batch`、`test_draft_queue_projection`。
- **退出 Gate:** 队列只收 PASS 不变量；四类 reason_code + 两类 DEDUP 可聚合；无 `batch.status`；embedding 依赖为 0。

### P5 — CLI 端到端（I11）

- **I11 (M):** `sf alpha agent draft`（directive + budget 批量生成 → 去重 → gate → 队列）；`alpha draft list --batch/--round`（按 lineage / source 分组）；`approve/reject --batch` + `--veto`（整批否决）；`main.py` 注册。审批仍走 `approve_draft`（author_of_record = 审批人）。
  - 测试: CLI 端到端 smoke（定向）+ `test_cli_batch_approval`。
- **退出 Gate:** directive → 批量生成 → 队列（只含 PASS）→ 批量批准 → Ledger creation event（author_of_record = 审批人）；veto 路径可用；机器淘汰草稿审计视图可见（reason_code）。

### P6 — M5 迁移 + 退出验收（I5 + I12b）

- **I5 (M):** `cycle.py` "无解释重复"断言改读 lineage；旧证据回退 `extends_prior / human_override`（语义不变）。
  - 测试: 更新 M5 定向测试；`scripts/a2_exit_gate.py` 回归。
- **I12b (S):** `scripts/b1_exit_gate.py` + `docs/audit/B1_exit_gate_report.md`（4 条验收：契约稳定率 / Gate soundness / 人工治理不变量 / Validation 零改动 parity）。
  - 测试: `scripts/b1_exit_gate.py`（独立进程可跑，对标 `a2_exit_gate.py`）。
- **退出 Gate（B1 DoD）:** 见 §6；`a2_exit_gate.py` 全绿（A2 不回归）+ `b1_exit_gate.py` 全绿。

## 4. 测试执行顺序

1. **P0 先跑基线**（验证引擎判决链快照，固定种子）——任何行为变更前的硬前置。
2. 每 phase 边界跑**定向测试**（该 phase 新增 + 受影响存量），phase 间跑**受影响面回归**。
3. P2 合入前，重跑 P0 基线同输入集，产出对账（判决无 diff）。
4. P6 收尾：`a2_exit_gate.py` + `b1_exit_gate.py` + M1 定向回归。
5. 每个 issue 遵循红-绿-重构；I3（Memory 查询）与 I8（管线）先契约后实现；**不跑完整 pytest**（网络 / LLM / ccxt 挂起约束——手选定向文件）。

## 5. 风险与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| I6 改动 A2 store 行为致 A2 回归 | 高 | P0 基线先行；I6 只改操作层；`a2_exit_gate.py` 回归 + approve 双保险测试 |
| I3 `known_sources` 语义误用（只取 killed 子集） | 高 | 验收强制"全集（含 passed / active）"断言；`test_memory_known_sources` 覆盖 |
| M5 断言迁移破坏 A2 退出标准 | 高 | 旧证据回退路径语义不变；`a2_exit_gate.py` 回归作为 I5 退出 Gate |
| LLM 输出解析不稳定 | 中 | mock 契约测试；fallback 语义；provenance 记录 seed / hash（Q6） |
| 范围膨胀（V1 升级 / embedding / 快照子系统 / B3 排程） | 高 | 范围纪律显式列出；code review 检查点；I4a 数据注入钉扎 |
| 队列不变量被 WARNING / SOFT_FAIL 破坏 | 中 | 不变量只收 PASS 冻结；新状态需单独 ADR，不提前造 |
| 批内去重误杀（包络不同视为重复） | 中 | L1 只含 claim key；L2 限定同 parent + 同 modification；语义相似明确归 B2 |
| 完整 pytest 无法作为回归门（网络 / LLM 挂起） | 中 | 定向文件门；`b1_exit_gate.py` 独立进程可跑（对标 `a2_exit_gate`） |

## 6. 定义完成（B1 DoD）

- [x] P0 基线快照落盘（approve→registry→validate + M1 定向）
- [x] ResearchDirective + lineage v0.1 + Memory 查询扩展（I1–I3）
- [x] Generator Core（规则 + provenance 三要素）+ LLM Adapter（I4a–I4b）
- [x] ReviewState 终端态 + GateVerdict 版本化 + cycle 快照引用（I6–I7）
- [x] G1–G5 预筛 + 队列只收 PASS + approve 双保险（I8–I9）
- [x] DraftBatch / DraftQueue 投影（无 batch.status）（I10）
- [x] 批量审批 CLI 端到端 + 整批否决（I11）
- [x] M5 读 lineage，`a2_exit_gate.py` 回归全绿（I5）
- [x] `scripts/b1_exit_gate.py` 全绿 + `B1_exit_gate_report.md` 完整（I12b）
- [x] Validation 引擎零改动（M1 定向 + parity 无 diff）

## 7. B1 之后（衔接简表，不在本计划内）

- B2: Alpha Knowledge Graph（语义去重、图谱查询、V1.1 `contexts` 单独 ADR）。
- B3: Automated Experimentation（排程 / 预算执行语义 / 频率并发 / 成本调度）。
- B4: Continuous Learning Loop（相关性护栏、planner / 优先级）。
- B5: Outcome Wiring（Bandit 回注、Strategy Implementation / Execution Policy）。
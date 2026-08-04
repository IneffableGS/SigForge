# B1 Code Review 处置记录（合入前）

> **Review:** 2026-08-03（固定点 `HEAD` 37d571e → 工作区；Standards 10 项 / Spec 6 项）
> **处置:** 三层 —— 必须修复（block merge）/ 应该修复（低风险改进）/ 记录即可（不改代码）
> **复验:** 修复后定向回归 + `a2_exit_gate.py` + `b1_exit_gate.py` 全绿（见文末）。

## 必须修复（4 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| S1 | B1 退出门从不运行完整 `a2_exit_gate.py`，I5 的 A2 回归验收未自动化 | criterion 4 内以 subprocess 运行完整 A2 退出门并断言退出码 0（probe 不是替代） | `scripts/b1_exit_gate.py` `check_validation_zero_change` |
| S5 | 契约稳定率用同一固定种子重放 3 次，rate=1.0 构造性通过、阈值不可证伪 | 3 轮改用固定不同种子 `(11, 23, 47)`，逐轮记录 seed 与 rate，断言均 ≥90%（同 directive 固定 hash，Q6 确定性按 (directive, seed) 重放） | `scripts/b1_exit_gate.py` `check_contract_stability` |
| S6 | `--reference-cycle` 默认 None → 默认 CLI 路径 G4 碰撞 verdict 的 `memory_snapshot_ref=None`，不可重放 | 改为 `required=True`（cycle 锚点是 I7/AD-9 硬契约；研究轮次必须声明 Memory 锚点） | `src/sigforge/cli/alpha.py` `register_parsers` |
| T3 | 同包双 `GateVerdict` 名称冲突（`governance.py` vs `draft.py`），误 import 风险 | 草稿层改名 `DraftGateVerdict`；`governance.GateVerdict`（A2 冻结）不动 | `draft.py` / `gates.py` / `dedup.py` / `test_gate_verdict.py` |

## 应该修复（5 项，已修复）

| # | 发现 | 处置 | 证据 |
|---|---|---|---|
| T1 | `_VALID_DIRECTIONS` 原样重复（`draft.py` / `gates.py`） | 单一来源 `canonical.VALID_DIRECTIONS` | `canonical.py` |
| T2 | `_regimes_overlap` 重复（`draft.py` / `cycle.py`） | 单一来源 `canonical.regimes_overlap` | `canonical.py` |
| T4 | canonical-json+sha256[:16] 惯用法重复 3 处 | `canonical.content_hash`；`research_directive` / `research_agent` / `dedup` 复用 | `canonical.py` |
| T8 | CLI 双重构造 `DraftHypothesis`（同 14 字段）+ 跨模块 import 私有 `_new_draft_id` | `dataclasses.replace`；`draft.new_draft_id` 公开化 | `cli/alpha.py` / `draft.py` |
| T9 | `b1_p0_baseline` 硬编码源码行号，编辑即漂移 | 改为描述性文本；同时修正 reject 行为描述为 B1 现状（保留终端态） | `scripts/b1_p0_baseline.py` |

## 记录即可（7 项，不改代码）

| # | 发现 | 处置 | 说明 |
|---|---|---|---|
| S2 | I11 文字写 `alpha draft list/approve/reject --batch`，实现为平级 `alpha list/approve/reject` | 记录偏差 | A2 M4 已冻结顶层平级形态；`--batch/--round` 与 `--group` 提供批量视图/分组；改嵌套会破坏 A2 冻结接口，合入前不改 |
| S3 | I1 "CLI / config 序列化形态" 无 config 文件加载 | 记录 | `to_dict/from_dict` 即序列化形态；config 文件加载归 B2/B4（B1 范围外） |
| S4 | `cycle check` CLI 与 `check_exit_b` 读 lineage ref 被指"超范围" | 记录（核实为有意/既有） | `cycle check` CLI 是 A2 M5 产物（`A2_M5_Cycle_Validation.md` L13/26/52），非 B1 新增；`check_exit_b` 读 lineage `ref_hypothesis_id` 是 M5 断言读 lineage 的自然延伸，旧证据回退语义不变 |
| T5 | lineage basis 三处分发（Repeated Switches） | 记录 | G3 校验 / 死因豁免 / cycle 断言语义分层不同，统一 map 反而增加抽象；枚举本身已收敛 |
| T6 | `memory.py` `getattr(..., "context", None)` 死分支 | 记录 | B2 V1.1 `contexts` 预留，docstring 已注明 |
| T7 | `_candidate_params` `list[dict]` 字符串键 / `expected_direction: Literal|str` | 记录 | 生成器内部结构 + legacy 空串兼容；收益低、改动面中，暂不动 |
| T10 | `cycle_digest` append None 再过滤 / `check_exit_c` 违规存 JSON 字符串 | 记录 | 内部实现细节，不阻塞合入 |

## 复验结果

- 定向回归：25 文件 253 passed（11.80s）。
- `scripts/a2_exit_gate.py`：PASS（cycle 1 H01 passed / H02、H05 killed；cycle 2 H06、H07 approved）。
- `scripts/b1_exit_gate.py`：PASS。
  - 1_contract_stability：3 固定不同种子 (11, 23, 47) 各 8 草稿，g1–g3 通过率 1.0。
  - 2_gate_soundness：queue_only_pass=true，eliminated_share=0.5。
  - 3_human_governance：machine_no_ledger_write=true，5 个 ledger 事件全为人工产生（H06 author=governor-1）。
  - 4_validation_zero_change：内嵌完整 A2 退出门子进程 green；M1 定向 56 passed；parity_cases=3、parity_diffs=[]、parity_ok=true。
- P0 parity：H01 passed/validated、H02 killed/falsified、H05 killed/falsified 与冻结期 A2 退出门报告（docs/audit/A2_exit_gate_report.md）一致；matches_a2_expectation 全 True；reproducible_self_check=True；基线仅 captured_at 与 cli_facts 更新（T9：描述性文本 + reject 保留终端态）。

# D-RC-01 Identity Provenance Trace

> **Type:** Read-only provenance trace (canonical-source recovery attempt for the three
> hypothesis-mapping identity fields). 未注册任何 mapping、未修改任何工件、未形成任何 ResearchRun。
> **Date (UTC):** 2026-09-25T13:25Z (local 21:25)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文 · 标记 FACT / INFERENCE / UNKNOWN / HUMAN DECISION
> **未覆盖历史记录**：`docs/audits/2026-09-23-research-to-authority-convergence.md` 保持原样（append-only 惯例）；
> 本文件是本轮 D-RC-01 溯源的可审计记录。

## 1. Baseline

```text
FACT HEAD e458222b… · master · staged 0 · unstaged 49（既有）· untracked 366 · Frozen Zone = ZERO-DIFF
FACT REAL_TRADING_ELIGIBLE = FALSE · REAL_MEASUREMENT_AUTHORIZED（BM-AUTH-2，Gate-1 批准）= TRUE（历史事实，非本轮授权）
FACT registry 未变（4883528CA98BC442，1 行 = spot unit）· sample1 未变（753571454BE6151B）
```

## 2. 目标与规则

```text
目标字段：research_hypothesis_ref · production_hypothesis_id · effective_version
目标指纹（由 4 个 human-approved 工件声明）：186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb
允许：从已有 canonical candidate 读取三字段 → 按 HypothesisMappingRecord 规则计算 → 与目标比较（验证）
禁止：从 fingerprint 反推；由文件名/时间戳/run id/报告标题/旧 mapping 推导身份
```

## 3. canonical schema 与 producer 路径（先 schema 后文件名）

```text
FACT HypothesisMappingRecord（src/sigforge/contracts/hypothesis_identity.py）
     record_fingerprint   = fingerprint({fingerprint_target, research_unit_ref, lock_sha256,
                                          research_hypothesis_ref, production_hypothesis_id,
                                          effective_version, status})
     mapping_fingerprint  = fingerprint({version="hypothesis-identity-v1", research_unit_ref,
                                          lock_sha256, research_hypothesis_ref, production_hypothesis_id})
FACT 正对照（算法与朝向验证）：用 spot 行字段重算 →
     mapping_fingerprint = ae162f2661df685a… == spot 工件声明值；record_fingerprint = a20ef66d… == 注册表记录值
FACT effective_version 不在 mapping_fingerprint 内（本轮实测：改 effective_version → mapping_fingerprint 不变、
     record_fingerprint 改变）⇒ effective_version 在原理上不可能由目标指纹恢复
FACT producer 路径：HypothesisMappingStore.validate(identity) →
     {research_unit_ref, lock_sha256, research_hypothesis_ref 必须命中一行} ∧ status=ACTIVE ∧
     production_hypothesis_id 相符 ∧ mapping_fingerprint 相符；build_research_run 以该校验为第一步
```

## 4. 溯源矩阵（已实际检查的范围）

| 来源类别 | 检查内容 | 结果 |
|---|---|---|
| registry | `docs/registries/hypothesis_mappings.jsonl`（1 行） | FACT 无 futures 行；mapping_fingerprint 命中 0 |
| futures 真实工件 | identity.json · identity_binding.json · t4_final_declaration.json · dataset_declaration.json · lock.json · admission.json · account_scope_* · bbo_policy · authorization.json · evidence/sample1.json | FACT 仅含 `hypothesis_family_id=EXECUTION_ECONOMIC_EDGE`、`hypothesis_identity_fingerprint=186f2cde…`；**无两个 identifier，也无 effective_version** |
| 治理记录 | Gate-1 decision package（含 §6 批准块）· HG-BM-07 · futures measurement convergence / preflight / handoff / model-handoff | FACT 批准块只含 unit/procedure/authorization/scope/protocol/BBO 值；无 mapping identifier |
| spot 工件 | BM-EDGE-ROUNDTRIP-1 全套 + registry 行 | FACT 有 `BM-EDGE-RT-1 → BM-EDGE-ROUNDTRIP-V1`（属 spot unit；lock 3718e08f… 与 futures 186baa8b… 不同 ⇒ 不可移植） |
| 代码 | `futures_research_identity.py`（draft/materialize）· `hg13_research_run_builder.py` · `economic_lifecycle.py` · `evidence_binding.py` · 全 `src/**/*.py` | FACT 无 futures 专属 mapping 常量；代码中出现的 mapping 值仅 spot 行与测试夹具（hyp-1 / SEQ-DIR-3 / hyp-c06 等） |
| 测试 | `tests/**/*.py` | FACT 无 futures mapping 期望值；`test_futures_gate1_artifacts.py` 仅校验 t4/lock/identity 指纹 |
| 脚本 | `scripts/**/*.py`（含 `bm_edge_futures_sample1_execute.py` / `_assemble.py`） | FACT 脚本以 `identity_binding["hypothesis_identity_fingerprint"]` 计算 run id；不声明两个 identifier |
| SQLite | `tradesv3.sqlite`(6 表) · `liquidation_rollup.db`(2 表) · `not_a_panel.db` | FACT 无 hypothesis/mapping/research_unit 列；`not_a_panel.db` 非 SQLite 文件 |
| 受控反证 1 | 工件 + 治理文档词汇（1413 个已声明字符串，1,996,569 有序对） | FACT 命中 = 0 |
| 受控反证 2 | 全仓代码 token 中 id-like 标识符（442 个，195,364 有序对） | FACT 命中 = 0 |

## 5. 判定

```text
FACT 存在 0 个候选（既非唯一 CASE A，也非多候选 CASE B）
FACT research_hypothesis_ref = MISSING（无任何 canonical 声明）
FACT production_hypothesis_id = MISSING（同上）
FACT effective_version = MISSING（且不进入 mapping_fingerprint ⇒ 原理上不可由指纹恢复）
INFERENCE 这两个 identifier 从未被写入任何 canonical artifact：4 个人工批准工件只记录了它们的**组合指纹**，
     而写入身份值的那一步没有留下工件（不是命名/位置分歧，而是**值本身不存在**）
HUMAN DECISION 恢复这两值需要新的真实声明；agent 不得猜测、不得反推、不得使用 legacy/spot fallback
```

## 6. 结论与所需真实 artifact

```text
STATE C — CANONICAL PROVENANCE MISSING

research_hypothesis_ref  = MISSING
production_hypothesis_id = MISSING
effective_version        = MISSING

需要的真实 artifact（任何一种即可）：
  (1) 一份 human-approved 的 hypothesis mapping 声明工件（含三字段；其 mapping_fingerprint 必须等于
      186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb），或
  (2) 由 Human 直接给出三字段（agent 随后以既有 HypothesisMappingRecord/Store 机械登记并验证指纹），或
  (3) 若认为该指纹本身有误：Human 裁定「4 个工件的指纹链 vs 新声明值」哪一方生效

FACT 本轮未注册 mapping（registry 哈希仍为 4883528CA98BC442）· 未形成 ResearchRun/ResearchResult/
     ResearchEvidence · 未创建任何 synthetic artifact · 未改 Frozen Zone / REAL_TRADING_ELIGIBLE
FACT 由于该缺失出现在 ResearchRun 之前，Gate A（ResearchRun → ResearchResult 对抗检查）本轮
     无可执行对象 ⇒ 保持 NOT REACHED（不视为通过）
```

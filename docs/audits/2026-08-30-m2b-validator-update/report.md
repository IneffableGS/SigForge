# M2-B Validator Update + Re-validation — Evidence Report（2026-08-30）

* 任务：`m2b_validator_update_task.md`（人工批准执行）
* 依据：官方回复（2026-08-30）+ `contract_change_approved.md`
* 状态：**VALIDATOR_UPDATED / RE-VALIDATION PASS**
* M2-B：**BLOCKED（维持，直至 M2-J 获准）**；M2-J：**PROPOSED_NOT_APPROVED**

## 1. Validator 新旧语义

| 维度 | 旧语义（更新前） | 新语义（更新后） |
| --- | --- | --- |
| 连续性规则 | `u == last_final + 1`（X+1 前提） | event 分组后 `current.pu == previous.final u`，且 `current.final > previous.final` |
| U 跳跃 | `u != prev_final+1` → gap fail | U/f 跳跃在 pu 链成立时 **不是** gap |
| snapshot 锚定 | 仅要求“存在 snapshot”；首个 update 不校验 | `pu == X` 或 bridging `U <= X <= f`；X 缺失（fixture）时不强校验 |
| 小时边界 | 无 | 新增 `previous_hour_final_update_id`：无 snapshot 小时由前序小时 final u 锚定；否则 fail-closed |
| noop | `side` 必须为 bid/ask（noop → fail） | `side=noop` 保留序列推进、不触簿 |
| retry 精确去重 | 相同 (u,f) → 一律 fail | 完全相同的重复事件/行 → 跳过；相同 (u,f) 但内容不同 → fail |
| covered/stale skip | 无显式语义 | provider 已跳过的事件不视为 gap（U/f 跳跃 + pu 链成立） |
| 无锚 | 无 snapshot → fail | 无 snapshot 且无前序小时/checkpoint → fail-closed（UNI/ADA/LINK 场景） |
| `update_id_semantics` | `"UNRESOLVED"` | 官方确认的 pu-chain 语义（原生 ID、snapshot 别名、checkpoint 语义） |

## 2. 新增/修改测试（TDD：先红后绿）

`tests/test_orderbook_bbo.py`（25 → 35 tests）：

* AVAX / NEAR 官方锚定示例（`pu == X`，`U > X` 通过）
* bridging 锚定 `U <= X <= f`（`pu != X` 亦通过）
* 首个 update 既不锚定也不 bridging → fail
* `U == pu + 1` 不再要求（U/f 跳跃 + pu 链成立 → 通过）
* covered/stale skip 不误判为 gap
* pu mismatch → fail-closed；final 不前进 → fail-closed
* noop 序列推进；retry 精确去重（事件级/行内级）容忍
* h11→h12 跨小时链（`previous_hour_final_update_id` 锚定）；pu mismatch → fail
* 无 snapshot 且无前序小时 → fail-closed
* contract 测试更新：`update_id_semantics` 已解析（非 UNRESOLVED）

## 3. 测试真实输出

* `pytest tests/test_orderbook_bbo.py` → **35 passed**
* `pytest tests/test_orderbook_bbo.py tests/test_bbo_canonical_build.py` → **41 passed**
* research-data 相关组（orderbook_bbo / evidence / verify / official_metrics /
  official_metrics_cli / orderflow_capability）→ **71 passed**
* 全仓库回归：**4891 passed, 13 skipped, 3 deselected, 0 failed**（37:43）

## 4. 过程中发现并修复的回归（诚实记录）

* 全量回归第 3 次运行曾出现 **2 failed**（`test_bbo_canonical_build.py`
  ×2）：根因是初版把 `last_update_id` 加入 `REQUIRED_COLUMNS`——这是 decode
  schema 门禁，**超出任务范围**并破坏既有 fixture。
* 处理：回退 `REQUIRED_COLUMNS`（decode 契约不变）；`replay_to_bbo` 改为
  **条件读取** `last_update_id`（列存在时锚定校验生效；真实 CryptoHFTData
  对象按官方 schema 含该列）。修复后全量回归第 4 次运行 **0 failed**。

## 5. Evidence Level（保持 L2 上限）

* L0 metadata：SUPPORTED
* L1 schema/parse：SUPPORTED
* L2 book-state invariants + accepted-sequence continuity：**SUPPORTED（条件性）**
  —— pu 链证明的是 *accepted sequence* 的连续性，不是源端全量捕获
* L3 event completeness：**NOT_PROVEN**
* L4 source completeness：**NOT_PROVEN**
* L5 independent validation：**NOT_PROVEN**

`event_time 单调 + bid<ask + qty>=0` 不得升级为 completeness evidence。

## 6. 文件改动

* `src/sigforge/research_data/orderbook_bbo.py`（validator 语义更新）
* `tests/test_orderbook_bbo.py`（+10 tests，1 个 contract 测试更新）
* 本 evidence/checkpoint 文档

未触碰：M2-J、Master Guide、Current Technical Direction、Gate/evaluator、
Frozen Zone、P5、USER WIP、其他模块。

## 7. 下一人工 Gate

`M2-B VALIDATOR UPDATE COMPLETE → WAITING_FOR_HUMAN_DECISION_ON_M2-J`

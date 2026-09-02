# T1-PnL — Evaluation Outcome Truth Convergence（CLOSURE Evidence）

> Date: 2026-09-02 · commits: `a3448cd`(S0) → `08e6148`(S1) → `64cea38`(S2) → 本文件(S5)

## Contract decision（T1-PnL-0）

- canonical realized-PnL authority = `derive_position_pnl → PnLRecord`（pnl-v1，单一派生）；
- `outcome.pnl_pct` = derived projection（OUTCOME evidence 边界不再伪造）；producer 不得
  自由写 realized pnl；缺失 PnL/funding 不得转 0.0；
- realized（fills+fees+funding）与 expected（TCA net_edge_bps/expected_funding_bps）严格分离；
- funding missing → PARTIAL/UNKNOWN；PARTIAL 不进入 certification-grade realized economic
  evidence；历史 ledger immutable；Decimal 精度保持，无第二计算实现。

## Funding Truth boundary

**realized funding source = NOT VERIFIED / EVIDENCE MISSING（维持）**；不得用 funding rate /
expected_funding_bps 冒充。Realized funding acquisition = 独立 deferred capability（另立
Human Gate）。因此现阶段新 OUTCOME 行的 realized pnl 恒为 PARTIAL/UNKNOWN（pnl_pct=None +
pnl_status），fail-closed，不伪造。

## Canonical chain & migration（T1-PnL-1/2）

- OUTCOME 写入（trade_service）清除 pnl_pct=None + `pnl_status=UNKNOWN`；不再经
  build_outcome 伪造 0（legacy TradeOutcome float schema 保留为 legacy 边界，注释说明）；
- evaluator（modern EvaluationRecord 路径）None-safe：spine pnl None → hit=None / summary
  UNKNOWN，移除 `else 0.0`；
- consumers：attribution / first_order_evidence / analyzers / offline_sizing 已数值守卫
  （None 跳过）；**optimizer_run 修复**：`float(payload.get("pnl_pct", 0.0))` → 非数值行
  跳过（原实现会 float(None) 崩溃 + 缺省 0 伪造）；
- 注意：`repository.pnl_summary`（execution_fills.realized_pnl 列求和，列无 writer→恒 0）
  为 dormant 第二计算面——**不 canoncial**，记录待后续 retire（未改）。

## COMPLETE/PARTIAL/UNKNOWN 语义

- COMPLETE：fills+fees+funding 全齐且 position closed（funding=0 显式可 COMPLETE）；
- PARTIAL：funding 缺失或 mark 缺失（realized None，missing 列出）；
- UNKNOWN：无 evidence（新 OUTCOME 行当前状态）；
- 消费者不得将 None/partial→0；certification 22bps gate 读 `oos.net_edge_bps`（expected），
  不受影响，未改变。

## Verification

- T1-PnL 契约测试 7 passed（build_outcome/writer 去伪造、evaluator 无 else-0、derive
  COMPLETE/PARTIAL、expected≠realized、optimizer 跳过 None、consumer 源守卫）；
- consolidated regression 69 passed（outcome/provenance/p0/fusion/regime/attribution/
  first_order/optimizer/evaluation/tca/alpha_routing）；governance 8/8（dead_code 18）；
- Frozen/P5/live_preflight/config 0 diff；`git diff --check` pass；USER WIP 未动。

## Remaining EVIDENCE MISSING / NOT VERIFIED

- realized funding source（deferred capability，另立 Human Gate）；
- legacy TradeOutcome float schema 的 from_outcome 边界（None→legacy float 无法表达，
  记录 PARTIAL，未改 schema）；
- repository.pnl_summary dormant second-calc（未 canoncial，待 retire）；
- full production-process E2E realized-PnL 验证（funding 到位后）。

## 最终裁决

**T1-PnL = CLOSED（Evaluation Outcome Truth 收敛）**：evidence 边界去伪造、消费者
None-safe、canonical 单一派生建立、funding-absent fail-closed；在明确记录 funding
EVIDENCE MISSING / legacy 边界 / dormant second-calc 的前提下。

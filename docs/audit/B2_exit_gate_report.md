# B2 Exit Gate Report

> **Run:** 2026-08-04T02:51:40.952701+00:00; **Status:** PASS
> **Basis:** ADR-0502 BD-1..BD-9; fixture = builtins H01-H05 + killed H02/H05 + approved lineage hypotheses（与单测同族装配）.

## 1. deaths 三键可用 + parity（BD-9 复用，不复制）

- parity: {'source': True, 'regime': True, 'reason': True}
- group keys: ['news_sentiment', 'ob_imbalance']; content_ok = True
- **Result:** PASS

## 2. trace 可追溯（flat / lineage / COUNTERS / OVERRIDES / CONDITIONING / unknown）

- checks: {'flat_h06_upstream_h02': True, 'structured_h08_lineage_extends': True, 'counters_h09_upstream_h05': True, 'overrides_h10_upstream_h02': True, 'conditioning_h12_upstream_h01': True, 'unknown_h01': True}
- **Result:** PASS

## 3. exhausted 符合 BD-7（阈值矩阵 + survivor 豁免）

- checks: {'news_min1_exhausted': True, 'news_min2_not_enough': True, 'ob_survivor_exemption': True, 'min3_none': True}
- **Result:** PASS

## 4. neighbors advisory only（envelope 无 verdict）+ 确定性

- checks: {'deterministic': True, 'envelope_only': True, 'matcher_version': True, 'exact_match_1_0': True, 'no_verdict_fields': True}
- top: [{'hypothesis_id': 'H02', 'score': 1.0}, {'hypothesis_id': 'H06', 'score': 0.266667}, {'hypothesis_id': 'H09', 'score': 0.266667}]
- **Result:** PASS

## 5. 零写入（graph 装配 + 查询不新增 ledger / evaluation 行）

- before = [15, 0]; after = [15, 0]
- **Result:** PASS

## 6. collision_view ↔ check_exit_a parity（M5 断言语义零变化）

- parity = True; collisions = 3; violations = []
- **Result:** PASS

## 7. 确定性（两次装配 / 查询输出一致）

- assembly_same = True; query_same = True
- **Result:** PASS

## 8. M1 定向测试（Validation 引擎零改动）

- {'ok': True, 'summary': ['56 passed in 3.39s'], 'rc': 0}
- **Result:** PASS

## 9. B2 定向测试（8 文件：5 基元 + 装配 + CLI）

- {'ok': True, 'summary': ['58 passed in 5.47s'], 'rc': 0}
- **Result:** PASS

## 10. A2 / B1 exit gates (P0 baseline precondition)

- a2_exit_gate = {'rc': 0, 'green': True}; b1_exit_gate = {'rc': 0, 'green': True}
- **Result:** PASS

## Overall: B2 EXIT GATE: PASS

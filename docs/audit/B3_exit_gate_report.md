# B3 Exit Gate Report

> **Run:** 2026-08-04T02:51:41.064221+00:00; **Status:** PASS
> **Basis:** ADR-0503 BE-1..BE-8（v0.3, BF-1 方案 A）+ B3-E1~E5；fixture = builtins H01-H05 + NEW_SOURCE open_interest directive（固定种子，与单测同族装配）.

## 1. B3-E1 编排可用（单轮全链路 + 审批注入 + 零新存储）

- approved: ['H06', 'H07']
- checks: {'schedule_passed': True, 'single_round': True, 'generated_2': True, 'queued_2': True, 'approved_2': True, 'validated_2': True, 'digest_passed_matches': True, 'status_passed': True, 'ledger_transitions': True, 'evidence_rows_2': True, 'no_new_storage': True}
- **Result:** PASS

## 2. B3-E2 预算执行（budget 截断 + 三字段摘要）

- checks: {'budget_1_generated': True, 'budget_1_queued_le': True, 'budget_1_round_fields': True, 'budget_1_digest_3fields': True, 'budget_3_generated': True, 'budget_3_queued_le': True, 'budget_3_round_fields': True, 'budget_3_digest_3fields': True}
- **Result:** PASS

## 3. B3-E3 幂等可重放（重放同 batch + 续跑不重复写 + --dry-run 零写入）

- replay batch: {'batch_id': 'B3-B3C-1-R1-783d03b7-7', 'queue_ids': ['DR-783d03b7-7-000', 'DR-783d03b7-7-001']}
- rows: {'before_full': 5, 'full': 11, 'after_resume': 11}
- cli_rc: 0
- checks: {'replay_same_batch': True, 'resume_no_duplicate_writes': True, 'dry_run_simulation_zero_write': True, 'cli_dry_run_zero_write': True}
- **Result:** PASS

## 4. B3-E4 频率 / 并发 / 轮次门（超限零副作用拒绝）

- checks: {'concurrency_reject_zero_side_effects': True, 'frequency_reject': True, 'max_rounds_bounds': True, 'cycle_format_hard_reject': True, 'bad_cycle_zero_side_effects': True, 'cycle_start_derivation': True}
- **Result:** PASS

## 5. B3-E5 approve→validate 固定种子 parity 与 A2 一致

- parity: {'H01_passed': True, 'H02_killed': True}
- **Result:** PASS

## 6. 确定性（相同 seed 两次装配 round 签名一致）

- first: ['B3-B3C-1-R1-783d03b7-7', ('DR-783d03b7-7-000', 'DR-783d03b7-7-001'), 2, 2]; second: ['B3-B3C-1-R1-783d03b7-7', ('DR-783d03b7-7-000', 'DR-783d03b7-7-001'), 2, 2]
- **Result:** PASS

## 7. M1 定向测试（验证引擎零改动）

- {'ok': True, 'summary': ['56 passed'], 'rc': 0}
- **Result:** PASS

## 8. B3 定向测试（7 文件：config + parity + round + digest + replay + gates + CLI）

- {'ok': True, 'summary': ['43 passed'], 'rc': 0}
- **Result:** PASS

## 9. B1 / B2 exit gates（P0 baseline precondition 回归）

- b1_exit_gate = {'rc': 0, 'green': True}; b2_exit_gate = {'rc': 0, 'green': True}
- **Result:** PASS

## Overall: B3 EXIT GATE: PASS

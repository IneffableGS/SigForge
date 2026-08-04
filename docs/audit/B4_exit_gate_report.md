# B4 Exit Gate Report

> **Run:** 2026-08-04T02:51:41.172236+00:00; **Status:** PASS
> **Basis:** ADR-0504 BC-1..BC-7 (v0.1) · B4-E1~E5 · fixture = M5 seeded family + B3-style open_interest full cycle (fixed seeds).

## 1. B4-E1 推进可用（单周期 advance -> ADVANCED + cursor 前进；--dry-run 零写入，含 CLI 子进程）

- approved: ['H06', 'H07']
- cursor: B3C-1; rows: 1
- cli_rc: 0
- checks: {'advance_b3c1_advanced': True, 'cycle_db_created': True, 'cursor_moved': True, 'round_approved': True, 'cli_dry_run_rc0': True, 'cli_dry_run_zero_append': True, 'no_new_files': True}
- **Result:** PASS

## 2. B4-E2 单调硬门（cycle == cursor+1 唯一合法；<= cursor / > cursor+1 写前拒绝）

- checks: {'reject_B3C-1': True, 'reject_B3C-3': True, 'reject_B3C-0': True, 'reject_B3C-x': True, 'reject_C1': True, 'zero_side_effects': True, 'first_cycle_must_be_b3c1': True, 'reject_before_any_write': True}
- **Result:** PASS

## 3. B4-E3 无解释重复 -> BLOCKED + 暂停 + 可解决重跑（EXTENDS_PRIOR 放行）

- blocked: {'status': 'BLOCKED', 'violations': ['H08']}
- resolved: {'status': 'ADVANCED', 'cursor': 'B3C-2'}
- checks: {'blocked_unexplained_repeat': True, 'pause_next_cycle': True, 'rerun_still_blocked': True, 'resolved_rerun_advances': True, 'extends_prior_justified': True}
- **Result:** PASS

## 4. B4-E4 边界零改动（A-D parity 直连 run_cycle_validation + B 豁免）

- checks: {'a_d_parity_with_run_cycle_validation': True, 'a_d_check_names': True, 'b_empty_cycle1_vacuous': True, 'blocked_repeat_detected': True}
- **Result:** PASS

## 5. B4-E5 确定性（同 fixture 重跑结果一致）

- identical: True
- **Result:** PASS

## 6. M1 定向回归（验证引擎不受影响）

- {'ok': True, 'summary': ['56 passed'], 'rc': 0}
- **Result:** PASS

## 7. B3 定向回归（experiment run 不受影响）

- {'ok': True, 'summary': ['43 passed'], 'rc': 0}
- **Result:** PASS

## 8. B4 定向回归（cycle correlation / ledger / advance / CLI advance）

- {'ok': True, 'summary': ['64 passed'], 'rc': 0}
- **Result:** PASS

## 9. A2 / B1 / B2 / B3 退出门（P0 基线）

- {'ok': True, 'gates': {'a2_exit_gate': {'rc': 0, 'green': True}, 'b1_exit_gate': {'rc': 0, 'green': True}, 'b2_exit_gate': {'rc': 0, 'green': True}, 'b3_exit_gate': {'rc': 0, 'green': True}}}
- **Result:** PASS

## Overall: B4 EXIT GATE: PASS

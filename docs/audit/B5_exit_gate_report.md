# B5 Exit Gate Report

> **Run:** 2026-08-04T04:28:32.910783+00:00; **Status:** PASS
> **Basis:** ADR-0505 BC-1..BC-7 · B5-E1~E5 · G-1..G-4（2026-08-04 冻结）· fixture = school 归属 draft -> attributed candidate -> paper_alpha outcome 全链路。

## 1. B5-E1 hook 可用（paper_alpha -> 校准奖励 -> bandit_outcome_reward 落账；policy 零变化；无 outcome -> None + counterfactual 兜底）

- reward: 0.02
- checks: {'reward_calibrated': True, 'reward_record_written': True, 'policy_untouched_by_reward': True, 'missing_outcome_returns_none': True, 'missing_outcome_zero_writes': True, 'counterfactual_fallback_usable': True}
- **Result:** PASS

## 2. B5-E2 归属链（candidate -> attributed_arm 由 creation evidence 派生；feedback_eligible 只含归属候选；候选 id 永不与 ARM_IDS 碰撞）

- checks: {'attributed_arm_derived': True, 'feedback_eligible_single': True, 'candidate_ids_not_arms': True, 'unattributed_candidate_arm_none': True, 'feedback_eligible_excludes_none': True}
- **Result:** PASS

## 3. B5-E3 回注可查询（by trace / hypothesis / arm；累计奖励与 bandit_state 重放一致）

- checks: {'by_trace_applied': True, 'by_hypothesis_count': True, 'by_arm_count': True, 'cumulative_reward': True, 'consistent_with_checkpoint_replay': True}
- **Result:** PASS

## 4. B5-E4 可回滚（void 标记 + checkpoint replay；重复 void no-op；void 后回注写前拒绝；append-only 历史保留）

- checks: {'void_written': True, 'replay_matches_never_settled': True, 'duplicate_void_noop': True, 'void_count_stable': True, 'append_only_history': True, 'settle_after_void_rejected': True}
- **Result:** PASS

## 5. 确定性（同 fixture 重跑，断言字典一致）

- identical: True
- **Result:** PASS

## 6. B5 定向回归（hook / recorder / query / rollback / CLI / loop wiring / cycle correlation）

- {'ok': True, 'summary': ['73 passed'], 'rc': 0}
- **Result:** PASS

## 7. A2 / B1 / B2 / B3 / B4 五退出门（subprocess 回归；B5-E5 零改动边界）

- {'ok': True, 'gates': {'a2_exit_gate': {'rc': 0, 'green': True}, 'b1_exit_gate': {'rc': 0, 'green': True}, 'b2_exit_gate': {'rc': 0, 'green': True}, 'b3_exit_gate': {'rc': 0, 'green': True}, 'b4_exit_gate': {'rc': 0, 'green': True}}}
- **Result:** PASS

## Overall: B5 EXIT GATE: PASS

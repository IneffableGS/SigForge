# Wave D — T2 Cross-State Invariant Contract（Completion Evidence）

> Date: 2026-09-02 · HEAD: `9838835` → Wave D commit（本文件随 Wave D commit）
> Baseline: ADR-0515（APPROVED）· 仅非 Frozen；Frozen enforcement = Wave E（NOT AUTHORIZED）

## 1. Invariant Contract（机器可验证，I1–I6）

`application/cross_state_invariant.py`（新，纯求值器 + 非 Frozen 消费链）：

```text
I1  LIVE ⇒ safety_state == normal
I2  LIVE ⇒ no UNKNOWN/SUBMITTING（reconciliation-only；数据缺失 fail-closed，无 age/grace）
I3  LIVE ⇒ position_sync == synced 且 not opens_blocked
I4  LIVE ⇒ readiness ready（R7 消费链：current_readiness_verdict）
I5  promote→LIVE 前置 I1∧I2∧I3∧I4
I6  违反 ⇒ 拒绝新 intent + opens_blocked + alert（fail-closed）；恢复需显式 reconciliation 收敛
```

## 2. 生产消费链（非 Frozen）

- **CLI promote（I5）**：`cli/trade.py cmd_mode_promote` — target==LIVE 时先求值 invariant，违反即 FAIL 返回
- **Publish gate（I6）**：`application/factory.py _publish_trade_intent` — mode==live 时 invariant 违反即拒绝 publish（gate ledger 记录 CROSS_STATE_INVARIANT，返回 block reason）
- **startup/periodic**：`evaluate_startup_invariants` / `evaluate_periodic_invariants` 提供（fail-closed，带测试）；live 循环接线属 Wave E 评估范围
- **I2 reconciliation-only**：`reconciliation_converged` — UNKNOWN/SUBMITTING 存在即 failure；无 age 阈值；`run_ledger_recovery` 的 60s 仅保护 in-flight SUBMITTING 不被误判 FAILED（F-1），不构成 invariant 放行
- **R7**：`snapshot_from_app` 默认消费 `current_readiness_verdict().eligible`（现有 33 项 readiness，未新增 capability）

## 3. 测试（16 个，全绿）

LIVE+NORMAL / LIVE+non-NORMAL（halted/recovery/emergency）/ LIVE+UNKNOWN / LIVE+SUBMITTING /
数据缺失 fail-closed / pos_sync!=SYNCED / opens_blocked / ready!=READY / promotion 全真/任一假 /
violation→reject+opens_blocked+alert / reconciliation 收敛 / 显式恢复 / restart 新鲜态 /
duplicate callback（submitted 非 violation）/ R7 消费链接线 / startup fail-closed。

## 4. 回归

- mode_runtime / emergency_promote / small_live_readiness / production_safety_matrix /
  trading_context×2 / position_sync_blocks_open / live_startup_truth_risk / risk_halting：**70 passed**
- provenance_e2e / p0_demo / fusion / pilot×2 / analyze_service：**60 passed**
- governance：8 check 全 PASS（`new_violations=[]`、frozen violations=0、dead_code 18 未增）

## 5. Frozen / P5

layer5_execution / small_live / soak_demo / P5 路径 **0 diff**；未触碰 Frozen 文件（含 pipeline/OMS）。

## 6. Known Limitations

- `snapshot_from_app` 不暴露 submission/position-sync 数据 → LIVE 下恒 fail-closed（安全但保守）；
  真实数据接入点（pipeline/ledger 读取）属 Wave E 范围
- startup/periodic 求值函数已提供+测试，但未接入 live 循环（避免越界；属 Wave E）
- I2 语义保持 reconciliation-only（无 age 放行）

## 7. Verification

`git diff --check` pass；Frozen/P5 0 diff；USER WIP 未动；Wave D 独立 commit，未 push。

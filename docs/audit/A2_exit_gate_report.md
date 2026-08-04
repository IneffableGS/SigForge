# A2 Exit Gate Report

> **Date:** 2026-08-03 · **Runner:** `scripts/a2_exit_gate.py`
> **Data:** `data/a2_exit_gate/`（lifecycle DB + evaluation DB + `exit_report.json`）

## 1. 运行方式

```
python scripts/a2_exit_gate.py --data-dir data/a2_exit_gate
sig-forge alpha cycle check --data-dir data/a2_exit_gate --cycle-start <ts> --json
```

第一个命令走真实代码路径跑完整两周期闭环；第二个命令用独立进程（`restore_from_ledger` 重建投影）复验。

## 2. 闭环内容

- **Cycle 1（验证引擎）**：H01/H02/H05 经 `build_scorecard → ValidationSpec → evaluate_hypothesis_gate → ValidationEvidence → Lifecycle Ledger`。
  - H01 funding_zscore（long）→ `passed / validated`（normalized IC ≈ +0.10）
  - H02 ob_imbalance（long）→ `killed / falsified`（IC 落入噪音带，`IC_BELOW_RANGE`）
  - H05 news_sentiment（short）→ `killed / falsified`（方向错误，`REGIME_MISMATCH`）
  - H03/H04 保持 backlog 脚手架（creation-only，不参与 C 断言）
- **Cycle 2（草拟管线）**：人类作者基于 cycle-1 Memory 草拟并批准。
  - H06 ob_imbalance + volatility filter，`extends_prior=H02`（碰撞豁免，EXTENDS_PRIOR）
  - H07 open_interest，`provenance=(H01,)`（引用 cycle-1 判决）
  - 两条均经同一验证路径 → `passed / validated`
- **Allocation（M3）**：3 个 passed+validated → 3 个 ResearchStrategyCandidate → eligible pool 3（非 arm）。

## 3. 退出断言结果（A/B/C/D 全绿）

| 断言 | 结果 | 依据 |
|---|---|---|
| A 禁止无解释重复 | OK | H06 与已杀 H02 碰撞，`extends_prior=H02` 豁免；无未豁免碰撞 |
| B 引用 ≥1 周期1判决 | OK | H06→H02、H07→H01 |
| C 证据链完整 | OK | 5 位参与者（H01/H02/H05/H06/H07）status + IC + reason 齐全 |
| D 分配端到端 | OK | candidate=3 → pool=3，`is_arms=False`，可查询 |

进程内 `A2 EXIT GATE: PASS`；独立进程 CLI `alpha cycle check` 亦 `passed=true`（exit 0），cycle 2 成员（H06/H07）由 Ledger 重建恢复。

## 4. 结论

A2 退出标准（蓝图 §7 A/B/C/D + 追加"周期2与周期1 Memory 可观测相关"）**满足**。首个完整 Research → Validation → Memory → Allocation 闭环周期跑通。SigForge 达到 A2 落地终态，具备进入 B 阶段（Autonomous Alpha Operating System）的前置条件。

# B1 P0 — Validation Zero-Change Baseline

> **Captured:** 2026-08-03T15:58:44.781736+00:00（B1 任何代码变更之前）
> **目的:** B1-I12b 的 parity 对账基准——证明 B1 落地后 Validation 引擎判决零变化。
> **Harness:** a2_exit_gate functions (ValidationSpec/build_scorecard/evaluate_hypothesis_gate/ValidationEvidence)；固定 IC 种子 101/202/505（**不沿用 a2_exit_gate 的 hash() 种子**，跨进程随机）。

## Cases（验证引擎判决）

| hypothesis | direction | regime | ic_range | gate_status | judgment | ic_mean | ic_ir | normalized_ic_mean | sample_n | failed_checks | a2 期望 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H01 | long | all | [-0.02, 0.02] | passed | validated | 0.0994 | 12.0243 | 0.0994 | 250 | - | passed |
| H02 | long | all | [-0.01, 0.01] | killed | falsified | 0.0052 | 1.656 | 0.0052 | 250 | ['falsifiable_ic_range', 'ic_mean'] | killed |
| H05 | short | event_risk | [-0.02, 0.02] | killed | falsified | 0.0503 | 9.5411 | -0.0503 | 250 | ['falsifiable_ic_range', 'ic_mean', 'ic_ir'] | killed |

**matches_a2_expectation:** True
**reproducible_self_check:** True

## Draft 序列化形状（当前，供 I2 对账）

- `to_dict` keys: ['author_of_record', 'description', 'draft_id', 'effective_regime', 'expected_direction', 'extends_prior', 'falsifiable_ic_range', 'human_override', 'invalidation_condition', 'name', 'provenance', 'rationale', 'source', 'symbol']
- 含 lineage / context / review_state: False / False / False（B1-I2 落地前必须全为 False）

## DraftStore 行为（当前）

- save→load 往返: True；remove→load 为 None: True
- CLI 事实: approve 后 `store.remove`（Ledger 已持有证据）；reject 后保留 REJECTED 终端态 + reason（ADR-0501 AD-9，审计轨迹）

## ValidationPolicy 默认值（M1 参考）

- `calmar_min` = 0.5
- `computation_min_samples` = 3
- `decay_window_days` = 30
- `ic_ir_min` = {<IcMethod.CROSS_SECTIONAL_PEARSON: 'cross_sectional_pearson'>: 0.3, <IcMethod.DIRECTIONAL_PEARSON: 'directional_pearson'>: 0.3}
- `ic_mean_min` = {<IcMethod.CROSS_SECTIONAL_PEARSON: 'cross_sectional_pearson'>: 0.02, <IcMethod.DIRECTIONAL_PEARSON: 'directional_pearson'>: 0.02}
- `judgment_min_samples` = 200
- `max_dd_max` = 0.2
- `sharpe_min` = 1.0
- `window_min_samples` = 10

## B1 parity 契约

- I12b 用同一 harness + 同一固定种子对账：判决 / judgment / failed_checks / normalized_ic_mean 逐字段相等。
- I2 落地前，`to_dict` 不含 lineage / context / review_state；落地后 omit-None 保持本基线形状不变。

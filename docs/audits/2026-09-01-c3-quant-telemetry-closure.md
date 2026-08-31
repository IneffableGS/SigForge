# C3 — Quant Telemetry & Prediction Trust Closure

* 日期：2026-09-01
* HEAD：`01f23cc`（C3.3–C3.6）＋ `e1051e7`（C3.1/C3.2）
* 性质：只读观测层；未改 EvaluationLedger 语义 / Frozen Zone / baseline；未启用 live trading。

## 1. Metric Contract（全部来自真实数据源，None-safe）

| 指标 | 来源 |
| --- | --- |
| `sigforge_{paper_alpha,live_alpha,alpha_validation}_count` | EvaluationLedger by_kind |
| `sigforge_alpha_validation_{ic,ir,decay_days}_latest` | 最新 alpha_validation payload（ic/ic_mean、ic_ir、decay/decay_halflife_days） |
| `sigforge_execution_gap_{count,mean_bps,p95_bps}` | 复用 `build_execution_gap_report` |
| `sigforge_human_override_count` / `sigforge_alpha_learning_trigger_count` | ledger governance kinds |
| 既有 8 个 truth/safety/pending/heartbeat gauge | 不变 |

## 2. 可回答的问题（真实链路）

- 预测有效性 / IC / IR / decay：`alpha_validation` 最新投影（shadow E2E 锁定真实 evidence 来源）。
- factor 健康：`FactorPanelStore` 只读（list_timestamps / has_panel），接入 `factor_panel_health`。
- execution/fill quality：execution_gap 报告复用（TCA/gap 同一实现）。
- approval 异常：pending 计数（既有）+ governance ledger 计数（human_override / learning_trigger）。
- shadow runtime 链：`authority→resolver→gate→evaluation→evidence→telemetry` 由
  `tests/test_alpha_shadow_e2e.py` 锁定（真实 registry + 真实 validation evidence；gate 拒绝 unhealthy）。

## 3. 实现

- `src/sigforge/observability/ledger_metrics.py`（只读投影，fail-safe）
- `src/sigforge/api/metrics.py`（`_attach_ledger_metrics` 扩展）
- `tests/test_ledger_metrics.py` / `test_metrics_endpoint.py` / `test_alpha_shadow_e2e.py`

## 4. 验证

- 定向：C3.1–C3.6 测试全绿（27+ passed）
- governance 66；architecture_boundary `new_violations=[]`；config_invariant / frozen_zone_integrity PASS
- 全量 CI-equivalent regression：4,955 passed / 1 failed（仅 `test_wave2a` pre-existing data drift 857>850）

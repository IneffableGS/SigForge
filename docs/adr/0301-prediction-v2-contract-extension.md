# ADR-0301: Prediction v2 强类型字段扩展合同脊柱

- Status: Accepted
- Date: 2026-07-29
- Phase: 3 (Adaptive Alpha Engine)

> **Status Note (2026-09-01):** C5 已将
> `contracts/adapters/forecast_to_prediction.py` 迁移至
> `sigforge.application.adapters.forecast_to_prediction`；本 ADR 决策语义不变。

## Context

AAE Phase 需要 PredictionOutput v2，新增 `expected_drawdown` 与 `regime_probability`。
`contracts/prediction.py::Prediction` 已有 `probability/confidence/expected_return/extensions`，
且 `contracts/adapters/forecast_to_prediction.py` 已把 volatility/quantiles/term_structure 写入 extensions。
可选方案：A 走 extensions 灰度；B 直接加强类型可选字段；C 建独立 PredictionRisk 附属对象。

## Decision

采用 B：在 `contracts/prediction.py::Prediction` 直接新增两个可选强类型字段
（`expected_drawdown: float | None = None`、`regime_probability: dict[str,float] = {}`，默认值保证向后兼容）。
此为合同脊柱变更（受 ADR-0202 约束），故以本 ADR 记录。

## Consequences

- 正面：字段强类型、可校验、下游可直接读取，不靠 extensions 约定
- 负面：3A 即触碰 contracts/；需向后兼容测试保证旧序列化不破

## Alternatives Rejected

- A（extensions 灰度）：零合同改动但字段弱约束，长期靠约定易漂移
- C（独立 PredictionRisk）：多一层合同与查询，3A 过度设计

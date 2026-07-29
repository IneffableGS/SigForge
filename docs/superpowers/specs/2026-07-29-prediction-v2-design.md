# Prediction Output v2 — Design Spec

> **文档类型**：Design Spec（brainstorming 产物，待评审，非实现）
> **日期**：2026-07-29
> **阶段**：AAE Phase 3A（排序第一模块）
> **依据 ADR**：ADR-0301（合同脊柱变更）、ADR-0302（regime 收敛前置）
> **约束**：全部改动非冻结区；新增均为可选字段/新函数；flag 门控；可撤销。

## 0. 摘要

Prediction v2 让"是否交易"从二值方向升级为**期望值过滤**（R/R 比）。
核心：为 `Prediction` 合同补 `expected_drawdown` + `regime_probability` 两个强类型字段，
在 `to_prediction()` 适配器内派生，并给 `AlphaGate` 增一道 flag 门控的 R/R 判据。

## 1. 合同字段（contracts/prediction.py，ADR-0301）

新增两个可选强类型字段（默认值向后兼容）：
- `expected_drawdown: float | None = None` —— 正数幅度，下行风险；方向由 `direction` 承载
- `regime_probability: dict[str, float] = {}` —— 3A 填 one-hot；3C regime 收敛后填真分布

## 2. 派生逻辑（contracts/adapters/forecast_to_prediction.py）

适配器签名扩展：`to_prediction(forecast, *, regime: str | None = None)`。

### 2.1 expected_drawdown（正数幅度）
- LONG：`abs(p10 - p50) / p50`
- SHORT：`abs(p90 - p50) / p50`
- NEUTRAL，或缺 p10/p50/p90 → `None`，extensions 记 `drawdown_unavailable`

Forecast.quantiles 实际键为 **p10/p50/p90**（engine.py:204 聚合），无 p05/p95。

### 2.2 regime_probability（3A one-hot，不违反 ADR-0302）
- regime 有值 → `{regime: 1.0}`
- regime is None → `{"unknown": 1.0}`，extensions 记 `degrade_reason`
- 3A 不做真概率化；等 3C regime 三处收敛 + HMM 后填真分布。

### 2.3 降级留痕
沿用适配器现有 `degrade_reason` 模式，区分"真值"与"没算出来"，保证 IC 验证不被静默兜底污染。

## 3. R/R Gate（layer7_evolution/alpha/gate.py）

### 3.1 配置（core/config/settings.py::AlphaSettings）
- `rr_gate_enabled: bool = False`（默认 OFF，零行为变更上线）
- `min_rr_ratio: float = 1.5`（crypto 成本敏感，可配置）

### 3.2 判据（与现有 min_edge_bps AND 并存）
`AlphaGate.allow()` 增可选 R/R 判据，仅当 `rr_gate_enabled` 为真时生效：
- `abs(expected_return) / expected_drawdown < min_rr_ratio` → 拒绝
- **不替换** min_edge_bps；两者同时通过才放行。

### 3.3 边界
- `expected_drawdown is None`（没算出来）→ 跳过 R/R 判据不拦截，留痕 `rr_skipped_no_drawdown`
- `expected_drawdown == 0`（无下行，极罕见）→ 视为 R/R 无穷大放行，留痕 `rr_infinite`
- 不猜测、不误杀（与 §2.3 降级一致）。

## 4. 调用点（application/trade_service.py）
现有唯一消费点（trade_service.py:54）调用 `to_prediction()` 时传入当前 regime（从 snapshot 取）。
Prediction 消费面极窄，下游冲击小。

## 5. 测试（四类，聚焦契约与降级，不端到端）
1. 派生正确性：Forecast(p10/p50/p90) → expected_drawdown 数值 + regime_probability one-hot 断言
2. 降级留痕：regime=None / 缺 p10 → 退化值 + extensions 标记断言
3. 向后兼容：旧 Prediction JSON（无新字段）反序列化不报错；默认值正确
4. R/R Gate：flag OFF 行为等同现状（回归保护）；flag ON 低 R/R 被拒 + None/0 边界

## 6. 文件级改动清单（全部非冻结区）
| 文件 | 改动 |
|---|---|
| contracts/prediction.py | +2 可选强类型字段（ADR-0301） |
| contracts/adapters/forecast_to_prediction.py | 派生 2 字段 + regime 参数 |
| layer7_evolution/alpha/gate.py | R/R 判据 |
| core/config/settings.py | rr_gate_enabled + min_rr_ratio |
| application/trade_service.py | 调用点传 regime |
| tests/ | 四类测试 |

## 7. 风险清单
| 风险 | 等级 | 缓解 |
|---|---|---|
| 新字段影响下游 | 低 | 可选默认值 + 向后兼容测试；消费面仅 trade_service |
| p10 口径低估厚尾回撤 | 中 | 分位数比正态更贴厚尾；3C 可迭代口径 |
| R/R Gate 误杀有效信号 | 中 | flag 默认 OFF + shadow 验证 + None 不拦截 |
| regime one-hot 被误当真概率 | 低 | extensions 留痕；ADR-0302 明确 3A 非真概率 |
| 触碰冻结区 | 零 | 全部 L2/L4/L7 内，不涉 L5 |

## 8. 转交
本 spec 评审通过后 invoke writing-plans 生成 3A 实现计划。不含生产代码。

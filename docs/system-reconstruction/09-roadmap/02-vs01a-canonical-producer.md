# VS-01A Implementation Record — Canonical StrategyDecision Producer

> Status: VS-01A = PASS（focused 范围）. No commit, no push.

## Owner / Semantic Basis

| Area | Canonical owner | Approved basis |
|---|---|---|
| Confidence | StrategyDecision（Decision Plane） | HG-D-1 Q1=B；bounded [0,1]；Q2=F1 禁 fallback |
| Expected Economics | Research | STOP-7（Historical Research Statistics）；HG-C1-1（carrier Research-owned，17.0bps CONSERVATIVE_MODEL） |
| Formula scale（22 / 50） | 复用已批准 bars，仅作测量尺度 | PRODUCTION_MIN_EDGE_BPS=22.0；certification n>=50；未重定义任何 criterion |
| Binding | 复用 CanonicalEconomicBinding | 未新建 identity namespace |

## What changed

| Area | Change | Canonical owner |
|---|---|---|
| Confidence | NEW `application/canonical_confidence.py`（`vs01-confidence-v1`，0.5+0.5*(ci_low/22)*min(n,50)/50，clamp [0.05,0.95]，缺失即 raise） | StrategyDecision |
| Expected Economics | NEW `application/canonical_expected_economics.py`（`vs01-expected-economics-v1`，AlphaEvidence 直通 5 字段 + gross-cost-net 一致性检查，cost source_class=CONSERVATIVE_MODEL） | Research |
| StrategyDecision | `production_strategy_decision.py` +103/-14：NEW `produce_canonical_strategy_decision_from_evidence`（唯一 Research-input 入口）；校验全部移至 persist 之前，write 为最后一个 mutating 步骤 | StrategyDecision |
| Persistence | 未收紧 `StrategyDecisionStore.write`（offline foundation HOLD 路径依赖现状；canonical 不变量由 producer 强制） | - |
| Tests | NEW `tests/test_vs01_canonical_producer.py`（T1-T8，19 tests） | - |

## Formula 诚实声明

`vs01-confidence-v1` 的映射形状（0.5 基准、0.05/0.95 截断）是工程 v1 选择，
calibration 明确推迟；可溯源（`confidence_provenance` 记录版本/公式/输入），
待 VS-01B 人审时批准或替换。质量门仍在 Certification/Authority，不在本函数内。

## Tests

- Focused（NEW）：19 passed。
- Regression：`test_production_strategy_decision` + `test_certification_binding_entry` + `test_c06_*` + `test_core_convergence_foundation` = 57 passed；`test_certification_decision` + `test_c07_gate` = 31 passed；VS-01+producer 复测 31 passed。
- Full pytest：NOT RUN。`tests/governance` 全量与两个大回归套件超出单命令执行窗口（后台会话不可轮询），未取结果，不声称通过。

## Boundary verification

- Frozen Zone：ZERO-DIFF（`git status` 在 frozen paths 下无输出）。
- C06/C07/C08/D7/Certification/REAL_TRADING_ELIGIBLE：unchanged（仅消费其 validator，未改语义）。
- Legacy：untouched（`intent_adapter` fallback 原样保留）。
- 身份：无新 namespace。

## Remaining blocker（VS-01B）

canonical StrategyDecision 可生产、可持久、可过 C06 校验；但 D7
ProductionExecutionAuthorization 尚未为其签发，TradeIntent 仍不可产出。
下一阻塞点：`produce_production_execution_authorization` 对新 decision 的端到端联调。

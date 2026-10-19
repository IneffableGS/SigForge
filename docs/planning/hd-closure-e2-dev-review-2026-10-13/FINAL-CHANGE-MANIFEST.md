# Final Change Manifest — 2026-10-13

## 修改(授权范围内)

| 文件 | 变更 |
|---|---|
| `layer5_execution/exchange/base.py` | +`fetch_total_balance_usdt` 协议(E2,Frozen Zone 授权) |
| `layer5_execution/exchange/binance.py` | +total 实现(同一 ccxt 调用) |
| `layer5_execution/exchange/fake.py` | +`_total_balance`/`fetch_total_balance_usdt` |
| `strategy_decision_coordinator.py` | `build_risk_context_from_account` → total-equity 语义(available 独立;UNKNOWN/非正 fail-closed);docstring 更新 |
| `tests/test_hd07_regime_integration.py`、`tests/test_real_context_integration.py` | total/available 分离调用更新 |
| `docs/planning/final-governance-reconciliation-2026-10-12/CURRENT-DEV-SPRINT-MAPPING.md` | "DEV-1" 截断修正 → "DEV-18" |
| `tests/test_hd07_regime_integration.py`(M06 轮) | equity→total 调用更新 |

## 新增

`tests/test_coordinator_idempotency.py`;本目录 8 文档。

## 保护核验

Frozen Zone:仅 E2 授权的 3 个 exchange 文件(用户明确授权的最小实现);manifest 未动;HEAD/分支未变;39 tracked(含授权变更);既有 WIP 全保留;无 stage/commit/push;无外部副作用。

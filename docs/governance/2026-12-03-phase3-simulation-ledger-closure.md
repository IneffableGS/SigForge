# Phase 3 单合约模拟账本关闭记录

> **状态：**CLOSED — PASS WITH KNOWN LIMITATIONS
> **日期：**2026-12-03
> **批准：**所有者于 2026-12-03 经 `DG-4` 批准补齐正式关闭记录并入台账（`CHG-2026-12-003`）。
> **实现提交：**`bf2d1f99`（`feat(research): add the phase 2 clock to authoring and a paper simulation ledger`, 2026-12-01）
> **分支：**`integrated`

本记录补齐对已提交且验证通过的 Phase 3 单合约模拟账本（`simulation_ledger`）的正式治理关闭归档。它不修改既有实现代码，不接入实盘交易器或生产 OMS，不产生 Qualification、Certification 或任何下单授权。

## 1. 判定

Phase 3（单合约研究模拟账本投影）按 **CLOSED — PASS WITH KNOWN LIMITATIONS** 关闭。

实现合同已在代码与测试中完整兑现：仅读取具有 `research_clock = "phase2_single_contract"` 的 Phase 2 研究运行产物（`result.json` + `trades.jsonl`），按文件锁定与 SHA-256 身份绑定逐笔复制已发布现金流与已平仓净盈亏生成 `simulation_ledger.json`，不重定价、不修改原研究结果、不自动重跑。

## 2. 实现范围与调用链

对应提交 `bf2d1f99` 修改的 7 个文件：

- `src/sigforge/layer7_evolution/research/simulation_ledger.py`（323 行）：核心投影器（`project_simulation_ledger` / 文件排他锁 `_exclusive` / SHA-256 一致性校验与四舍五入误差校验 `_within_rounding`）。
- `src/sigforge/application/research_authoring.py`：暴露只读模拟账本读取入口，无 `research_clock` 或非 Phase 2 运行不投影。
- `src/sigforge/api/bridge_research_authoring.py`：为 `/api/research/strategy-specs/{id}/simulation-ledger`（只读）等既有研究作者接口提供账本读取字段。
- `scripts/research/research_run.py`：研究运行完成后对 `phase2_single_contract` 运行触发一次账本投影。
- `docs/architecture/naming-conventions.md`：命名规范登记。
- `tests/test_simulation_ledger.py`（297 行）与 `tests/test_research_clock_api.py`（298 行）。

## 3. 验证结果（FACT）

- `pytest -p no:cacheprovider -q tests/test_simulation_ledger.py tests/test_research_clock_api.py`：**19 passed, 0 failed**（2026-12-03 实测确认）。
- Frozen Zone：零 diff（`simulation_ledger.py` 不导入也不修改 `layer5_execution`、`core/secrets`、`core/config/binance_env.py` 或 `live_preflight.py`）。

## 4. 已知限制与边界

1. **适用范围限定：**仅服务于 `phase2_single_contract` 单合约探索运行，未接入 Phase 4（固定 `index20`）或 Phase 5（逐月 PIT `index20`）周度组合研究。
2. **真相隔离：**`simulation_ledger.json` 属于研究探索派生账本（`stat_kind=EXPLORATORY`、`authorizes_orders=false`），不是生产 OMS 账本对账，也不构成交易所成交事实或策略资格/认证依据。

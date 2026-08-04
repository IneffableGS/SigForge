# EP1 Phase 10 P0 基线与现状 Readiness（2026-08-04）

> **Status:** P0 基线完成；**数据源探测失败 → 数据补足前置 BLOCK**（HR-7 / D9）
> **Basis:** `docs/adr/0513-real-factor-panel-measurement-acceptance.md` v0.2 · `docs/implementation/EP1_Phase10_Implementation_Plan.md` v0.1（M1/M2/M3 已并入）

## 1. 现状记录（真实数据）
- `data/factor_panel.db`：`factor_values` 1 ts（2026-07-12T15:00）、1 symbol（SOL/USDT:USDT）、9 factor_id、9 行；`forward_returns` 2 行（4h/1d）；`factor_ic` 0 行。
- **结论**：真实 panel 无法产出任何 IC point（`pearson n>=3` + `len(forward)>=3` 均不满足）——与 ADR-0513 §2.9 一致。

## 2. 既有基线（PARITY-1）
- 定向测试：**159 passed**（validation_runner / round_validation_hook / validate_parity / cycle2_provenance / cycle_correlation / draft_pipeline / experimenter_round / replay / research_agent / pit_regime_label_pipeline / regime_sliced_validation）。
- 既有门：**B1 / B3 / B4 / EP1 生产接线门 全 PASS**。
- **PARITY-1 基线稳定**：既有 injected/synthetic 路径零行为变化。

## 3. 数据源能力探测（只读，P0 第 3 步）
- 方法：`create_binance_exchange(testnet=False, market_type=spot/future)` + `load_markets()`（显式 market_type，M2；B-2 约束）。
- 结果（`docs/audit/phase10_p0_datasource_probe.json`）：
  - `spot`：**RequestTimeout**（binance GET /api/v3/exchangeInfo，15s 超时）
  - `future`：**RequestTimeout**
- **结论：当前环境无法访问 binance API（网络受限）**。

## 4. Readiness 判定
- **数据补足前置 = BLOCK**（ADR-0513 HR-7 / D9）：
  - Real-Market Measurement Acceptance = **NOT READY**（真实数据不可得，不伪造、不部分验收、不降门槛）。
  - 数据补足前置 = **BLOCKED（外部依赖）**：需要网络可达 binance API 的环境，或经 ADR FOLLOW-UP 评估替代真实数据源。
- **不执行**：I1 whitelist 定稿（需数据源可获取性预检，R0-5 无法完成）、I2 backfill、I3 panel、R0/R1/R2。

## 5. P0 baseline artifacts
1. 现状记录（本文件 §1）。
2. 门/测试基线（本文件 §2）。
3. 数据源探测报告（`phase10_p0_datasource_probe.json`）——失败，BLOCK 条件。

## 6. 进入 P1 条件（当前未满足）
- 数据源可达（binance API 或经 ADR FOLLOW-UP 的替代数据源）；
- 可获取 symbol ≥10（R0-5 预检通过）；
- 其余基线已满足（PARITY-1 稳定、全门 PASS）。
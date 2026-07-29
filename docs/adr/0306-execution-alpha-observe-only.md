# ADR-0306: Execution Alpha 仅限只读观测，禁止改下单逻辑

- Status: Accepted
- Date: 2026-07-29
- Phase: 3 (Adaptive Alpha Engine)

## Context

执行优化零实现。slippage 目前仅为回测成本参数（`pnl_backtest.py` 默认 2bps）与
fill 记录字段（`bridge/store.py` 记录实际 slippage_bps）。
TWAP/VWAP/拆单必然改写 `order_command_factory.py` + `oms.py` + `pipeline.py`——全在冻结区。

## Decision

1. AAE Phase 禁止任何改写 OMS 订单生成语义的执行优化。
2. 唯一允许：对 `bridge/store.py` 已记录的真实 slippage_bps 做**只读执行质量观测**，
   进 AlphaScorecard 的 execution_quality 维度，量化 paper-live gap。
3. 真正的 TWAP/VWAP 拆单放 Phase 4+，且须独立 Parity 论证。

## Consequences

- 正面：Execution Truth / OMS Contract 零改动；仍能量化执行质量
- 负面：暂不主动优化执行成本

## Alternatives Rejected

- 3C 做拆单优化：改冻结区，违反核心约束
- 连 slippage 观测也不做：浪费已有 fill 记录数据

# EP1 Phase 2 Implementation Log — signal IC 序列化 + window_returns 语义

> **Status:** Implemented (定向验证通过，待合入评审)
> **Date:** 2026-08-04
> **Basis:** `docs/adr/0506-ep1-phase2-signal-ic-window-returns.md` v0.2（四项决议已确认）
> **Related:** `docs/audit/EP1_Phase1_review.md`（S1/S2/S3）、`docs/audit/migration-impact-ep1-production-wiring.md`

## 范围

Phase 2 处理 G1 剩余差距 + 评审项：

1. **signal 路径 per-bucket IC 序列化（AD-1）**：`sample_n` = 桶数（IC 序列长度），与 factor 路径同构。
2. **window_returns 派生语义（AD-2）**：factor 路径等权跨 symbol 均值（与 IC ts 对齐）；signal 路径桶收益均值（与桶 IC 对齐）；显式传入覆盖派生（`explicit`）。
3. **trace_id 唯一化（AD-4 / 评审 S1）**：默认 `val-<hypothesis_id>-<UTC 微秒>`，轮次可区分。
4. **Gate 零改动（AD-3）**：不豁免 missing 检查；派生无数据 → 显式 `no_window_returns` skip。

## 实现项

- **`alpha/measure.py`**（新增，不改 legacy 桥）：
  - `signal_ic_series_with_returns(signals, bucket_width="1d") -> (list[IcPoint], list[float])`：per-bucket directional IC + 对齐桶收益均值；桶内 IC 不可算（<2 有效信号）跳过，与 factor 路径 `len(forward)<3` 跳过同构。
  - `signal_ic_series` / `signal_bucket_returns` 便捷封装。
  - `measure_ic_series` signal 分支**保持 batch 单点 legacy 语义**（`test_generic_ic_measurement.py` parity 零改动，双路径延续 ADR-0401 Alt-5）。
- **`alpha/memory.py`**（最小侵入，向后兼容）：`ValidationEvidence` 新增可选字段 `window_returns_source: str = ""` + `to_dict` 输出 + `from_validation` 参数。既有测试全部用关键字构造，零破坏（113 项回归全绿）。
- **`alpha/validation_runner.py`**（Phase 2 扩展）：
  - `factor_window_returns(factor_store, exchange, horizon, ics_ts)`：每 ts 等权 forward-return 均值，与 IC ts 对齐（IC ts 必有 forward≥3，均值恒非空）。
  - `_measure(...)`：factor / signal 双分支测量 + 派生 window_returns。
  - `run_validation`：支持 `signals` / `signal_store+symbol` 注入（signal 路径）；`no_window_returns` skip；默认 trace_id 唯一化；evidence 携带 `window_returns_source`。
  - `provider_for` 保持 factor-only 纯测量（signal ics_provider 挂载留 Phase 3 CLI）。

## 测试（`tests/test_validation_runner.py`，21 passed）

Phase 2 新增 11 用例：桶序列化 / 稀疏桶跳过 / 桶收益对齐 / signal passed（显式 gate 友好 window_returns）/ signal killed（噪声 IC 落带）/ 派生 factor window_returns 契约（不 skip + source 标注 + 迁移发生）/ 派生 signal window_returns 契约 / 显式覆盖 source / `no_window_returns` skip / trace_id 轮次唯一 / signal 缺数据源报错。

## 验证

- `tests/test_validation_runner.py`：**21 passed**（含 Phase 1 的 10）。
- 定向回归（memory/cycle/loop/ledger/ic/policy 等 10 文件）：**113 passed**——`ValidationEvidence` 加字段向后兼容，零改动边界保持。
- 双路径确认：`measure_ic_series` signal batch 单点语义与 `test_generic_ic_measurement.py` 原断言一致（未改测试）。

## 已知语义（记录）

- **派生 window_returns 的 gate 形态由数据决定**：合成面板 forward 全正 → 派生 wr 单调 → `max_dd=0` → `calmar=None` → backlog（gate 零改动，行为正确）；真实面板 forward 有正有负，形态由市场数据决定。测试对派生契约断言（不 skip + source + 迁移），不断言 gate 状态。
- signal 桶收益的 sharpe/calmar 形态依赖信号质量（v0.1 记录，不影响 AD-2 派生语义）。
- S3（测量性能债：`build_factor_report` 连带 quintile/decay）仍未优化，Phase 3 或独立工作项。

## 遗留（Phase 3 / 后续）

- CLI 挂载（`sf alpha validate` / `experiment run --production`）与 signal ics_provider 接线。
- signal outcome 结算 bar 对齐（D3 决策 B，独立工作项）。
- `measure_ic_series` 性能优化（仅 IC 测量路径）。
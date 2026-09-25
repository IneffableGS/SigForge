# CHG DRAFT - Futures Measurement Phase 2 (Post-Gate-1 Engineering Integration)

- 日期：2026-09-23
- 状态：`DRAFT`（写入 `CHANGE-LEDGER.md` 需 Human Gate / 提交授权）
- 基线：`HEAD=e458222b53bb6f26913bd720153457ba437afb7e`；Gate 1 已 materialize

## 1. 本变更做了什么（全部 Frozen Zone 外、只读）

| 能力 | 模块 | 语义 |
| --- | --- | --- |
| 只读账户 evidence 客户端 | `application/futures_preflight.py` | 复用 HG12-A signed GET 传输（`_read_only_endpoints` 可被子类扩展），新增只读 `/fapi/v2/account`、`/fapi/v1/positionSide/dual`、`/fapi/v2/positionRisk`；order/position-changing endpoint 仍不可达 |
| account facts 采集 | `futures_preflight.collect_account_facts()` | 8 项 requirement（environment/permission/fingerprint/wallet/position/margin/leverage/binding）每项 OBSERVED+source 或 UNKNOWN+reason；canonical binding 恒 UNKNOWN（Human Gate artifact） |
| account-scope evidence 展示 | `futures_preflight.account_scope_items()` | approved rule 的逐项 OBSERVED/UNKNOWN 视图；resolver 的 PROVEN 判定逻辑未改 |
| readiness preflight | `futures_preflight.run_preflight()` | identity/authorization（重算 artifact 指纹）、account scope、protocol metadata（declared/observed，MISMATCH fail-closed）、fee/funding/flat provenance、BBO（gate/coverage/policy）、lifecycle/EconomicSample/CanonicalSequence readiness、safety 全部带 provenance 输出 |
| CLI | `cli/futures_measurement.py` `preflight` | `--facts-file`（离线）/ `--live`（只读 signed 查询；无凭据 fail-closed）；无写入、无下单、不启动 capture |
| governance | `governance/checks/futures_measurement.py` | `futures_preflight.py` 纳入边界扫描（禁 layer5/strategy 导入、禁无限循环、禁 Spot 引用） |

## 2. 实测只读 preflight（--live，真实 Mainnet GET）

```text
identity            = OBSERVED (BM-EDGE-FUTURES-ROUNDTRIP-1, 指纹重算一致)
authorization       = OBSERVED (BM-AUTH-2, fingerprint match)
account_scope items = 7/8 OBSERVED (env, permission, fingerprint=feb7613d,
                      wallet=120.04482161, HEDGE, CROSS, 20x)
canonical_binding   = UNKNOWN -> account_scope = UNPROVEN (gate 仍关闭)
protocol metadata   = OBSERVED (20x/CROSS/HEDGE 与 declared 一致)
fee/funding/flat    = UNKNOWN (无真实 lifecycle fill/window/reader)
BBO                 = capture BLOCKED (gate 关闭), coverage 0 (INSUFFICIENT)
lifecycle           = READY (identity+authorization+protocol)
EconomicSample      = BLOCKED (scope UNPROVEN + 无真实 provenance)
CanonicalSequence   = BLOCKED
REAL_MEASUREMENT    = FALSE / REAL_TRADING = FALSE
```

## 3. 安全状态

```text
Frozen Zone diff = 0；layer5 未触碰
Spot BM-EDGE-ROUNDTRIP-1 = 逐字节未变（测试验证）
CANONICAL_ACCOUNT_SCOPE_APPROVED / BBO_CAPTURE_AUTHORIZED /
REAL_MEASUREMENT_AUTHORIZED / REAL_TRADING_ELIGIBLE = 全部 FALSE
MAINNET ORDERS / FUNDS MOVEMENT = NONE（仅 GET 查询）
Synthetic Production Sample = NONE
```

## 4. 验证

```text
Futures suite + funding income + governance = 277 passed
compileall = PASS；git diff --check = PASS
```

## 5. 剩余 Human Gates（Gate 2 之前）

1. canonical account binding artifact + `CANONICAL_ACCOUNT_SCOPE_APPROVED`
2. measurement window 固定（现为 `PENDING_GATE_2`）+ T4 最终 dataset declaration
3. BBO continuous capture 授权（`BBO_CAPTURE_AUTHORIZED`）
4. 全部 preflight = OBSERVED 后单独一票 `REAL_MEASUREMENT_AUTHORIZED`

## 6. Phase 3 增量（同 draft，2026-09-23）

| 能力 | 模块 | 语义 |
| --- | --- | --- |
| HEDGE position 只读 reader | `futures_preflight.PositionRiskReader` | positionRisk 行按 symbol+positionSide 映射（ONE_WAY 回退 BOTH）；缺行 = 空 mapping = UNKNOWN，绝不假设 flat |
| Flat provenance 接线 | `run_preflight(position_reader=..., observed_at_utc=...)` | 只读 position evidence → 四腿（BTC/ETH × LONG/SHORT）逐行 FLAT/NOT_FLAT/UNKNOWN；任一非 FLAT → flat=UNKNOWN |
| CLI `preflight --live` | `cli/futures_measurement.py` | live 模式自动携带 position reader + 真实 observed 时间戳 |

实测（--live，只读 GET）：`flat = OBSERVED`（BTC/ETH × LONG/SHORT 全 FLAT）；
其余状态不变（account_scope UNPROVEN、fee/funding UNKNOWN、BBO BLOCKED、sample BLOCKED）。
验证：futures suite + funding income + governance = 280 passed；compileall / git diff --check / Frozen Zone diff = PASS / 0。

Phase 3 未解决、必须 Human Gate：

1. canonical account binding artifact（唯一缺的 account-scope evidence；仓库无批准依据，未创建）
2. measurement window（`PENDING_GATE_2`；无批准值）
3. `BBO_CAPTURE_AUTHORIZED`（continuous capture 仍未启动）

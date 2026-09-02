# Wave B — T1 Position/Balance/PnL Truth Contract（Completion Evidence）

> Date: 2026-09-02 · HEAD: `15ef6cc` → Wave B commit（本文件随 Wave B commit）
> Baseline: ADR-0515（APPROVED）· 只实施非 Frozen 部分；Frozen write-path 未触碰

## 1. Canonical Truth Decisions（落实为可测试 contract）

| Truth | Canonical | 证据 |
| --- | --- | --- |
| Position | **fill history projection**；`repository.recompute_position` = canonical builder | 测试：multi-fill 加权均价、restart 确定性、duplicate fill_id 幂等 |
| Balance | **exchange venue** 唯一权威；本地仅 `local_projection`（非权威） | `BalanceObservation.is_authoritative` 语义测试 |
| PnL | **单一派生** `derive_position_pnl`（fills+fees+funding） | 13 个矩阵测试；`algorithm_version="pnl-v1"` |
| EvaluationLedger | 观察/引用者，非 Position/PnL/Balance authority | 语义未改（仅新增 PnLRecord 作为派生 Truth） |

## 2. 新增/修改（非 Frozen）

- `contracts/position.py`：+4 additive 字段（fees_usdt/funding_usdt/realized_pnl_usdt/unrealized_pnl_usdt，默认 None）
- `contracts/pnl_record.py`（新）：position_id/symbol/status(complete|partial|unknown)/algorithm_version/realized/unrealized/fees/funding/source_fill_ids/missing/computed_at
- `contracts/balance.py`（新）：BalanceObservation（source exchange|local_projection + is_authoritative）
- `application/pnl_truth.py`（新）：单一 PnL 派生（开仓 fee 计入 unrealized、平仓 fee 计入 realized、平仓时全量 realized；fail-closed）
- `tests/test_t1_truth_contract.py`（新）：13 测试

## 3. Fail-closed 纪律（测试锁定）

- incomplete fee → PARTIAL + `missing=["fee:<fill_id>"]`，realized=None（不假设 0）
- incomplete funding → PARTIAL + `missing=["funding_usdt"]`（显式 0 才 complete）
- open position 无 mark_price → PARTIAL + `missing=["mark_price"]`
- 无 fills → UNKNOWN
- duplicate callback → `record_fill(immutable=True)` 幂等（recompute 不变）

## 4. PnL 语义（单一实现）

`realized = Σ(close lots at price−avg) − closing_fees − funding`（平仓时 open fees 全量 realized）
`unrealized = (mark − avg) × qty − open_fees`（short 反向）
复用现有 fill 证据（execution_fills：fill_id PK / fee_usdt / realized_pnl 列）与 TCA funding 概念；**未建立第二套 TCA/execution-gap 计算**。

## 5. 测试结果

- 新：`tests/test_t1_truth_contract.py` **13 passed**（RED→GREEN）
- 受影响既有：contracts_position/repository/execution_ledger_visibility/g6_cleanup/tca_record/protector×3/risk_state_service **54 passed**；test_oms **11 passed**
- governance：8 check 全 PASS（`new_violations=[]`、baseline `edges=[]`、frozen violations=0）

## 6. Frozen Boundary Findings（→ Wave C Required）

**预览 vs canonical 语义冲突已文档化（未改 Frozen 文件）**：

- `layer5_execution/position_service.build_position_from_execution`（Frozen）从**单次 OrderResult** 构建并 `save_position`
- `persistence/repository.recompute_position`（非 Frozen）从 **fill 历史聚合投影**
- 多 fill 场景：preview size=0.1（单 fill）≠ canonical size=0.2（聚合）——测试 `test_preview_single_fill_differs_from_canonical_multi_fill` 锁定该边界
- 完整 canonical convergence（仅投影写 position）必须修改 Frozen `position_service` 写路径 → **Wave C 必需**
- Balance：未发现本地 projection 被当作 canonical producer 的 production 路径（无本地 balance 写）→ Balance 不触发 Wave C
- PnL：`pnl_pct` producer 直写存在于 EvaluationLedger payload（已知，N3/T1）——Wave B 未越权修生产 write-path；以 PnLRecord 建立权威派生，评估引用收敛属后续非 Frozen 工作/或需评估域调整（标记，不越权）

## 7. Wave C Change Set Proposal（NOT AUTHORIZED — 等待 Human Gate）

| 项 | 内容 |
| --- | --- |
| file | `src/sigforge/layer5_execution/position_service.py`（Frozen） |
| symbol | `build_position_from_execution`（intent-preview 角色） |
| current behavior | 从单次 OrderResult 构建 Position 并 `repository.save_position`（可覆盖 canonical） |
| canonical target | preview 不写 repository；position 写入仅经 `repository.recompute_position`（fill 投影）或显式 reconciliation 修正；preview 仅返回预览对象 |
| why Frozen change necessary | 消除双写/覆盖：多 fill 下 preview 写会把 canonical 聚合覆盖为单 fill 值 |
| tests required | preview 不写库测试；multi-fill 后 canonical 保持聚合；重复执行 preview 不改变 position；现有 OMS/protector 回归 |
| rollback risk | 低（行为收敛：position 写路径唯一化；preview 调用方返回值不变） |
| semantic impact | position 持久化仅由 fill 投影驱动；`signal_id`/`opened_at` 等派生字段由投影提供 |
| P5 impact | 0（不触 P5 runner/state） |
| safety impact | 降低 position drift 风险；不改变 fail-closed 语义 |

## 8. Known Limitations

- PnL 派生未接入生产写入（仅 contract + 测试；评估引用收敛未实施——需评估域变更，非 Frozen 但未授权）
- mark_price 来源 NOT VERIFIED（调用方显式提供；无实时 mark 数据源接入证据）
- funding 数据源：目前仅显式入参（TCA funding 为 bps 概念，未统一为 USDT 流）
- installed/transitive dependency 仍 PARTIAL（Wave A 保持声明级 fingerprint）

## 9. Verification

`git diff --check` pass；Frozen Zone / P5 / governance.yaml / small_live / soak_demo **0 diff**；USER WIP 未动；Wave B 独立 commit，未 push。

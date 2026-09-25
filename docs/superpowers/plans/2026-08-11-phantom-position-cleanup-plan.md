# PHANTOM POSITION CLEANUP PLAN — `pos-btc_usdt`（demo/soak force-open 残留）

> **Status:** DRAFT — 只读设计，等待用户明确批准后才执行
> **Date:** 2026-08-11
> **Scope:** 仅对齐 `data/small_live/sigforge.db` 本地仓位与 MAINNET truth（BTC/USDT flat）；不触碰 Frozen Zone / 凭据 / 其它数据；不执行任何 venue 写操作

---

## 1. 结论（先给答案）

- **推荐本地状态**：对 phantom 的入口 fill 执行 **VOID correction**，并由系统投影把 `pos-btc_usdt` 置为 **`closed`**。
- **语义**：这是系统标准的 “G6：fill 已记录但非真实 venue 成交” 修正机制（`FillCorrectionService.void_fill`）。它**不删除/不修改**任何历史行；不创建假平仓 fill；仓位 `closed` 由 `recompute_position` 投影得到（入口 fill 被 VOID 后有效 fill 为空 → qty=0 → `close_position`），并带 audit 记录说明“phantom，非真实成交”。因此 **不是伪装成真实成交**。
- **不使用** `reconciled`（那是过程结果，落在 truth snapshot，不是仓位状态）、`archived`（系统无此仓位状态）、直接删除（禁止）。

---

## 2. 关联关系与完整本地生命周期（evidence-first）

```text
analyze trace 9cd1678d…（08-10T15:07Z，event_risk，council）
  → force-open 覆盖：intent soak-force-92c04ae8af55（thesis="wp08f-f5-force-open"，open_long，2%）
  → approval appr-abb6eae6f8（confirmed，approval_events.appr-abb6eae6f8:confirm）
  → submission_ledger.intent_submissions[soak-force-92c04ae8af55] = submitted
      exchange_order_id=28536492026
  → oms_orders.oms-soak-force-…-entry = filled（exchange_order_id=28536492026）
  → execution_fills.28536492026:1 = buy 0.0016 @ 64635（trace=soak-force-92c04ae8af55）
  → positions.pos-btc_usdt = open（long 0.0016 @ 64635，无 SL/TP）
  → sigforge_evaluation live_alpha（venue="binance_testnet" 遗留标签，mode=testnet）
  → app_state.execution_truth_state（08-10T15:53Z：truth_verified，recovery_state=synced，对 DEMO venue）
  → app_state.risk_state（balance_usdt=5116.11，exposure BTC 0.0016 —— DEMO 账户余额）

08-11T07:11:58Z 平仓尝试：intent sig-ec2d3cd7c987
  → submission_ledger state=failed，reason=Binance -4061 "Order's position side does not match user's setting"
  → oms_orders.oms-sig-ec2d3cd7c987-close = rejected（exchange_order_id=None）
  → 无 fill、无执行副作用
```

### 文件/表关联

| 表 / 文件 | 内容 | 清理是否改动 |
| --- | --- | --- |
| `sigforge.db`·`positions` | pos-btc_usdt open | **UPDATE status='closed', closed_at**（经 recompute/close_position） |
| `sigforge.db`·`fill_corrections` | 空 | **INSERT VOID 修正行**（新增） |
| `sigforge.db`·`execution_fills` | 28536492026:1 | **不变**（VOID 不删不改原行） |
| `sigforge.db`·`oms_orders` / `pending_approvals` / `approval_events` | 全部历史 | **不变** |
| `sigforge.db`·`app_state` | truth/risk 快照 | 仅由 reconciliation 步骤更新 truth（safety 语义不变） |
| `submission_ledger.db` | soak-force submitted；close failed(-4061) | **不变** |
| `sigforge_decision_ledger.db` | PREDICTION/TRADE_INTENT/ALPHA 行 | **不变** |
| `sigforge_evaluation.db` | live_alpha（soak-force）等 | **不变**（历史证据保留） |
| `sigforge_events.db` | 事件 | **不变** |
| `data/small_live/audit/*` | audit | **追加** log_fill_correction 行 |
| `data/small_live/ops/recovery-report-*.json` | recovery 报告 | reconciliation 步骤写入（sanctioned） |

## 3. 关键证据结论

1. **`wp08f-f5-force-open` 明确是 demo/soak force-open 产物**：thesis_summary 精确匹配 `_force_open_intent()` 的固定标记；`signal_id=soak-force-*`；alpha_ref=null。
2. **MAINNET truth（本次只读对账）**：BTC/USDT:USDT **flat**；USDT balance = 120.0（free=120）；近 10 条已关闭订单 = 0；open-orders 查询瞬时 NetworkError（不改变结论）。
3. **本地对应关系**：本地 open 0.0016 @ 64635 在主网**不存在** → `venue-missing / local-only`；本地 risk_state balance 5116.11 与主网 120 差异显著 → **本地数据是 DEMO-soak 污染**。
4. **rejected close（-4061）**：到达 venue 被拒（submission 记录 Binance -4061），exchange_order_id=None、无 fill → **无执行/venue 副作用**；且 -4061（position side 不匹配）进一步佐证主网无该仓位。

## 4. 推荐的最小清理操作（执行阶段，需批准）

> 注意：`admin fill-correction` CLI 默认用 **DEMO** 环境构建 app（`build_testnet_app(..., environment=DEMO)`）。本清理的目标 venue 是 **MAINNET**，因此执行不能用该 CLI 默认路径，否则 reconciliation 会对着 DEMO 把仓位同步回来。

**推荐执行方式（无代码改动，ops 运行）**：

1. 用主网构建 app：`build_live_app(config_dir=config/small_live, data_dir=data/small_live)`。
2. 构造 `FillCorrectionService(repository, oms=pipeline.oms, audit=pipeline.audit, reconciliation_fn=lambda: run_trading_startup_recovery(sf))`。
3. 调用 `svc.void_fill(original_fill_id="28536492026:1", reason="phantom fill: demo/soak force-open artifact, no MAINNET execution", source="phantom-cleanup", evidence="MAINNET venue flat (positions none; USDT 120.0); local pos-btc_usdt long 0.0016@64635 venue-missing")`。
4. 效果：`fill_corrections` 插入 VOID；`recompute_position('BTC/USDT')` → qty=0 → `close_position(pos-btc_usdt)`（status=closed）；audit 追加；`run_trading_startup_recovery` 对 **MAINNET** 对账 → truth_verified、flat、opens_blocked=false。
5. 不做：任何 venue 写操作（无撤单/平仓/开仓）；不删除任何历史行；不改 Frozen Zone；不改凭据。

若你希望走 CLI，需要先批准一个小代码改动（给 `admin fill-correction` 增加 `--env/--live` 选择），**另行提交**，不在本清理内混做。

## 5. 必须保留的历史 evidence

- `pending_approvals`/`approval_events`（force-open 审批链）
- `submission_ledger`（submitted + failed(-4061)）
- `oms_orders`（entry filled + close rejected）
- `execution_fills`（28536492026:1 原行，只增 VOID 不删）
- `decision_ledger`、`evaluation`（live_alpha 标注 soak）、`events`、audit 历史
- 主网只读对账证据（本 plan §3）

## 6. 清理后的验证 Gate（必须全过）

1. **MAINNET 只读复查**：`fetch_positions("BTC/USDT:USDT")` 仍为 flat；USDT balance 不变（120.0）。
2. **本地**：`positions` 无 open 的 BTC/USDT（status=closed 或不存在）；`fill_corrections` 有 VOID（fill=28536492026:1，含 reason/source/evidence）；`execution_fills` 行数不变；`oms_orders`/`submission_ledger`/`evaluation` 不变。
3. **投影**：`effective_fills_for_symbol('BTC/USDT') == []`；`recompute_position('BTC/USDT') is None`。
4. **truth**：`app_state.execution_truth_state` → truth_verified=true、reconciliation_pass=true、opens_blocked=false、symbols_synced=["BTC/USDT"]。
5. **无 venue 副作用**：主网 open orders 为 0（重试只读查询确认）；无新 fill/order。
6. **工作区**：无代码/配置/凭据改动；Frozen Zone diff=0。

## 7. 根因与后续（不在本清理内执行）

- 根因：demo soak 数据写入了本应 mainnet-only 的 `data/small_live`。建议后续（P2，单独批准）：为 small_live 增加“仅 mainnet 写入”的隔离守卫，避免跨环境污染复发。

## 8. 执行前置

- 本 plan 批准 → 执行 §4（含 §6 验证）→ 结果 checkpoint 汇报。未批准前不执行任何清理。

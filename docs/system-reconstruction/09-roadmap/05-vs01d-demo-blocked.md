# VS-01D Record — Canonical Demo Path MAPPED, execution BLOCKED

> Status: VS-01D = BLOCKED（STOP-08 + §10：缺人工批准）. Read-only 映射完成；
> 新增仅环境边界单元测试；零真实订单；Frozen ZERO-DIFF；无 secret 落盘。

## 真实路径（只读追踪结论）

```text
submit_canonical_intent（application/canonical_submission.py）
  → OMS.execute_intent / execute_command（layer5_execution/oms.py:556,742，唯一边界）
  → ExchangeClient（base.py）→ BinanceExchange（exchange/binance.py）
  → create_entry_order / query_order / fetch_my_trades / resolve_fill（fee 真实来源）
  → stable_client_order_id（幂等）→ fetch_position_size（flat 验证）
  → OMS.record_fill（provenance 透传，HG12）→ repository fills
  → ExecutionTruthStartup / reconcile_execution / TruthSnapshot（truth/startup.py）
```

环境：`BinanceEnvironment.DEMO` → `https://demo-fapi.binance.com`（`binance_env.py`）；
testnet 全路径 fail-closed（`DeprecatedTestnetError`）；env↔endpoint↔credential
三方一致性 `validate_environment_consistency`；mainnet 需 `--confirm-live`。
凭证：`.env` 中 DEMO key/secret 存在（仅存在性确认，未读取值、未打印、未认证）。
Reduce-only：`OMS.execute_reduce_only_close` 存在（含 venue position 下降验证）。

## §6 二十问 virtual 答案摘要

1 唯一调用点：pipeline 内部（`pipeline.py:492,1085`）。2 client：BinanceExchange。
3 选择：显式 `--env demo` 经 `resolve_binance_environment`，永不推断。
4 配置：`BinanceEnvironmentProfile` + `.env` 对应源。5/6 testnet 分支存在但全抛
DeprecatedTestnetError。7 endpoint：profile.endpoint。8 读取：`.env` 经现有
secret 管理（未动）。9 preflight：`live_preflight.py`（mainnet 向；demo 需同级
最终 preflight，待执行时跑）。10 返回：ccxt order（含 order id）。
11 保存：OMS repository order row。12 clientOrderId：`stable_client_order_id` +
`client_order_id_for`。13 symbol：`_binance_symbol` 映射，全程透传。
14 side/qty/price/reduceOnly：intent→sizing→precision→submit。15 查询：
`query_order`/`fetch_order`。16 fills：`fetch_my_trades`。17 fee：真实返回
（`resolve_fill`，可为 None→NULL，永不估算）。18 funding：order/fill 不返回，
属后续缺口（VS-01E）。19 slippage：arrival BBO 字段为 tỉnh（缺 arrival 观测即
NULL）。20 ExecutionTruth producer：`ExecutionTruthStartup` + reconciliation。
21 关联：record_fill provenance 透传；order row 需在执行时绑定
decision/authorization/intent id（执行前在缝内确认，不发明新 namespace）。

## BLOCKED 原因（精确）

- STOP-08：没有已批准的 Demo symbol / side / notional（搜治理/审计无本次
  canonical demo 执行授权；pilot/runbook 均为 legacy 非 canonical）。
- §10：真实 D7 授权须人类经现有机制批准；自助批准=禁止的 synthetic approval。
- 因此：未做 venue 连通性探针、未认证凭证、未下单。以上三项在批准后按序执行。

## 已交付（BLOCKED 内）

- NEW `tests/test_vs01d_demo_boundary.py`（7 passed）：endpoint 隔离、testnet
  fail-closed、跨环境凭证拒、错 endpoint 拒、mainnet 需显式确认、resolution 永不猜。
- Regression：VS-01A/B/C 42 passed。
- Full pytest：NOT RUN。

## Human decisions required（ unblock 清单）

1. symbol（建议 BTC/USDT，来自 ALLOWED_LIVE_SYMBOLS 启发但需人批 Demo 版）。
2. side + notional/quantity（最小可成交量）。
3. D7 真实授权（approved_by + provenance，经现有 producer）。
4. 确认 `.env` DEMO 凭证有效归属当前操作人（存在性已确认，有效性待认证探针）。
5. 授权执行窗口（何时开/平）。

## Boundary

Frozen ZERO-DIFF；C06/C07/C08/D7/Certification/REAL_TRADING_ELIGIBLE unchanged；
Mainnet：零接触；Testnet：未启用且保持 fail-closed；Legacy：untouched。

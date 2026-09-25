# Frozen Protection Investigation Report

- Date: 2026-08-22
- HEAD: `8f45fba` (investigation-only; no code/commit/push)
- Scope: Binance Demo USDT-M SOL/USDT protection order capability, phantom-ID root cause, Demo/Mainnet comparison.

## A. Verified working Demo protection requests (real venue evidence)

All on demo-fapi, account flat, minimal test orders created then canceled:

| Variant | Request | Response / venue truth |
|---|---|---|
| ccxt market-stop (adapter-equivalent) | `create_order('SOL/USDT','market','sell',0.55,None,{'stopLossPrice':80.0,'reduceOnly':True})` | Accepted. Returns conditional/algo order: `algoId=1000000176791283`, `algoType=CONDITIONAL`, `orderType=STOP_MARKET`, `positionSide=BOTH`, `reduceOnly=true`, `triggerPrice=80.0`, `algoStatus=NEW`. Listed in `fapiPrivateGetOpenAlgoOrders`. |
| Explicit STOP_MARKET | `create_order('SOL/USDT','STOP_MARKET','sell',0.55,None,{'stopPrice':80.0,'reduceOnly':True})` | Accepted (`algoId=1000000176791324`, same shape). |
| Historical protections (05:42:43 round) | `stopLossPrice=93.58*0.97=90.77`, `takeProfitPrice=93.58*1.06=99.19` | Existed as open algo orders: `1000000176776380 STOP_MARKET trigger 90.77`, `1000000176776384 TAKE_PROFIT_MARKET trigger 99.19` (canceled during this investigation). |

Query/cancel namespace (works): `fapiPrivateGetOpenAlgoOrders({'symbol':'SOLUSDT'})`,
`fapiPrivateGetAllAlgoOrders(...)`, `fapiPrivateDeleteAlgoOpenOrders({'symbol':'SOLUSDT'})`.

## B. Verified unavailable requests

- `STOP_LOSS_LIMIT` / `TAKE_PROFIT_LIMIT`: rejected by ccxt/venue:
  `binance STOP_LOSS_LIMIT is not a valid order type for the SOL/USDT market`
  (matches market orderTypes: no limit-stop types).

## C. Phantom-ID root cause — CONFIRMED

Not phantom creation. Binance USDT-M (demo, and mainnet per exchangeInfo) treats
STOP_MARKET / TAKE_PROFIT_MARKET as **conditional/algo orders**: create returns
`algoId` (surfaced by ccxt as `id`), and the orders live in the
`/fapi/v1/algo/*` (conditional) namespace.

SigForge's protection verification used the **regular-order namespace**
(`fetch_order` / `fetch_open_orders`), which cannot see algo orders:

- `fetch_order(algoId)` → `-2013 Order does not exist`
- `fetch_open_orders` → `[]`

⇒ false "protection not verified". The orders actually existed with
`algoStatus=NEW`. Additional finding: reduce-only algo protections **persist
after the position is closed** (GTC) and were only removed during this
investigation via the algo cancel endpoint.

## D. Demo / Mainnet construction difference

**None** for capability. Both `SOL/USDT` USDT-M markets advertise:
`['LIMIT','MARKET','STOP','STOP_MARKET','TAKE_PROFIT','TAKE_PROFIT_MARKET','TRAILING_STOP_MARKET']`
(same LOT_SIZE/MIN_NOTIONAL). Demo is a faithful capability mirror; the
adapter fix validated on demo applies to mainnet.

## E. Minimal SigForge adapter fix scope (recommendation, NOT implemented)

`src/sigforge/layer5_execution/exchange/binance.py`:
- Add conditional/algo helpers: `fetch_open_conditional_orders(symbol)` and
  `cancel_conditional_order(symbol, algo_id)` (fapi algo endpoints).

`src/sigforge/layer5_execution/oms.py`:
- `_place_protection`: verify created protections in the **algo namespace**
  (open algo orders contain the returned algoId) instead of regular
  `fetch_order`.
- `execute_reduce_only_close` / `_cancel_position_protection`: cancel residual
  algo protections after close (regular cancel cannot see them).

Protection payload itself (market-stop + `reduceOnly` one-way / `positionSide`
hedge) is already correct and verified.

## F. OMS / Policy / Approval / Pilot changes

- Policy/Approval/Pilot: no structural change required. Pilot evidence should
  record algoId + algoStatus; pilot exit already routes through
  `OMS.execute_reduce_only_close` (once OMS cancels algo protections, regular
  + algo open orders both reach 0).

## G. Next step

**YES** — proceed to a minimal adapter-repair Wave (Frozen `layer5_execution`,
protection-correctness only), TDD:
1. binance.py algo query/cancel helpers + recording-client tests;
2. oms.py protection verification via algo namespace + algo cancel on close;
3. re-run P2 demo round-trip; then P3 final readiness.

## Investigation hygiene

Demo left flat: position=0, regular open orders=0, open algo orders=0 (4 algo
orders canceled: 2 test + 2 historical). Mainnet: 0 calls beyond public
read-only exchangeInfo; no orders. No code/config/commit/push changes.

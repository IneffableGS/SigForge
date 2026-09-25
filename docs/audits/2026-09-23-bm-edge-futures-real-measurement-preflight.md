# HG-BM-EDGE-FUTURES-REAL-MEASUREMENT — Read-only Preflight

日期：2026-09-23  
结论：`E = MULTIPLE BLOCKERS`

本轮严格只读。没有下单、撤单、开平仓、转账、杠杆/保证金/持仓模式变更，
没有修改代码、配置、authorization、Human Gate 或治理状态，也没有生成任何
Research/Candidate/Certification/Authority artifact。

## 1. Baseline

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e
Branch = master
HEAD...origin/master = 3 0
REAL_TRADING_ELIGIBLE = FALSE
REAL_MEASUREMENT_AUTHORIZED = FALSE (unchanged)
Frozen Zone diff = 0
M2 = CLOSED
C06 = CLOSED / IMPLEMENTED
C07-R = CLOSED / VERIFIED
C08 = AUTHORIZED / IMPLEMENTED
```

## 2. Scope reconciliation

当前仓库的 BM-EDGE 定义仍是 Spot：

```text
docs/research/BM-EDGE-ROUNDTRIP-1/admission.json: data_universe.market = spot
docs/research/BM-EDGE-ROUNDTRIP-1/preregistration.md: real execution spine = binance spot
authorization BM-AUTH-1: symbols = BTC/USDT, ETH/USDT; market type 未声明
```

用户本轮明确意图是 Binance Futures。因此：

```text
BM-EDGE MARKET TYPE = SCOPE MISMATCH
CURRENT = SPOT
INTENDED = USDT-M FUTURES
```

本轮未自行修改研究定义或授权。

## 3. Binance Futures read-only facts

凭据仅以 fingerprint 形式记录：

```text
environment = MAINNET
credential_source = BINANCE_MAINNET_API_KEY
api_key_fingerprint = feb7613d5785bd62
```

Futures account/config 查询：

```text
Futures account endpoint = reachable through v2/config endpoints
canTrade = TRUE
enableFutures = TRUE
multiAssetsMargin = FALSE
position mode = HEDGE (dualSidePosition = TRUE)
BTCUSDT position = flat
ETHUSDT position = flat
BTCUSDT open orders = []
ETHUSDT open orders = []
```

余额与保证金：

```text
FUTURES_USDT wallet = 120.04482161
AVAILABLE_MARGIN = 120.04482161
totalMarginBalance = 120.04482161
crossWalletBalance = 120.04482161
unrealized PnL = 0
initial/maintenance/open-order margin = 0
SPOT_USDT = 0
```

项目的 `account_scope_declaration()` 仍返回 `UNPROVEN`；交易 API 权限可证明，
但研究所需专用 measurement account/scope 尚未形成项目认可的 canonical
account-scope authority。

## 4. Futures symbols and account settings

| Item | Current Reality | BM-EDGE Required | Result |
|---|---|---|---|
| Market | Binance USDT-M futures | Binance Futures | PASS |
| Contract | `BTC/USDT:USDT`, `ETH/USDT:USDT`; raw `BTCUSDT`/`ETHUSDT` | USDT-M contracts | PASS |
| BTCUSDT | `TRADING`, perpetual, linear, settle USDT | tradable BTCUSDT | PASS |
| ETHUSDT | `TRADING`, perpetual, linear, settle USDT | tradable ETHUSDT | PASS |
| BTC precision/limits | qty step/min `0.001`, min notional `50` | notional `25` | **MISMATCH** |
| ETH precision/limits | qty step/min `0.001`, min notional `20` | notional `25` | PASS |
| Position mode | HEDGE | must be explicitly reconciled | UNRESOLVED |
| Margin mode | CROSS | must be explicitly reconciled | UNRESOLVED |
| Leverage | BTC/ETH `20x` | procedure does not declare a value | UNRESOLVED |
| Futures permission | API restriction `enableFutures=True`, `canTrade=True` | Futures trading permission | API PASS |
| Account scope | runtime declaration `UNPROVEN` | proven dedicated scope | **FAIL** |

The BTC futures exchange minimum notional is `50`, while BM-AUTH-1 declares
`maximum_notional=25`. This is a hard scope/venue constraint mismatch; it was not
worked around.

## 5. Fee, funding, BBO and fill truth

```text
declared fee unit = USDT (runtime declaration)
actual BTCUSDT maker rate = 0.000200
actual BTCUSDT taker rate = 0.000500
actual ETHUSDT maker rate = 0.000200
actual ETHUSDT taker rate = 0.000500
commission asset on a real fill = NOT OBSERVED
fee truth for EconomicSample = UNKNOWN

current BTC funding rate = 0.00003621
current ETH funding rate = 0.00010000
next funding time = 2026-09-23T08:00:00Z
realized funding event for this measurement = NOT OBSERVED
funding truth for EconomicSample = UNKNOWN
```

Current Futures orderbook queries are available:

```text
BTCUSDT best bid/ask = 86697.5 / 86697.6
ETHUSDT best bid/ask = 2769.06 / 2769.07
exchange/local observation fields = available from orderbook query
```

The existing arrival-BBO collector is Futures-oriented
(`wss://fstream.binance.com/public/stream`, `bookTicker`, local receive semantics),
but its status is:

```text
execution_path_capture = BLOCKED_BY_FROZEN_ZONE
continuous capture source = NOT DEPLOYED
```

Therefore arrival-BBO → order submission → acknowledgement → fill provenance is not
ready for this measurement.

The Binance adapter can query Futures data, but the Bootstrap Measurement runtime
still rejects non-paper profiles with `REAL_MEASUREMENT_NOT_AUTHORIZED`. No
`REAL_EXCHANGE_FILL` was created. Normal-exit/HITL logic is only exercised through
the paper capability path; a Futures measurement runtime binding is absent.

## 6. Preflight result

```text
READ-ONLY PREFLIGHT = FAIL
ACCOUNT SCOPE = UNPROVEN
FUTURES PERMISSION = PROVEN (API-level)
FUTURES FUNDING = PROVEN wallet balance; measurement funding truth UNKNOWN
FUTURES SYMBOLS = MISMATCH (BTC minimum notional 50 > declared 25)
FEE TRUTH = UNKNOWN for actual commission asset/fill mapping
FUNDING TRUTH = UNKNOWN for realized lifecycle attribution
ARRIVAL BBO = NOT READY
REAL FILL = NOT READY
NORMAL EXIT = NOT READY
MEASUREMENT RUNTIME = NOT READY
```

## 7. Verification

Fresh focused suite:

```text
52 passed, 7 failed
```

The seven failures are the known expired test fixture chain in
`tests/test_bootstrap_measurement_e2e.py`: helper authorization window
`2026-09-20 → 2026-09-21` is expired on `2026-09-23`, producing
`AUTHORIZATION_EXPIRED` / `WINDOW_EXPIRED`. No test window or guard was changed.

```text
git diff --check = PASS
Frozen Zone diff = 0
Full pytest = INCONCLUSIVE
```

## 8. Final stop

```text
BM-EDGE-ROUNDTRIP-1
MARKET INTENT = BINANCE FUTURES / LEVERAGED CONTRACT

REAL_MEASUREMENT_AUTHORIZED = UNCHANGED (FALSE)
REAL_TRADING_ELIGIBLE = FALSE
MAINNET ORDERS = NONE
FUNDS MOVEMENT = NONE
```

最短修复路径：

1. 以新的、明确写入 USDT-M Futures/contract/notional 的 Human Gate 与
   authorization 解决 Spot→Futures scope mismatch，并处理 BTC `minNotional=50`
   与现有 `25` 定义的冲突；不得自行改写。
2. 形成项目认可的 account-scope authority，并补齐真实 Futures funding/fee
   provenance。
3. 在不改 Frozen Zone 语义的前提下，提供可审计的 Futures arrival-BBO
   execution-path capture、real-fill reconciliation、normal reduce-only exit
   与非-paper measurement runtime。

```text
STOP — WAIT FOR NEXT HUMAN GATE
```

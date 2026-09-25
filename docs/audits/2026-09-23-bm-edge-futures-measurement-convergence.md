# HG-BM-EDGE-FUTURES-REAL-MEASUREMENT-CONVERGENCE

日期：2026-09-23  
范围：只读 scope reconciliation、Futures measurement contract 设计、runtime 前置核验  
结论：`BLOCKED — NOT READY FOR REAL MEASUREMENT`

本报告没有修改研究定义、authorization、Human Gate、Frozen Zone、`REAL_MEASUREMENT_AUTHORIZED`
或 `REAL_TRADING_ELIGIBLE`，没有创建任何 Research/Candidate/Certification/Authority
artifact，没有下单、撤单、开平仓、转账或其他 Mainnet 资金动作。

## 1. Current baseline

```text
HEAD = e458222b53bb6f26913bd720153457ba437afb7e
BRANCH = master
HEAD...origin/master = 3 0
REAL_MEASUREMENT_AUTHORIZED = FALSE
REAL_TRADING_ELIGIBLE = FALSE
Frozen Zone diff = 0
M2 = CLOSED
C06 = CLOSED / IMPLEMENTED
C07-R = CLOSED / VERIFIED
C08 = AUTHORIZED / IMPLEMENTED
MAINNET ORDERS = NONE
FUNDS MOVEMENT = NONE
```

工作区原有 modified/untracked 内容已保留；没有执行 `reset`、`restore`、`clean`、
`stash`、`delete`、`commit` 或 `push`。

当前 BM-EDGE identity/binding：

```text
research_unit_ref = BM-EDGE-ROUNDTRIP-1
research_unit_identity_sha256 = 8381501d...e64e3f
research_unit_lock_sha256 = 3718e08f...356ee2
research_run_id = 3f9266c3...618372
run_fingerprint = 1c60a656...cd75c94
dataset_identity_fingerprint = 14031bc8...3febec7
measurement procedure = bm-economic-edge-roundtrip-v1
valid sample target = 50
attempt cap = 60
maximum open measurement = 1
sequence_status = NOT_PERSISTED_PENDING_REAL_SAMPLES
```

`ResearchRun`/`CanonicalSequence` 尚未落盘，原因是 binding 明确要求等真实
`COMPLETE` sample 存在后再持久化；当前没有 sample、trace 或 `ResearchResult`。

## 2. Spot → Futures scope reconciliation

### 2.1 当前声明

以下 artifact 仍声明 Spot 或 Spot 语义：

| Artifact | 当前值 | 结论 |
| --- | --- | --- |
| `docs/research/BM-EDGE-ROUNDTRIP-1/admission.json` | `data_universe.market = spot` | 与目标冲突 |
| `docs/research/BM-EDGE-ROUNDTRIP-1/preregistration.md` | `real execution spine = binance spot` | 与目标冲突 |
| `data/bootstrap_measurement/authorization.jsonl` (`BM-AUTH-1`) | `BTC/USDT`, `ETH/USDT`, `maximum_notional = 25`，未声明 market type | 与 Futures 目标不充分/冲突 |
| `measurement_dataset_declaration.json` | 继承上述 authorization scope | identity 已绑定 Spot scope |
| `dataset_identity.json` / `research_run_binding.json` | 已固定当前 dataset/run fingerprint | 不能静默改写 |

`docs/research/BM-EDGE-ROUNDTRIP-1/lock.json` 的 immutable 规则明确规定：
immutable field 变更必须创建新的 `research_unit_id`。因此本轮不能把现有
`BM-EDGE-ROUNDTRIP-1` 原地改成 Futures，也不能重写其 identity、dataset
fingerprint 或 `BM-AUTH-1`。

### 2.2 目标 scope

```text
VENUE = Binance
MARKET = USDT-M Futures
INSTRUMENT = linear perpetual
SETTLEMENT = USDT
SYMBOLS = BTCUSDT / ETHUSDT
TRADING = leveraged contract measurement
```

### 2.3 冲突矩阵与最小治理变更

| 冲突 | 当前事实 | Futures 目标 | 最小可审计处理 |
| --- | --- | --- | --- |
| market type | `spot` | `USDT-M Futures` | 新 Human Gate + 新 research unit identity |
| symbol form | `BTC/USDT`, `ETH/USDT` | `BTCUSDT`, `ETHUSDT` | 新 scope canonicalization；不得猜测 legacy identity |
| BTC notional | `25` | exchange min `50` | 新 authorization 的 `maximum_notional >= 50` |
| leverage | 未写入 BM procedure identity | 观测为 `20x` | 作为 declared measurement metadata；不作为 edge |
| margin/position mode | 未写入 BM procedure identity | `CROSS` / `HEDGE` | 新 protocol 明确声明，并保存 observed truth |
| fee | declared/rate only | actual fill commission | 以真实 fill/trade 结算；缺失则 UNKNOWN/FAIL |
| funding | rate 可读 | realized venue income | 只在真实 lifecycle 绑定到账单事件 |
| arrival BBO | collector/contract 存在，执行 capture 未部署 | entry/exit 双边可绑定 | 需要 BBO capture Human Gate；不得伪造或回填 |

所需 Human Gate 的 exact decision：

1. 是否批准一个新的 Futures research unit identity（不得复用当前 Spot lock）。
2. 新 unit 的 canonical market/venue/instrument/symbol scope。
3. `maximum_notional` 是统一 `50 USDT`，还是 BTC/ETH 分别设置；不得继续沿用 `25`。
4. 是否将 `leverage=20`、`margin_mode=CROSS`、`position_mode=HEDGE` 固定写入 protocol metadata。
5. 新 account scope、capital budget、fee truth、funding truth 与 arrival-BBO clock 的规范。
6. 是否批准 measurement-only Futures adapter/runtime；该批准不等于 Production Trading Authorization。

## 3. BTC/ETH notional analysis

当前只读 venue filters：

```text
BTCUSDT min notional = 50 USDT
ETHUSDT min notional = 20 USDT
quantity step/min observed = 0.001
leverage observed = 20x
available margin = 120.04482161 USDT
```

按 `notional / 20x` 计算的理论初始保证金和费率影响如下；这是 measurement
算术，不是交易策略建议，实际 commission 仍必须以 fill truth 为准。

| 候选 notional | BTCUSDT | ETHUSDT | 20x 理论初始保证金 | 双边 maker 费率估算 | 双边 taker 费率估算 | 结论 |
| ---: | --- | --- | ---: | ---: | ---: | --- |
| 25 | 不满足 min 50 | 满足 min 20 | 1.25 | 0.010 | 0.025 | 不能作为双标的统一 Futures scope |
| 50 | 满足 min 50（仍须通过 quantity/venue filter） | 满足 | 2.50 | 0.020 | 0.050 | 最小统一技术可行值，须 Human Gate |
| 60 | 满足 | 满足 | 3.00 | 0.024 | 0.060 | 技术可行，暴露更高，须 Human Gate |
| 100 | 满足 | 满足 | 5.00 | 0.040 | 0.100 | 技术可行，非必要的额外暴露，须 Human Gate |

结论：

```text
minimum technically valid notional:
  BTCUSDT = 50
  ETHUSDT = 20

minimum governance-valid notional:
  未确定；必须由新 Human Gate 授权，且 BTC scope >= 50

measurement protocol recommendation:
  若要求 BTC/ETH 统一可比 scope，候选值为 50 USDT；
  这只是待审批的 protocol 候选，不是本轮授权。
```

`120.04482161 USDT` 在平仓、无未实现 PnL、单一 open measurement 的当前快照下，
从纯保证金算术看可以覆盖 `50/20 = 2.5 USDT` 的一笔 20x 理论初始保证金及小额
fee buffer；但这不能证明 account scope、风险预算或累计 50 个样本的资金充足性。
旧 authorization 的 `maximum_capital=1500` 也不能未经 Human Gate 直接套用到
当前账户。

Leverage 不进入 edge 本身。`EconomicSample` 的 `entry_notional` 应记录实际合约
名义金额，PnL/net-bps 不得把杠杆当作额外 alpha；margin、leverage、position mode、
margin mode 只作为 declared/observed execution metadata。

## 4. Futures measurement contract（待 Human Gate 批准）

沿用 `bm-economic-edge-roundtrip-v1`、`EconomicSample`、`ResearchRunStore` 与
`CanonicalSequence`，不另造第二套研究框架。

| 字段 | Futures contract |
| --- | --- |
| venue/market | Binance / USDT-M Futures |
| symbols | canonical `BTCUSDT`, `ETHUSDT` |
| settlement | USDT |
| leverage | declared + observed；当前只读观测 `20x` |
| margin mode | declared + observed；当前只读观测 `CROSS` |
| position mode | declared + observed；当前只读观测 `HEDGE` |
| entry | 明确 `side` + `positionSide`，记录 order/ack/fill |
| exit | 与 entry 对应的 opposite side/positionSide；语义必须是 reduce-only/close-only |
| notional | 每个 sample 的实际 entry notional；不得小于 venue filter |
| maximum concurrent open measurement | `1` |
| normal exit | `reduce-only` 语义；HEDGE 下当前 adapter 通过 `positionSide` 选择方向，未证明显式 `reduceOnly` 可发送 |
| fee truth | 每个真实 fill 的 commission amount、commission asset、trade/fill id；declared rate 仅作估计 |
| funding truth | `[entry_ts, exit_ts)` 内真实 Binance income/funding event；只有 rate 不算 realized funding |
| arrival BBO | entry/exit 各自的 bid/ask、venue event timestamp、local receive timestamp、source/capture id |
| acknowledgement | order submission timestamp、Binance acknowledgement timestamp、exchange order id |
| fill reconciliation | exact-one fill/trade binding；数量、价格、venue fill timestamp、commission 必须一致 |
| flat verification | exit 后读取 position，确认目标 `positionSide` 为 flat；未确认则 INVALID/INCOMPLETE |
| sample completion | entry 与 exit 双边真实 fill、数量闭合、flat verified、fee/funding/slippage truth 完整 |
| failed/incomplete | safety exit、未闭合、部分平仓、缺 fill/fee/funding/BBO、身份不一致均不得计入 valid n |
| attempt/sample cap | `attempt_cap=60`, `valid_sample_target=50`, automatic loop prohibited |
| provenance classes | `DECLARED` / `OBSERVED` / `DERIVED` / `UNKNOWN` 必须分开保存 |

Economic contract 保持：

```text
net_bps = (gross_pnl - fee - slippage - funding) / entry_notional * 10000
```

不能把 `current funding rate` 当成已支付 funding，也不能把 declared maker/taker
rate 当成实际 commission。

## 5. Account scope / funding / fee provenance

只读 Futures 事实：

```text
environment = MAINNET
credential_source = BINANCE_MAINNET_API_KEY
api_key_fingerprint = feb7613d5785bd62
canTrade = TRUE
enableFutures = TRUE
multiAssetsMargin = FALSE
position mode = HEDGE
margin mode = CROSS
BTC/ETH leverage = 20x
BTC position = flat
ETH position = flat
BTC/ETH open orders = []
FUTURES_USDT wallet = 120.04482161
AVAILABLE_MARGIN = 120.04482161
unrealized PnL = 0
SPOT_USDT = 0
```

项目 `account_scope_declaration()` 仍为 `UNPROVEN`。API permission、wallet snapshot
和当前 flat 状态不能自动等同于 canonical measurement account scope。

费率只读事实：

```text
BTCUSDT maker = 0.000200
BTCUSDT taker = 0.000500
ETHUSDT maker = 0.000200
ETHUSDT taker = 0.000500
actual fill commission asset = NOT OBSERVED
fee_truth = UNKNOWN
```

项目已有 fee/fill provenance contract，但当前没有真实 Futures fill 可绑定。

Funding 只读事实：

```text
current BTC funding rate = 0.00003621
current ETH funding rate = 0.00010000
next funding time = 2026-09-23T08:00:00Z
realized funding event = NOT OBSERVED
funding_truth = UNKNOWN
```

仓库已有 Binance realized-funding adapter/attribution contract，但尚未有本研究
lifecycle 的真实 entry/exit window 与 account-scope 绑定；若 lifecycle 未跨 funding
event，也必须记录 `funding_event = NONE_OBSERVED`，而不是把 rate 当现金流。

## 6. Arrival-BBO / execution truth

已有能力：

- `src/sigforge/application/bbo_live_collector.py` 使用 Binance USDⓈ-M
  `bookTicker` 公共流，能保留 venue event time 与 local receive time。
- collector 具备 deterministic observation id、gap/reconnect 计数、append-only
  `ArrivalBboStore` 与“未来 quote/stale quote => UNKNOWN”保护。
- `src/sigforge/application/bbo_truth.py`、HG-11/HG12-C binding contract 与
  execution seam 已存在。

当前缺口：

```text
continuous capture source = NOT DEPLOYED
execution_path_capture = BLOCKED_BY_FROZEN_ZONE
historical overlapping BBO for this lifecycle = NOT AVAILABLE
entry arrival BBO exact binding = NOT READY
exit arrival BBO exact binding = NOT READY
```

现有代码同时保留 venue event clock 与 local receive clock；Futures live collector
把 local receive time 作为 arrival lookup，而旧 BBO truth lookup 仍按 venue event
time 查询。新 Futures protocol 必须由 Human Gate 选择并固定 attribution clock，
不能在样本中静默切换。

因此目前不能证明：

```text
arrival BBO
→ order submission
→ acknowledgement
→ exchange order id
→ exact fill/trade
```

这不是缺 quote API，而是缺“执行路径时间链 + durable binding”。若实现该链路
需要修改 `src/sigforge/layer5_execution` Frozen Zone，必须另行 Human Gate；本轮
不绕过。

## 7. Real fill / normal exit / HITL

`BootstrapMeasurementService` 的所有 submit/confirm entry/exit 入口都调用
`assert_submission_profile()`，当前只接受 `paper` profile；任何 live/Futures
profile 都 fail-closed 为：

```text
REAL_MEASUREMENT_NOT_AUTHORIZED
```

paper capability 只能验证治理路径，不能产生 `REAL_EXCHANGE_FILL`。

现有 measurement runtime 已有：

```text
entry -> HITL pending approval -> existing execution spine
normal exit -> HITL pending approval -> existing execution spine
automatic loop prohibited
maximum open measurement = 1
```

但还没有 Futures real-measurement binding、真实 position observation、真实
reduce-only exit、exit fill reconciliation 或 final flat verification。

HEDGE 适配器代码明确：在 Binance dual-side mode 下通过 `positionSide` 选择
开/平方向，并不发送 one-way 模式的显式 `reduceOnly` 字段。故当前只能说具备
HEDGE close mapping contract，不能宣称已满足本 protocol 的“真实 reduce-only
normal exit”。

## 8. EconomicSample / ResearchRun / ResearchResult path

| Stage | Existing | Runtime ready | Frozen | Missing | Required gate |
| --- | --- | --- | --- | --- | --- |
| Real Futures fill | Binance adapter/query surface | No | Potentially execution seam | real order/fill absent | explicit measurement gate |
| Entry/exit fill reconciliation | `RealFill`/fill binding contracts | No real rows | Execution truth seam | order/trade ids and exact quantities | app/runtime gate |
| Fee reconciliation | `fee_usdt`/`fee_source` contract | No | No | actual commission asset/fill mapping | app/runtime gate |
| Funding reconciliation | realized-funding adapter/attribution | No lifecycle | No | account-scope + interval event binding | app/runtime gate |
| Arrival BBO | collector + append-only store | Capture not deployed | execution-path capture blocked | durable submission-to-fill chain | Frozen Zone Human Gate if needed |
| Normal exit/HITL | paper path and guard | Futures path no | possible layer5 dependency | HEDGE semantics + flat proof | explicit measurement gate |
| EconomicSample | canonical builder, fail-closed on missing costs | No sample | No | complete real lifecycle | after real samples |
| ResearchRun/CanonicalSequence | stores and binding contract | Empty | No | complete sample-bearing pair | after COMPLETE samples |
| ResearchResult | store/producer contracts | Empty | No | ResearchRun + validation evidence | after ResearchRun |
| Candidate/Certification/Authority | governance surfaces exist | Must remain empty | protected semantics | out of scope | never automatic in this task |

## 9. Frozen Zone / application / governance blockers

### Frozen Zone

`execution_path_capture` is explicitly `BLOCKED_BY_FROZEN_ZONE`。如果要在 order
submission seam 内完成 arrival-BBO capture、timestamp correlation 或修改 HEDGE
close semantics，必须先取得明确 Frozen Zone Human Gate。本轮没有修改。

### Application layer

可在不改变 Frozen Zone 语义的前提下由后续任务实现、但本轮未实施：

1. measurement-only Binance Futures adapter/runtime，保持与 Production Strategy
   Authority、StrategyDecision、TradeIntent 和 C08 seam 隔离。
2. account-scope declaration 与 Futures funding/fee provenance binding。
3. entry/exit order acknowledgement、fill reconciliation、position-flat verifier。
4. 统一 declared/observed/derived/unknown metadata。
5. 不改生产 eligibility 的 test-only fixture clock/future window 修复。

### Governance

当前必须由 Human Gate 决定：

1. 新 Futures research unit identity（现有 Spot lock 不可原地迁移）。
2. 新 authorization scope（market、symbols、notional、capital、window、attempt cap）。
3. leverage/margin/position metadata 是否固定进入 protocol。
4. BBO attribution clock 与 continuous capture deployment。
5. Futures real-measurement adapter/runtime 的明确授权。
6. 在所有 preflight 通过后，单独决定是否把 `REAL_MEASUREMENT_AUTHORIZED` 置为 TRUE。

上述任何一项都不等于 `REAL_TRADING_ELIGIBLE`，也不授权 Production Trading。

## 10. Focused tests and verification

本轮直接相关离线 focused suite：

```text
193 passed, 7 failed
```

7 个失败全部来自 `tests/test_bootstrap_measurement_e2e.py` 的同一过期 fixture：

```text
fixture authorization window = 2026-09-20 → 2026-09-21
current date = 2026-09-23
guard result = AUTHORIZATION_EXPIRED / WINDOW_EXPIRED
```

后续 `MEASUREMENT_NOT_FOUND`/CLI 失败是该 guard rejection 的连锁结果。没有为了
“修绿”修改生产 guard、授权窗口或治理语义；本轮也没有修改 test fixture。

其他验证：

```text
compileall = PASS
git diff --check = PASS
Frozen Zone diff = 0
Full pytest = INCONCLUSIVE
```

## 11. Final decision table

| 项目 | 状态 | 是否可本轮解决 | blocker |
| --- | --- | --- | --- |
| Spot→Futures scope | `SCOPE MISMATCH` | 否 | locked Spot identity；需新 research unit + Human Gate |
| 25→BTC min 50 | `HARD MISMATCH` | 否 | BM-AUTH-1 max 25；BTC venue min 50 |
| Account scope | `UNPROVEN` | 否 | `account_scope_declaration()` 未证明 canonical scope |
| Funding | `UNKNOWN` | 否 | 无真实 lifecycle realized funding event |
| Fee | `UNKNOWN` | 否 | 无真实 fill commission asset/trade mapping |
| HEDGE/CROSS/20x | `OBSERVED, NOT PROTOCOL-BOUND` | 否 | 需新 protocol 明确 declared + observed |
| Arrival BBO | `NOT READY` | 否 | continuous capture 未部署；execution-path capture Frozen |
| Real fill reconciliation | `NOT READY` | 否 | runtime 只接受 paper；无真实 order/fill |
| Normal reduce-only exit | `NOT READY` | 否 | HEDGE 通过 positionSide close；无真实 flat proof |
| Measurement runtime | `PAPER ONLY` | 否 | `REAL_MEASUREMENT_NOT_AUTHORIZED` |
| Frozen Zone | `BLOCKED` | 否 | 若需执行路径 capture/语义改动，必须新 gate |
| `REAL_MEASUREMENT_AUTHORIZED` | `FALSE` | 否 | 本轮无明确 live measurement authorization |
| `REAL_TRADING_ELIGIBLE` | `FALSE` | 否且不得改 | Production eligibility 永不由本任务提升 |

最终状态：

```text
BM-EDGE-ROUNDTRIP-1 = BLOCKED — FUTURES SCOPE / PROVENANCE / RUNTIME PREFLIGHT FAILED
READY_FOR_MEASUREMENT = NO
READY_FOR_EXPLICIT_REAL_MEASUREMENT_HUMAN_GATE = NO

REAL_MEASUREMENT_AUTHORIZED = FALSE
REAL_TRADING_ELIGIBLE = FALSE
MAINNET ORDERS = NONE
FUNDS MOVEMENT = NONE
```

## 12. 最短下一步

1. Human Gate 批准新的 Futures research unit identity，并确定 `50` 或
   symbol-specific notional policy；不要修改当前 Spot artifact。
2. 在 Frozen Zone 外实现 measurement-only Futures adapter、account scope、
   fee/funding binding、order/fill/flat provenance 与离线测试。
3. 对 arrival-BBO 执行路径要求单独 gate；若需要 Frozen Zone 修改，先停在该 gate。
4. 重新执行 read-only preflight，确认所有字段为可审计 `OBSERVED`，再单独取得
   `REAL_MEASUREMENT_AUTHORIZED`。
5. 仅在明确授权后执行 bounded real measurement；完成 sample-bearing
   `ResearchRun/CanonicalSequence/ResearchResult` 后立即 STOP，不推进
   Qualification、Candidate、Certification、Authority 或 Production Trading。

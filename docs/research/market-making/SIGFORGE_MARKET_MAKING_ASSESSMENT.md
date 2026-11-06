# SigForge 做市（Market Making）能力与可行性评估

> 日期：2026-11-05 · 分支 `research/evidence-driven-evolution` @ `450c90df`
> 性质：只读研究与审计。未修改业务代码、配置、数据库、计划任务或运行状态，未下任何订单；本文件是唯一写入。
> 证据标注：**【FACT】** 可由代码、数据或运行记录复核；**【推断】** 基于事实的推理；**【UNKNOWN】** 本轮无法验证。
> 外部参考快照：Hummingbot `v2.17.0`（`9af100d`，Apache-2.0）、hftbacktest（`5f3ec40`，MIT）、NautilusTrader `develop`（`0e61f6c`，LGPL-3.0）。
> 自有数据实证：`data/market_streams/stream_1s.db`（2026-10-24 15:26 → 2026-11-05 02:03 UTC，28 个 USDⓈ-M 永续），方法与脚本见附录 B。

---

## 0. 结论速览

**一句话：现在不应引入做市。** 原因不是"还没做"，而是在 SigForge 的手续费档、网络位置、数据粒度和资本规模下，做市在经济上不成立；它同时与已冻结的产品范围、执行层冻结区和当前 MVP 路线正面冲突。可以低成本借鉴的是做市领域的**测量方法**（markout、被动成交建模），用来把方向策略的成本证据从"假设成本"升级为"实测成本"、并降低高换手策略的实际交易成本，而不是做市本身。

| 问题 | 回答 |
|---|---|
| 1. 当前自动交易的真实水平 | 具备"受控、低频、人工门控"的自动执行：人批准后把单个决策变成真实市价单并对账（主网有 3 笔成交证据），以及按周把一个小组合调到目标仓位（实验交易器，模拟环境 10 笔成交，主网未执行）。**不具备**无人值守地开新风险、挂单（maker）执行、报价生命周期、实时成交回报、本地订单簿、低延迟网络。唯一无人值守的下单动作是实验交易器在累计止损触发时的只减仓平仓。 |
| 2. 做市的核心与成熟实现 | 收益 = 半价差 + 返佣 − 逆向选择 − 手续费 ± 库存损益。成熟实现中，Hummingbot 强在连接器与订单生命周期工程，hftbacktest 强在队列与延迟建模，Nautilus 强在回测与实盘一致和风险敞口口径。 |
| 3. 适配程度与主要缺口 | 研究治理（预注册、一次性评估、认证分层）可以直接承载"做市假设"；交易侧几乎没有可复用的代码路径，只有设计模式（安全状态机、真相对账、限时范围授权）。缺口集中在交易所原语、订单管理、行情、延迟、经济样本单位和授权模型。 |
| 4. 自有数据上的经济性 | 在 28 个币上按秒回放挂在最优价的被动单，60 秒 markout：严格成交口径（价格穿过才算成交）下 **28/28 在扣手续费前就为负**（−0.9 至 −3.4 bps）；最乐观口径（永远排在队首）下扣 2 bps maker 费后只有 ADA、ATOM 为正（+0.07、+0.57 bps），两者都是盘口排队极深的大 tick 币。26/28 个币的**半价差本身就小于 maker 费**，与任何模型假设无关。 |
| 5. 推荐路线 | 现在：不开发做市，保持其"非目标"地位；用 1–3 人日做两项只读研究（实盘成交 markout 诊断、maker 优先执行的成本研究）。满足第 7.3 节全部触发条件后，才以新产品章程启动"预测驱动 + 库存约束"的单场所单标的做市。 |
| 6. 是否值得引入与优先级 | 不值得（当前）。优先级最低，不进入 2026-11 至 2027-01 路线。最可能先到来的不是做市，而是"被动执行"：它降低高换手策略的真实成本，也为分层认证的成本真实性层提供实测成本。 |

---

## 1. SigForge 当前的自动交易能力（问题 1）

### 1.1 能力阶梯

| 能力 | 状态 | 关键证据 |
|---|---|---|
| 只读行情与账户 | 已实现，常驻运行 | 计划任务 `SigForge-Market-Streams` 正在运行【FACT】 |
| 人工批准的单笔下单（生产链） | 已实现，有主网证据 | `data/small_live/sigforge.db`（profile `testnet: false`）3 笔成交，2026-08-10 / 08-20【FACT】 |
| 按计划的组合调仓（人工确认） | 已实现；模拟环境有证据；主网未执行 | `data/experimental_live/demo/ledger.jsonl` 11 条（10 成交，1 笔 PUMPUSDT `-4140` 拒绝）【FACT】 |
| 无人值守地开新风险的持续策略 | **未实现** | 生产链逐决策人工授权；实验交易器主网每次调仓要求所有者在交互终端输入计划编号（`scripts/ops/experimental_trader.py:105-141`）【FACT】 |
| 无人值守的减风险动作 | 部分实现 | 实验交易器监控每 15 分钟一次，累计止损时只减仓平仓（`scripts/ops/experimental_trader.py:200-208`）；生产链 Kill Switch / Flatten【FACT】 |
| 挂单（maker）执行与报价生命周期 | **未实现** | 见 1.2 |
| 事件驱动、低延迟的持续报价（做市） | **未实现** | 见 1.2–1.4 |

### 1.2 分项审计

| 子系统 | 实际实现 | 对做市意味着什么 |
|---|---|---|
| **交易所适配器**（`layer5_execution/exchange/binance.py`，冻结区） | ccxt REST 同步调用。`create_entry_order` 只传 `newClientOrderId` / `positionSide` / `reduceOnly`（`:361-404`），限价单为默认 GTC。**没有** post-only（GTX）、IOC/FOK、批量下单、改单、WebSocket 下单、用户数据流、`countdownCancelAll`。`fill_stream` 注释为 "MVP fill stream via query poll (WS deferred)"（`:665`）。`resolve_fill` 用 `fetch_order` + `fetch_my_trades(limit=100)` 取真实成交价与手续费（`:508`）。 | 做市所需的交易所原语几乎全部缺失，补齐必须改冻结区。 |
| **幂等与对账** | 由业务键派生稳定的 clientOrderId；幂等命中必须在 300 秒内且 symbol / side / reduceOnly 一致，否则抛 `IdempotencyCollisionError`。启动时先恢复成交、再同步持仓、再对账（`truth/startup.py`、`recovery/*`）。 | "以交易所为准"的原则可复用；做市的事件速率下需要改为事件驱动。 |
| **OMS**（`layer5_execution/oms.py`） | `execute_intent` 是同步、单意图、单订单流程（`:556-700`）。状态机含 `PARTIAL_FILLED`（`contracts/order_lifecycle.py`）。`cancel_order` 只在清理保护单时调用（`:993`）。 | 没有在途订单簿、撤改单循环、部分成交累计和丢单处理。 |
| **交易意图**（`contracts/intent.py`） | 意图类型为开多 / 开空 / 加仓 / 反手 / 平仓 / 止损 / 止盈等；入场必须带 `ExitSpec`（止损 0–10%、止盈 0–30%）；仓位为 1%–10% 权益（`:34-51`）。 | 没有"报价 / 撤单 / 改单"语义。 |
| **生产执行授权（D7）** | 每个决策一份人工签发的授权，`attempt_cap` 默认 1（`contracts/production_execution_authorization.py:124`）；经 决策→意图适配器 / 意图闸门 / 执行权限（C06/C07/C08）全链复核。 | 做市每小时有成百上千次挂撤，逐笔授权在结构上不可能。 |
| **风控**（`layer5_execution/risk/*`、`safety/*`） | 逐意图前置 / 后置检查（仓位比例、止损相对强平缓冲、持仓数、日亏损）；每 300 秒一次风险停机检查（`application/trading_runtime.py:236`）；Kill Switch、Emergency Flatten、安全状态机。 | 硬上限、单一停机状态、只减仓平仓可以复用；缺库存上限、挂单最坏敞口、报价速率、价带、陈旧行情暂停、断线自动撤单。 |
| **持续运行** | `trading_runtime.py` 的周期循环：风险 300 秒、离场检查 60 秒（`:294`）、成交恢复 300 秒（`:489`）、真相修复 ≥300 秒。计划任务中没有常驻的 `serve-trading`；全部任务跑在笔记本的 Windows 计划任务上【FACT】。 | 节奏是分钟级；做市需要常驻进程和秒级以下的事件循环。 |
| **实验交易器**（`application/experimental_live.py`） | 独立的签名 REST 客户端，只发 `"type": "MARKET"`（`:220`）；每次调用都重新校验所有者签字的范围 JSON（有效期至 2026-12-04）；逐仓 3 倍；`STOP` 文件拒绝新增风险（`:382-383`）。 | 它是"限时、限额、机器可读的范围授权"的唯一样板，做市的授权模型可以从这里演化。 |
| **治理** | `security_boundary` 只允许 `layer5_execution/` 内出现下单调用，唯一例外是 `experimental_live.py`，且只在范围有效期内（`governance/checks/security_boundary.py:18-25`）。 | 任何新的报价代码要么进冻结区，要么需要新的签字例外。 |

### 1.3 运行证据

- **生产链**【FACT】：3 个 profile 共 13 笔成交（`data/sigforge.db` 2、`data/small_live/sigforge.db` 3、`data/soak_demo/sigforge.db` 8），时间在 2026-07-22 至 08-20，都是 BTC / SOL 的小额 open / close 往返（soak 与首笔实盘测试）。手续费字段全部为空（或该表尚无此列）。没有任何记录显示下过挂单或撤改单。
- **实验交易器**【FACT】：2026-11-04 在模拟环境下 11 笔市价单，最终 10 个逐仓仓位，保证金合计 70.45 USDT；截至 2026-11-05 01:52 UTC 未实现损益 +0.19 USDT（`status.json`）。主网目录为空。
- **全仓库**【FACT】：所有真实或模拟环境的下单入口（OMS、实验交易器、`futures_measurement_order_client.py` 的 `submit_market_hedge_order`）发出的都是市价单。SigForge 从未在交易所挂过一张被动单。

### 1.4 行情与网络

- **行情粒度**【FACT】：bookTicker 与 aggTrade 被聚合成每秒一行（最优买卖价与数量、该秒主动买卖量、成交笔数、成交最高 / 最低价），见 `layer1_data/stream_accumulation.py`。diffDepth 会落库（`orderbook_timeseries.db`），但**不重建本地订单簿**：没有快照对齐和序列号校验，队列满时丢弃最旧消息（`sources/orderbook/binance_ws.py:88-91`）。
- **采集连续性**【FACT】：长期跑的 20 个币，在 11.4 天里只有 33%–50% 的秒有数据（笔记本待机；"迁到常开主机"的建议 R1 已于 2026-11-03 由所有者搁置）。最近约 1 小时内采集器重连 10 次（`heartbeat.json`）。代码注释写明连接经由本地代理（`stream_accumulation.py:26`）。
- **下单延迟**【FACT】：实验交易器日志中，从交易所 `updateTime` 到本地记录约 194–232 ms；顺序下单的间隔约 435–484 ms（模拟环境、经本地代理）。【推断】主网延迟数量级相近；专业做市商托管在交易所同区域，延迟在个位毫秒。两者相差约两个数量级。

### 1.5 模拟能力

- `application/quote_fill_model.py`【FACT】借鉴 Hummingbot paper trade：市价单吃第一档、超出部分不成交；限价单只有在成交价**严格穿过**限价时才按 maker 成交（相等不算，因为不知道排队位置），默认 maker 2 bps、taker 5 bps。`quote_paper_account.py` / `quote_paper_simulator.py` 在它之上实现了带 TTL 的限价单。计划任务 `SigForge-Paper-LowVol` 每天运行。
- `FakeExchange` 的限价单立即按限价成交（`exchange/fake.py:170`），不能用于任何被动成交研究。
- 结论【推断】：研究级的"被动单是否成交、成交后价格怎么走"已经可以测（第 4 节就是这样做的），但没有队列位置、没有多档深度、时间分辨率 1 秒，不足以模拟做市。

---

## 2. 做市机器人：原理、类型与评价（问题 2）

### 2.1 收益模型

一笔 maker 成交的经济价值：

```
每笔净值 = 半价差捕获 + 返佣（若 maker 费为负） − 逆向选择 − maker 手续费
总损益   = Σ 每笔净值 + 库存持有期的价格损益 − 资金费（永续） − 对冲成本
```

- **逆向选择**：被动单更容易在"价格即将朝不利方向移动"时成交（Glosten–Milgrom 1985；Kyle 1985）。行业通用的度量是 **markout**：买单成交后 h 秒，`(mid_{t+h} − P) / P`，卖单取反。
- **库存风险**：做市商被动积累仓位，需要在价差收入和库存方差之间取舍（Ho–Stoll 1981）。
- 这决定了做市的本质是**规模和速度的生意**：每笔利润以 0.1 bps 计，靠大量成交、低（或负）费率、靠前的排队位置取胜。

### 2.2 主要类型

| 类型 | 优势来源 | 关键依赖 | 代表实现 |
|---|---|---|---|
| 对称固定价差 | 价差 | 费率低、逆向选择弱 | Hummingbot `pure_market_making`、V2 `pmm_simple` |
| 库存感知（A-S / GLFT） | 价差 + 库存控制，主要降低方差 | 波动率与订单到达强度的标定 | Hummingbot `avellaneda_market_making`；hftbacktest GLFT 教程 |
| 预测驱动（alpha 偏移） | 用短期信号（微观价格、盘口不平衡、订单流、跨所领先、基差）偏移报价，躲开有毒流 | 秒级以下的有效信号与低延迟 | hftbacktest "Market Making with Alpha"；Nautilus `composite_market_maker` |
| 跨所做市（XEMM） | 在流动性差的场所挂单，在流动性好的场所对冲 | 两个场所、对冲延迟 | Hummingbot `cross_exchange_market_making`、`xemm_executor` |
| 大 tick 排队做市 | 一个 tick 的价差远大于费用，抢占队首 | 队列位置与延迟竞赛 | hftbacktest "Queue-Based Market Making in Large Tick Size Assets" |
| 网格 | 震荡行情中的均值回归；不是严格意义的做市 | 趋势中亏损无上限 | Hummingbot `grid_executor`；Nautilus `grid_mm` |

### 2.3 核心算法

**Avellaneda–Stoikov（2008）**：中间价为布朗运动，订单到达强度 `λ(δ) = A·e^{−κδ}`（δ 为离中间价的距离），CARA 效用。

```
保留价   r = s − q·γ·σ²·(T − t)
总价差   δa + δb = γ·σ²·(T − t) + (2/γ)·ln(1 + γ/κ)
```

**Guéant–Lehalle–Fernandez-Tapia（2013）**：无限期、带库存上限的版本，常用的近似闭式解（记号以原文为准）：

```
δb(q) ≈ (1/γ)·ln(1 + γ/κ) + (2q + 1)/2 · sqrt( σ²γ / (2κA) · (1 + γ/κ)^(1 + κ/γ) )
δa(q) ≈ (1/γ)·ln(1 + γ/κ) − (2q − 1)/2 · sqrt( σ²γ / (2κA) · (1 + γ/κ)^(1 + κ/γ) )
```

**两个模型都假设成交与之后的价格无关（没有逆向选择项）。** 第 4 节的数据表明，在 SigForge 能观察到的市场里，这个假设不成立：成交本身就预示价格的不利移动。Cartea–Jaimungal–Penalva（2015）把短期 alpha 与逆向选择纳入控制问题，这正是"预测驱动做市"的理论基础。

**短期信号**：微观价格（Stoikov 2018）、队列不平衡（Gould–Bonart 2016）、订单流不平衡 OFI（Cont–Kukanov–Stoikov 2014，已在 `docs/research/literature/registry.jsonl` 登记）。这些信号的有效期通常在毫秒到秒级。

**排队与延迟模型**：hftbacktest 把延迟拆成行情、下单、回报三段，可用实测序列插值；队列位置用概率模型（如 `RiskAdverseQueueModel`、`PowerProbQueueFunc`），再用实盘成交校准（引自 `docs/research/global-quant-platform-benchmark/02-platform-profiles.md` §12）。

### 2.4 Binance USDⓈ-M 的微观结构要点

- **费率**：普通用户（VIP 0）USDⓈ-M maker 0.02%、taker 0.05%，BNB 抵扣 9 折（Binance FAQ）。USDC 本位永续在 2025-12-10 的公告中为 maker 0%、taker 0.04%，期限"until further notice"。**2026-11-05 已在本账户上核实（FACT，`GET /fapi/v1/commissionRate`，HG-EXEC-INFRA-1105 ⑤）：**USDⓈ-M 的 BTC / ETH / SOL 为 maker 0.02%、taker 0.05%；USDC 本位的 BTC / ETH / SOL 为 maker 0%、taker 0.04%（`data/account_events/mainnet/commission_rates.json`）。
- **做市商计划**：按"每周 maker 成交量占全站比例"分档；2025 年一档门槛为 0.10%。【推断】对 120 USDT 的账户而言，这个量级不可达。
- **订单属性**【FACT，来自实验交易器回报】：回报中带 `selfTradePreventionMode: "EXPIRE_MAKER"`、`priceMatch: "NONE"`、`goodTillDate`。说明场所支持自成交防护、按最优价自动定价和 GTD。post-only 为 `timeInForce=GTX`。另有批量下单 / 改单、`countdownCancelAll`（断线自动撤单）和 WebSocket 下单接口（与 REST 同参数、同限频），具体上限以官方文档为准。
- **tick 约束**【FACT，第 4 节】：BTC、ETH 的价差几乎总是一个 tick（0.01、0.04 bps）；ADA、ATOM 的一个 tick 分别为 4.9、6.2 bps，最优价排队名义的中位数为 5.7 万、8.9 千 USDT。前者没有价差可赚，后者赚钱的前提是排在队首。

### 2.5 做市的风险控制清单

库存上限（按标的、按组合、含所有挂单的最坏敞口）；单笔与每秒报价速率上限；价带（离参考价过远不挂）；陈旧行情暂停（超过 N 毫秒没有更新就撤单）；断线自动撤单（`countdownCancelAll` 作为看门狗）；波动或强平潮时暂停；最大订单年龄与刷新容差（限制撤改流量）；日亏损与回撤停机；交易所维护与合约状态（如 `-4140`）；资金费结算前后的库存处理；自成交防护。

### 2.6 评价体系

- **成交质量**：1 / 10 / 60 / 300 秒 markout 分布；成交率；在线时长（双边报价时间占比）；排队位置。
- **损益分解**：价差捕获、库存损益、手续费 / 返佣、资金费，单位为每成交额 bps。
- **风险**：最大库存、库存半衰期、日收益 Sharpe、最大回撤、尾部事件损失。
- **工程**：下单与撤单延迟分位数、订单与成交数之比、拒单率、限频命中、断线次数。
- **回测与实盘对账**：把模拟和实盘的累计曲线叠在一起，先校准延迟和队列模型，再逐步放大规模（hftbacktest 文档里的流程）。

---

## 3. 开源项目：值得借鉴的设计与具体实现（问题 4）

### 3.1 Hummingbot（v2.17.0，`9af100d`，Apache-2.0）

**结构**【FACT】：连接器（统一 REST / WebSocket，覆盖中心化订单簿、链上订单簿和 AMM）→ V1 策略（`hummingbot/strategy/`：`pure_market_making`、`avellaneda_market_making`、`cross_exchange_market_making`、`perpetual_market_making`、`hanging_orders_tracker.py` 等）→ V2 框架（`controllers/market_making/` 中有 `pmm_simple.py`、`pmm_dynamic.py`、`dman_maker_v2.py`；`hummingbot/strategy_v2/executors/` 中有 position / order / dca / grid / twap / xemm / arbitrage / lp 执行器与 `executor_orchestrator.py`）。

**Avellaneda 实现**【FACT，`avellaneda_market_making.pyx`】：
- 保留价 `price − q·γ·vol·time_left_fraction`。原文是 σ²，这里乘的是 `vol`，其量纲取决于指标实现【UNKNOWN】。
- 价差 `γ·vol·time_left_fraction + 2·ln(1 + γ/κ)/γ`。
- "无限期"模式把 `time_left_fraction` 固定为 1。
- κ、α 来自 `trading_intensity.pyx`：把市场成交按"离当时中间价的距离"汇总成交量，用 `scipy.optimize.curve_fit` 拟合 `a·exp(−b·t)`，缓冲 30 个时间桶。
- 另有 `min_spread` 下限、按库存缩放挂单量的 `order_amount_shape_factor`、`order_refresh_tolerance_pct`、`max_order_age`、`filled_order_delay`、挂单保留（hanging orders）、多档报价。

**V2 做市控制器基类**【FACT，`market_making_controller_base.py`】：默认 `binance_perpetual` / `WLD-USDT`，`buy_spreads = "0.01,0.02"`（即 100 / 200 bps），`executor_refresh_time = 300`、`cooldown_time = 15`，`leverage = 20`，`HEDGE` 模式，止损 3%、止盈 2%、时限 2700 秒，止损与时限离场用市价单。

**评价**：
- 【推断】κ 是从"市场成交价离中间价多远"拟合出来的，不是"自己报价的成交强度"；在一个 tick 价差的市场里，几乎所有成交都在 ±半价差，κ 基本不可识别。"无限期"模式把有限期公式当固定惩罚用，GLFT 才是规范的无限期解。
- 【推断】V2 的做市控制器本质上是"以价差入场、三重障碍离场的仓位策略"，和学术意义上的紧价差做市不是一回事；默认 20 倍杠杆偏激进。
- 【FACT，引自 `02-platform-profiles.md` §6】V2 回测是按 K 线的向量化近似（入场价取入场 K 线收盘价，止损用当根 high/low），不建模价差和延迟。

**值得借鉴的工程实践**（只借思想，不集成）：
1. **在途订单跟踪**（`ClientOrderTracker` / `InFlightOrder`）：以 clientOrderId 为主键，处理"已发出未确认""确认前收到成交""订单丢失"等状态。
2. **刷新容差与最大订单年龄**：价格变化不超过容差就不撤改，从源头控制撤单流量与限频。
3. **预算检查**：下单前为所有挂单预留余额 / 保证金，避免被超额成交。
4. **控制器与执行器分离**：策略只产生"要什么"，执行器管订单生命周期与离场。和 SigForge 的"决策 ≠ 执行"同构。
5. **限频器**（`AsyncThrottler`）：按交易所的权重规则排队。
6. **paper trade 撮合语义**：已经被 SigForge `quote_fill_model.py` 吸收。

### 3.2 hftbacktest（`5f3ec40`，MIT）

【FACT，官方文档】由 L2（按价位）/ L3（按订单）行情重建完整订单簿；行情与下单延迟可以用实测数据建模；按队列位置模拟成交；Numba 加速；教程覆盖 GLFT 与网格、大 tick 资产的排队做市、以盘口不平衡 / 基差 / APT 为 alpha 的做市、订单延迟的影响、L3 回测；同一套算法代码（仅 Rust）可用于 Binance Futures 与 Bybit 实盘。

**借鉴**：(1) 把延迟拆成三段并用实测数据回放；(2) 队列位置概率模型，并用实盘成交校准；(3) "回测与实盘对账"的方法；(4) 它的教程本身就是一份"预测驱动 + GLFT"做市的工程参考。

### 3.3 NautilusTrader（`develop` @ `0e61f6c`，LGPL-3.0）

【FACT，`crates/trading/src/examples/strategies/composite_market_maker/README.md`】单标的报价：
- 只有当锚定中间价或信号残差的影响超过 `requote_threshold_bps` 才撤单重挂。
- 提交前从缓存读出"当前净持仓 + 所有在途买单 / 卖单"的**每边最坏敞口**，并执行 `max_position`。
- 库存偏移 `inventory_shift = inventory_skew_factor × net_position`，两侧同步平移、保持价差。
- 信号偏移来自合成标的的残差。
- 只挂 `post_only`。

另有 `grid_mm` 示例。

**借鉴**：每边最坏敞口的口径，是做市风控里最容易做错、也最值得照搬的一条；按价格变化阈值重挂，而不是按定时器重挂。

### 3.4 其他

Passivbot、OctoBot、Tribeca 等社区项目本轮未逐一核实【UNKNOWN】；就已知公开资料看，它们不提供上述三者之外的方法论增量。

### 3.5 借鉴与不借鉴

| 借鉴什么 | 用在 SigForge 哪里 | 时机 |
|---|---|---|
| markout 指标与"回测 vs 实盘"对账 | 实验交易器及任何真实成交的执行诊断 | 现在可做 |
| 被动成交的保守口径（严格穿价 / 队首两种边界） | `quote_fill_model` 已有严格口径；成本研究同时报两种边界 | 现在可做 |
| 在途订单跟踪、刷新容差、预算检查、限频器 | 将来若扩展执行层（maker 优先执行） | 触发后 |
| 每边最坏敞口（含挂单）、post-only、按阈值重挂 | 将来的报价风控 | 触发后 |
| 队列与延迟模型（hftbacktest） | 将来的做市研究工具 | 触发后，且需要 ADR 例外 |
| **不借鉴**：整套 Hummingbot / Nautilus 作为执行内核 | — | ADR-0011 禁止"超低延迟撮合内核为中心"的形态；05 N1 不并行建设执行内核；会形成第二套身份与真相平面 |

---

## 4. 实证：SigForge 自有数据上的做市经济性

### 4.1 方法

对每个币，每 5 秒取一个时点 t：
- 在最优买价挂买单、在最优卖价挂卖单（"touch"），另外在离中间价 1–20 bps 处各挂一组；
- 挂单持续 10 秒；
- 成交规则取两个边界：
  - **严格**：成交价必须穿过挂单价（`low < P`，与 `quote_fill_model` 相同）。这相当于排在队尾，是保守边界；
  - **乐观**：该秒只要有成交价等于或穿过挂单价就算成交（`low ≤ P`），相当于永远排在队首，是上界；
- markout 从成交那一秒算起，取 1 / 10 / 60 / 300 秒后的中间价；
- 净值 = 毛 markout − 2 bps（VIP 0 maker）。

数据源为 `stream_1s.db`，只读打开。超过 3 秒没有报价的时点不用。脚本见附录 B。

### 4.2 结果：挂在最优价，60 秒 markout（bps）

| 币种 | 时长 h | 秒覆盖率 | 中位价差 | 最优价名义中位数 USDT | 严格：10 秒成交率 | 严格：毛 | 严格：净 | 乐观：成交率 | 乐观：毛 | 乐观：净 |
|---|---|---|---|---|---|---|---|---|---|---|
| BTCUSDT | 274.7 | 0.50 | 0.01 | 476,740 | 0.38 | −1.13 | −3.13 | 0.83 | −0.09 | −2.09 |
| ETHUSDT | 274.7 | 0.44 | 0.04 | 253,353 | 0.56 | −1.16 | −3.16 | 0.94 | −0.14 | −2.13 |
| SOLUSDT | 274.6 | 0.44 | 0.99 | 114,959 | 0.44 | −1.39 | −3.39 | 0.93 | +0.29 | −1.71 |
| XRPUSDT | 274.6 | 0.50 | 0.77 | 33,863 | 0.40 | −1.38 | −3.38 | 0.79 | +0.08 | −1.92 |
| DOGEUSDT | 274.6 | 0.44 | 1.30 | 35,999 | 0.38 | −1.49 | −3.48 | 0.87 | +0.27 | −1.73 |
| BNBUSDT | 274.6 | 0.44 | 0.14 | 18,053 | 0.49 | −1.08 | −3.08 | 0.90 | −0.15 | −2.15 |
| ADAUSDT | 274.6 | 0.42 | 4.90 | 57,336 | 0.19 | −2.06 | −4.06 | 0.89 | +2.07 | **+0.07** |
| LINKUSDT | 274.6 | 0.48 | 0.88 | 5,527 | 0.40 | −1.76 | −3.77 | 0.66 | −0.40 | −2.40 |
| LTCUSDT | 274.6 | 0.41 | 1.77 | 6,785 | 0.27 | −2.08 | −4.08 | 0.72 | +0.10 | −1.90 |
| NEARUSDT | 274.6 | 0.44 | 2.25 | 19,925 | 0.53 | −2.00 | −4.00 | 0.90 | +0.49 | −1.51 |
| SUIUSDT | 274.6 | 0.44 | 1.09 | 7,886 | 0.51 | −1.69 | −3.69 | 0.84 | −0.11 | −2.11 |
| UNIUSDT | 274.6 | 0.43 | 1.42 | 4,763 | 0.52 | −1.94 | −3.94 | 0.82 | −0.18 | −2.18 |
| APTUSDT | 257.4 | 0.46 | 1.45 | 725 | 0.39 | −2.08 | −4.08 | 0.68 | −0.24 | −2.24 |
| ATOMUSDT | 257.4 | 0.43 | 6.17 | 8,852 | 0.07 | −3.42 | −5.42 | 0.65 | +2.57 | **+0.57** |
| ARBUSDT | 238.2 | 0.44 | 0.60 | 574 | 0.61 | −1.69 | −3.69 | 0.81 | −0.66 | −2.66 |
| AVAXUSDT | 238.2 | 0.43 | 1.13 | 5,254 | 0.43 | −1.74 | −3.74 | 0.81 | −0.09 | −2.09 |
| BCHUSDT | 238.2 | 0.43 | 0.36 | 978 | 0.55 | −1.59 | −3.59 | 0.74 | −0.76 | −2.76 |
| DOTUSDT | 238.2 | 0.44 | 0.99 | 739 | 0.49 | −1.82 | −3.82 | 0.80 | −0.35 | −2.35 |
| OPUSDT | 238.2 | 0.41 | 0.91 | 434 | 0.50 | −2.05 | −4.05 | 0.76 | −0.57 | −2.57 |
| POLUSDT | 228.5 | 0.33 | 1.12 | 366 | 0.36 | −2.16 | −4.16 | 0.61 | −0.75 | −2.75 |
| ZECUSDT\* | 17.2 | 0.86 | 0.08 | 5,542 | 0.84 | −0.95 | −2.95 | 0.93 | −0.44 | −2.44 |
| 1000PEPEUSDT\* | 11.2 | 0.89 | 0.20 | 711 | 0.79 | −1.54 | −3.54 | 0.89 | −0.75 | −2.75 |
| AAVEUSDT\* | 11.2 | 0.84 | 0.76 | 842 | 0.62 | −1.88 | −3.88 | 0.80 | −0.86 | −2.86 |
| ENAUSDT\* | 11.2 | 0.89 | 0.55 | 1,123 | 0.76 | −1.71 | −3.71 | 0.88 | −0.72 | −2.72 |
| PUMPUSDT\* | 11.2 | 0.88 | 2.35 | 2,774 | 0.56 | −2.79 | −4.79 | 0.84 | −0.24 | −2.24 |
| TAOUSDT\* | 11.2 | 0.87 | 0.42 | 1,130 | 0.66 | −1.69 | −3.69 | 0.83 | −0.71 | −2.71 |
| TRXUSDT\* | 11.2 | 0.86 | 0.31 | 4,549 | 0.15 | −0.88 | −2.88 | 0.91 | +0.09 | −1.91 |
| WLDUSDT\* | 11.2 | 0.89 | 2.65 | 6,380 | 0.54 | −2.46 | −4.46 | 0.90 | +0.39 | −1.61 |

\* 只有约 11–17 小时数据（2026-11-04 起收缩到核心币种后才开始采集），结论更弱。

60 秒毛 markout 的朴素标准误：长样本币为 0.01–0.07 bps，短样本币为 0.1–0.3 bps。时间窗彼此重叠，真实的不确定性更大，但符号不会因此改变。

### 4.3 挂得更远是否有帮助（严格口径，小 tick 币）

| 币种 | 离中间价 | 10 秒成交率 | 60 秒毛 markout |
|---|---|---|---|
| BTCUSDT | 最优价 / 2 / 5 / 12 bps | 0.384 / 0.114 / 0.020 / 0.001 | −1.13 / −0.92 / −0.92 / −0.01 |
| ETHUSDT | 同上 | 0.556 / 0.233 / 0.051 / 0.005 | −1.16 / −0.82 / −0.76 / −0.66 |
| BNBUSDT | 同上 | 0.485 / 0.155 / 0.026 / 0.002 | −1.08 / −0.85 / −0.72 / +1.16 |

挂远 d bps，换来的是 d bps 的距离，但"价格先走了 ≥ d bps"本身就是成交条件，之后价格往往继续走。markout 已经计入了这 d bps，仍然为负；只有在成交率降到 0.1%–0.5% 的距离上才偶尔转正，样本很少，属于噪声。大 tick 币不在表中：离中间价若干 bps 的价格不在 tick 网格上，这组测试对它们无效。

### 4.4 探索性检查：按盘口不平衡偏移报价能否翻正（不是证据）

在 10 个币上，只在盘口偏向的一侧挂单（买单只在 `bid_qty / (bid_qty + ask_qty) ≥ 0.67` 时挂，卖单只在 ≤ 0.33 时挂），60 秒净值：

- 严格口径：10/10 为负，−3.0 至 −4.5 bps；按不平衡分组的买单 markout 几乎不变（例如 BTC −1.12 对 −1.00）。
- 乐观口径：9/10 为负；只有 ADA 为 +1.49 bps，而 ADA 是排队最深的大 tick 币，"永远在队首"在那里最不现实。

【推断】在 1 秒分辨率下，盘口不平衡的信息已经衰减殆尽。即使有更细的数据，以约 200–450 ms 的延迟也来不及利用。本检查未预注册，不计入任何确认性检验，只用于判断"预测驱动做市是否有近在眼前的信号"：没有。

### 4.5 解读

1. **手续费下限（与模型无关）**【FACT】：只有 ADA（价差 4.90 bps）和 ATOM（6.17 bps）的半价差大于 2 bps 的 maker 费。其余 26 个币，即使零逆向选择、每次都成交，价差收入也覆盖不了手续费。BTC、ETH 的半价差（约 0.005、0.02 bps）比 maker 费小约两个数量级。
2. **逆向选择**【FACT】：即使在乐观口径下，主流币的毛 markout 也只有 −0.15 到 +0.49 bps，大部分半价差被逆向选择吃掉。严格口径下，毛 markout 普遍为 −1 到 −2 bps，大于半价差。
3. **排队与延迟**【推断】：真实结果在两个口径之间，取决于排队位置。约 450 ms 的往返延迟意味着 SigForge 几乎总在队尾，即接近严格口径。大 tick 币的利润集中在"新价位形成时第一个挂上去"，这是延迟竞赛。
4. **费率情景**【推断】：本账户在 USDC 本位永续上的 maker 费为 0（2026-11-05 核实，见 §2.4）。按 0 maker 费计算，乐观口径下有 9/28 个币毛值为正（+0.08 至 +2.57 bps），严格口径下仍然 28/28 为负。盈利完全取决于排队位置，即取决于 SigForge 没有的延迟优势。另外，USDC 本位的订单簿与 USDⓈ-M 不同，本轮没有数据【UNKNOWN】。
5. **规模**【推断，示意计算，不是预测】：假设能做到每笔净 +0.5 bps，按 120 USDT 本金每天周转 50 倍（6,000 USDT）计算，每天约 0.30 USDT，一年约 110 USDT。工程投入约 3–4 人月（第 7.4 节），外加常开主机与运维成本。做市收益随资本扩张的上限也受排队份额约束。

### 4.6 局限

- 1 秒聚合：只有最优价、该秒成交高低价，没有逐笔顺序和队列信息。
- 静态挂单 10 秒，没有重挂、多档、库存偏移，不是一个完整策略的回测。
- 样本：USDⓈ-M、11.4 天、秒覆盖率 33%–50%（笔记本醒着的时段），只覆盖 2026-10 下旬至 11 月初的行情。
- 两个成交口径只给出区间，不给出点估计。
- 这些都只能说明"在 SigForge 的条件下，简单的被动报价没有边际"。证明"做市一定不赚钱"需要 L2 / L3 数据和队列模型；但证明"值得投入"同样需要，而 SigForge 两者都没有。

---

## 5. 与现有能力的关系：适配度与缺口（问题 3）

### 5.1 逐组件对照

| 组件 | 现状 | 与做市的关系 | 可复用 | 缺口 |
|---|---|---|---|---|
| 行情中心（`layer1_data/hub.py` 的 `MarketDataHub` 与流采集器） | 发布订阅 + REST 源；bookTicker / aggTrade 分片与冗余连接、心跳、缺口报告；按秒聚合入库 | 做市需要逐事件 L2 与自身订单回报 | 分片与冗余连接设计、心跳与缺口报告、按秒库用于研究 | 本地订单簿重建（快照 + diff + 序列校验，不能丢消息）、毫秒级事件时间管线、用户数据流、常开主机 |
| 预测（`layer2_forecast`） | 唯一有前瞻表现的是 HAR 日级波动率模型；方向模型在 L2 长历史评估中无一显著优于基线 | 报价宽度需要波动率；偏移需要秒级方向信号 | HAR 只能作为慢变量（是否暂停、价差下限） | 秒级信号：无（订单流单元 H-OFLOW-1H 已在评估前撤回，见变更 CHG-2026-11-011） |
| 假设、预注册与认证链 | 一流：预注册、锁、一次性评估调度、块 bootstrap、Holm、试验记账 | "扣费后净 markout > 0"可以写成预注册假设，用一次性评估判定 | 全部可复用；与 2026-11-04 认证分层提案的"成本真实性"和"实盘分级"两层吻合 | 需要新的评估函数与经济单位（见下） |
| 合议（`layer4_decision`，多 Agent / LLM） | 正按配对检验结果归档无证据部分（OI-27 / OI-45） | 报价循环是毫秒到秒级，LLM 是秒到分钟级，且没有正向证据 | 只能用于会话结束后的人读报告 | 不应进入报价路径 |
| 策略决策（`strategy_engine/contract.py` 的 `StrategyDecision`） | 单次方向决策：方向、止损、止盈、持有期、风险预算 | 做市对应"开启一个报价会话"的一次性决策，不是每个报价 | 身份、指纹、来源字段 | 需要新的动作语义（先在命名规范 §3 登记） |
| 交易意图（`TradeIntent`） | 开 / 平 / 加 / 反手，强制止损止盈，1%–10% 权益 | 不适用于逐笔报价 | — | 强行套用会让每个报价消耗一次授权与账本 |
| 风控（`layer5_execution/risk`、`safety`） | 逐意图规则、周期性停机、Kill / Flatten、安全状态机 | 需要连续的库存与挂单敞口控制 | 硬上限、单一停机状态、只减仓平仓、以交易所持仓为准 | 库存上限（含挂单最坏敞口）、报价速率、价带、陈旧行情暂停、`countdownCancelAll` 看门狗 |
| OMS | 同步、单意图；状态机含部分成交 | 需要异步、多订单、持续撤改 | 状态枚举与合法迁移 | 在途订单跟踪、撤改单、部分成交累计、丢单处理、限频 |
| Binance 适配器 | REST 同步、市价 / GTC 限价 | — | 幂等 clientOrderId、成交与手续费解析 | GTX、批量与改单、WebSocket 下单、用户数据流、`countdownCancelAll`、费率查询；且全部在冻结区 |
| 执行真相（启动恢复、对账、成交恢复） | 以交易所为准，轮询为主 | 做市每小时数百至数千笔成交 | 原则与启动流程 | 改为由用户数据流驱动的事件溯源 |
| 经济样本（`contracts/economic_sample.py`） | 一个仓位生命周期 entry → exit；来源区分真实、模拟、历史重建 | 做市的经济单位是"报价会话 / 时间窗"，包含大量成交，仓位不归零 | 来源区分、"状态不进身份"的设计 | 新单位：报价会话样本（价差捕获、库存损益、费用 / 返佣、资金费、markout 分布） |
| 评估（`layer7_evolution` 的 `Evaluation`、`application/single_evaluation.py`） | 一次性评估调度器已上线 | 做市评估指标不同 | 调度器与"只评估一次"机制 | markout 类评估函数 |

### 5.2 边界与已有决定（都已在仓库中成文）

| 边界 | 内容 | 来源 |
|---|---|---|
| 产品范围 | 非目标（冻结）明确列出 Market Making Infrastructure、HFT Infrastructure、Multi Venue Trading；扩展需要"新产品章程" | `docs/architecture/Production_Architecture_Specification.md` 第 9 章（`:443`） |
| 借鉴政策 | 禁止"超低延迟撮合内核为中心"的形态 | `docs/adr/0011-benchmark-policy.md` |
| 平台对标结论 | 05 N5："HFT 级延迟 / 队列建模、做市"不在业务范围；07 §5 的重评条件是"研究转向分钟级以下，或需要限价单排队" | `docs/research/global-quant-platform-benchmark/05-recommendations.md:58`、`07-development-roadmap.md:162` |
| 当前路线 | 在出现第一个前瞻 PASS 之前，冻结生产授权链与执行层、新数据源、新回测或执行引擎 | `07-development-roadmap.md:21` |
| 冻结区 | `layer5_execution/` 零 diff（CI 强制） | `CLAUDE.md` |
| 下单边界 | 下单调用只能在执行层或签字例外文件中出现 | `governance/checks/security_boundary.py:18-25` |
| 类比先例 | 双腿 delta 中性结构与冻结的单腿执行脊柱不兼容，因此不做 | `docs/adr/0305-no-delta-neutral-arbitrage.md` |
| 方法论图谱 | 做市（Avellaneda-Stoikov）为 ABSENT | `docs/system-knowledge/QUANT-METHODOLOGY-CATALOG.md:220` |

【推断】做市需要同时突破以上七条中的至少六条。这已经不是"加一个策略"，而是重新定义产品。

---

## 6. 做市方向比较

| 方向 | 边际来源 | 本仓库数据给出的证据 | 延迟要求 | 与 SigForge 的契合 | 判断 |
|---|---|---|---|---|---|
| 传统对称做市 | 价差 | 26/28 币半价差 < maker 费；两种口径净值几乎全负 | 中到高 | 低 | 不可行 |
| 库存感知（A-S / GLFT） | 价差 + 降低库存方差 | 模型的"成交与价格无关"假设被数据否定；库存控制只改方差，不改均值 | 中到高 | 中（模型可审计、可预注册） | 单独使用不可行 |
| **预测驱动 + 库存约束** | 用秒级信号躲开有毒流，再用 GLFT 控库存 | 目前没有秒级有效信号；1 秒分辨率下盘口不平衡无效 | 高 | **最高**：唯一能发挥 SigForge "严格验证预测"长处的方向 | 方向上最合适；前提缺失，暂不可行 |
| 跨所做市（XEMM） | 跨场所价差与领先滞后 | 无（只有 Binance 交易，另有 Bybit 爆仓数据） | 高 | 低（Multi Venue 属于非目标；双腿与 ADR-0305 同类） | 不考虑 |
| 大 tick 排队做市 | 一个 tick 的价差 | ADA / ATOM 只在"永远队首"口径下为正 | 极高（延迟竞赛） | 最低 | 不可行 |
| 网格 | 震荡行情的均值回归 | 未测；趋势中亏损无上限 | 低 | 低（不是做市；也不是认证过的 alpha） | 不考虑 |
| maker 优先执行（不是做市） | 节省 taker 费、赚部分半价差 | 严格口径下被动成交的逆向选择约 1–2 bps，可能小于节省的 3 bps 费用加半价差；未成交的机会成本未测 | 低 | **高**：降低高换手策略的真实成本 | **值得研究**（第 7.2 节） |

---

## 7. 推荐的技术路线与架构（问题 5）

### 7.1 决定

**不把做市作为 SigForge 的新策略方向（当前）。** 保持其"非目标"地位，并把本报告作为下次复审的证据基线。

### 7.2 现在就可以做的两件事（只读研究，不碰冻结区，约 1–3 人日）

**A. 实盘成交的 markout 诊断（约 1 人日，实验交易器主网开始后优先）**
- 对每笔真实成交，用 `stream_1s.db` 计算到达时的半价差，以及 1 / 10 / 60 / 300 秒 markout。
- `execution_fills` 表已有 `arrival_bbo_observation_id`、`arrival_bbo_received_at`、`arrival_slippage_bps` 字段【FACT】，可以沿用这套口径。
- 输出属于执行诊断，不进入经济真相。用途是给分层认证（`cert-v2`）的成本真实性层提供实测成本：该层规定，没有实测成本时按保守模型 17 bps 计并标记为"假设成本"，只允许进入小额实盘第 1 级、不允许加资金；实盘分级还要求"实测成本落在成本模型的 90% 区间内"（`docs/governance/2026-11-04-certification-standard-redesign-proposal.md` §5 C1、D）。17 bps 在这里是被替换的回退值，不是门槛。

**B. maker 优先执行的成本研究（约 2–3 人日）**
- 依据【FACT】：22 bps 已不再是研究门槛或认证门槛（研究门槛改为 CI 下限 > 0 与 Sharpe > 1.0，HG-GATE-1103 / 1104；认证改为分层标准 `cert-v2`；22 只作为没有实测成本时的逐笔门槛回退值 17 + 5）。但成本仍然按 `2 × 17 bps × 换手` 从每期收益中扣除（例如 `layer7_evolution/research/low_vol_unit.py:31, 51`），其中 10 bps 是 taker 手续费（OI-06）。所以它不再是治理障碍，而是高换手策略的真实经济成本：对每周调仓一次的低波动组合影响很小（2026-11-05 实算：每次调仓单边成交约为总名义的 31%，一年约 16 倍总名义，按每单位成交 5.66 bps 计，成本约为每年总名义的 0.9%；初稿写的"换手约 3%"是研究单元每期平均换手，已更正），对 1h–4h 级别的策略仍然决定盈亏。
- 方法：用已有的 `quote_paper_simulator.py`（支持限价单与 TTL），在 H-LOWVOL-1W 的调仓和将来的 1h–4h 候选上，比较三种执行：市价；最优价 post-only + TTL 10 / 30 / 60 秒后转市价；最优价 post-only + TTL 后放弃。报告手续费、价差、逆向选择、未成交的机会成本，并同时给出严格与乐观两个成交口径。
- 产出是一个有来源的、按标的与规模区分的"被动执行成本"估计，可作为成本真实性层的实测成本来源。已冻结单元锁内的 17 bps 不改；新单元是否采用实测成本由所有者决定；`PRODUCTION_MIN_EDGE_BPS = 22` 字面量不变。
- 如果结论是正的，下一步是把 post-only + TTL + 回退市价作为**执行算法**加入执行层（需要对冻结区具体路径的明确授权）。这也是将来任何做市都必须先有的第一块积木，所以这条路线不会浪费投入。

### 7.3 重新评估做市的触发条件（需要全部满足）

1. 至少出现一个前瞻 PASS 或认证候选，07 路线中的执行层冻结解除；
2. 目标场所的 maker 费率经账户查询确认 ≤ 0（例如 `GET /fapi/v1/commissionRate` 查得 USDC 本位永续 0%）；
3. 有常开主机，部署在交易所同区域，实测下单往返进入十毫秒量级（具体目标需要用队列模型反推）；
4. 有预注册的报价假设，在经 demo 成交校准过的队列 / 延迟模型下，扣费后净 markout 的置信下限 > 0；
5. 所有者签发新的产品章程，并修订 ADR-0011 的适用范围。

### 7.4 若触发：目标架构

```
研究侧（复用现有治理）                         执行侧（新的独立平面，不经过 TradeIntent / 生产执行授权）
──────────────────────                        ─────────────────────────────────────────
报价假设预注册 + 锁                             报价授权包（所有者签字的机器可读范围：
  │                                              标的、库存上限、单笔上限、报价速率、
L2/L3 采集（常开主机）                            日亏损、价带、有效期、approved_by）
  │                                              │ 每个循环都重新校验（沿用实验交易器样板）
队列 / 延迟模型（hftbacktest 作为外部工具，       ▼
  输出只作发现层输入）                          报价引擎（GLFT 库存控制 + alpha 偏移挂钩 + 守卫）
  │                                              │ 每边最坏敞口（含挂单）检查，post-only，
前瞻模拟报价（扩展 quote_fill_model 到 L2）       │ 按价格阈值重挂
  │                                              ▼
一次性评估 → 认证分层                            订单管理（在途跟踪、撤改、部分成交、限频）
  （统计真实性 / 经济意义 / 成本真实性 /           │
    实盘分级：资金跟着实盘证据走）                ▼
  │                                            交易所网关（WebSocket 下单 + 用户数据流 +
  └──────── 经济真相：报价会话样本 ◄──────────     countdownCancelAll 看门狗）
                                                 │
                                               执行真相：由用户数据流事件溯源，
                                               复用 Kill Switch / Flatten / 安全状态机
```

**设计要点**：
- 授权粒度从"每个决策"改为"每个报价会话的风险包络"。这是新的治理概念，需要人工闸门决定，不能复用生产执行授权（D7）的 1:1 语义。
- 执行侧是独立进程、独立 profile 与数据库，不进入分析与合议路径；与现有生产链共享的只有安全状态机与真相对账的原则。
- 经济单位是"报价会话样本"，与"仓位生命周期样本"并列，来源字段沿用"真实 / 模拟 / 历史重建"的区分。
- 做市只在单场所、单标的、逐仓、小额范围内起步，资金按"实盘分级"规则逐级放大。

**工程成本估算**【推断】：

| 工作 | 人日 |
|---|---|
| 常开主机与运维（含监控、告警、时钟） | 3–5 |
| L2 订单簿重建 + 用户数据流 + WebSocket 下单 | 8–12 |
| 交易所适配器扩展（GTX、批量 / 改单、看门狗、费率查询；冻结区） | 3–5 |
| 订单管理（在途跟踪、撤改、部分成交、限频） | 10–15 |
| 报价引擎（GLFT + 偏移挂钩 + 守卫） | 5–8 |
| 队列 / 延迟模拟与 demo 成交校准 | 10–15 |
| 报价授权包、治理检查、看门狗 | 5–8 |
| 报价会话经济样本与评估函数 | 5–8 |
| demo 浸泡与对账（日历时间另计） | 5–10 |
| **合计** | **约 55–85 人日（3–4 人月）**，另有持续运维 |

---

## 8. 是否值得引入，以及优先级（问题 6）

**不值得（当前）。** 理由按分量排序：

1. **经济上不成立**【FACT + 推断】：VIP 0 费率下，26/28 个币的半价差小于 maker 费；剩下两个大 tick 币只在"永远队首"的口径下勉强为正。约 450 ms 的延迟意味着 SigForge 处于队尾。按 120 USDT 的规模，即使假设最好的情形，年收益也在百 USDT 量级。
2. **没有可用的优势**：做市里唯一与 SigForge 长处匹配的是"预测驱动"，但它需要秒级有效信号，SigForge 目前没有，而且在现有数据粒度和延迟下也验证不了。
3. **与已成文的边界冲突**：产品非目标、ADR-0011、冻结区、下单边界、当前路线的冻结清单（第 5.2 节）。
4. **挤占 MVP**：未来三个月的关键事件是在途单元的单次评估（HAR 波动率评估 2026-11-24 起；其他单元在 11 月至 2027-01 陆续到期）、实验交易器主网首轮调仓（范围有效至 2026-12-04）、无证据模块归档（OI-27 结论 2026-11-13）。做市需要 3–4 人月和至少五个人工闸门（新章程、新授权概念、冻结区授权、费率查询、主机），会和这些事项争夺同一位所有者的时间。

**优先级**：

| 事项 | 优先级 | 时机 |
|---|---|---|
| 实盘成交 markout 诊断（7.2 A） | 中高 | 实验交易器主网首轮调仓之后 |
| maker 优先执行成本研究（7.2 B） | 中 | 排在路线阶段 A（DP-1 至 DP-4）之后，可与阶段 B 并行 |
| 执行层加入 post-only + TTL 执行算法 | 低，有条件 | 7.2 B 结论为正，且执行层冻结解除 |
| 做市 | 最低 | 第 7.3 节触发条件全部满足 |

---

## 9. 不确定性（UNKNOWN）

- ~~USDC 本位永续 maker 0% 优惠在 2026-11 是否仍然有效~~：2026-11-05 已核实为有效（§2.4）；优惠何时结束仍然未知。
- 主网（而非模拟环境）的下单与回报延迟分布。
- 真实排队位置对成交与 markout 的影响（没有 L2 序列与 L3 数据）。
- USDC 本位订单簿的价差、深度与竞争程度。
- 1 秒聚合与秒覆盖率 33%–50% 带来的样本偏差（只覆盖笔记本醒着的时段）。
- Binance 做市商计划当前的分档、门槛与返佣数值。
- Binance 批量下单条数、订单限频等接口上限的当前值。
- Hummingbot Avellaneda 实现中 `vol` 的量纲。

---

## 附录 A：证据索引

| 主题 | 位置 |
|---|---|
| 交易所接口协议 | `src/sigforge/layer5_execution/exchange/base.py` |
| 下单参数（无 GTX / TIF） | `src/sigforge/layer5_execution/exchange/binance.py:361-404` |
| 轮询式成交流 | `src/sigforge/layer5_execution/exchange/binance.py:658-665` |
| 成交价与手续费解析 | `src/sigforge/layer5_execution/exchange/binance.py:508` |
| 算法单命名空间 | `src/sigforge/layer5_execution/exchange/binance.py:478` |
| OMS 单意图执行 | `src/sigforge/layer5_execution/oms.py:556-700` |
| OMS 撤单只用于保护单清理 | `src/sigforge/layer5_execution/oms.py:993` |
| 订单状态机 | `src/sigforge/contracts/order_lifecycle.py` |
| 意图类型与入场 / 离场规格 | `src/sigforge/contracts/intent.py:19-51` |
| 生产执行授权 attempt_cap | `src/sigforge/contracts/production_execution_authorization.py:124` |
| 运行时周期循环 | `src/sigforge/application/trading_runtime.py:236, 294, 489, 736` |
| 实验交易器（只发市价单、STOP 文件） | `src/sigforge/application/experimental_live.py:218-220, 378-383` |
| 实验交易器范围 | `docs/governance/2026-11-04-experimental-live-exception.json` / `.md` |
| 主网人工确认与自动平仓 | `scripts/ops/experimental_trader.py:105-141, 200-208` |
| 下单边界检查 | `src/sigforge/governance/checks/security_boundary.py:13-25` |
| 被动成交模型 | `src/sigforge/application/quote_fill_model.py` |
| FakeExchange 立即成交 | `src/sigforge/layer5_execution/exchange/fake.py:170` |
| 按秒聚合与代理注释 | `src/sigforge/layer1_data/stream_accumulation.py:1-33` |
| diffDepth 丢最旧 | `src/sigforge/layer1_data/sources/orderbook/binance_ws.py:88-91` |
| 经济样本单位 | `src/sigforge/contracts/economic_sample.py:38-66` |
| 策略决策合同 | `src/sigforge/application/strategy_engine/contract.py:147` |
| 成本假设与实测 | `docs/refactor/OPEN-ISSUES.md`（OI-06）、`data/research/execution_cost_20261103.json` |
| 全系统审计 | `docs/refactor/2026-10-24-system-audit-and-evolution-plan.md` |
| 产品非目标 | `docs/architecture/Production_Architecture_Specification.md:433-449` |
| 借鉴政策 | `docs/adr/0011-benchmark-policy.md` |
| 平台对标与路线 | `docs/research/global-quant-platform-benchmark/02, 05, 07` |
| 生产链成交记录 | `data/{.,small_live,soak_demo}/sigforge.db` 的 `execution_fills` / `oms_orders`（只读查询） |
| 实验交易器记录 | `data/experimental_live/demo/ledger.jsonl`、`status.json` |
| 采集器健康 | `data/market_streams/heartbeat.json` |
| 计划任务 | `Get-ScheduledTask SigForge*`（只读查询，2026-11-05 10:0x 本地时间） |

## 附录 B：markout 研究的复现

脚本未提交到仓库（研究过程产物），核心逻辑如下。只读打开数据库：`sqlite3.connect("file:...?mode=ro", uri=True)`。

```python
# 参数：每 5 秒采样，挂单 10 秒，markout 1/10/60/300 秒，maker 2 bps
# 每个币：按秒补齐索引，报价最多前向填充 3 秒，mid = (bid + ask) / 2
for dist in ("touch", 1, 2, 3, 5, 8, 12, 20):            # 离中间价 bps
    for side in ("buy", "sell"):
        p = bid[t] if dist == "touch" else min(bid[t], mid[t] * (1 - dist / 1e4))   # 卖单对称
        # 成交：t+1..t+10 秒内第一次 low < p（严格）或 low <= p（乐观）；卖单用 high
        tau = first_second_where_trade_through(p, t + 1, t + 10)
        edge_h = (mid[tau + h] - p) / p * 1e4                # 卖单取反
        net_h = edge_h - 2.0
```

运行方式：`python -I mm_markout.py data/market_streams/stream_1s.db out.json`。乐观口径只把比较符从 `<` / `>` 换成 `<=` / `>=`。盘口不平衡检查按 `bid_qty / (bid_qty + ask_qty)` 在挂单时刻分组。在本机上，三个脚本合计运行约 10 分钟。

## 附录 C：参考资料

- Hummingbot：<https://github.com/hummingbot/hummingbot>（`v2.17.0` / `9af100d`）；`hummingbot/strategy/avellaneda_market_making/avellaneda_market_making.pyx`；`hummingbot/strategy/__utils__/trailing_indicators/trading_intensity.pyx`；`hummingbot/strategy_v2/controllers/market_making_controller_base.py`；`controllers/market_making/`；`hummingbot/strategy_v2/executors/`。
- hftbacktest：<https://github.com/nkaz001/hftbacktest>（`5f3ec40`）；文档 <https://hftbacktest.readthedocs.io/en/latest/>。
- NautilusTrader：<https://github.com/nautechsystems/nautilus_trader>（`develop` / `0e61f6c`）；`crates/trading/src/examples/strategies/composite_market_maker/README.md`、`grid_mm`。
- Binance USDⓈ-M 费率说明：<https://www.binance.com/support/faq/360033544231>。
- Binance USDC 本位永续限时费率（2025-12-10）：<https://www.binance.com/en/support/announcement/03180947641b414ebcb9a6c407fe80e2>。
- Binance 合约做市商计划：<https://www.binance.com/en/support/articles/360036035071>。
- Binance 衍生品 API 变更日志：<https://developers.binance.com/docs/derivatives/change-log>。
- 文献（卷期页码凭记忆，以原文为准）：
  - Avellaneda & Stoikov (2008), *High-frequency trading in a limit order book*, Quantitative Finance 8(3)；
  - Guéant, Lehalle & Fernandez-Tapia (2013), *Dealing with the inventory risk*, Mathematics and Financial Economics 7(4)；
  - Guéant (2016), *The Financial Mathematics of Market Liquidity*；
  - Cartea, Jaimungal & Penalva (2015), *Algorithmic and High-Frequency Trading*；
  - Stoikov (2018), *The micro-price*, Quantitative Finance 18(12)；
  - Cont, Kukanov & Stoikov (2014), *The Price Impact of Order Book Events*, Journal of Financial Econometrics 12(1)；
  - Gould & Bonart (2016), *Queue imbalance as a one-tick-ahead price predictor*；
  - Glosten & Milgrom (1985)；Kyle (1985)；Ho & Stoll (1981)。

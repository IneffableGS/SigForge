# 研究实验室与模型 / 策略引擎：真实性审查与工作流改造（2026-11-10）

所有者要求（2026-11-10）：重点审查并完善“研究与假设实验室”和“模型与算力引擎”两个页面，使它们服务于完整的量化工作流：研究发现机会 → 实验验证假设 → 模型评估 → 生成策略 → 策略决策 → 风险控制 → 自动下单与调仓 → 执行反馈与持续评估；补齐交易机器人能力的展示，参考 Binance 交易机器人，但不虚构交易能力、不越过授权边界。

本文记录审查结论（FACT / 推断 / UNKNOWN 分开写）、借鉴取舍、改造后的信息架构和接口改动。

## 1. 结论摘要

- 两页原有的数据大多是真实的，并且已经按“缺失显示 --”的规则处理过；但有 4 处空壳或失实的展示（第 2 节），已删除或改写。
- 更大的问题是**信息架构与实际能力错位**：系统里唯一真正在自动交易的是实验交易器（S1 周度多空组合、S4 事件策略、S2 将于 2026-11-16 在主网启动），它就是 SigForge 的“交易机器人”，但它只出现在“交易台 → 实验交易”的日志式页面里；研究页和模型页都没有把“研究证据 → 策略 → 运行状态 → 反馈”连起来。
- 改造：研究实验室新增默认子页“研究流水线”；“模型与算力引擎”改名“模型与策略引擎”，分为“策略运行台”“模型评估”“执行通道与风控”三个子页。只新增了两个只读接口的**增量字段**，没有新路由、没有写操作。

## 2. 真实性审查发现

| # | 位置 | 发现（FACT） | 处理 |
|---|---|---|---|
| 1 | 模型页“策略生命周期”面板 | 读取 `baseline_net_edge_bps`、`current_realized_edge_bps`、`consecutive_sub_threshold_observations` 等字段，后端 `bridge_lifecycle.decay_tracker` 固定返回 `null`；“PSI > 0.25 告警”标签对应的 `drift_metrics` 固定为空（后端注明“没有 KS/PSI 漂移监控”）；文案声称“监控数据/特征漂移（PSI/KS）”。且与研究页“策略生命周期”重复 | 删除该面板与 `models.lc` 文案；生命周期只保留在研究页（那里的字段与后端一致） |
| 2 | 研究页“市场雷达”的新闻情报面板 | `SigForgeContext` 里 `const [news] = useState([])` 从未赋值，分类按钮（ETF / 宏观 / 监管）没有数据来源 | 删除面板、`news` 状态、`NewsItem` 类型与 `radar.news` 文案 |
| 3 | `SigForgeContext.evaluateClaimGate` | 没有调用方，只会请求固定返回 501 的 `POST /api/research/claim-evaluate` | 删除 |
| 4 | 证据页“研究可信度”面板 | 标题宣称“Purged Walk-Forward 与过拟合防护”，三列里一列固定 NOT_WIRED | 标题改为实际内容（账本证据链与 DSR 门槛），NOT_WIRED 列改为一行说明并链接到“尚未接通的环节” |
| 5 | 模型页内嵌研究 Copilot | 依赖 `sigforge.intelligence.llm_client`，属于证据冻结模块；它只起草待审假设 | 移到研究页“策略生命周期”子页（草稿所在处），不再出现在模型评估页 |
| 6 | :3001 研究界面的模型页 | :8001 分析后端自 2026-11-09 16:08 起未重启，`/api/models` 返回旧桩 `not-wired`、`/api/models/evaluations` 为 404 | 部署问题，不是代码问题：需要所有者重启 :8001（见第 8 节） |
| 7 | 研究页“市场状态看板” | 使用 `RegimeEngineV3`（证据冻结清单内），页面已注明“仅作研究参考，不构成交易意图” | 保留，记录在案（第 8 节） |

## 3. 交易能力盘点（2026-11-10）

FACT 来自代码与运行数据；“推断”单独标出。

| 能力 | 状态 | 依据 |
|---|---|---|
| 周期再平衡（目标组合 → 差额 → 先减后增 → 市价单） | 已具备，在跑 | `application/experimental_live.py` `plan_rebalance` / `execute_plan`；计划任务每周一 08:45（demo 与 mainnet） |
| 多策略同账户、按策略归因与停止线 | 已具备 | `application/sleeves.py`；范围文件 `sleeves` |
| 事件策略（新永续上线做空 21 天 + 对冲） | 已具备，在跑（主网） | `application/event_sleeve.py`；每日 09:15 |
| 周内退出（S1 空头腿 2σ 止损 / 止盈） | 部分：只有这一条规则 | `application/leg_exits.py`；主网为交易所条件单（`/fapi/v1/algoOrder`，closePosition） |
| 账户累计止损、STOP、无人值守熔断、范围到期平仓 | 已具备 | `scripts/ops/experimental_trader.py` monitor / flatten；`STOP_UNATTENDED` |
| 订单状态与成交回报 | 已具备 | `ledger.jsonl`（FILLED / ERROR / SKIPPED / 交易所状态）；`application/account_event_stream.py` |
| 生产链路（`POST /trade`）：准入链（决策→意图适配器 / 意图闸门 / 执行权限，C06/C07/C08）、生产执行授权（D7）、OMS、SL/TP、对账 | 具备，但没有已授权策略 | 生产策略注册表 `records: []`；serve-trading 不跑策略循环；有效授权 0 |
| Kill Switch（SafetyStateMachine） | 只覆盖生产链路 | `experimental_live.py:592` 只认 `STOP` 文件；`experimental_trader.py` 不引用 KillSwitch |
| TWAP / VP 拆单、改单 | 未实现 | 全库无实现；实验交易器只发 MARKET 单 |
| 按偏离阈值再平衡、网格、DCA | 未实现 | — |
| 浏览器下单 | 设计上不提供 | 浏览器下单路由固定 403 |
| 方向预测模型准入 | 没有合格模型 | `ensemble.direction_qualified = []` |
| HAR 波动率接入仓位 | 评估阶段 | `vol_model_eval_*` 的 `kind` 写明 not wired into sizing |
| 漂移监控（KS / PSI） | 不存在 | `bridge_lifecycle` 注明 |
| walk-forward、声明闸门的网页接口 | 501 | `bridge_research` |

推断：运行中的策略都是签字范围里的冻结规则，不读取任何预测模型；模型评估目前不进入任何下单路径。

## 4. Binance 交易机器人：形态与取舍

调研来源以 Binance 官方 FAQ / Support 为主（2026-11-10 网络调研；部分官方页较旧，具体数值以 App 为准）：

- Trading Bots 总览：https://www.binance.com/en/support/faq/f0c2bd5bc16c40b9998d22549e91cd1c
- Spot Grid：https://www.binance.com/en/support/faq/d5f441e8ab544a5b98241e00efb3a4ab
- Futures Grid：https://www.binance.com/en-IN/support/faq/f4c453bab89648beb722aa26634120c3
- Rebalancing Bot：https://www.binance.com/en/support/faq/what-is-rebalancing-bot-and-frequently-asked-questions-29bbbd2e7fc24085be7a8a7d02779457
- Spot DCA：https://www.binance.com/en/support/faq/797f6e465186474fac2add2f7ce0474a
- Funding Rate Arbitrage：https://www.binance.com/en/support/faq/detail/f330e17d6fc04679b9b21d6f9350e787
- Algo Orders（TWAP / VP）：https://www.binance.com/en/support/faq/detail/91d7e7d0633846adb0ef9020037cc391

主要类型（官方）：现货 / 合约网格（区间内挂单，成交后在相邻格反向挂单，出区间暂停）；再平衡机器人（2–10 个币按目标占比，按偏离阈值 0.5%–50% 或固定间隔 30 分钟–28 天触发，Limit IOC 下单）；DCA（价格偏离后分批加仓，到止盈平仓；官方条款提示可能永久亏损）；资金费率套利（现货 + 永续对冲收资金费）；TWAP / VP 算法单（按时间或成交量占比分片，越过限价暂停，到期可能部分成交）。

生命周期（官方）：创建（参数、投入、可选触发价 / 止盈止损）→ 运行（总收益 = 网格收益 + 浮动盈亏，APR 按运行时长年化）→ 修改（合约网格改参后锁 10 分钟）→ 终止（撤销全部挂单，持仓按“停止时卖出 / 保留”开关处理）。另有 AI 参数（按近 7 / 30 / 180 天行情推导）与策略广场复制。

借鉴（已落在“策略运行台”）：

1. 每个策略一张“运行状态”行：资金、停止线、级别、虚拟归因、当前敞口、最近记账；收益拆分只显示真实成交推出的数，按策略的拆分标明是虚拟归因估算。
2. 终止方式显式化：把 STOP、累计止损、策略停止线、无人值守熔断、STOP_S4、范围到期逐条列出触发、效果与此刻状态；平仓命令给出原文，由所有者在终端执行。
3. 再平衡的触发方式写清：SigForge 只有周期触发，没有阈值触发。
4. 能力对照表：每项标“已具备 / 部分具备 / 未实现 / 设计上不提供”，并给出依据文件。

不借鉴（理由写在能力对照表里）：一键 AI 参数与复制机器人（参数必须预注册并由人批准；LLM 组件在证据冻结中）；DCA（越跌越加与停止线冲突）；页面上启停与运行中改参（浏览器不下单；参数只在签字范围文件里改）；网格与杠杆网格（没有证据）。TWAP 拆单与阈值再平衡只记为“未实现”：按证据冻结决定，新增执行能力要先有需要它的预注册假设。

## 5. 改造后的信息架构

研究与假设实验室（`#/research`），子页按工作流排序：

1. **研究流水线**（新，默认）：一屏读完整条链。7 段（发现机会、候选待决、预注册与前瞻、确认性检验、认证、孵化、执行反馈），每段给出真实计数、来源接口和下一步去处；两个出口写明（认证候选 → 生产链路；孵化策略 → 资金阶梯）。“策略谱系”把签字范围里的每个策略按规则编号精确匹配到前瞻单元、确认性检验和证据文件，并列出主网 / 模拟盘的级别与阶梯判定。“尚未接通的环节”列出 8 个链上存在但未接通的部分及后端此刻的报告。
2. 研究筛选、Alpha 验证与证据、策略生命周期（含研究 Copilot）、交易归因、量化核心论文库、市场状态雷达（去掉空新闻面板）。

模型与策略引擎（`#/models`，原“模型与算力引擎”）：

1. **策略运行台**（新，默认）：实验交易器的策略。读数条（账户累计盈亏与停止线、在册策略、最近调仓、监控、无人值守），策略行（规则、类型、预期、证据、风控参数、资金阶梯条件与实测成本、状态），自动化运行机制（6 步，每步给登记的计划与后端读到的最近一次运行），停止与平仓，与 Binance 机器人的能力对照。订单、成交与调仓明细仍在“交易台 → 实验交易”，从读数条右端跳转。
2. **模型评估**：原模型页的注册表与评估证据，去掉重复的生命周期面板和 Copilot，加一句“在册策略不读取这些模型”的说明。
3. **执行通道与风控**（新）：实验交易器、生产链路、受控模拟三条通道的订单来源、风控数字（读自签字范围与风控配置）、人工批准方式与此刻状态；写明 Kill Switch 不覆盖实验交易器。

所有新页面只读：没有下单、批准、启停或修改风险的控件。

## 6. 接口改动（只增字段，无新路由）

- `GET /api/experimental/{env}/strategies`：每个策略增加 `kind`（`weekly_book` / `event`）、`environments`、`evidence`、`expectation`（`weekly_return` / `weekly_std` / `event_return` / `event_std` / `source`）、`gross_cap_usdt`、`max_gross_usdt`、`target_annual_vol`、`risk_multiplier`、`excluded_symbols`、`requires_demo_promotable`、`exits`、`event`（不含所有者的资金记录 `funded`）；顶层增加 `ladder_generated_at`。全部照抄签字范围文件与 `ladder_report.json`，缺失为 `null`。
- `GET /api/experimental/overview`：`scope` 增加无人值守包络字段（`mainnet_unattended`、`max_run_notional_usdt`、`max_run_orders`、`max_price_deviation`、`consecutive_failure_limit`、`monitor_max_age_minutes`、`warning_loss_usdt`、`plan_ttl_minutes` 等）；每个账户增加 `stop_unattended_file`、`stop_s4_file`、`monitor_health`。

两条路由都需要 API key，不在 `api_get_probe.json` 的形状快照里；`api_routes.json` 不变。

## 7. 验证

- 后端：`tests/test_bridge_experimental.py` 新增 2 个用例，13 个通过；`tests/characterization` 全部通过（含前端调用与后端路由的契约、前端治理诚实性守护）。
- 前端：`tsc --noEmit` 通过；vitest 233 个通过（新增 `strategyDesk.test.ts` 12 个、`researchFlow.test.ts` 8 个，`routes.test.ts` 更新默认子页）。
- 浏览器：临时后端 :8011（独立数据目录，只放 `data/` 的只读副本）+ 临时前端 :3011，逐页核对研究流水线、策略运行台、模型评估、执行通道与风控、证据页、雷达页；1440 与 390 宽度下无横向溢出。没有重启 :8000 / :8001。

## 8. 待所有者决定 / 后续

1. **实验交易器是否服从 Kill Switch**：目前页头 Kill Switch 停不了实验交易器（只认 `STOP` 文件）。让它也读 SafetyStateMachine 会改变实盘行为，需要所有者决定，并可能需要修订签字范围。
2. **重启 :8000 与 :8001**：新字段在重启前不可见；:8001 目前连 `/api/models/evaluations` 都没有。重启由所有者决定。
3. `CLAUDE.md` 的例外条款仍引用 2026-11-04 的范围文件；代码（`experimental_live.SCOPE_PATH`）使用的是取代它的 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`。CLAUDE.md 需要跟着更新。
4. 研究页“市场状态看板”使用证据冻结中的 `RegimeEngineV3`；到期判定时一并处理。
5. 阈值再平衡、TWAP 拆单：只有在出现需要它们的预注册假设时再做。

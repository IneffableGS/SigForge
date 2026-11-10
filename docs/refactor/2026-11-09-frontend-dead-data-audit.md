# 前端死数据与前后端未连接审查（2026-11-09）

> 范围：`frontend/` 全部页面组件、hooks 与 i18n 文案，以及它们调用的 `/api` 路由。
> 方法：4 个只读审查分组并行（交易驾驶舱与行情、执行与决策合议、研究工作台、模型/治理/设置），逐个读取被调用路由的后端处理函数并对比字段，在线 GET 真实返回核对（未访问 `/api/binance/*`，未发任何写请求）。主审抽查 9 条高优先级发现，全部属实。
> 结论标记：除注明"推断"外均为 FACT（代码或真实返回已核对）。本文只记录问题，未做任何修改。
> 更正与修复状态（2026-11-10）：第二节"交易与执行"中关于 $5,000 上限和持仓上限 3 的两条原判断有误，已在原行更正；该小节 12 条已全部修复（前端加一条只读路由 `GET /api/execution/risk-limits`）。第三节的 `useExecutionDesk.ts:361-370`、`UniverseScannerView.tsx:470-474` 与第四节的 `portfolioEnginePassed:true`、"未认证显示 0 持仓"随同修复。其余条目未动。
> 本会话已修复、不再列入：页头状态行、研究证据页（声明闸门、数据集记录、证据表、可信度、cert-v2 卡片）、评分卡与合议的写死种子、扫描页的扫描报告、各页 22 / 18.1 bps 旧文案。

## 一、总览

| 严重度 | 含义 | 条数 |
|---|---|---|
| 高 | 误导性数字，或与交易 / 安全 / 凭据有关 | 23 |
| 中 | 区块或按钮永远没有数据、点了没用，或静默失败 | 33 |
| 低 | 文案、精度、单位等 | 约 20（第四节按类合并摘要） |

条数按本文列出的条目计；同一问题出现在多个文件时合并为一条（例如"HOLD 时仍可起草"覆盖驾驶舱、合议页、控制台三处）。

后端显式未接线（固定 501）的路由共 15 个；前端仍为其中多数保留了可点击的按钮或整块面板：
`POST /api/lifecycle/decay-record`、`POST /api/lifecycle/recommendations/approve`、`GET /api/baseline/verify`、`GET /api/simulation/research-feedback`、`POST /api/simulation/reconcile`、`POST /api/research/walk-forward`、`POST /api/research/certify-candidate`、`POST /api/infra/unified/train`、`POST /api/models/benchmark/run`、`POST /api/models/ai-assist`、`POST /api/models/compare`、`POST /api/models/experiments`、`POST /api/research/claim-evaluate`、`GET /api/simulation/four-truths`、`GET /api/infra/jobs`（以及 `/api/infra/artifacts`、`/api/infra/workers/status`）。

## 二、高优先级（23）

### 交易与执行（与下单、仓位、风控直接相关）

| 位置 | 问题 | 证据 | 建议 |
|---|---|---|---|
| `App.tsx:86-103,237-256`；`DecisionCouncil.tsx:111-129`；`CommandConsole.tsx:71-73` | 后端结论为 HOLD（`executionIntent=null`）时，驾驶舱 / 合议页 / 控制台仍能起草 BUY 或 SELL：方向来自前端规则（分数阈值 → 席位权重 → 默认 BUY） | `bridge_pipeline.py:438-446,496-497` | 只在后端给出 `executionIntent.side` 时允许起草 |
| `useMarketFeed.ts:47` → `SigForgeContext.tsx:284,427` | 账户权益预设 25000，未登录时仍用它算仓位，并作为 `targetAccountBalance` 发给分析管线和标的池扫描，覆盖后端默认 10000，驱动"预估利润" | 主审已核对 | 权益未知时为空，不发该参数，并禁止起草 |
| `utils/leverageBrackets.ts:32-34` | 默认杠杆预设 37 倍；不在静态表里的交易对显示"Binance 官方最大 50x"，是编造的默认值 | 主审已核对 | 默认 1-2 倍；最大杠杆未知时显示 "--" |
| `useExecutionDesk.ts:382-386`；`ExecutionPanel.tsx:668-680,1079-1084` | 草稿卡上的止损 / 止盈价格是前端按标记价 ±2.5% 推算的，模拟账户根本不下止损止盈单 | `bridge_paper.py` 只接收 symbol / side / qty | 后端没给就显示 "--" |
| `ExecutionPanel.tsx:550-570`；`header.ts` 主网确认弹窗 `live.rule2` | **更正**：原判断"后端没有 5,000 上限"有误——`config/sigforge_risk.yaml` 有 `max_notional_hard_cap_usdt: 5000`，执行风控规则（`risk_rules.py`）实际执行；8% 单仓、3 笔持仓、3 倍杠杆也来自同一文件。真正的问题是前端写死这些数、没说明只作用于实盘链路（模拟账户不执行），且滑块可到 125 倍 | `config/sigforge_risk.yaml`；`layer5_execution/risk/risk_rules.py:40-67` | 已改为从后端读取并注明只作用于实盘链路 |
| `UniverseScannerView.tsx:483-494` | "在 OMS 交易"先切交易对、紧接着起草，起草函数拿到的仍是切换前的交易对和标记价 → 意图起草到上一个交易对 | 主审已核对 | 把交易对作为参数传给 `generateTradeIntent` |
| `useMarketFeed.ts:70-114` | 行情接口返回空数据加 `error`（如被限频时）时，旧价格、标记价、资金费率继续显示，看起来像实时；起草也用这个旧标记价 | `frontend_bridge.py:247-249` | 记录行情时间和错误，过期显示为过期或空 |
| `useMarketFeed.ts:84,168` | 缺少溢价指数时，用最新价或 K 线收盘价冒充"标记价"，并用于起草 | 后端给的是 `markPrice:null` 加 `premiumIndexError` | 保持为空 |
| `useExecutionDesk.ts:258-275` | 主网持仓的标记价 / 杠杆为空时，显示为规模 $0、盈亏 0.00%，开仓时间被设成当前时间 | `binance_account_readonly.py:229-231` | 用空值，表格显示 "--" |
| `ControlledSimulationView.tsx:101-121,653` | 生产执行授权只按本地时间窗显示"有效"，忽略后端的 `state`（可能是 `INVALID:…`）和尝试次数是否用完 | `bridge_governance.py:67-95` | 显示后端 `state` 和已用 / 上限 |
| `council.ts`、`pipeline.ts` 文案 | 写着"已符合交易所过滤规则""MIN_NOTIONAL: PASSED""合规意图"，后端实际返回 `venueFiltersApplied:false`、`minNotionalPassed:null`、`advisory:true` | `bridge_pipeline.py:535-544` | 标注为"建议预览，未经交易所过滤" |
| `App.tsx:269-277`；`app.ts` 持仓文案 | **更正**：上限 3 是后端实盘风控配置（`max_open_positions: 3`），不是前端编的；问题在于前端拿它拦截模拟账户（后端模拟账户没有这条限制）；"PortfolioEngine 空仓"是错的；主网未登录读不到账户时也显示"空仓" | `config/sigforge_risk.yaml`；`useExecutionDesk.ts:277,322` | 去掉 "/3" 和前端拦截，读不到账户时显示"账户不可读" |

### 数据显示错误

| 位置 | 问题 | 证据 | 建议 |
|---|---|---|---|
| `DataLayersView.tsx:78,163` | 资金费率乘了两次 100：0.01% 显示为 +1.00% | 主审已核对（`formatPercent` 内部已 ×100） | 直接传原始费率 |
| `SigForgeContext.tsx:338` → `DecisionCouncil.tsx:610-621` | 每个席位的"工具执行轨迹 … 18ms"是写死的 `latencyMs: 18`；引擎类型标签也是前端编的 | — | 删除或显示后端 `evidence` |

### 研究工作台

| 位置 | 问题 | 证据 | 建议 |
|---|---|---|---|
| `StrategyLifecycleView.tsx:236-277,456-540` | 漂移监控显示"0 个特征、0 个严重漂移"，文案说 KS/PSI 漂移检测在运行；后端明确说没有这个监控（`drift_monitor.available=false`） | `bridge_lifecycle.py:190-194` | 显示"未接线：原因"，去掉 KS/PSI 文案和计数 |
| `StrategyLifecycleView.tsx:147-170` | "防重复证伪检验"只在失败类别为 `COST_FLOOR_EROSION` 时拒绝，而后端从不产生这个类别 → 永远显示绿色"允许" | `layer7_evolution/alpha/lifecycle.py:37-47` | 删除，或接后端的真实检查（`cli/alpha.py:519`） |
| `bridge_lifecycle.py:235`（后端） | 知识库调用 `hypothesis_registry_view(sf)` 没传工作区目录 → 交易运行时下证伪记忆永远为空（台账里实际有 H06/H07 已证伪）；上一条的检验因此也放行 ret_4h | 主审已核对；与之前修复研究路由是同一根因 | 传入 `data_dir=workspace_data_dir(request)` |

### 模型、治理、设置

| 位置 | 问题 | 证据 | 建议 |
|---|---|---|---|
| `AIModelRegistryView.tsx:176-235`；`/api/observability/metrics` | 6 个运行指标永远是 "--"：前端读的字段后端没有；后端返回的是写死的 0 且 `source: not-wired`，违反"种子值返回 null"规则 | `frontend_bridge.py:643-648`；真实值分散在 `/health`、`/api/governance/status` | 改读真实来源，指标路由返回 null |
| `useBackendSnapshot.ts:69,97-99,145` | "后端心跳：正常"在后端挂掉后不会变回异常（所有请求都 `.catch(()=>null)`，置 false 的分支基本到不了）；接口失败后各区块继续显示上次的数据 | 主审已核对 | 每轮按 `hRes?.ok` 设置，失败时标记过期 |
| `SettingsChannelCenter.tsx:56-82,98-115` | 飞书预置为"已启用"，带打码的 webhook 和密钥，像已配置；后端默认其实是关闭和空值；读取 401 时预置值留在页面上 | 主审已核对 | 初始为空 / "--"，显示加载错误 |
| `SettingsChannelCenter.tsx:496-657` | 整个"告警触发与防风暴"区（去重、间隔、各类开关）保存了但不生效：后端 `rules_applied_by_dispatcher: False`，没有任何代码读取这些开关；文案还承诺"5 分钟智能聚合" | `bridge_notifications.py:172` | 标注"仅保存、未生效" |
| `settings.ts:90,110` | "已保存并加密！""加密头信息"：配置（含 SMTP 密码）是明文 JSON 写盘 | 主审已核对（`bridge_notifications.py:226-229`） | 改掉这两处说法 |
| `AuditTrail.tsx`；`audit.ts:13-15` | 标题"系统审计轨迹与 ADR 治理账本——不可篡改"，实际是浏览器内存里最多 100 条、刷新即丢的界面日志；导出后看起来像证据 | `SigForgeContext.tsx:174,195-202` | 改名为"本次会话界面日志"，或接 `/api/observability/logs` |

## 三、中优先级（33）

**永远没有数据或点了没用的区块 / 按钮**
- `ComputeInfraView.tsx:50-79`：整个算力控制台永远空（3 个路由都是 501），错误只进控制台；文案声称"亚毫秒执行""虚拟工作堆配额"等不存在的能力。
- `AIModelRegistryView.tsx:107-130,283-378`：基准测试表永远空，"重新运行"转圈后什么也不发生（501）；引用的 `docs/research/timeseries_benchmark_report.md` 不存在。
- `AIModelRegistryView.tsx:380-647`：模型目录、对比矩阵、实验运行永远空（`/api/models` 按设计返回空，对比接口 501）。
- `AIModelRegistryView.tsx:239-281`：基线封存"校验"永远 501；描述里的 `bun.lock` 不存在。
- `AIModelRegistryView.tsx:684-842`、`StrategyLifecycleView.tsx:373-401`：衰减卡片只渲染永远为空的字段，后端真实给的 `decay_value`、`ic`、`hit_rate`、样本数、阈值、窗口都没显示；推荐卡"规则 / 影响"永远 "--"；"批准"按钮永远 501 且失败无提示，已驳回的草稿也显示批准按钮；后端给的 `approval_path`（`sf alpha approve`）被忽略。
- `StrategyLifecycleView.tsx:138,180,191`：501 的错误读的是 `error` 而不是 `detail`，用户只看到笼统失败；批准请求里写死了 `approver: 'HUMAN_GOVERNOR_OPERATOR'`。
- `StrategyLifecycleView.tsx:244`：HUD"已终止"计数统计的状态后端从不产生，永远 0；DECAYING 不计入任何地方。
- `MarketRadar.tsx:141-205`：新闻区和 5 个分类筛选永远空（`news` 从不赋值，字段名也和后端 NewsItem 不符）；`/api/data-layers` 其实返回了新闻。
- `MarketRadar.tsx:117-132`、`CandleChart.tsx:360-377`：持仓量、24h 变化、24h 爆仓三列永远 "--"，没有任何后端来源。
- `UniverseScannerView.tsx:150-157`：1w、1 个月两个周期按钮后端不支持（422），永远失败。
- `ExecutionPanel.tsx:741-751`：模拟账户 `quotes_available:false` 时批准必然 503，按钮仍像可用。
- `App.tsx:311-316`：主网下"平仓"只写一条审计日志，页面无任何反应。
- `ResearchScreeningView.tsx:169`（后端 `bridge_research.py:652-654`）："已认证候选"计数读的是记录里不存在的 `decision` 键（实际是 `final_state` / `certified_candidate`），也没用规范认证存储 → 永远 0。主审已核对。
- `ResearchScreeningView.tsx:377`："候选"列显示的是筛选行数，周批次显示 10 而实际 `new_candidates` 为空。
- `AlphaScorecardView.tsx:56-101`："登记新假设"只是浏览器本地草稿，却以真实台账行的样子插进"台账 · 只读"的列表（编造的状态切片、作者），刷新即消失；还直接改写了全局状态数组。

**静默失败 / 过期数据当作当前数据**
- `useExecutionDesk.ts:78-87,221-225`：模拟账户状态请求失败后，旧持仓和成交继续显示。
- `ExperimentalTradingView.tsx:190-213`：切换环境后请求失败，旧环境的订单 / 运行 / 成交挂在新环境标签下。
- `BinanceFundingRateWidget.tsx:30-43,194`：接口返回空加错误时，旧费率留在"Binance 实时数据"下。
- `SigForgeContext.tsx:178,404`、`CognitionPipelineModal.tsx:53,148`、`DecisionCouncil.tsx:173`：首次运行前 4 个阶段全显示完成；失败后弹窗仍显示"已完成并验证"，合议页显示"分析管线运行正常"。
- `SigForgeContext.tsx:549`：撤销授权被后端拒绝时，原因（422 `AUTHORIZATION_REVOKE_REJECTED`）丢失。
- `StrategyLifecycleView.tsx:77-95`：列表为空时不显示后端给的 `source/detail`（如 `alpha-decay-monitor:not-wired`）。
- `SettingsChannelCenter.tsx:117-177,186-197`：保存不检查成功与否；测试邮件用的是已保存配置而非表单；401 提示"检查网络"；连通测试在网络错误时编造 `999ms / DEGRADED`，正常时固定写"OPTIMAL (REST)"。
- `SettingsChannelCenter.tsx:268-313`：webhook 地址和签名密钥对投递无效（后端用环境变量里的飞书应用机器人），前端忽略了后端的 `feishu_channel.configured` 和说明。

**字段对不上 / 前端推算冒充后端**
- `SigForgeContext.tsx:345-350`、`App.tsx:191-194`：后端市场状态 `UNKNOWN` 被显示成"趋势"；前端期待的 `FUNDING_ARBITRAGE` 后端从不发送；多空方向被丢弃。
- `SigForgeContext.tsx:308-312,360-364`：立场标签由前端阈值决定，投票数却来自后端方向，二者会矛盾；置信度缺失时显示 0% 而不是 "--"。
- `SigForgeContext.tsx:284`、`App.tsx:221`：分析永远用 1h 周期，与图表所选周期无关。
- `useExecutionDesk.ts:361-370`：后端给出执行意图时，数量和名义来自后端，保证金、比例、杠杆来自前端，卡片数字对不上（管线 fail-closed 时暂不触发）。
- `ControlledSimulationView.tsx:205,461-464,794`：交易对校验放行任意 XXXUSDT，后端只支持 BTCUSDT；"成交偏离 bps"是对着 FakeExchange 固定报价算的。
- `DataLayersView.tsx:75,127-133`：MA20/MA50/RSI14 用最多 10 根 K 线计算，永远 "--"。
- `BinanceFundingRateWidget.tsx:49-97,163`：结算倒计时按固定 00/08/16 UTC 本地计算，"/ 8h"写死，年化按 ×3×365；后端已给 `nextFundingTime`、`countdownMs`、`fundingIntervalHours`，4h / 1h 结算的交易对会算错。
- `CandleChart.tsx:56`、`MarketRadar.tsx:92`、`LightweightKlineChart.tsx:203`：除 DOGE、XRP 外一律保留 1 位小数，低价币显示为 "$0.0"。
- `UniverseScannerView.tsx:470-474`：对其他交易对点"查看推演"，切换交易对会清空分析，弹窗显示"尚无分析"（推断）。
- `scanner.ts` 等：文案说扫描"每个永续合约"，实际前端不传上限，后端只扫 10 个。

## 四、低优先级（约 20，按类摘要）

- 文案漂移：控制台 `sf analyze` 在分析完成前就打印旧立场，`forecast-walkforward`、`ask` 什么也不运行；"4 个自主代理""Chronos2 多周期优势""Risk Sentinel"杠杆理由、"由决策委员会动态定仓"（实为波动档位）等与后端不符；`-2015` 提示用于所有认证失败。
- 精度与单位：K 线成交量是币本位却带 "$"；TradingView 的 1s / 6M / 12M 实际画的是 1 分钟 / 1 个月；行情雷达"8h 资金费率"表头对非 8h 结算的交易对不对，0.00012 高亮阈值无依据。
- 状态标签：图表引擎"微秒渲染""原生信号分解"、TradingView"80+ 画线工具 / Pine Script"（实际不加载指标）、"主网数据源"徽标不随源状态变化。
- 小问题：数据层订单流缺字段时显示 $0 / 均衡；资金费率组件只显示写死的 6 个交易对（后端核心 10 个）；`ExecutionPanel` 未认证显示"0 持仓"；成交记录统一贴当前环境标签；模拟对账 0 条记录显示"平衡：是"；意图对象里写死 `portfolioEnginePassed:true`；文献库 H-TAKER-4H 状态过期（实为已撤回）、详情加载失败无提示；筛选页同批次重复行导致 React key 冲突；告警页"全部 N"计数与文案中的写死日期；Copilot 技能加载失败无提示；评分卡 "(最低 50)" 写死；"晋级要求"按钮只写审计日志。

## 五、检查后确认无问题的部分

交易归因页及 `utils/attribution.ts`；筛选页候选决策流程（错误显示 `detail`）；Copilot 会话与确认流程；告警页字段；市场状态看板（如实显示 `available:false` 及原因）；数据源健康面板；工作流总览引用的脚本与数据库；K 线适配与时间处理；模拟单 / 结算 / 账户持仓字段名；Kill Switch 启用与恢复；主网批准 / 平仓 / 紧急平仓的拒绝路径；实验交易页字段；受控模拟的运行、账本、WAL 字段；扫描报告与单实例。

## 六、建议的修复顺序

1. **交易安全相关**：HOLD 时禁止起草；去掉 25000 权益和 37 倍杠杆预设；止损止盈 / $5,000 上限 / "合规意图"文案；扫描页起草错交易对；过期行情与伪标记价；授权状态以后端为准。
2. **明显错误的数字**：资金费率 ×100 两次；运行指标改读真实来源；心跳状态；设置页预置的飞书配置与"加密"说法；审计轨迹改名。
3. **后端两处小修**：生命周期知识库用工作区目录；"已认证候选"计数改读规范认证存储。
4. **未接线区块统一处理**：算力控制台、基准测试、模型目录、漂移监控、批准按钮、基线校验、新闻区、持仓量列等，统一显示"未接线 + 原因 + 命令行入口"，或整体收起。
5. **静默失败**：统一读取后端 `detail` / `source`，失败时标记过期，不再保留旧数据冒充当前数据。
6. 低优先级文案与精度问题。

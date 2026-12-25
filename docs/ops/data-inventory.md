# 数据清单：系统需要什么数据、在采什么、什么时候采

> 核实于 2026-11-10 · HEAD `664b429a` · 方法：读取本机计划任务（`Get-ScheduledTask`）、各采集脚本的说明、`data/` 下各库的实际起止日期、实验交易器的输入；第三方 API 一节另有公开资料和一次只读实测。
> 标记：**FACT** 已核实；**推断** 有依据但未验证；**UNKNOWN** 无法核实。
> 起因：审视报告把"没有数据清单"列为根因之一（`docs/research/2026-11-05-system-review.md` §5.1、§10 R2）。
> 维护：新增、停用或改时间的采集任务，同步改本文第 2 节；`scripts/ops/check_scheduled_tasks.ps1` 可检查任务是否健康。
> 2026-11-10 更新（CHG-2026-11-061）：常驻行情流采集，以及依附它的补缺、退出信息日汇总、报价模拟账本都已停用；数据归档到仓库外的 `D:\SigForge-archive\2026-11-10\`；H-EXITINFO-1 已撤回。见 `docs/governance/2026-11-10-market-streams-retirement.md`。

## 1. 系统需要哪些数据

### 1.1 实盘（实验交易器，签字范围 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`）

范围内的策略：S1 低波动周调仓（H-LOWVOL-1W，demo + 主网，档位 1）、S2 趋势跟踪（S2-TSMOM-VT-1W，档位 0）、S4 新永续事件（S4-NEWPERP-FADE，仅主网）。2026-11-10 主网的策略归因里只有 S1 的仓位（`data/experimental_live/mainnet/sleeves.json`）。

| 数据 | 用途 | 读取位置 |
|---|---|---|
| 加密 20 指数成分的现货日线（收盘价、成交额） | S1 的 28 日波动；S2 的 4 / 12 周收益与 28 日波动；日线不新鲜时拒绝调仓 | `data/research/crypto_index/daily_bars.db` |
| 币安上新、下架公告 | 上新是 S4 的入场事件；下架时否决新开仓；超过 2 小时未更新视为不新鲜 | `data/announcements/binance.db` |
| 标记价格、账户、持仓、成交 | 止损监控、交易所端止盈止损、对账 | 交易所实时接口、账户事件流 |

**FACT：** 实盘决策不读持仓量、资金费率、多空比、强平和每秒盘口（`scripts/ops/experimental_trader.py` 的输入只有上表三项）。

### 1.2 前向评估中的研究假设

| 假设 | 数据 | 来源 | 判定时间 |
|---|---|---|---|
| ~~退出信息（H-EXITINFO-1）~~ | ~~币安和 Bybit 强平、每秒主动买卖~~ | 2026-11-10 撤回，未评估；历史数据版 H-EXITINFO-2 为草案，用 Coinalyze 日度强平和 Data Vision 日线，不自采 | — |
| Hyperliquid 持仓（H-HLPOS-24H） | 每小时持仓快照 | 自采 | 2026-12-23 |
| 持仓量确认、资金费（H-OICONF-4H、H-FUND-4H） | 4 小时衍生品面板 | 自采 REST（`derivatives_history.db` → `panels_v2/factor_panel_v2_4h_deriv.db`） | 最早 2027-01-06 |
| 低波动（H-LOWVOL-1W） | 日线 | 同 1.1 | 第一次检视 2027-02-07 |

### 1.3 每周研究发现

加密 100 的永续日线、资金费结算、日度衍生品指标，全部来自币安公开归档 Data Vision（`data/research/universe100/`）。

### 1.4 冻结模块

AI 分析管线（`analyze`）读 Coinalyze 强平（自采覆盖率不足 95% 时的回退）、Santiment、ETF 资金流、LunarCrush 等。该管线在证据冻结范围内，不授权下单（`docs/governance/2026-11-05-evidence-freeze-decision.md`）。

## 2. 采集任务与时间点

计划任务按本机北京时间（UTC+8）设置；括号内为 UTC。日线在 UTC 00:00（北京 08:00）收盘。

### 2.1 外部采集

| 任务 | 采集内容 | 写入 | 计划时间 |
|---|---|---|---|
| ~~`SigForge-Market-Streams`~~ | 加密 20 成员的每秒最优报价与逐笔成交；全市场强平；Bybit 强平 | 已归档 | **2026-11-10 停用**（CHG-2026-11-061） |
| ~~`SigForge-Stream-Gap-Fill`~~ | 用 REST 补成交缺口 | 已归档 | **2026-11-10 停用** |
| ~~`SigForge-Paper-LowVol`~~ | 在录下的报价上模拟成交的 H-LOWVOL-1W 账本 | 已归档 | **2026-11-10 停用**；S1 在 demo 和主网账户上运行 |
| `SigForge-Derivatives-Accumulate` | 35 个合约的持仓量、主动买卖比、多空账户比（5 分钟）与资金费率；币安 REST 只保留约 30 天 | `derivatives_history.db` | 09:20、21:20（01:20、13:20） |
| `SigForge-Binance-Vision` | Data Vision 日文件：metrics（5 分钟）与盘口深度 | `binance_vision/vision.db` | 11:10（03:10） |
| `SigForge-Research-Universe` | 加密 100 永续日线、资金费、日度指标，再生成研究面板 | `research/universe100/` | 08:40（00:40） |
| `SigForge-Crypto-Index` | 加密 20 成分合同与现货日线，再生成指数面板 | `universe/binance_index20_v1.json`、`research/crypto_index/daily_bars.db` | 08:10（00:10） |
| `SigForge-Binance-Announcements` | 上新、下架公告 | 每个数据目录各一份 `announcements/binance.db` | 每 30 分钟 |
| `SigForge-Hyperliquid-Positioning` | 鲸鱼与聪明钱持仓快照 | `hyperliquid/positioning.db` | 每小时第 39 分 |
| `SigForge-Hyperliquid-Decision-Backup` | 当天 [00:00, 03:00) UTC 决策窗口内没有快照时补拍 | 同上 | 09:50、10:20、10:45（01:50、02:20、02:45） |
| `SigForge-Deribit-DVOL` | BTC、ETH 期权波动率指数（小时线） | `deribit/dvol.db` | 10:50（02:50） |
| `SigForge-ETF-Sync` | Farside ETF 资金流 | `etf_flow/` | 09:40、21:40（01:40、13:40） |
| `SigForge-Santiment-Sync` | Santiment 链上与社交指标 | `santiment/` | 08:30（00:30） |
| `SigForge-Research-Sources` | Coin Metrics 社区版、DefiLlama、维基关注度、Arkham、LunarCrush | `research_sources/` | 每 6 小时：00:22、06:22、12:22、18:22 |
| `SigForge-Account-Events-Demo` / `-Mainnet` | 账户事件流 | 各环境数据目录 | 常驻；看门狗每 5 分钟检查 |

### 2.2 本地加工（读已采数据，不连外部）

| 任务 | 内容 | 计划时间 |
|---|---|---|
| `SigForge-Factor-Panels-V2` | 4h、1h、1d 因子面板；4h 衍生品面板（读 `derivatives_history.db`）。1h 订单流面板 2026-11-10 起不再生成 | 00:50、12:50（16:50、04:50） |
| ~~`SigForge-Exit-Info-Daily`~~ | 强平与主动买卖的日度汇总（H-EXITINFO-1，已撤回） | 2026-11-10 起脚本已删除。这个任务在管理员会话中注册，需要所有者在管理员 PowerShell 里停用；停用之前每天 09:30 的运行会失败 |
| `SigForge-Source-Health` | 探测外部源可用性，状态变化发邮件 | 每 30 分钟 |

### 2.3 读取这些数据的决策任务（供对照先后顺序）

| 任务 | 时间 | 依赖 |
|---|---|---|
| `SigForge-Experimental-Rebalance-Demo` / `-Mainnet` | 每周一 08:45（00:45） | 08:10 指数任务写入的昨日日线；缺日线时先等待，不下单 |
| `SigForge-Experimental-Event-Sleeve-Mainnet` | 每天 09:15（01:15） | 公告（2 小时内） |
| `SigForge-Experimental-Monitor-Mainnet` / `SigForge-Experimental-Monitor` | 每 5 / 15 分钟 | 标记价格、账户 |
| `SigForge-Weekly-Discovery` | 每周日 10:00（02:00） | 加密 100 数据 |

### 2.4 实际运行时间和计划不一致（FACT）

主机是笔记本，休眠时任务不跑，唤醒后补跑：

- 2026-11-10 计划在 08:10、08:30、08:40 的任务，实际都在 09:04 执行。
- Hyperliquid 每小时快照的断档：11-08 05:39 至 12:27 UTC（约 7 小时）、11-08 13:39 至 11-09 01:09 UTC（约 11.5 小时）、11-09 09:39 至 11:32 UTC、11-09 23:39 至 11-10 01:04 UTC。
- 强平和每秒盘口只能实时采，断档补不回来，这是 2026-11-10 停用行情流采集的原因之一。那天 19:19 系统退出 Modern Standby 后，采集器因 600 秒无数据退出一次。

## 3. 本地库现状（2026-11-10 实测，FACT）

| 库 | 内容 | 起止 | 合约数 |
|---|---|---|---|
| ~~`market_streams/stream_1s.db`（1.45 GB）~~ | 每秒报价与成交 | 2026-10-24 至 11-10，已归档 | 28 |
| ~~`market_streams/liquidations.db`~~ | 币安全市场强平（COIN-M 行 2026-11-10T09:26:14Z 起才是美元，CHG-2026-11-060） | 2026-10-25 至 11-10，已归档 | 835 |
| ~~`market_streams/liquidations_bybit.db`~~ | Bybit 强平 | 2026-10-26 至 11-10，已归档 | 27 |
| `derivatives_history.db` | 5 分钟持仓量等 / 资金费率 | 2026-09-25 / 2025-10-24 至今 | 35 / 36 |
| `binance_vision/vision.db` | metrics 5 分钟 / 盘口深度 | 2025-10-26 / 2026-09-26 至 11-08 | 35 |
| `research/universe100/perp_daily.db` | 永续日线 | 2020-01-01 至 11-08 | 913 |
| `research/universe100/derivatives.db` | 资金费结算 / 日度指标 | 2020-08-01 / 2025-10-27 至今 | 385 / 208 |
| `research/crypto_index/daily_bars.db` | 现货日线 | 2022-06-01 至 11-09 | 220 |
| `hyperliquid/positioning.db` | 持仓快照（203 次） | 2026-10-25 至今 | — |
| ~~`research/exit_info/daily.db`~~ | 强平与主动买卖日汇总 | 2026-10-24 至 11-09，已归档 | 835 |
| `deribit/dvol.db` | DVOL 小时线 | 2025-10-26 至 11-09 | BTC、ETH |
| `announcements/binance.db` | 公告 | 2017-07-21 至 11-09 | — |

- Data Vision 与自采 REST 的持仓量逐点对比：390,477 对中 387,749 对完全一致（99.3%），不一致集中在 2026-10-15（`binance_vision/status.json`）。
- 币安公开归档每类数据的历史起点见审视报告 §5.1。强平没有归档，只能实时采或向第三方取。

## 4. 第三方 API 评估：Coinglass 与 Coinalyze（2026-11-10）

### 4.1 现状（FACT）

- Coinalyze 已接入：`src/sigforge/layer1_data/sources/coinalyze/`，`config/sigforge.yaml` 中 `liquidation_feed.coinalyze_enabled: true`，只作为分析管线 24 小时强平的回退来源；源健康探测可用率 85.1%（47 次，状态 DEGRADED，最后错误 ConnectError）。
- Coinglass 客户端存在（`sources/coinglass/`，v4 接口），`coinglass_enabled: false`，没有 key。

### 4.2 Coinalyze 实测（用已配置的 key 只读请求；未注明时为 `BTCUSDT_PERP.A`）

| 接口 | 日度最早 | 1 小时最早 | 5 分钟最早 |
|---|---|---|---|
| 持仓量 | 2022-09-30（SOL 为 2020-09-14） | 2026-09-07 | 2026-11-03 |
| 资金费率 | 2020-01-21 | 2026-08-18 | — |
| 强平 | 2020-01-25（SOL 为 2020-09-14） | 2026-08-12 | 2026-10-17 |
| 多空比 | 2020-05-31 | 2026-08-18 | 2026-11-03 |
| K 线（含主动买量 `bv`） | 2019-09-12 | 2026-08-18 | 2026-11-03 |

- 覆盖 28 个交易所，5,781 个合约，其中币安永续 819 个（USDT 本位 755 个）；一次请求可查多个合约（实测 4 个）。
- 限速每分钟 40 次（官方文档）。日内数据只留约 1,500–2,000 个点，日度数据不删（官方文档）；上表与此一致。
- 合约列表只含在市合约：LUNA、SRM、FTT、MATIC 不在列表里，但按合约代码仍能取到 MATIC 的日度强平（2020-10-22 至 2024-09-04）。做横截面时，成分要从 Data Vision 的历史清单取，否则有幸存者偏差。
- 探测期间经本机代理多次出现连接失败。商用条款 UNKNOWN。

### 4.3 Coinglass（公开资料，未实测）

| 档位 | 月费 | 限速/分钟 | 用途 | 日内历史（第三方评测整理，需核实） |
|---|---|---|---|---|
| Hobbyist | $29 | 30 | 个人 | 没有 4 小时以下；4h 180 天；日度全部 |
| Startup | $79 | 80 | 个人 | 30m 90 天；1h 180 天 |
| Standard | $299 | 300 | 商用 | 1m 6 天；5m 30 天；1h 360 天 |
| Professional | $699 | 1,200 | 商用 | 1h 720 天 |

Coinalyze 没有、Coinglass 有的数据：ETF 资金流、期权、交易所链上余额、盘口与清算热力图（热力图是模型推算，不是原始数据）、WebSocket 推送。

### 4.4 判断

1. **不能替代自采。**
   - 实盘需要的日线、公告、标记价、账户事件必须直接从币安取。
   - 币安有公开归档的数据（持仓量、多空比、主动买卖比、资金费、K 线、逐笔成交、盘口深度），Data Vision 的历史更长、粒度更细、带文件哈希，第三方反而更差。
   - 每秒最优报价两家都不提供；Hyperliquid 地址级持仓两家都不是同一口径（Coinglass 的鲸鱼接口 UNKNOWN）。
2. **真正的增量只有强平和跨交易所聚合。**
   - Coinalyze 的日度强平从 2020 年开始，可以补笔记本休眠造成的缺口，也可以做历史留出样本。
   - 限制一：币安强平推送每个合约每秒最多一条，是抽样；第三方收到的是同样的抽样（推断），不会更全。新信息主要是其他交易所的数据。
   - 限制二：数据使用登记表（`docs/registries/data_usage.json`）按数据族登记，不按来源。强平在 2026-04-25 至 08-27 已被 H-LIQX 用过，换供应商不能让这段重新可用；此前的窗口未登记。
3. **实盘决策不会因此变化。** 实盘不读这类数据；只有新假设用它们通过评估、并经所有者签字纳入范围后才会影响下单。过去的衍生品类结果偏弱：只用持仓量的模型（OI-ONLY-BTCUSDT-8H）样本外 −58.6 bps，4 小时主动买卖假设（HO-TAKER-4H）未通过，资金费因子两段为正但未过门槛（审视报告 §4）。每多一种数据配置，探索记账就多一次检验。
4. **只接 Coinalyze 基本够用。** 对系统用得上的日度、周度频率的跨所持仓量、资金费、强平、多空比，它和 Coinglass 等效且免费，系统已接入。Coinglass 只有在某个已预注册的假设明确需要 ETF、期权、热力图或更长日内历史时才值得付费（1 小时历史至少 Startup，商用至少 Standard）。

## 5. 待所有者决定

| 事项 | 前提 |
|---|---|
| 引入 Coinalyze 的强平历史（补缺口或做历史留出样本） | 按 CLAUDE.md，新数据源需要已预注册的假设需要它，且公开归档确实没有（强平满足后者）；退出信息假设的预注册锁定了自采来源，改用需修订预注册 |
| 衍生品积累任务改读 Data Vision、停掉 REST 积累 | 持仓量确认、资金费两个假设判定前不动它们读的库；Data Vision 有约 1 天发布延迟 |
| 采集迁到常开主机 | 审视报告已提出，所有者此前搁置；第 2.4 节的断档是这项的直接代价。2026-11-10 行情流停用后，仍依赖实时采集的只剩 Hyperliquid 持仓（H-HLPOS-24H，12-23 判定）与账户事件流 |

## 6. 资料来源

- [Coinalyze API 文档](https://api.coinalyze.net/v1/doc/)
- [CoinGlass API 价格](https://www.coinglass.com/pricing)
- [CoinGlass API 指南](https://www.coinglass.com/learn/CoinGlass-API-Full-Guide-en)
- [CoinGlass API 评测（dev.to，含按档位的日内历史表）](https://dev.to/great-time-flies/coinglass-api-review-2026-is-it-worth-it-for-crypto-quant-traders-2bcf)

---

## 7. 仓库外独立数据、归档与研究证据资产登记（2026-12-22 治理收敛）

经 2026-12-14 及 2026-12-22 多轮全盘清理（累计清理 5 个 `D:\SFR-*` 离线沙箱、2 个 CS-MAPT 工作树、2 个 `%LOCALAPPDATA%\Temp` 遗留工作树、`D:\SigForge-cs-mapt-verify-20261218` 及全部可再生缓存，跨轮累计释放 **`7,876.70 MB` / `7.69 GB`**），`D:\` 盘仅保留主仓 `D:\SigForge` 与以下 **10 个受保护/授权引用的仓库外资产目录**（`D:\SFR-*` 已清零；全部大资产均不纳入 Git 源码仓库，当前均仅存本地 `D:\` 盘，尚无异盘备份）：

| 路径 | 分类与用途 | 当前容量 | 主仓/授权引用 | 保护级别与迁移条件 |
|---|---|---:|---|---|
| `D:\SigForge` | **在用资产**：唯一正式 Git 仓库（`integrated`）、`.venv`、`data/`、`data_runs/` 及运行中计划任务入口 | `21,805.31 MB` | 主项目本身 | 核心在用；不得误删 |
| `D:\SigForge-archive` | **统一归档根**：`2026-11-10/`（市场流退役归档）、`2026-11-11/`（历史治理快照）、`cs-mapt-evt-20261222/`（主树 78 项 WIP 备份、`verify-20261218` 190 份收据、两 Temp 工作树备份、5 个 `SFR-*` 沙箱元数据回执及总索引 `archive-index.json`） | `545.90 MB` | `docs/governance/2026-11-10-market-streams-retirement.md`、`docs/ROADMAP.md`、`CHANGE-LEDGER.md` | **长期只读归档**；新增历史归档统一落入本根下按日期/专项分目录，禁止在 `D:\` 根目录新建分散归档目录 |
| `D:\SigForge-V1` | **归档资产（受保护研究证据）**：V1 RC.1/RC.2 产物、`RC-20261214-01` 与 `2026-12-14` 前向精度快照（含 `research/`、`research-rc2/`、`market/`、`modeldeps/`、`release/`、`paper/`） | `406.70 MB` | `CLAUDE.md`、`docs/governance/2026-12-13-research-campaign.json`、`2026-12-14-research-campaign-rc2.json` | **不可重建研究证据**；迁移须先经所有者批准并同步引用 |
| `D:\sigforge_research` | **在用/归档资产**：6 份权威 CS-MAPT-EVT 研发规格（`CS-MAPT-EVT/`）及 2026-09 `exp0_*`、`h-bbo-cd-btcusdt-h6*` 历史研究证据 | `118.44 MB` | `config/research/bbo_cd_collector.json`、`CHANGE-LEDGER.md` | **不可恢复历史证据与规格**；保持原位只读 |
| `D:\SigForge-cs-mapt-recovery-20261220` | **归档资产（L1/EVT 授权 `data_root`）**：20 币 `minutes_v1/`、`indexPriceKlines_v1/`、`markPriceKlines_v1/`、`funding_v1/` 及对应官方原始 ZIP 与回执（`raw/` 440 份、`indexPriceKlines/` 360 份、`markPriceKlines/` 360 份） | `2,073.54 MB` | `docs/governance/cs_mapt_l1_owner.json`、`cs_mapt_evt_risk_owner.json`、`docs/ROADMAP.md` | **授权绝对路径依赖 + 原始来源回执**；保持原路径只读 |
| `D:\SigForge-cs-mapt-evidence-20261221` | **归档资产**：22 币分钟级 CVD（`minute_cvd_v1/`）、`fet_listing/` 首笔成交原件及权威交接/验收收据 JSON | `298.07 MB` | `docs/governance/cs_mapt_l1_owner.json`、`docs/ROADMAP.md` | **授权引用与不可变收据**；保持原路径只读 |
| `D:\SigForge-cs-mapt-pair-20261221` | **归档资产**：AVAX/FET 分钟成交/标记行情及 `quality.json`、`identity-funding-observations.json` | `75.88 MB` | `docs/ROADMAP.md` | **历史输入证据**；保持原路径只读 |
| `D:\SigForge-cs-mapt-l1-20261221` | **归档资产**：`L1-20261221-01`（试次 `8`，`0/8` BY-FDR）隔离工作区、授权记录、试次账本与完整结果 | `8.24 MB` | `docs/governance/cs_mapt_l1_owner.json`、`docs/ROADMAP.md` | **不可变研究结果与试次账本**；严禁改动 |
| `D:\SigForge-cs-mapt-pair-20261221-june` | **归档资产**：2026-06 补档官方 ZIP/Parquet 原件与清单 | `4.26 MB` | `D:\SigForge-cs-mapt-pair-20261221` 配套原件 | **来源补档原件**；保持原路径只读 |
| `D:\SigForge-cs-mapt-evt-risk-20261222` | **归档资产**：`EV-20261221-01`（试次 `3`，1h 探索性校准）隔离工作区、试次账本与完整结果 | `0.42 MB` | `docs/governance/cs_mapt_evt_risk_owner.json`、`docs/ROADMAP.md` | **不可变研究结果与试次账本**；严禁改动 |
| `D:\SigForge-cs-mapt-pair-20261221-funding` | **归档资产**：AVAX/FET 结算费率观测原件与清单 | `0.17 MB` | `D:\SigForge-cs-mapt-pair-20261221` 配套原件 | **历史结算观测原件**；保持原路径只读 |

### 长期目录治理约定

1. **禁止在 `D:\` 根目录新建分散的临时沙箱/验证目录**（如 `D:\SFR-*`、`D:\SigForge-verify-*`）；一次性测试缓存、临时构建与探测目录统一写入 `%TEMP%` 或指定临时根并在任务收口时即刻清理。
2. **统一归档入口**：已完结专项的历史备份、回执、WIP 快照与索引统一归入 `D:\SigForge-archive\<topic>-<YYYYMMDD>\` 并维护 `archive-index.json`（记录来源、原路径、分支/Commit、SHA256 与恢复方式）。
3. **绝对路径保护**：被 `docs/governance/*.json` 或 `config/research/*.json` 绑定的外部数据/工作区根目录在获得所有者批准并完成哈希校验与引用同步前，不得擅自移动或重命名。
4. **双份备份建议**：上述仓库外资产当前均仅存本地 `D:\` 盘（`D:\SigForge\data` 等约 `21.7 GB`），建议所有者定期执行异盘/离线冷备。

---

## 8. 腾讯云 Lighthouse 研究数据资产登记（2026-12-25 实机核验）

| 云端路径 | 用途与覆盖 | 容量与规模 | 治理与同步方式 |
|---|---|---|---|
| `/data/sigforge/research/universe/binance_index20_v1.json`（软链至 `/opt/sigforge/data/universe/`） | 加密 20 指数合同（48 个月，`2023-01`–`2026-12`，`underfilled=[]`） | `109 KB` | 供默认 `/api/binance/tickers` 与 `/api/binance/funding-rates` 使用；实时活跃观察池不冒充历史 PIT 研究池 |
| `/data/sigforge/research/active_klines/` | 活跃永续合约 5 周期主库（`1d/4h/1h/15m`: 102 币；`1m`: 100 币，多出 `CCUSDT`/`LAYERUSDT`）；严格覆盖 `2020-01-01`–`2026-11-30`（`>=2026-12-01` 行数为 `0`；7 缺口全为 2019 预 Data Vision 期） | `~13.6 GB`（含 `1m` `12.2 GiB`） | `active-only` 存在幸存者偏差，禁止冒充无偏 PIT 池；只读保留；清单见 `coverage_quality_manifest.json`（SHA256 `08b95f7b...`） |
| `/data/sigforge/research/active_klines_holdout/` | `>= 2026-12-01` 受保护前瞻增量库（已无损合并原 `2026-12-01..22` 与增量 `2026-12-23..24+`，连续覆盖） | `~256.4 MB`（截至 `2026-12-24`） | 由 `sigforge-active-klines-sync.timer`（每日 01:30 UTC，单并发、`flock`+活跃回测避让）自动维护；严禁自动进入可自由调参探索样本 |
| `/data/sigforge/research/forward_aux/` | 核心 20 币前向衍生品与合约规则快照（每日 `exchangeInfo`+`fundingInfo` 规则、已结算资金费、1h Mark Price、分钟 CVD `MINUTE_AGGREGATED_NOT_TICK_ORDER`） | `~7.48 MB` | 由 `sigforge-forward-aux-sync.timer`（每日 02:15 UTC）自动维护；标注 `holdout_isolated=true` |
| `/data/sigforge/research/cs_mapt_recovery/` | 由 Windows 迁移并逐分区 SHA256 校验通过的固定 20 币 CS-MAPT 研究快照（`minutes_v1` 340/340、`funding_v1` 20/20 及 4 份权威清单） | `~504.5 MB` | 覆盖 370 天 `[2025-10-27, 2026-11-01)` UTC（首轮 334 天 `[2025-10-27, 2026-09-26)`）；零收益预检峰值内存 `496–506 MB`；L2 探索待所有者签署 Linux 合同 |
| `/data/sigforge/research/cs_mapt_evidence/` 与 `cs_mapt_archived_runs/` | `minute_cvd_manifest.json`（SHA256 `27178844...`）、历史身份/可用性收据、归档 L1（`L1-20261221-01`）/ EVT（`EV-20261221-01`）结果及 6 份权威 v1.0 规格 | `~9.0 MB` | 只读归档证据，严禁修改 |
| `/data/sigforge/backups/` | 每日 SQLite Online Backup API 一致性快照 + 元数据/清单/systemd 单元/配置归档（保留 7 份，root `600`） | `~10.72 MB/份` | 由 `sigforge-backup.timer`（每日 03:30 UTC）自动维护；已完成隔离恢复演练（13/13 SQLite `ok`）及异机拉回 Windows `D:\SigForge-archive\cloud-backups-20261225\`（SHA256 校验 + 所有者独占 NTFS ACL） |

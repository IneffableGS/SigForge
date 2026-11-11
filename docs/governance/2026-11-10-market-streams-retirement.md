# 停用常驻行情流采集（CHG-2026-11-061）

> 日期：2026-11-10 · 标记：**FACT** 已核实；**推断** 有依据但未验证；**UNKNOWN** 无法核实。
> 授权：所有者 2026-11-10 原话："重新评估这些需要自采的数据，如果不重要或者投入产出比太低，就取消采集，已经采集的数据也可以全部删除，数据涉及的假设、研究、设计全部进行优化修改。"
> 对评估后四项建议的选择（同日）：
> - "停行情流相关四个任务（推荐）"
> - "压缩归档后删原文件（推荐）"
> - "撤回并起草历史数据版（推荐）"
> - "改用 Coinalyze 24h 强平（推荐）"

## 1. 停用了什么

| 计划任务 | 采集或加工的内容 | 处理 |
|---|---|---|
| `SigForge-Market-Streams` | 加密 20 成员的每秒最优报价与逐笔成交、币安全市场强平、Bybit 强平 | 进程（PID 48464）于 2026-11-10T11:45:15Z 停止，任务已停用（Disabled） |
| `SigForge-Stream-Gap-Fill` | 用 REST 补每秒成交的缺口 | 已停用 |
| `SigForge-Exit-Info-Daily` | H-EXITINFO-1 的每日汇总 | **未能停用**（`Disable-ScheduledTask`：Access is denied，这个任务在管理员会话中注册）。脚本已删除，停用之前每天 09:30 的运行会失败。需要所有者在管理员 PowerShell 里执行 `Disable-ScheduledTask -TaskName SigForge-Exit-Info-Daily` |
| `SigForge-Paper-LowVol` | 在录下的报价上模拟成交的 H-LOWVOL-1W 账本（120 USDT） | 已停用 |

任务只是停用、没有注销。脚本删除后，即使有人重新启用这些任务也跑不起来。真正恢复需要先从 git 取回脚本，再重新注册。

保留不动：
- `SigForge-Derivatives-Accumulate`：H-OICONF-4H、H-FUND-4H 最早 2027-01-06 判定，判定前不动它们读的库。判定之后改读 Data Vision 的 `metrics`（逐点 99.3% 一致）。
- `SigForge-Hyperliquid-Positioning` 及其补拍任务：H-HLPOS-24H 在 2026-12-23 判定，不成立就停。

## 2. 依据（2026-11-10 核实）

| 数据 | 读取方 | 能否从归档或 API 获取 | 代价 |
|---|---|---|---|
| 每秒报价 | 报价模拟账本（与 demo 账户重复跑 S1，只有日报在读）；实盘成交诊断（`account_event_stream.py markouts`，手动，最后一次 2026-11-05）；11-05 执行成本研究（已结束）；H-EXITINFO-1 用中间价折算金额 | **不能**：Data Vision `bookTicker` 2023-06、2024-03 的文件仍在，2026-11-08 的不在（HEAD 404） | `stream_1s.db` 17 天 1.45 GB；11-10 07:19Z 的覆盖率：10-24 起采的币 44%–57%，11-04 起采的币约 73%，最长断档 4,473 分钟 |
| 每秒成交 | H-EXITINFO-1 的 H3；1 小时订单流面板（唯一使用它的 H-OFLOW-1H 已于 2026-11-04 撤回） | **能**：Data Vision `aggTrades`（2026-11-08 文件存在），1 分钟 K 线也带主动买入量 | 同上 |
| 币安强平 | H-EXITINFO-1 的 H1/H2；市场概览页（上级会话开发中，未提交） | 逐条：**不能**（`liquidationSnapshot` 2021、2023、2026 年都是 404）；聚合：Coinalyze 日度从 2020 年起，已接入 | 2026-11-07 至 11-10 覆盖率 67%；推送每合约每秒最多一条，是抽样 |
| Bybit 强平 | H-EXITINFO-1 辅助；市场概览页 | 聚合：Coinalyze | 小 |

- FACT：实盘决策（实验交易器）不读这几类数据（`docs/ops/data-inventory.md` §1.1）。
- FACT：同类数据此前的检验都没有通过：强平类 H-LIQX 被否决；订单流类 H-OFLOW-CHD 被否决，HO-TAKER-4H 在留出样本失败，H-OFLOW-1H 已撤回（`docs/registries/confirmatory_tests.json`）。
- FACT：采集器累计 11,659 次重连、41 次主动退出、86 次启动（`runs.ndjson`）。
  - 2026-11-10 为修正 COIN-M 金额重启过两次（CHG-2026-11-060）。
  - 同日 19:19:24 系统退出 Modern Standby（系统日志 Kernel-Power 507），4 秒后采集器因 600 秒无数据退出（`fatal_exit`），看门狗 11:20:52Z 把它拉起。
- 推断：H-EXITINFO-1 最早 2027-05-08 出结果，预注册自己写了"功效有限"，用途只是 S1 已有仓位的提前平仓。在笔记本上前向采集 26 周的投入，换不来相应的信息。

## 3. 改动

**代码**（`scripts/ops/` 与 `src/`）：
- 删除只服务于停用任务的入口脚本和注册脚本：
  - `run_market_streams.py` 及其启动脚本、注册脚本；
  - `fill_stream_gaps.py` 及其启动脚本、注册脚本，以及只被它使用的 `layer1_data/stream_gap_fill.py`；
  - `paper_low_vol.py` 及其启动脚本、注册脚本；
  - `aggregate_exit_info_hidden.ps1`、`register_exit_info_task.ps1`。
- 一并删除它们的测试。
- `layer1_data/exit_info.py` 与 `scripts/ops/aggregate_exit_info.py` 保留原样：H-EXITINFO-1 的锁定文件按字节哈希记录了它们，作为历史记录不动。
- 面板任务（`accumulate_factor_panels.py`）不再建 1 小时订单流面板，新鲜度检查（`universe_factor_panels.PANEL_FILES`）也不再检查它。`derivative_panels.py` 按 H-NEWINFO 锁定，没有改。
- 源健康检查新增 `RETIRED_LOCAL`：停用的本地采集只在状态文件还在时列出，缺失时不算故障，日报因此不会把它当成待办。
- 日报去掉报价模拟账本一节。
- `account_event_stream.py markouts` 在没有每秒报价库时返回 3，并输出 `MARKOUT_QUOTES_UNAVAILABLE`，不再新建空库。
- 模拟盘接口 `/api/simulation/paper/*` 原本就会报 `PAPER_QUOTES_UNAVAILABLE`，没有改。
- `config/sigforge.yaml`：`liquidation_feed.binance_ws_enabled: false`。冻结中的分析管线不再打开币安强平库（打开不存在的库会新建一个空库），直接用已启用的 Coinalyze。正在运行的服务进程要等下次重启才读到这项配置，重启与否由所有者决定。

**研究**：
- H-EXITINFO-1 撤回：不评估，不计入确认性检验次数，见 `docs/research/2026-11-10-h-exitinfo-1-withdrawal.md`。
- 历史数据版的草案见 `docs/research/2026-11-10-h-exitinfo-2-preregistration-draft.md`，锁定前需要所有者批准。

**市场概览页**：强平面板改用 Coinalyze 24 小时强平。代码在上级会话里，尚未提交，已转告该会话，本次没有改它的文件。

## 4. 数据

- FACT：`data/market_streams/`、`data/research/exit_info/`、`data/research/paper_low_vol/` 共 14 个文件、1,605 MB，先移到仓库外的 `D:\SigForge-archive\2026-11-10\raw\`，再压缩成三个 zip：

  | 归档 | 大小 | 文件 |
  |---|---|---|
  | `market_streams.zip` | 567,611,185 字节 | `stream_1s.db`（1,517,039,616）、`stream_1s_fill.db`、`liquidations.db`（30,011,392）、`liquidations_bybit.db`、`runs.ndjson`、`collector.log`、`gap_report.json`、`heartbeat.json`、锁文件 |
  | `research_exit_info.zip` | 298,878 字节 | `daily.db` |
  | `research_paper_low_vol.zip` | 3,779 字节 | `paper.db`、`book.json`、`equity.ndjson`、`status.json` |

- 每个文件压缩前记下 sha256，压缩后从 zip 读回来逐个比对，14 个全部一致（`MANIFEST.json`，`all_verified: true`）。核对之后才删除未压缩的 `raw\`。
- 可以复现的范围：
  - 用过这些数据、已有结论的研究：H-OFLOW-1H 的撤回记录、11-05 执行成本研究；
  - 2026-11-10 的覆盖率与 COIN-M 修正。
- 以后是否删除归档，由所有者决定。

## 5. 回滚

1. 从 git 取回删除的脚本（本次提交之前的版本）。
2. 用注册脚本重新注册任务，或者对停用的任务执行 `Enable-ScheduledTask`。
3. 解压归档到 `data/`。

停用期间的强平和每秒报价无法补回。

# 统一基准、复现与研究真实性
> [历史归档 · 源审计 · 2026-12-12](README.md)　下文状态仅适用于原快照。
## B1｜同一段真实行情，三条离线模拟路径 · E4

2020-12-01 00:00–01:03 UTC。取本地 studies/minute_klines.db 里 BTCUSDT 最早的 64 根 1m，逐根验证相差 60,000 ms。数据为本地归档，未向交易所重新鉴真。行序列 SHA-256 为 aa97b194e9fd7d611a76440ac1c38b379f8cf395737902d6dc53df006233ca29。信号、方向、数量、成本均为人为规定。这个样例只检查计算合同，无 Alpha 意义。

共同规则为初始 1,000 USDT，bar 0 收盘决定买 0.01 BTC，bar 1 开盘买，末根 63 收盘强制卖完。费率每边 10 bps、滑点每边 5 bps、乘数 1，零借贷、无 Funding、无杠杆、无盘口容量约束。SigForge 使用默认 IntradayStrategy 与 PendingOrder，设置不触发的保护价。VectorBT 直接移位信号并显式传 price，终点使用最后收盘价。Decimal 独立计算买价 19756.823475、卖价 19622.593795，费用 0.39379417270，净值 1000+0.01×(卖价−买价)−费用 = **998.26390902730**。三条路径的成交索引、价格、费用和净值误差均在 1e-9 以内，25 次热重复逐次一致。[src/sigforge/layer7_evolution/research/intraday_backtest.py L670–682](../../../src/sigforge/layer7_evolution/research/intraday_backtest.py#L670) [src/sigforge/layer7_evolution/research/intraday_backtest.py L1430–1466](../../../src/sigforge/layer7_evolution/research/intraday_backtest.py#L1430) [src/sigforge/layer7_evolution/research/intraday_backtest.py L1656–1701](../../../src/sigforge/layer7_evolution/research/intraday_backtest.py#L1656) [vectorbt/portfolio/base.py L2937–3017](https://github.com/polakowo/vectorbt/blob/16eae937db92ce990db544af5ac9434b1b1f4226/vectorbt/portfolio/base.py#L2937-L3017) [复现脚本 · 外部 compare_execution.py 指纹](manifest.json)

|实现与原始 JSON|首次调用 ms|热调用中位 ms|折算 bar/s|进程峰值工作集 MiB|末值 USDT|
|---|---:|---:|---:|---:|---:|
|[SigForge HEAD](benchmark-sigforge.json)|2.864|1.622|39,457|80.29|998.2639090273|
|[VectorBT Numba](benchmark-numba.json)|13,086.205|9.800|6,530|396.16|998.2639090273|
|[VectorBT Rust](benchmark-rust.json)|19.920|8.646|7,403|280.12|998.2639090273|

Windows ARMv8 主机，Python 3.11.9、NumPy 2.4.6，VectorBT/扩展均 1.2.2、Numba 0.68.1、pandas 3.1.2。三个进程串行。首次调用不含导入和读库，JIT/磁盘缓存可能已存在。热计时含一次构造、执行和取值，折算为 64/中位秒。峰值为整进程历史峰值，包含初始化、依赖与后续样例，无法拆成纯内核内存。各入口产出丰富度不同，小样本由固定开销主导。批量参数吞吐、并行扩展和六框架性能排名均 **NOT COMPARABLE**。首轮选在第 62 根发出信号，实际该收盘恰与下一开盘相同。为辨别时钟差异，补测了相邻且两价不同的第 61 根，表中数据和脚本保留这次最终运行。

## B2｜同一退出信号，不同成交钟 · E4

第 61 根收盘发出卖出意图。SigForge 默认日内 close_position_reason 于本根 close=19618.89 计价，含滑点后 19609.080555，最终 998.1289117597。VectorBT 按下一根开盘的显式输入，第 62 根 open=19616.52，含滑点后 19606.71174，最终 998.10524729785。差额约 0.02366446 USDT。两者各自符合各自的 Decimal 参考。该组收益 **NOT COMPARABLE**。差异来自退出时点，不能推论某引擎收益更高或有普遍前视。Phase 2 与这条默认日内路径分开。[src/sigforge/layer7_evolution/research/intraday_backtest.py L1596–1631](../../../src/sigforge/layer7_evolution/research/intraday_backtest.py#L1596) [src/sigforge/layer7_evolution/research/intraday_backtest.py L1166–1181](../../../src/sigforge/layer7_evolution/research/intraday_backtest.py#L1166) [观察值](benchmark-sigforge.json) [移位路径](benchmark-rust.json)

## B3｜合同探针与测试边界

|输入|可复现观察|结论范围|
|---|---|---|
|两份周收益无交集、周与 periods 无交集|纯周 0 期，混合 32 期且 PBO=1/3|仅为构造样例，位置对齐会误导。[结果](contract-probes.json)|
|2019 周收益 + 2022 daily_pnl，显式 ID|view 报 32 期、6 种分割，PBO=1，仍为探索。第 33 行改为反向极值未改变 4 块 logits|视图路径已复现，未发 HTTP，未读取真实用户研究结论。[结果](diagnostic-view.json)|
|5m 桶少一根、原始结束 59,999 ms|不完整桶丢弃，60,000 ms 才可读|E4 局部。[探针 · 外部 diagnostic_view.py 指纹](manifest.json)|
|正负 Funding 抵消与空窗|两笔净零为 ZERO_RATE，空窗为 MISSING，单靠此状态无法证明每笔为零|真实交易结算另需账单。[探针 · 外部 check_contracts.py 指纹](manifest.json)|
|100 入场，后续 H110/L90，SL/TP 各 5%|VectorBT 两核均按 95 退出|构造 OHLC 只验证双触路径，SigForge 同例 NOT RUN，参见 V7。|
|RD-Agent 标准收益键、负 MDD、重复观测|同一 18% 收益被正常键读成 0，回撤加深导致奖励从 0.01 增至 0.03，第二次 1D 更新为 5/6，参考 2/3|合成输入，独立函数行为 E4，端到端学习能力 UNKNOWN。[结果](rd-metric-probe.json)|
|SigForge 测试子集|49 passed，1 deselected，14.43 s|pytest 使用 HEAD 导出、禁仓库 conftest、自动插件和 cacheprovider，单次耗时只描述该子集。[原始输出 · 外部 isolated-tests.txt 指纹](manifest.json)|

**复现位置。** 从 外部 SigForge-Audit-20261211 目录 开始。reproduce/sigforge-pinned.zip 是对指定 HEAD 的 src/sigforge 及 tests 下 test_pbo、test_deflated_sharpe、test_cpcv_and_econometrics、test_risk_metrics、test_economic_evaluation_boundary、test_data_hygiene_and_funding_semantics 六个 .py 文件的 git archive，解压到 sources/SigForge-HEAD。明确排除 test_load_tradable_daily_bars_read_only_full_and_minimal_schema，涉及临时数据库构造。不要在原仓库运行测试。下列命令仅复现外部取证，最后三项会在外部覆盖相应基准 JSON。研究库可能持续更新，重验时先比较库哈希与切片哈希。

```powershell
rtk proxy python -B reproduce/local_baseline.py ../SigForge
rtk proxy ../SigForge/.venv/Scripts/python.exe -I -B reproduce/check_contracts.py --tests
rtk proxy ../SigForge/.venv/Scripts/python.exe -I -B reproduce/check_contracts.py
rtk proxy ../SigForge/.venv/Scripts/python.exe -I -B reproduce/diagnostic_view.py
rtk proxy ../SigForge/.venv/Scripts/python.exe -I -B reproduce/compare_execution.py sigforge
rtk proxy probe_vectorbt/venv/Scripts/python.exe -I -B reproduce/compare_execution.py rust
rtk proxy probe_vectorbt/venv/Scripts/python.exe -I -B reproduce/compare_execution.py numba
```

RD 单函数探针及其执行约定见 [R5](RD-Agent.md) 与 [脚本 · 外部 rd_metric_probe.py 指纹](manifest.json)。Qlib 股票撮合、LEAN .NET 运行时、Nautilus 模拟场所、Fincept 外部服务和 RD 训练循环缺等价实例或环境，本轮统一执行 NOT RUN。其余框架上游测试均 NOT RUN。

## B4｜下一批可验收用例 · PLANNED

|场景|判据|失败处理|
|---|---|---|
|收盘后决策、下一开盘、多事件同毫秒|逐事件记录 visible_at、seq、提交与成交，延迟一格重放应只改变之后事件|同根平仓或理论收盘假设分组|
|缺失/乱序/重复 bar，晚到修订|完整桶数量、空桶、拒绝原因、历史前缀哈希一致|拒绝填零式修复|
|退市、再上市、改名与动态池|月初/日内有效期、公告可见时刻、前后合约 ID 与退出价可追|无当时成员证明标 UNKNOWN|
|1/2/4/8h 切换，正负、缺点、同刻开平|对每一持仓按事件表及声明先后次序算一次；完整无事件与未知有别|缺覆盖不出实付结论|
|maker/taker、费币、滑点、部分成交|按成交 ID 汇总，手续费金额与币种可回到原始行。拆成三笔、重复两笔、撤后迟到应守恒|推断、估算和回报分别计数|
|双触、跳空、盘口不足、单腿失败|OHLC 保守规则版本固定，盘口重放用逐档量，单腿残值显式|缺盘口禁止声称队列或精确冲击|
|维持保证金、逐仓/全仓、强平|固定合约乘数、标记价、档位、抵押汇率与扣费先后，测试等于及跨阈值|无估值则未知，场所模型不同分组|
|重连、拒单、重复、落账失败|重放两次对比全序哈希、持仓、现金、未决和告警；真实事件替代推断不得重复计入|不得自动产生新授权或重试副作用|
|性能扩展|先将相同切片扩大到多个时长、资产与参数批次，固定线程、版本、随机源及冷暖条件。先对逐笔、权益、异常与未成交，再记录分位延时、峰值工作集和每秒有效配置|语义不一致停止排名，存首个分歧事件|

真实研究验收还需预注册 universe、特征、交易钟、费用、试次家族及终点。训练及调参只用可见样本，最终留出消费一次，所有失败与放弃进入分母。记录明细、未建模项和对照差异，任何 fixture 不得进入 evidence、qualification 或真实账户样本。

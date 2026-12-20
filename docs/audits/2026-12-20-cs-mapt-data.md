# 截面多尺度研究数据恢复与时点核验（R1）

2026-12-20 UTC。审计基线 `795c4045`，本节最后的本地数据核验基线 `475af287`。工程范围内的字段恢复 PASS WITH CONDITIONS，正式经济样本 BLOCKED。无收益计算、订单、持仓或授权变动。

[原始候选审计](2026-12-20-cs-mapt-candidate-review.md) · [数据版本、字段、逐合约与执行指纹](2026-12-20-cs-mapt-data.json) · [逐项结算缺口](2026-12-20-cs-mapt-funding-gaps.csv)

## 范围与输入

- `BINANCE_USDM` 的 20 个合约、UTC 半开区间 `[2025-10-27, 2026-11-01)`，由原审计 JSON 的 SHA256 和起止毫秒共同限制。资产名单见索引 `symbols`。2025 年 10 月只取最后五日日档，未读取跨界月档。后续为 12 个完整月。授权为恢复、质量核验与非收益开发。价格预热另见下文。未用锁定测试、确认性留样、未批准资产或付费数据。
- 外部版本根目录 `D:\SigForge-cs-mapt-recovery-20261220`。`data_audit.json` 和仓库数据索引内容相同，以 LF 规范化，SHA256 为 `c845d26c1414ee28889a9e939ecb5823f25fca7d6ae1b8bfe9c39e8f09397e84`。输入列表记录来源 URL、UTC 获取时间、字节数、内容与清单摘要，输出分区逐件记录来源和 SHA256。网页说明按下表登记，未将网页说明当作交易数据。原归档、SQLite、历史证据和预注册锁未改动。
- 本地优先。`local_inventory.json` 记录 14 个候选根目录、排除规则、4,133 个文件名和 2,549 个行情相关后缀匹配。未定位可复用的完整分钟原 ZIP。旧库有 OHLCV 和多数月文件的收据，独立日库有两种主动量和笔数。另一份缩小库不能补齐 19 个合约的主动量。已保存的日频估值不能用来估计每分钟价格。
- [官方归档格式与校验](https://github.com/binance/binance-public-data)（15:07:48 核读）定义了两种成交量、两种主动量与笔数。`vision_minute_klines.parse_klines_1m` 的可选参数默认关闭。`scripts/research/download_minute_klines.py:52-54` 读默认字段并按八位插入，旧的八位写法与扩列后的九列库存在兼容风险。`sync_minute_klines_daily.py:34,102` 显式八列并跳过已存在行，REST 路径同样丢弃可选字段。`application/target_discovery/minute_hydration.py` 单独开启主动买入基币量。旧库未持久化分钟笔数和主动买入报价额。可以定位信息损失机制，无法追溯每批历史写入者。公共库迁移须另批，修复限于隔离导入和读取。
- 本次主恢复共 1,400 份原件，835,676,468 字节。包括成交 340 个 ZIP、结算 100 个 REST 页、间隔 240 个 ZIP、两种估值各 340 个原 ZIP 加 20 个补档。`.CHECKSUM` 是发布方提供的 SHA256 校验和，无公钥签名含义。另有 338 份逐差异 REST 复核。四组 Parquet 原始分区共 1,329,184,322 字节，非 Git 追踪。`r1pack` 对所有清单、1,400 份输入、338 份差异响应和 1,040 份 Parquet 重验文件指纹，收据 SHA256 为 `aea1d314799de7c095cfc8636f28645d85df573c07ee3e2e7dd82c11ab53e7c3`。

## 恢复前后

| 字段或证据 | 原状 | 独立版本 | 使用限制 |
|---|---:|---:|---|
| 合约及覆盖 | 20 × 370 日 | 同范围 | 固定样本，非合格历史动态池 |
| 成交分钟主键、OHLC、量额 | 10,656,000 | 10,656,000 | 差异 0，重复 0，缺分钟 0，异常 OHLC 0 |
| 主动买入基币量 | 532,800（5%） | 10,656,000（100%） | 19 个合约增加 10,123,200，原非空逐行一致 |
| 主动买入报价额、成交笔数 | 分钟库均无列 | 各 10,656,000（100%） | 原 7,400 条日线作交叉核验 |
| 分钟标记价、指数价 | 本地未找到完整 1m 档 | 各 10,656,000 | 价格类型独立，重复、缺行及非法价格均为 0 |
| 资金费率 | 25,512 | 25,527 | 对 REST 实存键 100%，重复及已知值冲突 0 |
| 对应结算标记价 | 25,244 | 25,527 | 旧费率键覆盖 25,244/25,512，新观测键覆盖 100% |
| 间隔复核 | 旧费率表无间隔列 | 25,182/25,527 | 345 键无独立月档，另有 3 处节律疑点 |
| 历史时点规则 | 无整段有效版本 | 完整合约仍为 0/20 | 规则片段与发行记录不足以推定连续有效 |
| 真实接收时刻、逐笔成交及账户 | 未验证 | 未验证 | 估值时钟、公开结算与用户实际成交分开 |

`minutes1` 用 240 个旧文件记录比对官方 ZIP SHA256、行数和损坏计数。每日 OHLC 与笔数严格相等，四项量额只对浮点求和使用相对容差 1e−13，最大误差 3.039e−16。LTC 2026-03-25 21:55 和 PUMP 2026-04-13 11:59 零成交如实保留。`normalize_mapt_data.as_series` 剔除后再用 `strict_resample_ohlcv`，有效 1m/15m/1h/4h/1D 上限为 10,655,998 / 710,398 / 177,598 / 44,398 / 7,398。未把零成交当作流动性。因子计算需从经核验分区按已闭合可用时钟构造快照，`multiscale._participation` 只消费基币量，方向取 2×主动买入基币量/基币量−1。未把生产数据加载器或正式研究入口切换到新版本。

`markv1` 因计数不合格退出。`markholes` 和 `indexholes` 显示全部 40 个 2026 年 6 月估值月档各缺 6 月 29 日 1,440 行，共缺 57,600 行。`markday`、`indexday` 仅按原价种、合约及该日获取独立校验的日档。`markv2` 和 `indexv1` 保留双来源指纹，插入固定日历位置后校验每个开闭时间，不排序消重、插值或覆盖月档。`markv2` 墙钟包含主机计时跳变，不能把它作为稳定吞吐估计。估值样本计数不进入成交笔数。

## 结算与现金流

[官方市场接口](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data)（15:08:10 核读）。`funding1` 对每个合约分五段、每段 74 日限 1,000 条，API 右端毫秒取排他上界减一。逐项验证合约、整数 UTC 毫秒、唯一顺序、费率与结算标记价十进制串。新增原费率键中缺标记价 268 条，另发现 ZEC 2025-10-27 至 31 日原两库均无记录 15 条。逐项清单的 `rate_and_time_monthly_match` 只表示费率与键经档案复核。月档未提供独立结算价格。恢复后 13,624 个事件非整分钟，未舍入。17 个合约的月档记录为 8 小时，另 3 个为 4 小时，共 18,615 / 6,567 个事件。不可对 345 个未证实间隔套用 8 小时默认值。

- 2026-06-24，ENA、PUMP、TAO 在 00:00:00.005 后下个事件为 08:00:00.005，两源均无 04:00 事件而归档间隔标为 4 小时。暂不能判定漏数或确有停结。不得生成 04:00 的零费率行，不以两个同一发布方的观测源证明独立完整日历。首折隔离期和第二折验证期涉及该日，后续训练也须处理。逐事件日历、未结算证明和可获知时间未齐前，相关正式研究阻断。
- `markcompare` 对 25,527 个结算标记价所处的 1m 标记 K 线做独立诊断，等于开盘 19,785，等于收盘 395，超出高低区间 338。对这 338 条逐一重取 `/fapi/v1/markPriceKlines` 的前一分钟及当分钟，338 条当分钟 OHLC 与 ZIP 全部相同。264 个结算价在前一分钟区间，只有 17 个等于前收。差异涉及原缺口 3 条，见 CSV。只作诊断，替换次数为 0。
- `reconcile_mapt_funding.unit_check` 使用两笔相互独立的正负 1 单位、乘数 1 的算术探针，对照 Decimal 和现有 `_funding_cashflow`，共 51,054 次。公式 `−有符号数量 × 合约乘数 × 结算标记价 × 费率`。在探针中先计旧仓再处理同刻退出。乘数 1 是算术测试设定。未断言真实乘数、账户持仓或成交。无法由公开数据证明临界成交是否实际计费。真实账户级对账 NOT_RUN。

## 历史规则和时点资产池

下列网页核读时间均为 2026-12-20 UTC。可信度按可证明事实分层，官方公告可证明公布过的调整，FAQ 仅作规则解释，非逐日账户费表。区间终点、实际切换毫秒或完整变更链未证明时不延展，不将当前接口回填。

| 核读时刻与来源 | 可证明的事件或局限 | 采用方式 |
|---|---|---|
| 15:05:43 [BTC 最低名义金额](https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc) | 2026-04-09 公告，04-14 06:30 起约四小时逐步从 100 调至 50 USDT，已有订单除外 | 确定发生变更，具体切换及后续区间待证 |
| 15:05:50 / 54 [9 月 tick](https://www.binance.com/en/support/announcement/detail/2b19feada63c4f97b05322298f4121cb)、[2 月 tick](https://www.binance.com/en/support/announcement/detail/5bb4a627791043cc9fa5a083de3111c3) | 2026-09-17 06:30 和 02-12 07:00 的指定合约清单 | 所核表格未为本组补足 tick 历史，不外推 |
| 15:05:57 [杠杆及维持保证金](https://www.binance.com/en/support/announcement/detail/f9b4352902014b6a983b4838f958f757) | 2026-06-26 06:30 起的指定合约和组合抵押品调整 | 与本组逐仓整段参数无完整对应 |
| 15:06:05 / 27 [PumpBTC 首次上市](https://www.binance.com/en/support/announcement/detail/4a4bb43f865a4348828de4facfc9eee4)、[原合约结清改名](https://www.binance.com/en/square/post/25422343646546) | 2025-04-12 14:30 的 PUMPUSDT 属 PumpBTC，06-13 08:30 停开、09:00 结清，10:00 新代码 PUMPBTCUSDT | 原代码不能跨标的拼接 |
| 15:06:00 / 16 [Pump.fun 盘前](https://www.binance.com/en/support/announcement/detail/4bc8b483d10d4619babb2015066b2d89)、[转标准合约](https://www.binance.com/en/support/announcement/detail/e220b78bdf4848e3a61eb9fce99e2580) | 2025-07-10 07:30 盘前，07-14 17:20 开始转换，过渡最长约一小时 | 后存快照上市毫秒吻合盘前，不能视为标准合约连续交易起点 |
| 15:06:33 [TAO 合约上市](https://www.binance.com/en-AU/support/announcement/detail/2f3614471b344673841fbee7966e8ed5) | 2024-04-11 14:30，初始 tick 0.01、4 小时结算 | 初始规则，未证明研究期持续有效 |
| 15:06:10 / 20 [标记价与费率](https://www.binance.com/en/support/announcement/detail/c00588a7e8504b3eb28d02a2da00530b)、[结算变频](https://www.binance.com/en/support/announcement/detail/3243c81a35bd4f0c86a37315c3dc96cc) | 2025-09-18 08:01 变更计算方式，举例 PUMP 4 小时。05-02 08:00 起触及上下限可变频至每小时 | 不大范围假定常量，不擅自归因 6 月 24 日缺口 |
| 15:06:30 / 15:07:40 / 15:07:37 [英文说明](https://www.binance.com/en/support/faq/detail/360033525031)、[中文说明](https://www.binance.com/zh-CN/support/faq/detail/360033525031)、[另一地区说明](https://www.binance.com/en-AE/support/faq/detail/360033525031) | 2026-03-06 版本举例偏移 15 秒，另一版本提示处理可至 1 分钟，实际结算标记可与推送值不同 | 不同版本不能确定历史成交归属，采用保守边界和预登记对照，保留歧义 |
| 15:06:39 [合约费用说明](https://www.binance.com/zh-CN/support/faq/detail/98488a516eb84e3eb34605683dffd554) | 2026-06-18 更新，费用取决于实际成交、等级与折扣 | 无本地账户逐日费率版本，未选现行费率或示例数字 |

`history1` 于 15:04:50 调用 `load_index_contract` 重算两份指数合同指纹，按 `perp_symbol` 映射 PEPE 等，并检查重名。原始文件 12 月 20 日 00:26 / 00:40 生成。早于研究终点的成分仍受事后可见币、退市遗漏、复用代码和重建时点限制。20 指数在 2025-10 至 2026-10 顺序覆盖 16、16、17、18、17、17、18、18、18、18、18、18、20 个，100 指数中已恢复的 20 币前两个月仅在列 19 个，以后 20 个。按月具体差集见数据索引。按 2026 年 10 月名单回推或把缺成员剔除后重排都会引入选择偏差。

- `pit_registry.v1.json` 于 12 月 18 日生成，目录元数据有 96 个合约，活跃 74、退市 22。与 12 月 14 日单次快照的 20 个上市时点交叉比对，19 个一致，PUMP 缺目录记录。未验证每个历史日的交易状态，20 个合约均无合格的整段上市、停复牌、退市与终止结算链。退市样本数 0 不能当作已验证没有退市。
- `precision_snapshot_20261214.json` 获取于 12 月 14 日 14:51:43.614143，仅用于 `HistoricalPrecisionRegistry` 的反例。历史整段可核实的 tick、数量步长、最小及最大量、最小名义额、乘数、费用、杠杆层级、初始及维持保证金各为 0/20。未使用注册表默认乘数证明真实规则。需带交易所、合约身份、订单种类、适用账户、规则版本、有效起止、已知时间和原件指纹的分段证据。相邻分段无断裂、冲突、倒填后逐事件解析，再检验价格保护、市场单限制、部分成交和清算。
- 仅在原草案允许的价格预热 `[2025-07-19,2025-10-27)` 用只读 `perp_daily_ohlc.db` 取 day 与 OHLC，20 × 100 个合约日完整，逐币摘要在 `history.json`。未取该段订单流、资金费及衍生字段，不计收益。`docs/registries/data_usage.json` 已将价格列为用过的数据，不构成未见检验。历史接收时刻未观测。最终修订版只允许标明局限的诊断，不能证明历史可执行性。

## 复核及恢复

用独立工作树、权威 Python 3.11.9、PyArrow 25.0.0、`-B`、`PYTHONPATH=<工作树>\src`、外部 TEMP 和数值线程 1。以本索引校验原件与外部脚本指纹。`clocks1` 起动时仅存在未追踪的路由清单，后续两类导入及 `r1pack` 均在干净基线完成。`markv1` 的失败日志、补档与成功版本同时保留。外部 `package_r1.py` SHA256 为 `18edfeb56acf9833ed60f4a21607ac47e7f025f84b28334f35e49b4b134f4628`。

1. 原件先离线调用 `scripts.research.recover_mapt_sources` 的 `source_index(raw)`、`interval_index(interval_raw)` 和 `valuation_index(root,kind,supplement=...)`，核对索引 `inputs` 及全部收据。`acquire` 仅供获准的同范围缺件获取，按原件类型分目录，`intervals=True` 或 `valuation=kind`，缺日另用 `supplement=True`。只读核验不调用网络。原件变动需新版本，停用旧绑定。
2. 离线重验用下列命令，`build_*` 会重新比对每个分区，已有文件不覆盖。若要重建，指向全新外部目录并沿用核过的来源。独立保存输入、清单和外部脚本，禁止重写旧日志。下列命令只用于当前宿主已授权的非冻结数据。

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH='D:\SigForge-cs-mapt-evt\src'
$env:TEMP='D:\SigForge-cs-mapt-recovery-20261220'
$env:TMP=$env:TEMP
$env:CI='1'
$env:OPENBLAS_NUM_THREADS=$env:MKL_NUM_THREADS=$env:OMP_NUM_THREADS='1'
$python='D:\SigForge\.venv\Scripts\python.exe'
foreach ($script in 'build_minutes.py','build_funding.py','build_full_marks.py','build_full_index.py') {
    & $python -B (Join-Path $env:TEMP $script)
    if ($LASTEXITCODE) { throw $script }
}
```

3. `scripts.research.audit_mapt_history.history` 的入参依次为 `D:\SigForge\data`、`D:\SigForge\data_runs\research_archive\binance_usdm_v1\pit_registry.v1.json`、`D:\SigForge-V1\research-rc2\precision_snapshot_20261214.json`。返回对象用 `recover_mapt_sources.json_bytes` 计算摘要，对照 `history.json`。数据池或主库合法更新后如不符，应保留旧证据并新建版本。恢复数据可经 `normalize_mapt_data.load_checked` 按分区校验读取。身份与数据指纹须先对照已固定清单，不能由传入者自行宣称合格。

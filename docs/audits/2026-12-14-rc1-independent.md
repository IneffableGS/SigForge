# SigForge V1.0 RC.1 独立审计 · 2026-12-14

**进入集中修复 PASS。正式发布 BLOCKED。** 本次只审计原候选，未修复实现或放宽门禁。详见[机器可读结果索引](2026-12-14-rc1-independent.json)，包含全部失败节点、跳过分组、复验命令和证据摘要。

|判断|状态|依据|
|---|---|---|
|Engineering Readiness|FAIL|两平台调度失败，发布依赖解析失败。|
|Research & Financial Validity|PARTIAL|历史探索可复算，真实成本、可交易集合及独立盲测未建立。|
|Autonomous Trading Readiness|FAIL|Paper 有完整演练，账户级持仓校验存在反例。|
|Cloud Deployment Readiness|FAIL|私有观察进程可启动。冷安装失败，升级回滚与远程验收未完成。|
|Overall Release Readiness|FAIL|独立门禁未全部满足，保留 P5_FAIL_CLOSED。|

## 1 · 版本与发布制品

- PASS — integrated 初始 HEAD `0e06720e5c3cde4713525d6ac351d33d8d4f2c08`，唯一直接父提交 `c1b4fc63cf6ed6da192c06250347b5b0133cd090`。两者只差 7 份文档。全仓测试取前者，发布包取后者。六项依次为 9af29767、898f4123、1c2dd826、b3ffc381、c1b4fc63、0e06720e。开工时远端 340211dba351b0857c2b1e731cecb0433a74df7a，本地领先 26 项。审计文档提交在上述候选之后。
- PASS — 暂存区空，原 12 个修改和 6 个未跟踪文件。用 2026-12-12-frameworks/local-baseline.json 验证 17 个内容摘要，DESIGN.md 核对原始基线前缀和第 278 行唯一差异。隔离的两份 Windows Git 副本及 Linux 快照都来自提交。交付前全部 18 项与审计开工指纹相同，另复核 1,525 个外置证据文件。未将 WIP 放入候选。
- PASS — D:/SigForge-V1/release/rc.tar.gz 的 SHA-256 为 `456ae643285a0e677a73e5eb8f4b599b15b531adee02b6db7b460cc025fd4e5c`。1,398 个唯一普通文件，全部 1,397 个清单条目摘要吻合。独立按 deploy/rc/package.py 的范围导出父提交，1,255 个源码、配置和脚本完全一致，另有 REVISION、141 个 UI 文件及清单。Python 项目版本仍为 0.6.0。清单详见外置 baseline.json 的 all_files。
- PARTIAL B01 — 常规 Vite 构建 124/141 路径及字节匹配。采用原构建的单空格 VITE_SIGFORGE_API_KEY 和 envDir=false 后 141/141 匹配。只证明所用依赖下展开内容一致，未证明压缩包可逐字节重建或有供应链签名。

## 2 · 全量工程回归

|范围|状态|收集|执行|通过|失败|错误|跳过测试|排除|取消|另计收集跳过模块|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Linux 全仓|FAIL|10530|10519|10368|2|0|149|11|0|3|
|Windows 全仓|FAIL|10533|10530|10308|18|57|147|3|0|2|
|前端 52 文件|PASS|377|377|377|0|0|0|0|0|0|
|Windows 专属复验|PASS|28|8|8|0|0|0|20|0|0|
|治理及 Characterization 复验|PASS|165|165|165|0|0|0|0|0|0|

- PASS — 独立 collect-only 与 JUnit 核对。执行列为选中项，包含运行时跳过。pytest 摘要将模块跳过也计入，Linux 显示 152、Windows 149。两者均缺 gplearn 和 cryptohftdata，Linux 另跳过 test_memory_chroma。两平台各有 11 个通过的子测试，未重复计数。Linux 1403.40 秒、37 个警告，Windows 1998.03 秒、31 个警告。Linux 初次 shell 引号拆分使 pytest 运行 0 项，保留 linux.log，正式全仓为 linux2.log。
- PARTIAL E01 — Windows 全仓第一轮 GIT_CONFIG_GLOBAL=NUL 导致 git init 等失败。另有缺 USERNAME 导致 getpass 回退到 pwd、模型导入重复注册、缺副本 .venv、版本证据缺失等。隔离副本改用外置空 Git 配置、标准 .venv 位置和普通用户名，产品文件未变。按 classname 和 name 逐项核对全部 75 个错误或失败，73 个定向复验通过，2 个锁冲突仍失败。未将复验合并成一次全仓通过，也未逐变量隔离所有失败的因果。专属脚本三轮分别 6、1、0 个失败，仅 dry-run 和验证。Windows 缺 statsmodels 跳过的合成 campaign 用例另以已有 modeldeps 复验 PASS。
- PASS — Linux 全仓内治理 148、Characterization 17、按路径统计的架构 6、持久化与迁移相关 38、Paper 相关 82、研究与行情相关 17 均通过，分组有重叠。Windows 持久化与迁移分组 38 通过。未在正式数据库执行迁移，跨库一致恢复 NOT_RUN。
- PASS — TypeScript、Vite 生产构建、Ruff 0.15.21 按仓库规则通过。前端没有独立 lint 脚本，前端单独 lint NOT_RUN。主入口约 1,059 kB，仍有大块警告。
- FAIL G01 — 两平台均为 tests/test_run_single_evaluations_amended.py 的 test_scheduler_runs_the_amended_script_and_lists_withdrawn_units、test_unit_withdrawn_after_its_holdout_replica_failed_is_never_recorded。返回 2，断言期望 0。H-ACTIVE-4H 与 low_vol_forward_evaluate 明确报 risk_metrics.py 指纹不符。此前 Linux 另四项（边界覆盖、晋级梯级、日报迁移建议、实验客户端动态计划）本轮 Linux 均 PASS。
- PASS — tools/ops/verify_lock_origins.py 对照原始提交，H-lowvol、holdout-1、holdout-2、unit-amendment 分别 15/18/16/9 项一致。当前三个锁有漂移，除 risk_metrics.py 外，第一批还涉及 factor_screen、data_usage 和 binance_vision，第二批还涉及 data_usage。6e98a330 将 risk_metrics.py 规范化 SHA 从 0bb7395c… 变为 b915745c…，追加 downside_deviation、sortino、cagr、max_drawdown_from_equity。原 sharpe、max_drawdown、calmar 语法树一致，无法据此豁免整文件校验。
- PASS — 复核 618f4408 及远端基线至候选的变更路径，Frozen Zone、Evidence Freeze 相关源码、原策略身份和授权文件、历史锁和关闭合同未见对应改动。AGENTS §8、CLAUDE、ADR-0518、CHANGE-LEDGER 012、PRODUCT 与限定探索、Paper 权限边界基本一致。DESIGN 与部署说明中的只读需限定为外部路由，内部初始化见 D02。上述文档因审计只读未改。
- BLOCKED G02 — governance check 命令退出 0，原 verdict=PENDING。governance_state 指明 2026-08-31 至 09-03 连续性缺失及 post-P5 关闭。未重建历史链。其余静态门禁 PASS。

## 3 · 金融事实与研究审批

D:/SigForge-V1/research 固定快照使用 mode=ro、immutable=1。外部脚本独立计算，不调用原研究执行入口，不生成新试次或重建历史证据。

- PASS — 20 个标的各 131,040 根分钟数据，合计 2,620,800 根，逐标的核对 UTC 连续性、正价、开收在高低区间内。所有者附件、协议、快照、intraday_specs、110 条账本前缀、206 条中间与 436 条最终摘要匹配。重算 436 条 exploration_fingerprint。新增 326 个唯一规格，逐一核对 ledger.parameters.campaign、claim、status、result SHA 与不授权标识。96 RECORDED、230 SUCCESS，0 FAILED，仅数 SUCCESS 会漏动量。首末试次 01:14:35–01:18:23 UTC，无交叠。
- PARTIAL R01 — 原未启用草案到期后，v2 以此前继续指令登记首次激活 01:14:15 UTC。load_grant 核来源和协议，preflight 核规格和季度预算，存在 worker.lock、独占目录、单试次、0.25 秒看门狗、REVOKED 和八小时截止控制。线程环境变量仅在 CLI 检查。硬 CPU/内存配额、跨副本防重与中途撤销后的真实恢复未证明。先 claim 后 append，硬停可能只留下占位。依赖受管文件和目录权限，缺独立签名。未重跑已耗用授权。
- PASS — 动量覆盖 12 标的、5/15/60/240 分钟、12/26 与 24/52 两组。逐笔核方向、前序收盘、开盘及 3.5 bp 滑点、数量步长、非重叠、部分成交、手续费与净额。11 月退出日净额除以 100000 加此前已实现净额，96 项中 25 正，中位 −5.918338%。独立账户不合并。共 23,094 笔，8,104 笔有 TP1 标识，37 笔跨留出边界。
- PARTIAL R02 — 302 笔 TP1 成交缺 partial_fills（298 反向、4 样本末）。intraday_backtest.py 约 1600–1693 的两个出口只复制 open_pos.metadata。案例 IS-20261213-01 的第 378 笔。仅用已记录分笔有 300 笔超过舍入误差；补推 302 笔时若入场柱允许触发 TP1 仍有 8 笔不符。按实际从下一柱检查、半仓按步长下取整、计跳空与滑点，全部 302 笔毛额、手续费和滑点在序列化精度内。推算不恢复原始成交证据。
- PARTIAL R03 — 4,637 笔 signal_reverse_exit 按产生动作的同柱收盘模拟，25 笔样本末按最后收盘模拟，记录时间为柱起点。OHLC 无法还原真实触发时刻。已记录 485 笔跨日部分止盈，另推算 96 笔，合计 9 笔在切分前部分止盈、切分后整体退出。全单净额落在最终退出日，不能解释为逐日现金流或盯市回报。
- PASS — 用每小时最后一分钟收盘，重算对数收益平方和与 24/168/720 小时窗口，按 4 小时缩放。非重叠 4 小时目标，满 120 个成熟样本后 OLS，每 168 小时扩展重拟合，留出期间仅使用已成熟标签。朴素基准用 24h 缩放方差。QLIKE 为 r−log(r)−1，r 为真实方差除以预测方差。每组 179 点，HAR 最大绝对差 <3e−13，20 组只有 2 组优于朴素基准。用此前最多 120 个折外残差及拉普拉斯平滑复算概率，Brier skill 12 正，中位 0.006092。
- PASS — 只取 9–10 月 1,464 小时价格。190 对各固定一个方向，含截距回归、残差无常数 ADF、AIC 选滞后、MacKinnon N=2。最大 p 差 <3e−14。原始 p<0.05 有 15，5% BH 和 Bonferroni 各 1，BY 0。DOGEUSDT/XRPUSDT 的 p=0.000180306，BH q=0.0342581。共享标的与时段引入依赖，未逐对确认 I(1) 与稳定性。校正为事后诊断。参照 [statsmodels 协整](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)和 [FDR](https://www.statsmodels.org/stable/generated/statsmodels.stats.multitest.fdrcorrection.html)。
- PASS — 重新枚举并按紧凑 JSON SHA256 排序，前 20 对与预锁一致，未见按 p 回选。复算 168h 回归、24h 残差样本标准差、z 入场 2/退出 0.5/止损 4、权重、下一期收益和单边 8.5 bp 换手，40,320 条状态及净回报一致。留出各 720 小时，8 正，中位 −5.325146%；双倍成本 6 正，中位 −9.069988%；末端 11 组仍持仓，额外清仓敏感性中位 −5.365425%。5 组在留出首个时点有敞口。
- FAIL R04 — stat_arb_backtest.py:336–388 共 6 次 stop_z 后同柱同方向重入，交易表记录退出再开，成本只计前后权重差。RC-pair_controls-011 在 1793894400000 的净换手费约 0.073 bp，若先清后开按两次满额应为 17 bp。两种语义不可同时作为真实执行依据。水平价格回归 beta 直接转换为名义权重也不同于持有 beta 单位的价差。
- NOT_COMPARABLE R05 — 固定存续池缺完整历史可交易及退市时间，8 标的 64 规格因精度不足未领取。动量 5 bp 费和 3.5 bp 滑点为假设，滑点已进入成交价。资金费 0 仅表示未建模。真实结算、冲击、点差、排队与可见时钟未证实。未证明预锁前从未查阅 11 月，未作正式 PBO/DSR/CPCV 认证。无有效 Alpha 结论。

## 4 · 市场数据与工作台

- PASS — 从 market/pilot、market/second 原始分段重建两个标的订单簿。按 [Binance 订单簿规则](https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/How-to-manage-a-local-order-book-correctly)舍弃过早更新，首帧覆盖 lastUpdateId，后续 pu 对前 u，零量删除、数量绝对替换。首轮各 241 次、第二轮各 465 次更新，检查点序号和最终十档均一致，无交叉。每段采集各标的只有一次快照，真实重连 NOT_RUN，断流恢复仅有代码与合成验证。没有新增联网采集。
- PARTIAL M01 — 首轮 BTC/ETH 去重逐笔 3,728/4,270，BTC 两个单号缺口无端点佐证，原因未确认。第二轮 9,108/5,225，重叠 140,892/148,775 条，内容无冲突。BTC 相邻两个 1,000 条 REST 窗口间隔 947 ms，前窗止于 8514655945，后窗始于 8514656179。缺口与 89 个聚合区间相交，148 个不同首尾 ID 位于其中，29 个单号聚合，88 个区间完全在缺口内，合计量 12.485 BTC。能确认本地覆盖不足，不能断言全部 233 个整数是公开成交，也不能推断交易所丢单、网络丢包或精确丢笔数。
- PARTIAL M02 — 第二轮聚合号连续，BTC/ETH 为 3,242/951 条。标准化片段从可用盘口起始，头部少 58/2 条，余下 3,184/949 条与原流逐条一致。头部裁剪与 REST 缺口相互独立。文件轮转不保证全历史，未证明有自动补洞。
- PARTIAL — 本地记录时间减 E 的第二轮中位深度延迟 180.5/177 ms、聚合 188/176 ms，深度 P95 288/221 ms。聚合 T 是成交时钟，E 是发布时钟。OI 各 12 次，接收减 time 中位 4448/5706 ms。标记与 Funding 更新各 118 次，T 均晚于 E，为下一结算时点，未证明实际扣款。无时钟校准，差值不可直接解释为网络单程延迟。
- PASS — Chromium 全部请求本地拦截，使用发布包等字节 UI 和实际 campaign.json，326 行的 ID、标的、状态及呈现字段在百分比三位小数或六位有效数字舍入范围内一致。未呈现的完整流水、筛选校正及真实资金费未纳入。
- PARTIAL M03 — 31 次连接断开、124 次换标的，交替读取原 STOPPED 与 HTTP 503，未继续渲染有效报价，断开观察窗口内请求停止。244.05 秒，GC 后节点 2,959，监听器 225–244，堆 6.03 → 6.67 MB，峰值采样 6.85 MB。不能认定泄漏，也不能证明长期无增长。当前 RUNNING 行情、长会话、浏览器证书联测 NOT_RUN，前次真实刷新仅历史证据。

## 5 · Paper、组合与权限

- PASS — 在隔离 Linux 将 SIGFORGE_PAPER_REPLAY 指向第二轮两个标准化文件，运行 test_paper_replay.py::test_paper_cycle，哈希与前次一致。示例按初段振幅分配 50%/40% 权重、20 USDT 预算，数量下取整。合成 Decision 与 D7 → attempt → propose → reserve → begin_submission → confirm_and_execute → FakeExchange → protector → 取消关联单 → settle_flat。回放毛额 +0.0087540 USDT。跨进程 spawn 竞争同一预算用例通过，SQLite BEGIN IMMEDIATE 约束同文件预留。
- FAIL T01 — 隔离复用 _case、_scope，账户只配置 BTC、ETH，模拟余额 200 USDT，预算 20 USDT。空仓准入，给 ETH 设置 2 单位未登记库存拒绝 UNTRACKED_INVENTORY，改为范围外 SOL 同额库存仍进入 SUBMITTING。止于准入，无真实订单。paper_portfolio_budget.py 的 begin_submission 仅遍历 scopes 与已知持仓，缺整账户未知标的核验。
- PARTIAL T02 — 预留、提交、结算均限定 FakeExchange。未决普通单、未知状态、撤销、过期、重复尝试与异常结算有拒绝逻辑。保护单 ID 及 reduceOnly 检查不证明方向、数量、触发值覆盖。按止损比预留不能保证跳空和费用上界。结算依赖完整双腿与零费用。跨服务一致性、部分成交接管、撤换竞态、崩溃后继续交易未全面验证，预算与 D7、OMS 分属不同事务。
- NOT_COMPARABLE T03 — 回放按 E 排序，BTC/ETH 入场事件到本地还需 182/168 ms。测试显式确认审批、设置仓位、触发条件单并撤销兄弟单，未扣费用、冲击和 Funding。src 和 scripts 中 PaperPortfolioBudget 仅定义文件命中，完整装配在测试。未证明常驻生产自主执行。Demo 与 Mainnet BLOCKED，未改变 S1/S2/S4 或人工审批。

## 6 · Linux、安全与恢复

- PASS — 断外网 Linux 上对原包运行 deploy/rc/smoke.py，校验清单、临时证书、无客户端证书拒绝、GET /health 与 /symbols、前端、两个原快照、损坏快照 503、写方法及非白名单拒绝。强杀后由脚本重启。两轮各 101 次 symbols 采样，首尾 RSS 各自持平（436528、408196 KiB），启动 13.39/9.59 秒。SQLite 合成 5,615,616 字节，准备及备份 341 ms、恢复回读 88 ms。
- FAIL D01 — 原 install.sh 在断网空轮包环境校验清单并创建 venv 后解析 aiohappyeyeballs 失败，旧 current 测试指针未变。另对 PyPI 做 Linux x86_64 预取和 aarch64 定向核验，sgmllib3k==1.0.0 缺二进制轮包，[PyPI 文件页](https://pypi.org/project/sgmllib3k/1.0.0/)列出源码包。独立阻断为 linux.txt 固定 sympy 1.14.0、mpmath 1.4.1，现场 METADATA 要求 mpmath <1.4。Jinja2 的 MarkupSafe 也未显式固定，通常可由解析补齐。用 RECORD 隔离出指定的全部 86 项、屏蔽旧源码后观察进程冒烟仍通过，无法据此认定安装或 pip check 通过。升级后回滚 NOT_RUN，失败前保留旧指针不等于回滚成功。
- FAIL D02 — serve.py 以分析角色关闭执行及记忆，但仍走 factory.py:921 → factory_cognitive.py:42–44 → training/bootstrap.py。完整依赖下，隔离工厂初始化创建 5 个 DB、3 个 h6/h12/h24 joblib 和 synthetic_ohlcv 标志；仅指定依赖时出现三条缺 sklearn 警告，健康检查仍能通过。观察路由只读，初始化有写入与非必要训练。未见冻结文件改动或输出进入真实生产。
- PARTIAL D03 — 127.0.0.1、CERT_REQUIRED、禁代理头和 WebSocket、只允许无查询 GET。内层两条 API 使用进程随机凭据。受测范围未见匿名读取或生产密钥。受信客户端等权，未核验多角色、轮换吊销、真实代理、systemd 自动恢复与限额。快照只有有限结构校验，依赖可信目录。海外及正式部署 BLOCKED，72 小时 NOT_RUN。

## 7 · 集中修复顺序与复测门禁

下表建议均未实施。P0 指生产准入风险，未发生真实交易事故。

|优先级|状态|问题与验收|
|---|---|---|
|P0 T01|FAIL|取得完整账户快照，与授权及预留双向核对。复放空仓、ETH、SOL、账户未知和并发变化，禁止任何未解释库存扩大风险。|
|P1 T02/T03|PARTIAL|专项授权后验证保护数量和方向、提交边界撤销、幂等恢复。注入部分成交、超时、跳空、重启和残单，逐笔核账，不得无证据释放预留。按接收时钟与完整成本复验。|
|P1 D01|FAIL|固定可解析的受信轮包集合。空账户离线安装、pip check、切版、回退和恢复读回通过。|
|P1 D02|FAIL|隔离观察入口与训练，新目录及重启不生成模型，不调用冻结决策链。冻结路径修改另审。|
|P1 D03|PARTIAL|独立批准后核验远端身份、撤销、逐路由拒绝、服务管理、告警及实际 72 小时运行。|
|P1 G01|FAIL|保留原锁，经审批绑定完整历史源码及依赖。两个调度测试按审核合同通过，错误版本仍须拒绝。|
|P1 G02|BLOCKED|维持历史关闭，不补缺日。仅在独立治理决定和有效连续证据下重新评估。|
|P1 R01|PARTIAL|统一授权、硬限额与中断占位核账。用合成授权注入抢占、超时和崩溃，验证不漏计或重放。|
|P1 R02/R03|PARTIAL|所有出口保留分笔，区分信号、成交、可见与记账时刻。覆盖跨日和跨样本，逐腿复算且不发生同柱穿越。|
|P1 R04|FAIL|明确止损重入语义，平仓再开按双向计费，净仓调整须与交易表一致。六例逐事件核对。|
|P1 R05|NOT_COMPARABLE|新研究预登记 PIT、精度、结算、检验族和独立留出，共享资金逐事件验收，禁止改写旧试次。|
|P1 M01|PARTIAL|对高负荷窗口补偿或显式拒用，保留来源与缺口，不得由聚合伪造原始逐笔。|
|P2 M02/M03|PARTIAL|输出起点裁剪、时间误差与覆盖信息，联测断流、长期订阅及堆保留。|
|P2 E01|PARTIAL|固定 Windows 用户、Git、虚拟环境与依赖，在新干净环境单次全仓复验，保留失败清单。|
|P3 B01|PARTIAL|固定工具链及无密钥构建参数，独立重建逐文件比较，记录大块预算。|

部署依赖与观察入口、历史兼容、研究时钟、数据治理可并行修复。T01 关闭前禁止扩权。后续在新版本回归，P5 与实盘准入独立裁定。

## 8 · 复核入口与边界

外置根目录为 `%LOCALAPPDATA%/Temp/SF-RC1-Independent`。保留失败日志、脚本与 JUnit；临时制品不承诺永久可用。索引列出摘要。历史证据、凭据和原始数据未纳入本次提交。

- Windows Python 3.11.9，独立 Git 复制与临时 HOME、TEMP，候选 src 优先，复用依赖，CI=1、无用户站点、离线模型、Python 非本机连接和正式仓库非依赖路径防护。Windows 为进程级隔离，不宣称系统级断网。Linux WSL2 Ubuntu 24.04.3 aarch64、Python 3.12.13，独立网络/进程/挂载命名空间，chroot、UID 65534、无 capabilities、仅 loopback，4 核亲和、单进程 4 GiB 虚拟地址上限。两边不挂载真实研究库到测试副本。未用显式 --deselect 排除本地库用例，隔离副本不含本地库，由项目守卫跳过。
- `python -B -m pytest -p no:cacheprovider -q -ra --tb=short --junitxml=<外部路径>`，Linux 加 `-m "not windows_only and not embedding_integration"`。Windows 默认排除 embedding_integration。单独收集采用 --collect-only -q。具体复验范围见索引 commands。治理与锁检查首轮受无效 Git 配置影响，保留 gov.log 和 locks.log，正式复验 gov2.log 与 locks2.log 对应 `python -B -m sigforge.governance check` 和 `python -B tools/ops/verify_lock_origins.py`。
- `ruff check --no-cache src tests scripts tools deploy/rc`。Node v24.13.0、Vite 6.4.4，使用复制的 node_modules，`tsc --noEmit`、`vite build --outDir <外部目录>`、`vitest run --no-cache --maxWorkers=1 --minWorkers=1`。精确构建通过 Vite build({envDir:false,build:{outDir}}) 与单空格占位。ui.py 断外部请求。
- fin4.py 全量拆腿，fin5.py 增补同柱计时诊断，tp2.py 复核缺元数据部分止盈。毛额舍入容差 0.000051 + 数量 × 1.01e−6，费用及滑点 0.000051 + 数量 × 1e−9。早期整笔假设、序列化、可选字段和入场柱误差留在 fin 至 fin5 和 tp 日志。extra.py、market.py、supp.py、paper.py 分别核账本、行情、交易和模拟准入。
- 执行 `python -IB deploy/rc/smoke.py <隔离输入目录>`，输入 rc.tar.gz、campaign.json、live.json。临时账户 releases/rc 执行 `PIP_NO_INDEX=1 sh deploy/rc/install.sh`。另用 pip download --only-binary=:all: 校验轮包。subset.py 读取 RECORD 和 METADATA，obsboot.py 仅检查临时状态。未购买服务器、公开服务或调用实盘。

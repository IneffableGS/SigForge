# SigForge 未决问题登记表

> 维护规则：发现但当轮未修复的问题都登记在这里；修复后把状态改为“已修复”并写明提交或文档，不删除行。
> 状态：`待决策`（需要所有者或 Human Gate）、`待数据`（需要时间积累数据）、`待实施`（已有方案、未排期）、`观察中`（已缓解，需持续确认）、`已修复`。
> 起始日期 2026-10-25；来源：`docs/refactor/2026-10-24-system-audit-and-evolution-plan.md` 及其执行记录。

## 需要所有者 / Human Gate 决策

| 编号 | 问题 | 证据 | 为什么暂未修复 | 建议 / 下一步 | 状态 |
| --- | --- | --- | --- | --- | --- |
| OI-01 | phase13 面板积累停止（最后时点 2026-10-18T12:00） | `data/phase13_accumulation.ndjson`：exit 3（守卫要求的 `data/phase10_r1/*.db` 基线已被删除）、exit 2（回填直连 `api.binance.com` 遇 451）；计划任务已禁用 | 恢复需修改受保护的 phase10 守卫或找回基线；属于历史证据边界 | 建议暂不恢复：4h K 线可随时免费回溯，面板已有 1144 个时点（超过 210）；若要恢复，先由所有者决定基线处理方式并记入 CHANGE-LEDGER | 已修复（HG-AUDIT-1025-10，`62969d3`：phase13 正式退役，守卫与证据不动） |
| OI-02 | `ValidationPolicy.sharpe_min = 1.0` 作用于未年化的每期 Sharpe；Calmar 用每期均值当年化收益 | `layer7_evolution/alpha/scorecard.py`（`periods_per_year` 默认 1）、`alpha/policy.py:47-49`、`alpha/governance.py` | 改口径会改变门禁判定 | 由 Human Gate 决定：年化口径 + 重新标定门槛，或保留并改名为“每期 Sharpe” | 部分完成（HG-AUDIT-1025-05，`b964d71`：年化指标与回放已完成，门禁语义未变；门槛未定，先解决 OI-26） |
| OI-03 | 其余 15 个 SigForge 计划任务均被禁用，无记录 | `Get-ScheduledTask SigForge*`：Micro13、HBboCD、NativeSoak、P0、P5、Runtime 等，最后运行均在 10-19 前后 | 不知道是谁、为何禁用；部分绑定研究单元或 P5（已 FAIL_CLOSED） | 所有者确认哪些应删除、哪些应恢复；新的采集任务（`SigForge-Derivatives-Accumulate`、`SigForge-Market-Streams`）不受影响 | 已修复（HG-AUDIT-1025-11，`62969d3`；10-25 所有者在管理员会话中注销其余 9 个，复查 17 个存档任务均已不存在） |
| OI-10 | 两个玩具级趋势规则回测仍在 CLI 中 | `application/backtest_service.py`（“finance-agent style”）、`application/walk_forward.py` | 删除会改变 CLI 命令集（golden） | 同意后移除并更新 `tests/characterization/golden/cli_commands.json` | 已修复（HG-AUDIT-1025-08，`0885e1c`） |
| OI-11 | L2 ml-direction 模型没有预测能力 | `data/research/l2_eval_20261024/*.json`：BTC、ETH × 6/12/24 小时共 6 组，无一组显著优于最佳基线（McNemar p ≥ 0.31），Brier 全部差于气候态 | 是否把它移出默认决策路径属于产品与治理决策 | 建议：保留在 research 阶段，从默认融合中降权或移除；新模型须先通过 `scripts/research/l2_long_history_eval.py` | 已修复（HG-AUDIT-1025-03，`185b66e`：ml-direction 融合权重 0；进入默认融合的门槛已写入决定记录；10-26 规划 `docs/refactor/OI-11-L2-SKILL-PLAN.md` 第 1 步 HAR 波动率模型在 20 个币上全部显著优于基线，已经规范闸门晋级到 research / backtest，paper 待冻结系数之后 ≥ 30 天的前瞻证据：计划任务 `SigForge-Vol-Paper-Advance` 自 2026-11-24 起每天检查，满 30 天后只评估一次，PASS 即经闸门晋级 paper，FAIL 为终局（HG-VOL-PAPER-1026）；仓位已预先有条件批准（HG-VOL-SIZING-1026）：达到 paper 且 PASS 后自动成为 `risk_budget_v0` 的波动率输入，此前与 FAIL 时仓位逻辑不变，第 3 步反转因子已预注册 H-XREV-4H） |
| OI-15 | `TurtleAgent`、`MeanReversionAgent` 已定义但未接入，bandit 的臂却引用其 id | `layer4_decision/agents/schools.py:42,82`、`layer7_evolution/bandit/arms.py`；bandit 只观测不结算，但臂 id 已写入评估账本并用于 `rebuild_policy_from_ledger` 回放 | 删臂会让历史账本无法回放；接入则改变决策行为 | 结合 P3 简化一起决定：保留臂 id（账本兼容）并在 scorecard 中标注“未接入”，或接入两个流派 | 已修复（HG-AUDIT-1025-09，`5fb6ffb`：两个流派臂保留 id、不可选） |
| OI-17 | 研究 universe 仍含 MATIC/USDT（合约已改名 POL） | `data/universe/binance_spot_v1.json`；衍生品与流采集已在脚本中排除 | universe 文件是受治理的合同（有指纹） | 由所有者决定是否发布新版本 universe | 已修复（HG-AUDIT-1025-12，`7492b35`：v2 发布、新采集器已切换；10-25 FX-18：机会服务与 `sf alpha claim assess` 默认改用 v2，候选只取 universe 内的标的；H03 绑定的 claim 适配器仍默认 v1，可显式传入其他版本；v1 文件与既有证据不动） |
| OI-22 | 默认 `sf analyze`（不带 `--profile`）走全局开关：情景仿真、L4 LLM 辩论都开启 | `application/profile_router.py`：情景须“全局开且 profile 开”；`live_credible.py:156` 预检要求全局辩论开关为 true；`watch_fast` profile 已关闭两者 | 改全局开关会让 `live_credible` / `single_deep` 深度分析失去情景仿真且预检失败 | 产品决策：默认 analyze 改用 `analysis.default_profile`（`universe_momentum`），或保持深度、快速分析显式用 `--profile watch_fast`；改 CLI 默认需更新 golden | 已修复（HG-AUDIT-1025-04，`1b71952`：默认 `analyze_fast`，门禁不变） |
| OI-04 | 因子 IC 的 `window_days` 实为“面板时点个数”，4h 面板上 30 个时点只覆盖 5 天 | `layer2_factor/ic.py compute_ic_from_store`（`list_timestamps(limit=window_days)`）；该字段是 `factor_ic` 表主键，并贯穿 claim/evidence 层（`claim_evidence`、`claim_guards`、`claim_verdict`、`campaign_readiness`）、ADR 0513 验收口径与 `docs/audit/parity_baseline/` 基线 | 直接改为真实天数会改变证据含义与历史基线的可比性。10-25 已做补充式修正：`FactorICResult` 新增 `window_start_ts` / `window_end_ts` / `window_span_days`，如实记录实际覆盖的时间 | 推荐：保留 `window_days` 的历史含义（文档化为时点数），新增显式 `window_points` 与按天计的窗口参数，以新证据 schema 版本引入；旧证据不重算 | 已修复（HG-AUDIT-1025-06，`0f1293e`：`window_unit` points/days，证据格式 v2） |
| OI-26 | 因子假设的 Sharpe / Calmar 门禁衡量的是市场收益，不是因子收益 | `validation_runner.factor_window_returns`：每个时点取所有标的前向收益的等权平均；回放（`data/research/sharpe_unit_replay_20261025.json`）中 H06（`ret_4h`）与 H07（`ret_24h`）的 window_returns 完全相同 | 改风险指标的收益定义会改变门禁语义 | 推荐：因子假设改用因子组合收益（如按因子值排序的多空分位组合，扣除成本），旧证据不重算、以新证据版本引入；之后再用回放标定年化门槛（OI-02） | 已修复（`5421121`：因子假设的风险关改用因子多空组合收益，新证据标识 `factor_long_short_q30_v1`；旧证据不重算） |
| OI-18 | 重训沿用 model_id，自动继承原晋级记录，不重新审查证据 | `layer2_forecast/training/manifest.py model_id`；research 阶段只要求 manifest | 改身份规则影响晋级治理 | 讨论是否在 model_id 中纳入训练协议版本，或晋级记录绑定 manifest 指纹 | 已修复（HG-AUDIT-1025-01，`05b16bd`：身份只含训练输入，晋级绑定 manifest；6 个模型已重训并在 research 重新准入） |
| OI-30 | ETF 资金流（`etf_flow_24h_usd`）从未有过数据，分析里一直是降级状态 | 10-25 数据源健康矩阵（HG-BORROW-1025 第 1 项）首轮：`farside.co.uk` 对 httpx 一律返回 403（浏览器 UA、Farside 源自身 UA 都一样），同一 URL 用 curl 返回 200，是按客户端 TLS 指纹拦截而非 UA；`data/etf_flow/` 下没有任何同步文件（`sf admin etf-sync-farside` 同样失败），`data_providers.etf_flow.url` 为空，`provider: auto` 因此一直返回 `no_url` | 修复需要新增依赖（模仿浏览器指纹的 HTTP 客户端，如 `curl_cffi`）或配置付费数据源的 key，均需所有者决定 | 选项：(a) 引入 `curl_cffi` 只用于 Farside 抓取（新依赖要过 dependency-audit）；(b) 配置 SoSoValue 等 JSON 源的 key；(c) 维持现状并在分析中明确“无 ETF 数据” | 已修复（10-25 所有者选 (a)，FX-20） |

## 需要时间积累数据

| 编号 | 问题 | 证据 | 下一步 / 触发条件 | 状态 |
| --- | --- | --- | --- | --- |
| OI-06 | 实测往返执行成本尚无有效结论 | 首批约 1 小时流数据断线多，按 3 秒新鲜度过滤后无合格样本（`data/research/execution_cost_20261025.json`） | 积累 ≥ 24 小时干净数据后重跑 `scripts/research/measure_execution_cost.py`；再决定研究成本假设是否从 17 bps 更新（需记录来源） | 待数据 |
| OI-11a | ETH 的 L2 长历史评估 | 10-25 完成，已并入 OI-11 | — | 已修复 |
| OI-12 | `extended` 特征依赖只有约 30 天历史的 OI | Binance `openInterestHist` 保留期；`training/extended_features.py` | OI 自积累满一年（`SigForge-Derivatives-Accumulate` 自 2026-10-24 起）后重评 | 待数据 |

## 已有方案、待实施

| 编号 | 问题 | 证据 | 方案 | 状态 |
| --- | --- | --- | --- | --- |
| OI-08 | 实时模拟交易服务 | 10-25 完成 `application/quote_paper_account.py` 与 `/api/simulation/paper/{state,orders,settle}`；委托可带 `clientRef`（前端传意图 id），每笔成交记录决策时中间价并给出 `slippage_bps`（implementation shortfall）；真实盘口端到端验证通过 | 不需要服务端定时撮合：盘口持久化，晚撮合仍用决策之后真实到达的报价，结果相同 | 已修复 |
| OI-09 | 4 套模拟执行并存 | 10-25：前端 `useExecutionDesk.ts` 本地账本已移除，demo/paper 改走后端模拟账户（按记录的盘口成交，平仓与紧急平仓提交反向市价单）；顺带去掉主网持仓映射里按开仓价编造的止损止盈 | 剩余：评估 `paper_exec` 桥与 `production_simulation` 能否并入模拟账户；`FakeExchange` 受控链按设计保留为工程证据 | 已修复（10-25 评估完成：`paper_exec` 在冻结区 `layer5_execution/bridge/`，不可改；`production_simulation` 用 FakeExchange 验证真实执行管线的工程正确性，用途不同；二者都不再并入报价模拟账户） |
| OI-13 | 26/31 个包互相循环依赖 | 治理检查 `architecture_boundary`：`scc_count = 1`，10-25 起输出 `largest_scc_size = 26` | 强制“只减不增”需要在 `config/governance.yaml` 写入经 Human Gate 批准（`approved_at`）的上限，AI 不能代批；度量已就位 | 推荐：批准上限 26 并设为 BLOCK，之后每拆出一个包就下调；拆分从 `contracts`、`core` 等基础层的反向边开始 | 已修复（HG-AUDIT-1025-07，`4fedd05`：上限 26，BLOCK） |
| OI-14 | analyze 延迟高 | 10-25 空闲时实测 3 次 `sf analyze BTC/USDT`：281–300 秒。阶段：启动 16–36 秒、L1 行情 + 健康检查约 48 秒（其中健康检查前约 28 秒）、**L2 约 85 秒（主要是 Kronos 多周期推理）**、L3.5 情景 22 秒、L3 研究 28 秒、L4 合议 29 秒、报告 33 秒（原始记录 `data/research/latency_20261025/`） | 已试移出 Kronos 并撤回：`training/manifest.py config_fingerprint` 把 `forecast.models` 列表纳入指纹，ml-direction 的 `model_id` 随之改变，现有产物与晋级记录全部失配，准入 fail-closed（analyze 中止于 L2 健康检查）。改用 `kronos.enabled: false` 指纹不变，但会让 `live_credible` 预检的 Kronos 项失败 | 需决策：(a) 移出 Kronos 并按新配置重训 ml-direction、重走准入与晋级（结合 OI-11：该模型本身无预测能力）；或 (b) 让 `config_fingerprint` 只包含影响 ml-direction 训练的字段（改身份规则，属 OI-18）。其余已查清：L1 段（单独测 9 秒、完整 analyze 中 48 秒）由网络源与新闻 LLM 主导，波动大（RSS 源 22 秒超时、LLM 缓存未命中）；报告段是同步 LLM 叙事，已移出事件循环并限时（FX-15），耗时本身仍在，是否保留 LLM 叙事并入 OI-22 一起决定 | 部分完成（`sf analyze` 281–300 秒 → 约 30 秒；10-25 FX-21：LLM 客户端复用共享 SSL 上下文，冷启动证书加载 7.0 → 1.6 秒，L3 13.3 → 11.0 秒、报告 7.5 → 4.3 秒，实测端到端 27 秒；剩余主要是 L3 `hybrid` 插件与 CIO 叙事的 LLM 网络时间，是否保留等 OI-27 的证据。未做：L2/L3 并发（L2 推理在事件循环内同步计算，收益 ≤ 3 秒且改变事件顺序）；chromadb 延迟加载（会改变 L6 落盘行为）；偶发的退出等待约 7–8 秒，三次复现未出现，推断为取数线程卡在超时上，观察中） |
| OI-20 | 全量测试偏慢 | 10-25 全量（-n 4）10 分 26 秒，8681 通过、0 失败。最慢两个是 `test_collector_reconnect.py`（42 + 40 秒，在等真实的指数退避），已改为不等待退避、由序列结束触发停止，降到约 1 秒；其余慢测试每个 15–19 秒，都是构建完整 app 或跑 analyze 的集成测试（`test_alpha_outcome_closure`、`test_m5_smoke`、`test_bridge_pipeline` 等） | 目标 ≤ 8 分钟：为集成测试引入会话级共享的只读 app fixture；内存不足时 CI 并发按内存设定 | 已修复（`8723f8f`：会话级缓存确定性的 bootstrap 模型训练，全量测试 8 分 40 秒 → 5 分 14 秒；`test_collector_reconnect` 82 秒 → 1 秒） |
| OI-05 | `scripts/` 不在 lint 范围 | 15 处样式问题 + 1 个从未能解析的脚本（`scripts/research/rg05_v2_execute.py`） | 10-25：CI 改为 `ruff check src tests scripts`；历史证据脚本按文件、按规则豁免现有问题（`pyproject.toml` `per-file-ignores`），不改动脚本本身；无法解析的历史脚本列入 `extend-exclude`；新脚本必须干净 | 已修复 |
| OI-25 | `config/sigforge.yaml` 等文件中部分中文注释是乱码（UTF-8 被按 GBK 解码后再存为 UTF-8，且有字节丢失） | 例：第 24、48、396 行；2026-07-12 `ec444e3` 时已存在 | 只影响注释、不影响解析；原文无法逐字还原 | 有人熟悉原意时按语义重写注释，不做机械反解 | 已修复（`8799396`：两份配置共 46 处注释按语义重写，有效配置逐字段不变） |
| OI-27 | LLM 组件（L4 辩论、L3.5 情景、新闻 LLM、CIO 叙事）对决策质量的价值未评估 | HG-AUDIT-1025-04 已批准评估设计；目前只把前三项移出默认 profile，CIO 叙事仍在默认路径（约 7 秒） | 尚未实施 | 用同一批历史时点分别开 / 关各组件运行决策回放，比较方向准确率与成本后收益；有证据再决定它们留在哪些 profile | 进行中（`d56bded` 工具 + `ad3adc6` 定时任务 `SigForge-LLM-AB`，每天 08:10 / 20:10 记录 BTC、ETH 快速版与深度版并打分，到 2026-11-25；约 120 对样本后做配对检验。另：L3 `hybrid` 研究插件（13–17 秒）与 CIO 叙事（约 7 秒）也是 LLM 组件，在所有 profile 中都运行，不在本轮对照范围内，下一轮 A/B 再加对照组） |
| OI-28 | 验证流程尚未填充年化指标 | `validation_runner` 调用 `build_scorecard` 时未传收益 horizon 与采样间隔（需把 IC 时间戳传到这里） | 依赖 OI-26 的收益定义 | OI-26 定案后一起接入 | 已修复（`5421121`：验证流程传入 horizon 与实测采样间隔，新证据记录 `annualization`） |
| OI-19 | CHANGE-LEDGER `CHG-2026-10-005` 的 Commit 列写着 “not committed” | `docs/governance/CHANGE-LEDGER.md` | 10-25 追加 `CHG-2026-10-006` 记录其实际提交 `8ba03bb`、`2850244`（原行不改，台账只追加）；本批改动登记为 `CHG-2026-10-007` | 已修复 |

## 观察中

| 编号 | 问题 | 证据 | 缓解 / 观察方式 | 状态 |
| --- | --- | --- | --- | --- |
| OI-07 | 笔记本上的常驻流采集会因休眠、网络、外部信号中断 | `data/market_streams/runs.ndjson`；10-25 已定位并修复三个根因（FX-07～FX-09）；01:29 一次 `0xC000013A`（收到 Ctrl+C）退出，来源 UNKNOWN，已改为 `--daemon` 下忽略并记录 | 每 10 分钟自动拉起；观察 `runs.ndjson` 中 `sigint_ignored` / `exit` / `reconnect` 次数。10-25 07:00 统计：首批 7.6 小时覆盖率约 60%，BTC 19 段 > 60 秒缺口合计 2.9 小时（最长 40.6 分钟，含修复前的饿死时段与夜间休眠；休眠唤醒后按设计 fatal 退出、8 分钟内被拉起）；要做到 24 小时不断需常开主机。10-25 所有者选择先只改电源设置：插电时睡眠改为“从不”（本机只有 S0 现代待机，休眠未启用；合盖动作在本设备上未暴露）；关机与系统更新重启仍会中断。10-25 起 `SigForge-Stream-Gap-Fill` 每 6 小时从 Binance REST 补回缺口中的成交（单独存 `stream_1s_fill.db`，盘口无法补），首轮 20 个币 502 段全部补齐、68 万笔成交，与实时数据交叉核对买卖量完全一致；缺口报告进入数据源健康面板 | 观察中 |
| OI-31 | 并行全量测试期间仍有测试偶发改动真实的 `data/sigforge_chroma/chroma.sqlite3`（只见修改时间变化），导致 `test_small_live_config` / `test_live_preflight` 的隔离检查偶发失败 | 10-26：已修两处确证的泄漏（FX-25）；之后全量中仍出现一次，逐个单跑 13 个嫌疑测试均不复现，无测试时文件不变、无后台进程使用，推断为依赖测试执行顺序 | 诊断方法：一个临时 pytest 插件（未入库）在 `pytest_runtest_setup` / `pytest_runtest_teardown` 比对该文件 mtime 并记录变化时的测试 id，再对多次出现的嫌疑测试按同一 worker 的执行顺序重放；偶发失败时串行复跑确认 | 观察中 |
| OI-23 | 爆仓监听器（`sources/liquidation/binance_ws.py`）客户端 keepalive 仍为 20/20 秒 | 自 10-25 起断线写入 `data/market_streams/collector.log`；消息稀疏，不会触发队列反压 | 该模块也被交易运行时使用；有断线证据后再调整 | 观察中 |
| OI-24 | 本机 Python 3.11 为 x64 版本，在 ARM64（Surface）上仿真运行 | PATH 中有 `clangarm64`、`Python312-arm64`；`Python311` 为 x64 | Kronos 推理、L2 评估、全量测试都明显变慢，延迟测量受此影响 | 已修复（所有者采纳：`.venv-arm64` 作为开发测试与探索性研究的第二环境长期保留，不用于下单链路、交易运行时、采集器和受治理证据；`scripts/dev/arm64/setup_arm64_env.ps1` 可从零重建，数值库版本与主环境一致；`docs/ops/arm64-research-env.md`；每月复查是否具备切换主环境的条件） |
| OI-21 | 前端 API key 编进包、GET 默认公开 | `frontend/src/utils/api.ts`、`api/auth.py` | 本机单用户可接受；共享部署前改会话认证 | 已修复（HG-AUDIT-1025-13，`515bf0b`：`docs/ops/deployment-security-checklist.md`） |

## 已修复（本表建立前后）

| 编号 | 问题 | 修复 |
| --- | --- | --- |
| FX-01 | 逐笔与爆仓 WebSocket 静默失效（Binance 迁移到 `/market` 路由） | 10-24，路由常量修正 + `tests/test_binance_ws_routes.py` |
| FX-02 | 测试进程载入真实 `.env`（LLM / Binance 主网密钥），导致并行全量中真实调用 LLM | `f3ad730` |
| FX-03 | 校准后指标样本内计算 | `7947f73` |
| FX-04 | 三处 Sharpe 口径不一（含一处乘 √n） | 10-25，`tests/test_metric_unification.py` |
| FX-05 | `scripts/binance_official_bookticker_audit.py` 函数内局部导入遮蔽 `urllib`（F823） | 10-25，改为模块级导入 |
| FX-06 | 10-22 报告第 9.4 节结果行被 IDE 改回旧文本 | 10-25 恢复为提交 `aa7441f` 中的内容 |
| FX-07 | 采集器健康判定只看“任一事件”，盘口连接断了 18 分钟心跳仍报 healthy | 10-25，按连接分别计算、取最差（`stream_accumulation.worst_health`）+ 测试 |
| FX-08 | 采集任务默认优先级 7（BelowNormal），被并行的研究任务饿死（主线程长时间处于 Ready、心跳停写） | 10-25，`register_market_streams_task.ps1` 设 `-Priority 4` 并重新注册 |
| FX-09 | websockets 默认 `max_queue=16`，19 个币种 bookTicker 下队列满即停止读 socket，pong 被堵导致 keepalive 超时；握手默认 10 秒在代理 + 负载下超时 | 10-25，`max_queue=4096`、关闭客户端 ping（由 120 秒接收超时判活）、`open_timeout=30`；重启后 7 分钟 0 次重连 |
| FX-10 | 采集器异常退出不留记录；警告日志随隐藏控制台丢失 | 10-25，`runs.ndjson` 记录 `exit` / `sigint_ignored`，WARNING 写入 `collector.log` |
| FX-11 | `config/sigforge.yaml` 与 `sigforge.example.yaml` 有两个 `observability:` 顶层键，`analysis_trace` 段自 2026-07-28（`86d35f4`）起被静默丢弃 | 10-25 合并为一段；合并前后 `SigForgeSettings` 有效值逐字段相同（被丢弃的值恰好等于代码默认值，行为未变） |
| FX-12 | `config/integrations.yaml` 的 `coingecko_public` 条目丢了 id 行（2026-07-12 `8eab394`），其字段覆盖了 `binance_force_order_ws` 的说明与网址 | 10-25 恢复 id 行；新增 `tests/test_config_yaml_unique_keys.py` 拒绝任何配置文件出现重复键 |
| FX-25 | 测试写入仓库真实 `data/`：分析轨迹根目录默认是相对路径 `data`，每个跑 analyze 的测试都写 `data/traces` 与 `data/analysis_traces.db`；`test_admin_live_preflight_without_config_prints_notice` 在真实 `data/` 上构建应用并写 chroma；两者使隔离检查偶发失败 | 10-26：`analysis_trace.store.trace_root` 支持 `SIGFORGE_ANALYSIS_TRACE_ROOT`，只替换相对根目录（显式绝对路径不变，分析与 `sf trace` 共用），测试会话指向临时目录；该测试改在临时数据目录构建应用。全量前后快照：轨迹库与受保护路径不再变化 |
| FX-24 | `build_factor_panel` 每根 K 线都复制此前全部收盘价（每个币 O(n²)）且逐行开连接写库，2 年 1h 面板 28 分钟未完成 | 10-26：只传最后 7 个收盘价（因子只读这么多），按币一次事务批量写入；真实数据上重建的 4h 面板与旧版本逐行一致，1h 重建 35 秒；1h 首次回填改为约 2 年 |
| FX-23 | 数据源故障无人知晓（通知策略把运维事件一律记为 P3；Python 端也没有邮件发送实现，设置页的邮件一律"不支持"） | 10-26（HG-NOTIFY-EMAIL-1026）：仅 `data.source_health` 的故障/恢复事件定为 P2（必须带证据），走新的邮件渠道（smtplib，配置来自设置页），不走飞书；设置页邮件测试只校验连接与登录；QQ 邮箱服务器参数已预填（未启用，账号与授权码由所有者填写） |
| FX-22 | HG-BATCH-1025B 其余各项 | 10-25：universe v2 因子面板 4h / 1h / 1d（`data/panels_v2/`，首轮回填 1 年 / 6 个月 / 4 年，`SigForge-Factor-Panels-V2` 每天两次增量），新 claim 终于有 v2 的 4h 面板可用；市场状态看板（`/api/regime/board`，规范 RegimeEngineV3 + 失效条件 + 预热态，analyze 报告写明失效条件）；Hyperliquid 仓位采集（巨鲸 / 聪明钱两个按时点选出的群体，`SigForge-Hyperliquid-Positioning` 每小时）及其预注册假设 H-HLPOS-24H（攒满 120 个决策后唯一一次评估）；数据源健康矩阵补全：真实取数被动记录（错误信息落库前脱敏 URL 查询串与 key）、状态变化事件经通知平面发送（现行策略定为 P3，不推送）、报告写明当时故障的数据源；ETF 数据按工作日计算新鲜度；冻结区两份配置只改失效的 RSS 地址（例外 `HG-BATCH-1025-FZ`）；ARM64 约束锁定 `curl_cffi==0.15.0`；OI-11 规划与探索性扫描（`docs/refactor/OI-11-L2-SKILL-PLAN.md`） |
| FX-21 | OI-14：每个 OpenAI / Anthropic 客户端（及其代理传输层）都重新加载 CA 证书，冷启动一次 analyze 共 7 次、7.0 秒 | 10-25：LLM 客户端传入共享 SSL 上下文的 httpx 客户端；`shared_ssl_context` 在未设置 `SSL_CERT_FILE/DIR` 时两种参数共用一个上下文；校验方式不变 |
| FX-20 | OI-30：ETF 资金流从未有过数据（Farside 按 TLS 指纹拦截 httpx；HYPE 页面 `/hyperliquid/` 已 404） | 10-25（所有者选 (a)）：`farside_etf.fetch_farside_page` 用 `curl_cffi` 的浏览器指纹抓取（加入 `sigforge[news]`；未安装时退回 httpx，仍是 403，同步如实报 FAIL）；HYPE 改 `/hyp/`；健康探测走同一抓取函数；计划任务 `SigForge-ETF-Sync` 每天 09:40 / 21:40 运行 `sf admin etf-sync-farside`。首次同步 4 个资产全部成功，分析侧 BTC / ETH / SOL 的 `etf_flow` 变为 `available`。附带修复测试隔离：`test_data_providers_status_includes_etf_flow` 原先读取真实 `data/etf_flow/`，改为在 tmp 目录运行 |
| FX-19 | 外部数据源失效时没有任何地方能看到（之前的 BLS 403、Binance 451 都是事后才发现）；Bitcoin Magazine RSS 地址 `/.rss/full/` 已对程序返回 403 | 10-25（HG-BORROW-1025 第 1 项）：新增数据源健康矩阵 `layer1_data/source_health.py`，计划任务 `SigForge-Source-Health` 每 30 分钟探测一次，`GET /api/data-sources/health` 与 Data Layers 面板展示 P50/P95、可用率、最近成功时间；需 key 的源标 `NOT_PROBED`，超过 2 小时无探测标 `UNKNOWN`，仅观测不作门禁。首轮发现两个 403：Bitcoin Magazine 改用 `/feed`（主配置与示例配置；冻结区配置不动），Farside 见 OI-30 |
| FX-18 | OI-17 收尾：机会服务默认读 `binance_spot_v1` 合同，且不按合同过滤面板标的——phase13 面板（v1 时代）仍含已下架的 MATIC/USDT，可能被选为候选，而 provenance 只记录合同版本 | 10-25：新增 `CURRENT_UNIVERSE_VERSION = "binance_spot_v2"`；机会服务默认读 v2，合同外的面板标的以 `excluded_universe` 拒绝并记入 `filters_applied`；`sf alpha claim assess --universe` 默认 v2（v1 面板须显式传 `binance_spot_v1`）；`claim_plane_adapter.run_claim` 新增 `universe_version` 参数，H03 默认仍为 v1 |
| FX-17 | 采集器 10-25 白天又被强行终止 5 次（退出码 `0xC000013A`，无任何退出记录），均发生在本机高负载时段；`--daemon` 只能忽略 Ctrl+C，控制台关闭类事件 Python 无法拦截，触发源 UNKNOWN | 10-25：改由无控制台的 `pythonw.exe` 运行（`Start-Process -Wait` 保留任务状态与单实例），控制台事件不再能传到采集器；计划任务拉起间隔 10 分钟 → 5 分钟 |
| FX-16 | CI 自 2026-10-21 起在 `integrated` 上持续失败（33 个测试 + frontend 任务），与代码改动无关：测试读取被 git 忽略的本地数据、访问 `api.binance.com`（CI 机房 451），一个测试的预算取自本机账本，OpenAPI 导出脚本在 `frontend/` 目录下找不到配置 | 10-25（OI-29，`fix(ci)` 提交）：`requires_local_data` 显式跳过并写明缺少的路径，`network` 标记在 CI 上跳过；声明写入测试改用固定账本；开发脚本切到仓库根目录。干净副本 + `CI=1` 模拟全量：8587 通过、132 跳过、0 失败 |
| FX-15 | analyze 的“生成报告”阶段同步调用 LLM 生成 CIO 叙事（约 24–33 秒），阻塞事件循环（API 并发请求、`/health` 一并卡住）；OpenAI 客户端未设超时（SDK 默认 600 秒且重试） | 10-25，`reports/builder.build_report_async` 放进线程执行；叙事客户端 `timeout=30`、`max_retries=0`，失败回退模板（`tests/test_analyze_loop_nonblocking.py` 新增 2 个用例） |
| FX-14 | 3 个衍生品数据栈测试读取仓库真实的 `data/liquidation_rollup.db`、在测试中启动真实爆仓 WebSocket 监听器、访问 Coinalyze / Xoomar；爆仓路由修好后库中有了真实数据，2 个测试开始失败 | 10-25，测试改用 `tmp_path` 汇总库并关闭监听器自启动与外部源（`test_coinglass_sources.py`、`test_etf_flow_source.py`）；耗时 12.9 秒降到 0.9 秒 |
| FX-13 | 采集器致命退出时 `SystemExit` 在 `gather` 内抛出，连接协程在事件循环关闭时多记两条“Event loop is closed”伪重连 | 10-25，心跳返回退出码，主协程先取消并等待连接任务再退出（隔离验证：返回码 3，日志仅 `start`、`fatal_exit`） |

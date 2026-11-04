# 2026-11-04 三项批准提案的实施与对抗性事实审计

> 所有者要求（原话）："1、2、3均同意，可执行开发，开发完成后进行对抗性事实审计，同时要保证系统各环节、整体的合理性和流畅性。"
> 范围：
> - 认证重设计：CHG-2026-11-012；
> - 冻结单元修订：CHG-2026-11-011；
> - 统一币种标准：CHG-2026-11-013。
>
> 计划：`docs/superpowers/plans/2026-11-04-approved-proposals-implementation.md`；执行台账在 `.superpowers/sdd/…/progress.md`（不入库）。
> 审计方式：
> - 对当天写下的每一条事实性陈述回到代码和数据重新核对；
> - 对改动沿生产链逐环追查，看是否有仍按旧规则判定的地方；
> - 每发现一处，先写会失败的测试，再修。
>
> 审计人就是实施人（AI 助手），没有独立复核者。这一点的局限见第 5 节。

## 1. 审计中发现并已修复的问题

| # | 问题 | 后果（不修的话） | 修复 | 测试（先失败后通过） |
|---|---|---|---|---|
| 1 | 永续→现货代码映射无条件去掉"1000"前缀 | 现货代码本身带前缀的币（如 1000SATSUSDT）会被映射成不存在的 SATSUSDT，成分和采集名单出错 | `perp_spot_symbol` 改为对照现货清单判断 | `test_crypto_index_contract.py::test_a_perp_whose_spot_ticker_keeps_the_multiplier_maps_to_itself` |
| 2 | 策略绑定（没有经济资格结果时）仍按"候选 CI 下限 ≥ 22"复查 | 按新标准认证通过的候选永远绑不上生产策略版本，链路在认证之后断开 | 按决定的规则版本分支：cert-v2 查逐笔预期净优势 ≥ 5，cert-v1 保持原规则 | `test_strategy_authority_layered.py` |
| 3 | 交易路径的候选资格 `is_first_order_eligible` 同样要求 CI 下限 ≥ 22 | 新标准的候选在交易路径上被剔除 | 候选携带其认证决定的规则版本（`certification_rules_version`，默认空 = 旧规则）；统一用 `candidate_edge_ok` | `test_first_order_layered.py`（4 项） |
| 4 | 授权适配器的 `measured_edge_ge_min` 同上 | 同上 | 共用 `candidate_edge_ok` | `test_first_order_layered.py::test_authorization_edge_check_uses_the_same_rule` |
| 5 | 指数按月生效，但没有任何任务在新月份重建合同 | 12 月 1 日起所有采集器找不到当月成分，全部失败关闭，数据中断 | 新增计划任务脚本 `scripts/ops/register_crypto_index_task.ps1`（每天 08:10 本地）；健康矩阵监视合同状态文件（26 小时未更新即告警） | `test_source_health.py::test_local_collectors_crypto_index` |
| 6 | 单次评估计划任务在 2027-04-30 结束 | 修订后的单元最后一次查看在 2027 年下半年、截止 2028-01-31，任务会提前停止 | 注册脚本的结束日改为 2028-03-31 | —（需所有者重新运行注册脚本） |
| 7 | 确认性检验登记中 4 个 cryptohftdata 单元的"评估日期"写的是预注册日期 | 记录失实（不影响计数） | 改为"未记录（预注册于 …，2026-09-09 前已关闭）" | `test_confirmatory_registry.py` 仍为 6 项通过 |
| 8 | 币种标准提案 §2 第 5 行写"18+" | 记录失实 | 实数 19 | — |
| 9 | 币种标准提案中有 3 项本轮未实施（月中事件剔除、展示用指数点位、单币研究默认对象改为核心 10） | 若不写明，会被当成已完成 | 执行记录中如实列出；事件剔除登记为 OI-53 | — |
| 10 | 第一次实跑时，XAUT（黄金代币）进入了 11 月成分；候选中还有 U（稳定币）和代币化股票（CRCLB、SNDKB、SPCXB、MUB） | 指数里混入锚定资产，违反提案 §5 的排除规则；代币化股票满 180 天后也会进入 | 规则新增 `excluded_bases`（进入指纹），并新增价格稳定性判别：90 天收盘价变异系数 < 0.5% 即视为锚定资产，新出现的稳定币无需更新名单 | `test_crypto_index.py::test_pegged_assets_are_excluded_by_list_and_by_price_stability` |
| 11 | 生成器每次运行都重新拉取约 700 个币的月度成交额 | 每日任务对 Binance 发约 700 个请求，运行十几分钟 | 每个币只完整拉取一次，之后每次月份切换拉一次 | `test_build_crypto_index.py` |

## 2. 事实核对（只列当天写下、可回到数据核对的数字）

| 陈述 | 出处 | 复核结果 |
|---|---|---|
| 4h 多空组合每期净收益标准差约 78 bps | 修订记录 §4.1 | FACT：由 `l2_xs_ranker_scan_20261026.json` 的净收益区间 [−41.35, −33.38]、n = 1464 反推得 77.8（推断方法已注明） |
| 360 期时，原规则需要每期约 30 bps（年化 Sharpe ≈ 18）；新门槛需要 Sharpe ≈ 4.8 | 修订记录 §4.1、认证提案 §9 | FACT：重算得 30.0 / 18.1 / 4.83 |
| 最后一次查看需要每期约 4.0 bps（Sharpe ≈ 2.4） | 修订记录 §4.1 | FACT：3.98 / 2.40 |
| H-XREV 冻结前每期毛收益 0.81 bps、换手 0.704、按实际换手计成本约 24 bps | 修订记录 §4.4 | FACT：0.81 / 0.704 / 23.9 |
| 22 bps 每期相当于年化 482% / 80% / 11.4%（4h / 日 / 周） | 认证提案 §6 | FACT：481.8 / 80.3 / 11.44 |
| 手工 universe 幸存者偏差：+6.1 对 −1.8 bps/天，差约 8，约合年化 29%；每天平均重合 10.4 个币 | 币种提案 §3 | FACT：6.14 / −1.82 / 7.96 / 29.0% / 10.39 |
| 分阶段评估边界：三个 4h 单元 6.402 / 4.455 / 3.582 / 2.397；H-HLPOS-24H 5.405 / 3.738 / 2.993 / 1.968 | 修订记录 §3 | FACT：代码输出一致；等距四次查看复现 Lan-DeMets 参考值 4.333 / 2.963 / 2.359 / 2.014 |
| 三份预注册都写明认证是后续单独的关卡 | 认证提案 §9 第 3 项 | FACT：H-NEWINFO 第 53 行、H-XREV 第 67 行、H-HLPOS 第 87 行 |
| 修订时没有任何单元达到最少样本；原评估器在那之前只输出计数 | 修订记录 §2 | FACT：`h_newinfo.evaluate` / `h_xrev.evaluate` / `h_hlpos.evaluate` 在 n 不足时于任何统计计算之前返回；11-04 的 status.json 为 52–73 期 / 0 笔，目录内没有结论文件 |
| 10-26、10-27、10-28 第一次快照都在 UTC 01:xx | 修订记录 §4.3 | FACT：只读查看了快照时间，没有读收益 |
| 认证绑定不检查样本来源 | 认证提案 §2 | FACT：`evidence_binding` 与 `canonical_sequence` 中没有来源过滤；只有经济评估边界拒绝模拟成交与历史重建 |
| 秒级流每天约 70 MB | 币种提案 §6 | 推断：`data/market_streams` 共 792 MB，自 10-24 起约 11 天（目录内还含约 12 MB 的爆仓库），已标注为推断 |
| 4 个 4h 单元"约 12-25 到期" | 本人当天早些时候在对话中的说法 | **更正**：修订前调度器按近一周速率预计 2027-02-13（10-28 起面板停滞过 6 天）；修订后三个 4h 单元的第一次查看预计 2026-12-26 |

## 3. 系统中仍出现 22 的位置及其含义（逐个判定）

| 位置 | 比较的是什么 | 判定 |
|---|---|---|
| `production_contract.PRODUCTION_MIN_EDGE_BPS = 22.0` 及 `config_invariant` | 常量本身 | 保留（受保护阈值的字面量） |
| `alpha/gate.py` 与冻结区 `alpha.min_edge_bps: 22` | 逐笔预期优势 | 若输入是毛优势，即 22 的原意；权威优势的口径未声明，见 OI-52 |
| `research_certification.evaluate_certification` 默认参数 | cert-v1 数字规则 | 只在不带分层判定时使用（历史复算） |
| `strategy_authority`、`first_order_candidate`、`candidate_authorization_adapter` | 候选 CI 下限 | cert-v1 候选保留；cert-v2 候选已改为逐笔缓冲（第 1 节第 2–4 项） |
| `trade_service` 传给候选推荐 / 预检 / 授权的 `min_edge_bps` | 同上一行（经 `candidate_edge_ok`） | 已一致 |
| `alpha/authority.py`、`readiness_authority.py`、`measured_edge.py`、`runtime_factory.py`、`cli/admin_alpha_commands.py` | alpha 权威 / 实测优势的逐笔门槛 | 逐笔比较，与 E 层一致的前提是输入为毛优势，同 OI-52 |
| `evidence_pipeline.py`、`evidence_validation.py`、`research/validation.py` | 研究证据中的"每期净 CI 下限 ≥ 22"标志 | 研究平面的旧标志，不作为认证依据（候选的 `certified` 来自认证决定）；保留，避免改变历史证据的复算 |
| `statistical_contract.py` 的 `certification_hurdle_bps` | 评估合同元数据 | 描述 cert-v1；它参与评估合同指纹，改动会让已有研究运行的绑定失效，因此保留 |
| `economic_qualification_adapter.py` | 旧适配器的 hurdle 元数据 | 只用于旧路径的元数据；正式路径 `economic_truth_production` 已改 |
| `api/bridge_research.py`、`api/frontend_bridge.py` | 向前端报告常量 | 展示常量本身，正确 |

## 4. 需要所有者执行的操作

1. 运行 `powershell -ExecutionPolicy Bypass -File scripts/ops/register_crypto_index_task.ps1`，注册每日指数刷新任务（必须在 2026-12-01 之前完成）。
2. 运行 `powershell -ExecutionPolicy Bypass -File scripts/ops/register_single_evaluations_task.ps1`，把单次评估任务延长到 2028-03-31。
3. 秒级流采集器正在运行的进程仍按旧的 v2 名单订阅，重启后才改为核心 10。H-OFLOW-1H 已撤回，因此不急；可在方便时重启 `SigForge-Market-Streams`。

## 5. 局限

- 审计人与实施人是同一个（AI 助手），没有独立复核；按执行技能的要求，这里明确记为"自审"。
- 指数的历史成分受交易所接口限制：已从接口中删除的交易对看不到，已下架的永续会使对应的币在早期月份不合格。这两点已写入合同的 limitations。
- 实盘分级（D 层）未实施，按批准要等第一个候选出现。

## 6. 端到端运行结果（2026-11-04，本机实测）

| 环节 | 结果 |
|---|---|
| 指数合同生成（`build_crypto_index.py`，第二次运行，已含修复） | 47 个月（2023-01 至 2026-11），无 UNDERFILLED，指纹 `2f55624c…`；候选 220 个币。2026-11 核心 10：BTC、ETH、SOL、ZEC、XRP、NEAR、BNB、DOGE、SUI、UNI；其余成分：ENA、ADA、PEPE、TRX、WLD、PUMP、LINK、TAO、LTC、AAVE；观察带 10 个（AVAX、TRUMP、ARB、ONDO、FET、XLM、FIL、BCH、XPL、INJ）。现货→永续代码不同的 6 个（如 PEPE→1000PEPE） |
| 规则的实际效果（FACT） | 成分按近 90 天现货成交额中位数排名，不按市值，所以 ZEC 第 4、NEAR / UNI 进入核心，而 ADA、LINK 不在核心 |
| 指数面板（`build_index_panels.py`） | 日度 1403 天 × 20 币 × 6 因子（168,360 行）；周度 200 周 × 20 币（2023-01-02 至 2026-10-26）；`factor_screen.load_panel_factor` 可直接读取 |
| 修订后的单元调度（`run_single_evaluations.py`） | 4 个等待（三个 4h 单元 55 / 360 期，预计 2026-12-26 第一次查看；H-HLPOS-24H 2 / 60 天），2 个 WITHDRAWN，退出码 0；三个原锁与修订锁全部一致 |
| 各采集器解析的名单 | 秒级流 = 核心 10；衍生品 = 35 个（采集集合 30 + v2 中的其余币）；公告 / 研究数据源 = 35 个基础资产；`/api` 默认行情 = 核心 10，第 5 档 = 20 个成分（含 `1000PEPEUSDT`） |
| 实跑：衍生品累积 | 35 个币全部成功，退出码 0 |
| 实跑：公告同步 | 3 个数据目录，错误 0，退出码 0 |
| live-gate | GO，12 项全部 pass（只是加固清单报告，不代表可以实盘） |
| 治理检查 | PENDING（仅连续性链，已知且接受），警告 0 |
| 冻结区 | 与本轮起点相比零改动 |
| 前端 | `tsc --noEmit` 通过；vitest 78 项通过；`npm run build` 通过 |
| 观察到的既有问题（不在本轮范围） | 秒级流采集器的心跳文件自 11-03 14:27 UTC 起停在 `fatal`，但进程仍在写数据（最新 08:38 UTC）；健康矩阵因此显示过期，已登记 OI-54。该进程仍按旧的 v2 名单订阅，重启后改为核心 10 |
| 全量测试（最后一次代码提交 b176a07 之后） | 8965 通过、2 失败、21 跳过（`-n 3`）。两个失败都是联网测试（`@pytest.mark.network`，实时拉取 Binance K 线）：`test_real_research_foundation.py::test_t1_real_data_dataset_identity`、`::test_t2_replay_and_run_from_real_data`，串行重跑 14 项全部通过。同类网络抖动在本轮早些时候也出现过（`test_f_real_data_smoke`，重跑通过）。按 CLAUDE.md 的规定，判定为网络抖动，不是回归 |
| 阶段性全量（本轮中途两次） | 8867 通过 / 1 网络失败；8956 通过 / 1 网络失败（同上，重跑通过） |

# SigForge 全系统审计与演进方案（2026-10-24）

> 分支 `refactor/cleanup` @ `8b528dc` · 只读审计：未修改代码、配置、数据库或运行状态，未提交
> 可分享版本：claude.ai 私有页面「SigForge 全系统审计与演进方案」（https://claude.ai/artifact/VMPbxdDeag4giZLGvWqmKe）
> 前序文档：`docs/refactor/2026-10-22-reference-projects-evidence-review.md`、`docs/system-knowledge/QUANT-METHODOLOGY-CATALOG.md`

## 1. 结论速览

SigForge 已经是一个**研究治理一流、可交易产出为零、工程复杂度严重失衡**的系统：它能可靠地否定错误的策略，但到目前为止没有任何候选通过认证（`certified_candidates = 0`），而约一半代码在建设证据与授权机制。下一阶段的目标不应是加功能，而是收窄主线、补齐数据、统一模拟交易，把研究吞吐量提上来。

最重要的三个问题：

1. **没有可交易的 alpha，研究方向与成本结构不匹配。** 已检验的研究线全部以否定或不确定关闭：1H 规则线、H-XSEC 截面线、基差/carry 线、OI-only 单元、RG-05（0/18 合格）、H03（INSUFFICIENT）。它们集中在免费 OHLCV 级数据上的 1h–4h 方向信号，而研究成本假设为 17 bps 往返、认证门槛 22 bps；仓库自己的随机方向基线已是每笔约 −0.14%。
2. **模拟交易不可信且四分五裂。** 至少 4 套模拟执行互不相通（前端本地账本、`FakeExchange` 固定价、`paper_exec` 桥、`production_simulation` 未接线，`/api/simulation/*` 返回 501），没有一套用真实盘口撮合。
3. **数据只够做实时分析，不够做验证。** K 线与资金费率可免费回溯；OI 只保留约 30 天、爆仓与盘口只能实时获取、新闻没有免费历史库。实时因子库只有 1 个时点；生产 L2 模型只用 300 根 K 线、依赖无法长期回溯的 OI 特征。

核心建议：以“可信数据 → 研究实验 → 证据认证 → 统一模拟交易”为唯一主线；先补数据与模拟，再提高研究吞吐；把多 Agent、LLM、情景仿真、bandit、RL、TSFM 移出默认决策路径；在出现第一个认证候选之前，生产授权链保持冻结、不再扩建。

## 2. 真实水平评分卡

A 为可作标杆，D 为阻碍核心使命。

| 维度 | 等级 | 关键证据 |
| --- | --- | --- |
| 研究可信度（统计、防过拟合、平面隔离） | A | 块 bootstrap、Holm、预注册、探索记账、证伪带；10-22/10-24 两轮修正 9 处前视/指标缺陷，说明框架可信但实现仍需前视测试守护 |
| 量化产出（可交易 alpha） | D | 认证候选 0；6 条以上研究线以否定或不确定关闭；L2 重训后无一显著优于随机（OOS 26–33 点） |
| 数据 | C | 实时可用；OI/爆仓/盘口/新闻历史缺失；实时因子库 1 个时点；phase13 面板 1144 个 4h 时点 × 19 标的，但 10-18 后停止积累 |
| 模拟交易 | D | 4 套互不相通的模拟执行；没有盘口级成交模型；`/api/simulation/*` 为 501 |
| 软件架构 | D | 31 个包中 26 个构成同一个强连通分量（循环依赖），分层只在命名上成立 |
| 复杂度 | D | 约 19 万行源码、134 个 API 路由、85 个 SQLite 库、67 个配置类、19 个 `*_v0` 开关；约 100 个证据/门禁类模块 |
| 性能 | C | 单次 analyze 51–78 秒（L1 约 31 秒）；全量测试 14–19 分钟（`-n 4`） |
| 前端与交互 | C | 65 个文件约 2.3 万行，状态集中在 790 行的 Context；保留本地模拟成交与默认席位；没有前端测试 |
| 安全 | B | 下单走 Frozen Zone + HITL，fail-closed；但 API key 编进前端包，`.env` 含主网密钥，此前测试进程会读到它（已修，`f3ad730`） |
| 可靠性 | B | fail-closed、watchdog、单实例、分析追踪；但 85 个分散数据库，采集进程曾失败停摆（phase13 postmortem） |
| 可维护性与治理 | C | 8,500+ 测试与治理检查是优势；但 45 份 ADR、75 行变更台账、500 份文档、P5 闭门，治理成本远高于研究产出 |

## 3. 最重要的问题与根本原因

共同的根本原因：**系统在还没有一个可交易信号时，就按“完整生产系统”的形态同时建设了研究、授权、执行、AI 认知和前端五条线**。每条线都有理由，叠加后却挤占了研究和数据本身的投入。

### 3.1 根本性缺陷

| 编号 | 问题 | 证据 | 根本原因 |
| --- | --- | --- | --- |
| R1 | 没有可交易 alpha | `docs/research/2026-09-08-1h-rule-based-alpha-line-closure.md`（CLOSED）、`2026-08-27-h-xsec-certification-negative-conclusion.md`、`2026-09-09-basis-carry-alpha-line-closure.md`（CLOSED）、`2026-09-02-oi-only-unit-final-report.md`（HONESTLY REJECTED）、`rg-05/2026-09-18-rg05-v2-sequential-research-results.md`（0/18）、`2026-09-08-experiment-1-1h-core-alpha-results.md`（INCONCLUSIVE，随机基线约 −0.14%/笔） | 假设都是免费 OHLCV 级的短周期方向信号，换手高、成本墙 17–22 bps；每个假设都要走预注册 → LOCK → 人工闸门，研究吞吐低 |
| R2 | 模拟交易不可信、分裂 | `frontend/src/hooks/useExecutionDesk.ts` 自生成 fill（按标记价、固定 4 bps）；`FakeExchange` 固定 100000 成交（`REFACTOR-2026-10.md` §9.5）；`api/frontend_bridge.py` 的 `/simulation/*` 返回 501 | 模拟在前端、执行层、应用层各建了一套，没有一套以盘口为成交依据 |
| R3 | 数据不足以验证 | Binance OI 历史约 30 天；`data/factor_panel.db` 1 个时点；L2 训练 300 根 K 线（`--bars` 默认值，`prepare_backtest_derivatives` 一次最多 500 点）；`factor_panel_phase13.db` 最后时点 2026-10-18T12:00 | 采集是单次或一次性任务，没有常驻、受监管的数据转动机制 |

### 3.2 结构性问题

| 编号 | 问题 | 证据 |
| --- | --- | --- |
| S1 | 依赖方向失控 | `python -m sigforge.governance check` 的 `architecture_boundary.meta`：`scc_count = 1`，26/31 个包在同一强连通分量，含冻结的 `layer5_execution` |
| S2 | 复杂度失衡 | `trend_report.loc_by_pkg`：`application` 54,886 行 + `layer7_evolution` 33,814 行，占源码 47%；`layer2_factor` + `layer2_forecast` 合计 12,472 行 |
| S3 | 重复建设 | 8 套回测/回放；5 份 Sharpe、5 份最大回撤；5 条决策路径（L4 合议、`layer4_decision/fusion.py`、`application/strategy_engine`、`alpha/decision_service.py`、`experiments/strategy.py`）；regime v2/v3、legacy 注册表并存 |
| S4 | AI 层与证据层错位 | L3/L3.5/L4 多 Agent、LLM 辩论（`config/sigforge.yaml` `debate_llm_enabled: true`）、MiroFish 情景、bandit、PPO、Kronos 都在默认路径或配置里，没有一项有正向证据；测试曾因此真实调用 LLM（`f3ad730` 修复） |
| S5 | 存储碎片化 | `data/` 下 85 个 SQLite 文件；56 个模块直接 `sqlite3.connect` |

### 3.3 一般技术债

- 已修：测试环境读取真实 `.env`、校准指标样本内、训练标签前视、DSR 公式、因子前瞻收益语义等 9 项（`2a15230`…`7947f73`）。
- 尚存：`layer2_factor` 的 `window_days` 实为时点数；`scripts/` 不在 lint 范围，`scripts/research/rg05_v2_execute.py` 无法解析；前端无测试；文档行号漂移。

### 3.4 优化机会

- analyze 51–78 秒：L1 多源串行超时、Kronos CPU 推理、L3/L3.5/L4 全链路都在关键路径上。
- 全量测试 14–19 分钟，内存紧张时 worker 崩溃；前端 3–5 秒轮询。

## 4. 必须保留的设计

- 三个真相平面隔离：Research / Economic / Execution truth 互不代替，研究结论永不直接授权下单（`docs/system-knowledge/41-research-to-production-boundary.md`）。
- fail-closed 与诚实的否定：缺数据返回 INSUFFICIENT/NOT_RUN，负结果照样产出证据。
- 数据身份与可复现：字节级 DatasetIdentity、Replay Manifest、内容寻址 ResearchRun、身份派生种子、write-once 持久化。
- Claim Plane 统计门：块 bootstrap、独立 OOS 周期、Holm、预注册、探索记账。
- 执行隔离：Frozen Zone + D7/C06–C08 + 人工批准。
- 已收盘 K 线与 PIT 约定：`closed_candle_acquisition`、`panel.py`、研究评估器“下一根开盘入场”。
- 测试与治理检查自动化：8,500+ 测试、golden 快照、冻结区零 diff 检查。

## 5. 对标：借鉴什么、不引入什么

| 项目（许可证，审计时 commit） | 对应问题 | 借鉴什么 | 方式 |
| --- | --- | --- | --- |
| Hummingbot paper trade（Apache-2.0，`9af100d`） | R2 | 市价单沿实时订单簿逐档成交取均价（`paper_trade_exchange.pyx` `c_execute_buy` → `order_book.simulate_buy`）；限价单在实时成交越过限价时成交（`c_match_trade_to_limit_orders`） | 重写思想，数据用已有盘口/逐笔采集 |
| NautilusTrader（LGPL-3.0，`e88439b`） | R2 | bar `ts_init` 为收盘时刻；延迟、手续费、成交概率显式参数化；确定性成交 id | 仅思想 |
| cryptofeed（AGPL-3.0，`f2daed5`） | R3 | Binance futures：OI 走 REST `/fapi/v1/openInterest`，爆仓走 `forceOrder` WS；统一采集 → 后端写入模型 | 仅思想（AGPL 不嵌入） |
| alphalens-reloaded（Apache-2.0，`1bc181d`） | 因子研究 | Spearman 秩 IC（`performance.factor_information_coefficient`）、`factor_rank_autocorrelation`、`quantile_turnover`、`utils.compute_forward_returns` 的 `shift(-period)` | 重写进因子报告 |
| skfolio（BSD-3，`26d4860`） | 过拟合检验 | `model_selection/_combinatorial.py` `CombinatorialPurgedCV`（`purged_size`、`embargo_size`、`get_path_ids`）→ CPCV/PBO | 可选依赖或重写 |
| Qlib（MIT，`5435523`） | 研究吞吐 | 标签 T+1→T+2、Recorder 记录未提交 diff、年化缩放匹配市场日历 | 仅思想 |
| vectorbt / QuantStats / LEAN | 指标口径 | 样本标准差、显式年化、DSR/PSR 公式对照 | 作测试对照，不引入 |
| Freqtrade（GPL-3.0） | 前视偏差 | 截断/替换未来数据的前视检测 | 已实施为 `tests/test_truncation_invariance.py` |
| TradingAgents / Dexter / Hyper-Alpha-Arena | S4 | 历史回放中所有工具按 as-of 日期钳制；结算式反思 | 仅思想 |

明确不引入：MLflow（数据摘要只算前 10,000 行，弱于现有 DatasetIdentity，会成为第二事实来源）；Optuna 自适应搜索（与预注册和多重检验冲突）；LangGraph 类多 Agent 编排（没有证据表明它们改善决策）；任何以超低延迟撮合为中心的内核（ADR-0011）。

## 6. 目标架构

只有一条主线：**可信数据 → 研究实验 → 证据与认证 → 统一模拟交易**。生产授权与实盘执行保留并冻结，只有出现认证候选后才接入主线。这不是重写，而是把现有模块归位到五个平面、让依赖只向下。

| 平面 | 职责 | 由哪些现有模块构成 | 需要的改变 |
| --- | --- | --- | --- |
| 1 数据 | 采集、存储、质量、数据身份 | `layer1_data`、`research_data`、`closed_candle_acquisition`、`ohlcv_history` | 一个受监管的采集服务（OI 日更、爆仓/盘口/逐笔 WS）；市场数据收拢到少数几个库（或 Parquet + DuckDB）；统一 bar 收盘时间戳 |
| 2 研究 | 假设 → 特征 → 评估 → 指标 | `layer2_factor`、`layer2_forecast`、`research/evaluator`、`purged_cv` | 一个实验运行器 + 一个向量化评估器（取代 8 套回测）；一套指标库；秩 IC、换手、CPCV/PBO |
| 3 证据 | Measurement → Evidence → Claim → Qualification → Certification | `alpha/claim_*`、`application` 里的证据/资格模块 | 保留语义，合并同义模块（现约 100 个），一条生产者链 |
| 4 模拟交易 | 信号 → 意图 → 盘口级模拟成交 → 持仓/成本归因 | 新建，复用盘口/逐笔存储、`canonical_cost` | 取代前端本地账本、`paper_exec`、`production_simulation`；`FakeExchange` 只留给测试 |
| 5 授权与执行 | Authority → D7 → C06–C08 → OMS | `layer5_execution`（冻结）、生产授权模块 | 保持冻结，不扩建；不进入默认分析路径 |

接口层：CLI 与 API 只暴露五个平面的用例，前端只显示后端事实。辅助层（叙事与报告）：L3 研究摘要、L4 合议、LLM 只生成可读的解释，不产生方向或仓位，直到各自有认证证据。

依赖规则：接口 → 用例 → 平面 → contracts/core。在治理检查里把“强连通分量内的包数”设为只减不增的审计指标，逐步拆解 26 包循环。

## 7. 量化研究与模型路线

已关闭的研究线共同指向一个结论：在 17–22 bps 的成本墙下，1h–4h 的 OHLCV 方向信号不值得继续投入。

1. **先测真实成本，再谈 alpha**：用 demo 环境和盘口采集测量实际价差与滑点，把研究成本从 17 bps 的保守假设换成有来源的估计；认证门槛 22 bps 是受保护阈值，不改。
2. **研究方向按成本容忍度排序**：优先低换手的截面因子（日级以上调仓）、真实资金费率 carry、长周期风险溢价；利用已有的 phase13 面板（1144 个 4h 时点 × 19 标的，已超过 Claim 要求的 210 × 10）。
3. **因子研究标准化**：秩 IC、分位收益、秩自相关（换手）、IC 衰减一次成报告，每个因子只有一份标准输出。
4. **过拟合检验补齐**：在现有 purged walk-forward、DSR、Holm 之外，增加 CPCV/PBO，用于参数网格与多假设家族。
5. **模型策略：基线优先**：LightGBM 方向模型保留为基线，必须在至少 200 个 OOS 点上显著超过“总是看涨 / 动量 / 气候态”三个基线才允许影响决策（评估脚本 `scripts/research/l2_long_history_eval.py`）；`extended` 特征依赖只有约 30 天的 OI，在 OI 自积累满一年前不作为生产默认。
6. **TSFM / LLM / 多 Agent / bandit / RL**：只作为待验证的候选，走同一套评估器和证据链；没有证据前不进入默认路径。

## 8. 产品、交互与性能

产品形态从“实时交易驾驶舱”收拢为两个工作台：**研究工作台**（假设、实验、因子报告、证据状态）和**模拟交易监控**（持仓、成交、成本归因、与研究预期的偏差）。

| 方向 | 现状 | 目标值 |
| --- | --- | --- |
| 单次 analyze 延迟 | 51–78 秒 | p50 ≤ 15 秒：L1 并发 + 缓存 + 快速失败；Kronos 与 L3.5/L4 LLM 移出默认路径 |
| 前端事实来源 | 本地模拟成交、默认席位、启发式共识 | 0 个前端生成的事实；所有数字来自后端并带 `source` |
| 前端状态 | 790 行单一 Context、多处 3–5 秒轮询 | 按工作台拆分状态；行情用推送或合并轮询 |
| 前端测试 | 无 | 关键数据契约与工作台有组件测试 |
| 全量测试 | 14–19 分钟，内存不足时 worker 崩溃 | ≤ 8 分钟：移除退出核心的模块即可显著减少 |
| 安全 | API key 编进前端包、GET 默认公开 | 本机单用户可接受；若要共享部署，改用会话认证 |

## 9. 分阶段实施计划与验收标准

顺序按依赖排列；每个阶段以验收标准为门，不达标不进入下一阶段。

| 阶段 | 内容 | 验收标准 |
| --- | --- | --- |
| P0 数据与基线（1–2 周） | OI 日更；爆仓/盘口/逐笔采集作为受监管常驻服务；查明 phase13 停止原因；L2 长历史评估完成；全量测试稳定过绿 | 连续 14 天每日采集无缺口（心跳与缺口报告可查）；全量测试 0 失败；L2 在 ≥200 个 OOS 点上给出对三个基线的判定 |
| P1 研究正确性（2–4 周） | 一套指标库（收拢 5 份 Sharpe/MDD）；秩 IC、换手、标准因子报告；CPCV/PBO；向量化评估器取代 8 套回测中的研究用途 | 所有绩效展示经同一函数，带年化口径；前视与参照实现对照测试覆盖全部评估入口 |
| P2 统一模拟交易（4–8 周） | 盘口级模拟成交引擎（市价单逐档、限价单按成交越价）；接通 `/api/simulation`；前端去掉本地账本 | 同一信号在研究评估器与模拟引擎中的收益差异可由成本归因解释；前端 0 个自生成成交 |
| P3 简化与性能（与 P2 并行，持续） | 退出核心的模块移出默认路径；合并同义证据模块；存储收拢；拆强连通分量 | analyze p50 ≤ 15 秒；强连通分量内包数逐月下降；全量测试 ≤ 8 分钟 |
| P4 研究吞吐与产品 | 按新路线批量检验低换手假设；研究工作台 UI | 每月完成预注册假设数量翻倍，且每个假设都有完整证据记录 |
| P5 生产（条件触发） | 只有出现 CERTIFIED 候选后才启动；先 demo，再走既有 D7/人工批准 | 既有执行前提全部满足（`41-research-to-production-boundary.md`） |

### 9.1 P0 数据积累方案（已获批准，审计后启动）

| 数据 | 获取方式 | 频率 | 现有基础 |
| --- | --- | --- | --- |
| OI | REST `/futures/data/openInterestHist`（5m，保留约 30 天），每日拉取最近 30 天并按 (symbol, ts) 去重写入 | 每日一次，无需常驻 | 需新增小任务；`layer1_data/sources/open_interest.py` 可复用 |
| 爆仓 | WS `forceOrder` | 常驻 | `layer1_data/sources/liquidation/binance_ws.py` + `rollup_store.py` |
| 盘口 | WS depth / bookTicker | 常驻 | `layer1_data/sources/orderbook/*`、`sources/bookticker/*`（含 WORM、心跳、缺口检测） |
| 逐笔 | WS aggTrade | 常驻 | `layer1_data/sources/trades/*` |
| 资金费率 | REST `fundingRate`，按 `startTime` 翻页 | 每日一次 | `funding_history.py`（当前一次最多 500 点，需翻页） |

关键是**受监管**：一个进程管理器负责启动、心跳、缺口报告与自动重启，避免重演 phase13 采集停摆。

## 10. 处置清单

“退出核心主线”指移出默认分析/决策路径并停止扩建，不等于删除；删除要先迁移调用方和测试。

| 处置 | 内容 |
| --- | --- |
| 立即处理 | OI/爆仓/盘口数据积累（已批准，审计后启动）；查明 phase13 停止原因；全量测试过绿；完成 L2 长历史评估 |
| 下一步 | 指标库统一、秩 IC 与因子报告、CPCV/PBO、盘口级模拟成交、analyze 提速 |
| 保留（核心） | 数据身份与 Replay、Claim/Qualification/Certification、三个真相平面、Frozen Zone 与 HITL、`panel.py`、研究评估器、LightGBM 基线、成本模型 |
| 暂缓 | 生产授权链扩建、P5 新链、任何实盘相关新功能（等待第一个认证候选）；MLflow/Optuna 类工具 |
| 退出核心主线 | L3.5 MiroFish 情景仿真、L4 多 Agent 与 LLM 辩论作为方向来源、bandit、PPO/离线仓位、Kronos 等 TSFM 默认推理、regime v2、legacy 注册表、`measured_edge`、前端本地成交账本、重复的回测服务 |

## 11. 待验证事项与证据快照

尚缺直接证据、实施前需先验证：

- L2 长历史评估（1 年 1h、BTC/ETH × h6/h12/h24、每组约 330 个 OOS 点）仍在运行，模型是否超过基线待定。
- phase13 面板 10-18 后停止积累的原因未查。
- analyze 各层耗时只有粗粒度测量（15 秒目标需细分测量后确认）。
- 盘口级模拟成交所需的订单簿/逐笔采集在实际运行中的完整性未验证。
- `alpha/*` 下其余 Sharpe/回撤实现的口径未逐一核对。

证据快照：分支 `refactor/cleanup` @ `8b528dc`；治理检查（强连通分量、各包行数、`certified_candidates`）；`tests/characterization/golden/` 路由与命令快照；`docs/research/` 各研究线结论文档；`docs/refactor/REFACTOR-2026-10.md` 的性能实测；外部项目按审计当天 commit 浅克隆阅读，未执行。

## 12. 执行记录（2026-10-24 → 10-25，方案获批后）

### 12.1 P0 数据与基线

| 事项 | 结果 | 证据 |
| --- | --- | --- |
| 衍生品日更积累 | 上线：OI、主动买卖量比、多空账户比（5m，Binance 保留约 30 天，请求窗口 29 天：30 天起点会被拒绝，code −1130）与资金费率（首次回溯一年）。19 个标的首跑各 8,353 点、0 缺口；资金费率各 1,095 条 | `src/sigforge/layer1_data/derivative_accumulation.py`、`scripts/ops/accumulate_derivatives.py`、计划任务 `SigForge-Derivatives-Accumulate`（每日 09:20 / 21:20，StartWhenAvailable）、`tests/test_derivative_accumulation.py` |
| 常驻流采集 | 上线：每秒 bookTicker + aggTrade 聚合（19 标的）与全市场爆仓；单实例锁、15 秒心跳、120 秒重连、600 秒致命退出由计划任务重启 | `src/sigforge/layer1_data/stream_accumulation.py`、`scripts/ops/run_market_streams.py`、计划任务 `SigForge-Market-Streams`（登录时 + 每 10 分钟）、`tests/test_stream_accumulation.py` |
| 发现：逐笔与爆仓 WebSocket 静默失效 | Binance 已把 aggTrade 与 forceOrder 迁到 `/market` 路由，旧 `/ws`、`/stream` 能连接但不推送。现有 `trades/binance_ws.py`、`liquidation/binance_ws.py` 因此一直没有数据（CVD 因子、爆仓汇总为空）。已改正并加路由契约测试；修复后 69 秒约 3,000 笔成交、75 秒 76 条爆仓 | `tests/test_binance_ws_routes.py` |
| phase13 停止积累的原因 | 全部 SigForge 计划任务在 10-19 前后被禁用（无记录）；禁用前已失败：守卫要求的 `data/phase10_r1/*.db` 基线已被删除（exit 3），回填直连 `api.binance.com` 遇 451（exit 2）。恢复需改受保护守卫 → **待所有者决定**；K 线可随时免费回溯，暂不恢复 | `data/phase13_accumulation.ndjson`、`scripts/phase13_accumulate.py` `PHASE10_FILES` |
| 测试基线 | 根因：`sigforge.api.app` 导入时载入真实 `.env`，全量测试中途真实调用 LLM、带入 Binance 主网密钥；已修（`f3ad730`） | `tests/test_api_app_import_side_effects.py` |

### 12.2 P1 研究正确性

| 事项 | 结果 |
| --- | --- |
| 指标统一 | `alpha/analyzers.py` 的 Sharpe 乘了 √n（随样本量增长）→ 改用 `risk_metrics.sharpe`；`alpha/evaluation.py`、`shadow_portfolio.py` 由总体标准差改为样本标准差（`tests/test_metric_unification.py`） |
| 待决策（未改） | `alpha/scorecard.py` → `ValidationPolicy`：`sharpe_min = 1.0` 作用于未年化的每期 Sharpe（`periods_per_year` 默认 1），Calmar 用每期均值当年化收益。会改变门禁判定，需 Human Gate |
| 秩 IC 与换手 | `FactorICResult.rank_ic_mean / rank_ic_ir`、`FactorReport.rank_autocorrelation`（`tests/test_factor_rank_metrics.py`） |
| PBO（CSCV） | `layer7_evolution/research/pbo.py`；真实优势配置 PBO ≤ 0.05，纯噪声多种子均值约 0.5（`tests/test_pbo.py`） |
| 回测"收拢" | 复核后不合并：研究评估（因子组合、研究评估器）、决策管线回放、预测前推验证用途不同，指标已统一；`BacktestService`、`WalkForwardService` 两个玩具级趋势规则回测列为退出核心候选（有 CLI 入口，删除需同意） |
| L2 评估脚本修正 | 原基线缺"多数类"（标签需 > +0.1%，"不涨"约占 57%），会高估模型；已补并改为单线程多进程并行 |
| **L2 长历史结论（6 组全部完成）** | BTC、ETH × 6/12/24 小时，各约 332 个样本外点（一年 1h K 线，步长 24、最少训练 720，purge ≥ 周期）。**没有任何一组显著优于最佳基线**（McNemar p 均 ≥ 0.31）；**6 组 Brier 全部差于气候态**。准确率 0.497–0.532，名义最高的 ETH h=6（0.532 vs 多数类 0.508）不显著（p = 0.46）。结论：OHLCV 特征 + LightGBM 的 ml-direction 没有被证明的预测能力，留在 research，是否移出默认融合见 `OPEN-ISSUES.md` OI-11 | `data/research/l2_eval_20261024/*.json`、`scripts/research/l2_long_history_eval.py` |

### 12.3 P2 统一模拟交易（进行中）

- 已完成核心成交模型 `src/sigforge/application/quote_fill_model.py`：市价单在决策 + 延迟后的首个报价按最优价成交，超出最优档数量如实标为未成交；限价单可成交即吃单，否则仅在有效期内出现严格穿价成交时按挂单成交；手续费默认挂单 2 bps / 吃单 5 bps（显式假设）（`tests/test_quote_fill_model.py`）。
- 10-25 完成有状态模拟账户 `src/sigforge/application/quote_paper_account.py`：委托入库，`settle(now)` 用决策之后真实到达的每秒盘口撮合；盘口缺口超过 5 秒拒单（`STALE_QUOTES`），不拿缺口之后的价格成交；持仓、已实现盈亏、手续费全部由成交记录推导（`tests/test_quote_paper_account.py`）。
- 接通 API：`GET /api/simulation/paper/state`（只读，不建库）、`POST /api/simulation/paper/orders`、`POST /api/simulation/paper/settle`（需 API key），响应带 `authority: PAPER_EVIDENCE_ONLY`、`trading_authority: false`（`src/sigforge/api/bridge_paper.py`、`tests/test_bridge_paper.py`；路由 golden 已更新）。
- 未完成：前端执行台改用该 API、去掉 `useExecutionDesk.ts` 本地账本（OPEN-ISSUES OI-09）。

### 12.4 运维与配置修复（10-25）

| 问题 | 根因 | 处理 |
| --- | --- | --- |
| 盘口连接断了 18 分钟，心跳仍报 healthy | 健康判定只看“任一事件”的时间 | 按盘口、逐笔两条连接分别判定，取较差者 |
| 采集器主线程长时间处于 Ready、心跳停写 | 计划任务默认优先级 7（BelowNormal），被并行的研究任务饿死 | 任务优先级设为 4（正常）并重新注册 |
| 即使优先级正常，keepalive 仍每几分钟超时 | websockets 默认 `max_queue=16`，队列满即停止读 socket，pong 被堵在数据帧后 | `max_queue=4096`、关闭客户端 ping（由 120 秒接收超时判活）、握手超时 30 秒；重启后观察 7 分钟 0 次重连 |
| 采集进程无声退出（`0xC000013A`，收到 Ctrl+C，来源 UNKNOWN） | 隐藏控制台下 stderr 丢失，异常退出不留记录 | `--daemon` 模式忽略并记录 SIGINT；任何异常退出写入 `runs.ndjson`；库警告写入 `collector.log` |
| `observability.analysis_trace` 配置自 07-28 起被静默丢弃 | `config/sigforge.yaml`、`sigforge.example.yaml` 有两个 `observability:` 顶层键 | 合并为一段；合并前后有效配置逐字段相同；新增重复键测试覆盖 `config/` 全部 YAML |
| 集成清单中 CoinGecko 条目丢失、覆盖了 Binance 爆仓流的说明 | 07-12 插入新条目时误删 `- id: coingecko_public` 行 | 恢复 id 行 |

### 12.5 P3 延迟实测（10-25，机器空闲）

- 基线：`sf analyze BTC/USDT` 三次 281.1 / 291.6 / 299.6 秒，远高于目标 p50 ≤ 15 秒。阶段分解：启动 16–36 秒、L1 约 48 秒、L2 约 85 秒（主要是 Kronos 多周期 CPU 推理）、L3.5 22 秒、L3 28 秒、L4 29 秒、报告 33 秒。本机 Python 为 x64、在 ARM64 上仿真运行，绝对值偏大（OPEN-ISSUES OI-24）。
- 尝试从默认 `forecast.models` 移出 Kronos 后，analyze 在 L2 健康检查处 fail-closed：模型列表属于训练配置指纹，ml-direction 的身份随之改变，现有产物与晋级记录失配。**已撤回**，处置方案待决策（OPEN-ISSUES OI-14）。这说明“退出核心”不能只改配置，必须连同模型身份与准入一起处理。

### 12.6 第二轮执行（10-25 上午，所有者授权“现在就能做的”）

| 事项 | 结果 |
| --- | --- |
| 前端执行台改用后端模拟账户（OI-09） | `useExecutionDesk.ts` 去掉浏览器本地账本（原按标记价成交、不计滑点）；demo/paper 下单、平仓、紧急平仓都走 `/api/simulation/paper/*`，每 5 秒自动撮合与刷新；主网持仓映射不再按开仓价编造止损止盈。`npm run build` 通过，前端契约与诚实性测试通过 |
| 成交 ↔ 决策关联与执行成本（OI-08） | 委托带 `clientRef`（前端传意图 id）；每笔成交记录决策时中间价并给出 `slippage_bps`（implementation shortfall）。在实时盘口上端到端验证：BTC 0.002 买入在决策后 1 秒按卖一成交，平仓后已实现亏损约一个价差 |
| analyze 阻塞事件循环（FX-15） | “生成报告”中的 CIO 叙事是同步 LLM 调用（约 24–33 秒），且 OpenAI 客户端无超时（默认 600 秒）。已移出事件循环并限时 30 秒、失败回退模板 |
| 测试读真实数据（FX-14） | 衍生品数据栈测试读取仓库真实爆仓汇总库、启动真实 WebSocket 监听器、访问外网；改为 `tmp_path` 隔离 |
| 因子 IC 窗口（OI-04） | `window_days` 实为时点数，且贯穿 claim/evidence 层与历史基线，含义变更转为待决策；已补充记录实际覆盖的起止时点与天数 |
| `scripts/` lint（OI-05） | CI 改为 `ruff check src tests scripts`，历史证据脚本按文件、按规则豁免，新脚本必须干净 |
| 循环依赖度量（OI-13） | 治理检查输出 `largest_scc_size`（当前 26）；强制上限需 Human Gate 批准 |

Human Gate 待决事项的推荐方案见 `docs/refactor/2026-10-25-human-gate-recommendations.md`。

### 12.7 Human Gate 决定 HG-AUDIT-1025 的执行（10-25）

所有者批准了全部 13 项推荐（`docs/governance/2026-10-25-audit-recommendations-human-gate-decision.md`，CHG-2026-10-008），逐项实施（CHG-2026-10-009～019）：

| 项 | 结果 |
| --- | --- |
| -01 模型身份 | 指纹只含训练输入；晋级绑定 manifest。发现当前 6 个产物从未被单独晋级、靠同名继承准入；已按新身份重训并在 research 重新准入（`docs/governance/2026-10-25-hg-audit-1025-01-readmission-record.md`） |
| -02 / -03 | Kronos 移出默认模型；ml-direction 融合权重 0、照常上报 |
| -04 默认 analyze | 新 profile `analyze_fast`（门禁不变，只关 LLM 辩论 / 新闻 LLM / 情景仿真）。`sf analyze BTC/USDT` 从 281–300 秒降到 30.5–43.1 秒 |
| -05 Sharpe 口径 | 年化指标与回放完成，门禁语义未变。回放发现因子假设的风险指标用的是市场等权收益（H06、H07 收益序列完全相同），门槛暂不提出（OPEN-ISSUES OI-26） |
| -06 IC 窗口 | `window_unit` points / days，证据格式 v2 |
| -07 循环依赖 | 上限 26，BLOCK |
| -08 玩具回测 | 已删除（`sf walk-forward` 本身就无法运行） |
| -09 bandit | 两个未接入流派保留 id、不可推荐 |
| -10 / -11 计划任务 | phase13 退役；17 个禁用任务存档，8 个已注销，9 个需管理员运行注销脚本 |
| -12 universe | v2 发布（POL 替换 MATIC），新采集器已切换 |
| -13 环境 | 部署安全前提已成文；ARM64 环境因 `cryptography` 无 win_arm64 轮子受阻 |

未修复项统一登记在 `docs/refactor/OPEN-ISSUES.md`。

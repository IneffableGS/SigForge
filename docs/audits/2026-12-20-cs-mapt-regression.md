# 隔离回归复核与恢复条件（R4）

隔离分支 `13b4a82d`。接口合同 **FAIL**，市场观察定向修复 **PASS**，连续性 **BLOCKED**。这里只记录已执行的定向核查。工作区外收据位于 `D:\SigForge-cs-mapt-recovery-20261220`，整体复验另列。

## 接口真实调用

[逐项证据](2026-12-20-cs-mapt-routes.json) SHA256 `a0c5cfc98f99ca03bee209107baf0d7cc3b0a65367c08f0ceb2ba375edfa44ce`。使用既有字符化测试提取器与 `_surface._build_app`，在仓库外新建空的静态测试数据目录，由 Uvicorn 仅绑定 127.0.0.1 随机端口。禁用 lifespan、外部连接、真实凭证、行情采集和运行任务。实际 HTTP/1.1 健康探针 200。先确认 OpenAPI 与现有黄金清单一致，逐个检查无匹配处理程序，再分别携测试密钥及匿名调用。动态路径使用 isolated-0000，六个未注册 POST 仅发送空 JSON。没有触发回测。返回 401 只表示匿名写请求被认证层拒绝。

`http1` 清理子进程环境时误删 Git 配置键，`http2` 对本地套接字限制过严，拦截了 Windows asyncio 内部 socketpair。两次均未取为成功证据。修正后 `http3` 实测，脚本 `probe_routes_v3.py` SHA256 `c79c9751ca96db3829a6586c76301c30965e26518e9cae33576a39c40f5b5a20`，只放行本次探针地址和 Python 本地自管 socketpair。复核命令为候选根目录执行权威 Python 的 `-B -X utf8 D:\SigForge-cs-mapt-recovery-20261220\probe_routes_v3.py`，需同版宿主机 WIP 才能复核声明映射。

| 方法及路径 | 候选调用点（相对 frontend/src） | 测试密钥 / 匿名 | 主树未提交声明，仅静态核对 |
|---|---|---|---|
| `GET /api/docs/development-log` | `components/ChangelogView.tsx:194` | 404 / 404 | `server.ts:375` |
| `GET /api/forecast/probabilistic` | `components/visualizations/ProbabilisticForecastPanel.tsx:206`、`components/visualizations/SystemDataFlowTopologyPanel.tsx:215` | 404 / 404 | `server/observationRoutes.ts:221` |
| `GET /api/market/anomalies` | `components/market/MarketRegimePanel.tsx:125` | 404 / 404 | `server/observationRoutes.ts:72` |
| `GET /api/market/asset-network` | `components/visualizations/AssetRelationshipNetworkPanel.tsx:282`、`components/visualizations/SystemDataFlowTopologyPanel.tsx:214` | 404 / 404 | `server/observationRoutes.ts:194` |
| `GET /api/market/funding-history` | `components/market/DerivativesStructurePanel.tsx:105` | 404 / 404 | `server/observationRoutes.ts:26` |
| `GET /api/market/historical-snapshot` | `components/market/HistoricalReplayDrawer.tsx:64` | 404 / 404 | `server/observationRoutes.ts:113` |
| `GET /api/market/pair-detail` | `components/visualizations/AssetRelationshipNetworkPanel.tsx:324` | 404 / 404 | `server/observationRoutes.ts:87` |
| `GET /api/market/regime` | `components/market/MarketRegimePanel.tsx:124` | 404 / 404 | `server/observationRoutes.ts:55` |
| `GET /api/market/screener` | `components/market/MarketScreenerPanel.tsx:136` | 404 / 404 | `server/observationRoutes.ts:41` |
| `GET /api/research/experiments` | `utils/strategyBuilderApi.ts:786` | 404 / 404 | 无。遗留导出，详见下文 |
| `GET /api/strategy-builder/catalog` | `utils/strategyBuilderApi.ts:639` | 404 / 404 | `server/strategyBuilderRoutes.ts:111` |
| `GET /api/strategy-builder/sessions` | `utils/strategyBuilderApi.ts:644` | 404 / 404 | `server/strategyBuilderRoutes.ts:122` |
| `GET /api/strategy-builder/sessions/{}` | `utils/strategyBuilderApi.ts:649` | 404 / 404 | `server/strategyBuilderRoutes.ts:123` |
| `GET /api/topology/snapshot` | `components/visualizations/SystemDataFlowTopologyPanel.tsx:216` | 404 / 404 | `server/observationRoutes.ts:252` |
| `POST /api/strategy-builder/backtest` | `utils/strategyBuilderApi.ts:727` | 404 / 401 | `server/strategyBuilderRoutes.ts:178` |
| `POST /api/strategy-builder/diagnose` | `utils/strategyBuilderApi.ts:744` | 404 / 401 | `server/strategyBuilderRoutes.ts:226` |
| `POST /api/strategy-builder/modify` | `utils/strategyBuilderApi.ts:690` | 404 / 401 | `server/strategyBuilderRoutes.ts:139` |
| `POST /api/strategy-builder/parse` | `utils/strategyBuilderApi.ts:665` | 404 / 401 | `server/strategyBuilderRoutes.ts:128` |
| `POST /api/strategy-builder/reproduce` | `utils/strategyBuilderApi.ts:756` | 404 / 401 | `server/strategyBuilderRoutes.ts:236` |
| `POST /api/strategy-builder/validate` | `utils/strategyBuilderApi.ts:708` | 404 / 401 | `server/strategyBuilderRoutes.ts:157` |

- 这 20 个调用在 `56645f0d` 尚不存在，`654305ea` 出现，原 25 个研发提交未接入处理程序。候选有 13 个 server 下的 TypeScript 文件，缺根服务入口、根 Node 包、观察路由和策略构建路由。候选 Vite 的 /api 走单一目标，单改端口无法提供缺失实现。Python 现有路径如 /api/market/funding 并无相同历史序列合同。
- 对表中 19 条有声明的调用，主树 `server.ts` 178、183 行挂载两个路由组，另有日志路由。主树的 Vite 分流与 Node 黄金清单同属未提交 WIP。当前 Python 单源断言准确揭示了候选缺口，但不足以证明未来双服务路由的实际归属、认证、请求及响应。未执行或移植主树的服务或测试。
- 实验列表是独立的旧合同。候选 `fetchResearchExperiments` 为导出助手，未发现调用者。主树策略构建路由测试第 79 行明确预期旧路径 404，另有 `/api/research/node/models/experiments` 和已注册的 Python `/api/models/experiments`。旧返回类型含 summary、entries 和试次台账，不能直接改路径或假定等价。需所有者确定弃用或迁移合同。旧测试未变，未做白名单豁免或响应占位。
- 恢复顺序为所有者整理并批准确切 WIP 版本，独立集成树加入实际服务、依赖、路由与前端分流。按归属检查每个请求、键权限、未授权拒绝、响应结构及副作用，使用真实隔离 HTTP 验证，再核对双端黄金快照和既有断言。未经专项授权不运行策略实验接口。不得用未经证实的清单并集替代注册或实测。

## 市场观察

产品说明第 99 行要求分布。核对 `c8f640c3` 到 `654305ea`，改版后原分布组件调用丢失，已收盘收益和直方图工具仍可用。原测试的 n = 120 与 n = 117 对应剔除未完成尾柱、跳空邻接和截尾上限，断言合理。候选 `13b4a82d` 恢复分布，仅在匹配标的及周期、无读取错误和无未来尾柱时使用数据。保留旧断言并追加英文图形、未来、异标的、缺后继测试。observer_red 两项失败，observer_green 两文件 11 项通过，observer_types 无错误。该组件在主树有未提交实现，候选按历史与产品独立修复，原始行 8、69、416 与 WIP 重叠。整合时只保留一个分布及一套样本计算，避免叠加两个统计区。未对真实交易台进行发布验证。

## 三项真实库锚点

按 [Batch 0 隔离约定](2026-12-06-batch0-test-baseline.md) 和原候选 handoff 的显式排除清单，三项均为 NOT_RUN。本轮数据恢复仅读取已限定的数据字段，未取得执行以下既有真实收益重放的专门许可。

| 完整 pytest ID | 影响和恢复条件 |
|---|---|
| `tests/test_weekly_backtest.py::test_the_engine_reproduces_the_incubation_evidence` | 真实孵化证据及可变 U100 来源漂移未复验。经授权匹配历史输入后按原 1e−9 容差重放，漂移须单列。 |
| `tests/test_index20_fixed_trend.py::test_local_history_has_at_least_26_complete_sunday_weeks` | 固定成分至少 26 个完整周及经济口径未重验。需合法的原成分、日线与资金费库及锚点授权。 |
| `tests/test_index20_pit_trend.py::test_local_history_replays_every_week_from_that_months_members` | 逐月成分和固定对照同窗回放未验。需原始成分合同和历史库，窗口到 2026-11-16，越过本轮数据截止，不改锚点。 |

## 生产观察连续性

[七天链状态](2026-08-28-p5-continuity/p5_continuity_state.json) 只有 08-28 至 08-30 三份有效证据，缺 2026-08-31、09-01、09-02、09-03 四个 UTC 日，截止 09-04 14:43:25Z。合同为生产观察的七天连续性，合约标的项不适用。证据源是 pilot_data/pilot/soak_daily 的每日人工观察。历史 `8b1b9154:docs/audits/2026-09-12-p5-continuity-closure/report.md` 记录当时未设自动调度，旧校验没有及时暴露漏检，历史文件已清理，原指纹见 [R0](2026-12-20-cs-mapt-candidate-review.json)。禁止事后补签。

[12 月 14 日重启尝试](2026-12-14-p5-continuity/day0_attempt_20261214.json) 在跨状态不变量（I4）因就绪消费者（R7）未 READY 失败。[既有决定](../adr/0516-p5-i4-r7-phase13-decoupling.md) 仍禁止旁路。保持 P5_FAIL_CLOSED 与治理待定。申请范围为所有者先确认就绪能力与候选资格证据，另批新的起点和观察方式，按现行 supervisor 并配套每日验证及过期告警，七个连续日和事后就绪审计全通过才复议。未改旧链、运行计划、生产范围或审批锁。

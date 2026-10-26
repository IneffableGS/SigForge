# SigForge 命名规范

> 状态：生效 | 日期：2026-10-27
> 定位：系统级命名的单一事实来源，覆盖模块、层级、API、CLI、配置、数据库、UI、测试与文档。
> 领域术语的**含义**仍以 `docs/architecture/ubiquitous-language.md`、`docs/glossary.md` 与 ADR-0010 为准；本文规定这些概念**叫什么、怎么写**。

## 1. 原则

1. **名称表达职责，不表达来历。** 名称回答"它做什么"，而不是"它是哪一期、哪一波、哪个任务做出来的"。
2. **一个概念一个名字。** 同一概念在后端、前端、CLI、文档中用同一名称（中文显示名与英文标识一一对应）；不同概念不得共用相近名称。
3. **稳定优先。** 已持久化或对外承诺的标识（数据库字段、证据记录、拒绝码、对外响应字段）不为美观改名；需要改名时先提供兼容层（见 §6）。
4. **默认语言为简体中文。** UI 显示文本、文档正文用简体中文；代码标识符、路由、配置键、命令名用英文。业内通用缩写与专有名词保留英文（Alpha、OMS、IC、Sharpe、Walk-forward、Regime、Kill Switch、HITL）。

## 2. 标识分类

所有带编号或前缀的标识先归入下列四类，再决定处理方式。

| 类别 | 例子 | 规则 |
|---|---|---|
| **A. 过程标签**（无业务语义） | `Phase 10`、`EP1 Phase 11 I2`、`Wave K P5`、`Stage 4 (P4)`、`P0-A`、`B1-I8`、`Task C1`、`Sprint 22`、`M14-B1`、`D020 split`、`Phase 3 Enterprise` | **禁止**出现在任何名称中（模块、类、函数、路由、CLI、配置键、UI 标签、文档标题）。注释中也应删除。 |
| **B. 追溯 ID**（指向治理文档） | `ADR-0514`、`HG-D7-…-001`、`DEC-CERTAUTH-2026-09-16`、`CHG-2026-10-037`、`OI-38`、合同条款 `C-L1-05` / `C-M5-7`、ADR 条目 `AD-5` / `BD-1`、真值不变量 `T1/T2/T3/T6`（ADR-0515）、假设 ID `H01` / `H03` / `HYP-FACTOR-RET4H` | **只能作为引用**，放在名称之后的括注或"决策依据"里，例如 `ClaimPolicy v1 (ADR-0514)`；不得作为名称主体，例如 ~~`ADR-0514 Alpha Validation & Evidence`~~。 |
| **C. 稳定技术码**（已持久化或对外） | 拒绝码 `C06_REVERSE_PROVENANCE_FAILED`、`C08_HITL_REQUIRED`；授权 ID 前缀 `AUTH-D7-…`；master 契约响应字段 `c07_passed` / `c08_passed` / `d8_status` / `gates_evaluated.d7`；`EXPERIMENT0_REAL_EXECUTION_ENABLED`；P5 连续性链状态 `P5_FAIL_CLOSED`；晋级阶梯 `R4`–`R7` | **保留原值**，语义名称见 §3.3 映射表；新增代码引用时在注释中写语义名称。 |
| **D. 版本号** | `decision_artifact_v1`、`EvidenceIdentityV1`、`binance_spot_v2`、`regime_engine_v3`、`ClaimPolicy v1` | 允许，仅用于表示**合同 / schema / 数据版本**。不得用版本号区分仍然并存、职责相同的两套实现（这种情况属于命名冲突，见 §8）。 |

## 3. 规范术语表

### 3.1 架构层

包名 `layerN_*` 是技术标识。它被 Frozen Zone（`layer5_execution`）、governance `architecture_boundary`、45 份 ADR 和大量测试引用（见 `docs/refactor/REFACTOR-2026-10.md` §3），**保留不改**。显示与文档一律用中文层名，不写 `L0`–`L7`。

| 中文名 | 英文名 | 包 | 废弃写法 |
|---|---|---|---|
| 标的池层 | Universe | `layer0_universe` | L0、L0 Universe |
| 数据层 | Data | `layer1_data`（入口 `MarketDataHub`，中文"市场数据中心"） | L1、L1 DataHub、DataHub |
| 预测层 | Forecast | `layer2_forecast` | L2、L2 Predictor、L2 Forecast |
| 因子层 | Factor | `layer2_factor`（Factor Lab） | L2.5、L2.5 Factor Lab |
| 图谱层 | Graph | `layer2_graph` | — |
| 研究层 | Research | `layer3_research` | L3、L3 Hypothesis |
| 情景层 | Scenario | `layer3_scenario` | L3.5 |
| 决策层 | Decision | `layer4_decision`（决策委员会 Decision Council） | L4、L4 Council、L4 Quorum、L4.2 |
| 执行层 🔒 | Execution | `layer5_execution`（OMS） | L5、L5 OMS |
| 记忆层 | Memory | `layer6_memory` | L6 |
| 进化层 | Evolution | `layer7_evolution` | L7、L7 Evolution |

**`L1` 的歧义**：除"数据层"外，`L1` / `L2` 在市场微结构里指订单簿档位（`book_ticker` 即 level-1 / BBO）。规则：层只用中文层名或包名；订单簿写 `level-1 book` / `BBO` / `L2 orderbook`（仅限订单簿语境，必须带 `book` / `orderbook`）。

### 3.2 分析管线（数据 → 决策）

`AnalyzeService` 驱动的一次分析，统称**分析管线**（Analysis pipeline），不写 `L1→L4 pipeline`。

| 阶段 | 中文名 | 废弃写法 |
|---|---|---|
| 1 | 市场数据 | L1 DataHub |
| 2 | 预测 | L2 Predictor / L2 Forecast |
| 3 | 假设评估 | L3 Hypothesis |
| 4 | 决策委员会 | L4 Council |

### 3.3 生产授权链

代码类名本来就是语义名称，编号只是历史工作项代号。显示和文档用中文名，代码用类名。下表右列的代号只用于检索历史文档。

| 中文名 | 代码标识 | 历史代号 |
|---|---|---|
| 生产执行授权（人工签发） | `ProductionExecutionAuthorization`（`contracts/production_execution_authorization.py`） | D7 |
| 生产执行资格（8 项条件合取，默认拒绝） | `production_execution_eligibility`（`application/production_execution_eligibility.py`） | D8 |
| 决策→意图适配器 | `StrategyDecisionToTradeIntentAdapter` | C06 |
| 标准交易意图闸门 | `ProductionCanonicalTradeIntentGate` | C07 |
| 生产执行权限 | `ProductionExecutionAuthority` | C08 |
| 执行通道分类 | `execution_seam_classification.classify_execution_seam` | C08 classification |

### 3.4 研究、生命周期与工作台

| 中文名 | 英文名 / 代码 | 废弃写法 |
|---|---|---|
| Alpha 验证与证据 | `ResearchEvidenceView`、`/api/research/*` | ADR-0514 Alpha Validation & Evidence |
| Alpha 有效性声明闸门（Claim Gate） | `ClaimPolicy` / `ClaimVerdict`（ADR-0514） | ADR-0514 Claim Gate、ADR-0514 Gate |
| 策略生命周期 | `StrategyLifecycleView`、`/api/lifecycle/*` | Strategy Lifecycle Registry (L7)、P3 Continuous Lifecycle |
| 研究可信度 | `contracts/researchCredibility.ts`、`/api/research/{pre-registered,evidence-chain,deflated-sharpe,walk-forward}` | P1 Research Credibility |
| 经济账本 | `contracts/economicLedger.ts`、`/api/simulation/{ledger-state,wal-records}` | P2 Economic Ledger |
| AI 与算力基础设施 | `ComputeInfraView`、`contracts/computeInfra.ts`、`/api/infra/*` | P4 / Stage 4 Compute Infra |
| 基线封存 | `contracts/baseline.ts`、`/api/baseline/*` | P0 Baseline Seal |
| 真实市场因子面板 | 4h 因子面板（ADR-0513） | Phase 10 panel |
| 实盘上线闸门 | `application/live_gate.py`（`run_live_gate` / `LiveGateReport`），CLI `sf admin live-gate` | Phase 6 Gate |
| 市场数据总览 | `DataLayersView`、`/api/data-layers` | Data Layers (L1–L5) |
| DEMO 决策链端到端演练 | `application/demo_e2e.py`，profile `demo_e2e` | P0-F Phase 1 demo、`p0_demo` |

`市场数据总览` 的五个分区（行情、指标/因子、新闻/事件、资金流、大额资金行为）是**数据类别**，不是架构层，不得编号为 L1–L5。

## 4. 各类标识的格式

| 对象 | 格式 | 示例 |
|---|---|---|
| Python 包 / 模块 | `snake_case` 名词短语，描述职责 | `live_gate.py`、`execution_seam_classification.py` |
| 类 / 合同 | `PascalCase` | `ProductionExecutionAuthorization`、`LiveGateReport` |
| 函数 | `snake_case` 动词短语 | `run_live_gate`、`classify_execution_seam` |
| 模块 docstring 首行 | 语义标题；追溯 ID 放末尾括注 | `Claim correctness guards (ADR-0514).` |
| HTTP 路由 | `/api/<领域>/<资源>[/<动作>]`，`kebab-case` | `/api/governance/production-execution-authorization/issue` |
| 请求体模型 | `<动作><对象>Body` | `IssueProductionAuthorizationBody` |
| HTTP 错误码 | `UPPER_SNAKE`，以领域对象开头 | `AUTHORIZATION_REJECTED` |
| CLI 命令 | `kebab-case`；与路由同名的概念保持同名 | `production-execution-authorization-issue` |
| 配置键 / 数据库列 | `snake_case` | `alpha.ops_gate.enabled` |
| 前端组件 / 合同文件 | `PascalCase` 组件，`camelCase` 合同文件 | `ComputeInfraView.tsx`、`strategyLifecycle.ts` |
| UI 标签 | 简体中文（专有名词保留英文） | `生产执行授权（人工批准）` |
| 测试文件 | `test_<被测模块或行为>.py` | `test_live_gate.py` |

## 5. 不得改动的标识

以下标识即使带编号也**不改**；需要改时走对应的人工流程。

1. **Frozen Zone**（CI 零 diff）：`src/sigforge/layer5_execution/`、`core/config/binance_env.py`、`core/secrets/`、`application/live_preflight.py`、`config/small_live/`、`config/soak_demo/`。
2. **被预注册锁按字节哈希的文件**：`application/claim_plane_adapter.py`、`layer2_factor/derivative_panels.py`、`layer7_evolution/research/{h_hlpos,h_newinfo,h_xrev}.py`、`scripts/research/{h_hlpos_evaluate,h_newinfo_evaluate,h_xrev_evaluate,vol_model_qualify}.py`（锁文件在 `docs/audits/*-preregistration-lock.json`）。
3. **历史证据与其文件名**：`docs/research`、`docs/audits`、`docs/hardening/Phase*_*.md` 等。`live_gate` 仍按 `Phase1*`…`Phase5*` 匹配这些证据，文件名保持原样。
4. **治理文档 ID**：ADR 编号、`HG-*`、`DEC-*`、`CHG-*`、`OI-*`、假设 ID、P5 连续性链。
5. **§2 C 类稳定技术码。**

## 6. 兼容别名

阶段编号路由已改为语义路由。旧路径作为隐藏别名保留（`include_in_schema=False`，不进 OpenAPI / golden / 生成的 TS 类型），供 `origin/master` 前端线继续调用。由 `tests/test_api_legacy_route_aliases.py` 守护：别名与新路由行为一致，写操作同样需要 key。

| 旧路径（别名） | 新路径 |
|---|---|
| `/api/lifecycle/p3/*` | `/api/lifecycle/*` |
| `/api/research/p1/*` | `/api/research/*` |
| `/api/simulation/p2/*` | `/api/simulation/*` |
| `/api/infra/p4/*` | `/api/infra/*` |
| `POST /api/governance/issue-d7` | `POST /api/governance/production-execution-authorization/issue` |
| `POST /api/governance/revoke-d7` | `POST /api/governance/production-execution-authorization/revoke` |
| `POST /api/governance/evaluate-d8` | `POST /api/governance/production-execution-eligibility/evaluate` |

**移除条件**：`origin/master` 前端不再调用旧路径后，在同一提交中删除别名装饰器、本表和对应测试行。

## 7. 新增命名检查清单

提交前自查：

- [ ] 名称里没有 Phase / Wave / Stage / Task / P0–P5 / EP1 / Bn-In / Ln 等过程标签或层号。
- [ ] 概念已在 §3 中有名字的，用那个名字；没有的，先在 §3 补一行再用。
- [ ] ADR / HG 等 ID 只作为括注引用出现。
- [ ] 改了对外标识（路由、CLI、GET 响应结构）的，已同步 `tests/characterization/golden/`、`frontend/openapi.json`、`frontend/src/generated/`，必要时加兼容别名。

## 8. 遗留命名冲突与待决事项

下列问题已识别，但改动面大，或需要人工决定，本轮未处理：

| # | 现状 | 问题 | 建议 |
|---|---|---|---|
| 1 | `scripts/p0_*.ps1/.sh/.py`、`p5_continuity_*`、`phase13_*`、`r2_*`/`r3_*`/`r4_*`、`ep1_*`、`b1_p0_baseline.py` | 文件名带过程标签；其中 `p0_register_cron_*`、`phase13_register_cron.ps1` 会把脚本路径注册成 Windows 计划任务 | 先盘点本机已注册的计划任务，再成组改名（例如 `ops/testnet_*`），并重新注册任务；P5 与 phase13 相关脚本与连续性链 / 证据绑定，需人工确认 |
| 2 | 测试文件 `test_phase*_*.py`、`test_p1_p2.py`、`test_p[123]_evolution.py`、`test_r0_l1_*.py`、`test_vs02*` 等约 70 个 | 文件名带过程标签 | 按被测模块改名，需逐个确认被测对象；部分被历史文档引用 |
| 3 | `contracts/l1_*.py`、`application/l1_*.py`（数据层合同） | `l1_` 前缀即层号 | 可改为 `dataset_*` / `data_*`；需同步 governance 文档中的路径引用 |
| 4 | `layer2_forecast/regime_engine_v2.py` 与 `regime_engine_v3.py` 并存 | 用版本号区分同职责实现（v2 已 `ENGINE_FROZEN`） | 待 regime 收敛（ADR-0302 / ADR-0308）后删除 v2 |
| 5 | `layer2_factor/v2_panels.py` | "v2" 指 `binance_spot_v2` 数据合同，模块名本身不表达职责 | 可改为 `universe_factor_panels.py`；有 15 个导入点，且被预注册的研究脚本引用 |
| 6 | master 契约响应字段 `c07_passed` / `c08_passed` / `d8_status` / `gates_evaluated.{d7,c07,c08_d8}`、`d8_result`、`d8_evaluations_count` | 字段名带历史代号 | 与 `origin/master` 前端约定一致后再改；改时同时输出新旧字段一个版本 |
| 7 | 拒绝码 `C06_*` / `C08_*`，授权 ID 前缀 `AUTH-D7-` | 已写入 append-only 账本与证据 | 不改；新代码引用时在注释写语义名 |
| 8 | `docs/system-knowledge/*`、`docs/governance/*` 大量使用 D7 / C06–C08 / L1–L7 代号 | 知识库与治理文档以代号行文 | 知识库可逐步改为"语义名（代号）"；治理文档属于历史记录，不改 |
| 9 | 注释与 docstring 正文中的过程标签与层号（`src` 中约 740 处、198 个文件，Frozen Zone 除外；其中一部分是订单簿 L1/L2 等合法用法） | 本轮只改了模块标题、CLI 帮助和用户可见输出 | 后续按目录分批清理，每批跑全量测试；Frozen Zone 与 §5.2 锁定文件除外 |
| 10 | `cli/experiment0.py` 与 `EXPERIMENT0_REAL_EXECUTION_ENABLED` | "Experiment 0" 是带编号的实验名，开关受治理检查按字面量读取 | 保留；改名需 Human Gate 记录 |
| 11 | `application/h03_*.py` | `H03` 是登记的假设 ID（B 类） | 保留 |
| 12 | `/api/data-layers`、hash 路由 `#data-layers` | 显示名已改为"市场数据总览"，技术 ID 仍叫 data-layers | 可加别名后改为 `/api/market-overview`；收益低，暂不改 |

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

**`Ln` 的四种含义**（同一记号指不同概念，是本规范要消除的主要歧义）：

| 语境 | `L0` | `L1` | `L2` | 写法 |
|---|---|---|---|---|
| 架构层 | 标的池层 | 数据层 | 预测层 | 用上表中文层名或包名 |
| 研究主线（C-L1 合同、ResearchUnit） | dataset path / closure envelope 规则 | 研究数据层（数据身份、时钟、回放、准入） | 研究单元层（ResearchUnit / Run 绑定） | "数据层" / "研究单元层"；合同条款 ID `C-L1-xx`、`L2-I21` 原样保留 |
| 订单簿 | — | level-1 / BBO（`book_ticker`） | L2 orderbook（深度） | 必须带 `book` / `BBO` / `orderbook` |
| AI 输出级别（`OutputLevelGate`） | L0–L3 输出级别 | | | 仅在该模块语境内使用 |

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

### 3.5 已改名模块对照

便于检索历史文档。标 † 的旧路径保留了兼容别名（见 §6）。

| 旧名 | 新名 |
|---|---|
| `application/phase6_gate.py` | `application/live_gate.py` |
| `application/p0_demo_e2e.py` | `application/demo_e2e.py` |
| `application/c08_execution_classification.py` | `application/execution_seam_classification.py` |
| `application/a2_closure.py` | `application/directional_claim_closure.py` |
| `application/l1_{dataset_integrity,dataset_state,eligibility,provider_registry}.py` | `application/{dataset_integrity,dataset_state,research_eligibility,data_provider_registry}.py` |
| `contracts/l1_{clock_semantics,dataset_identity_kind,dataset_state,dataset_truth,eligibility,provider_identity,replay_manifest,research_requirement}.py` | `contracts/{data_clock_semantics,dataset_identity_kind,dataset_state,dataset_truth,research_eligibility,data_provider_identity,replay_manifest,research_data_requirement}.py` |
| `layer7_evolution/research/l1_{acquisition,providers}.py` | `layer7_evolution/research/book_ticker_{acquisition,providers}.py` |
| `layer7_evolution/research/wave2a.py` † | `layer7_evolution/research/regime_mean_reversion.py` |
| `layer7_evolution/research/wave2b.py` † | `layer7_evolution/research/mean_reversion_cost_sensitivity.py` |
| `layer7_evolution/research/wave2c.py` | `layer7_evolution/research/funding_rank_carry.py` |
| `layer7_evolution/research/wave2d.py` | `layer7_evolution/research/regime_threshold_calibration.py` |
| `layer2_factor/v2_panels.py` † | `layer2_factor/universe_factor_panels.py` |
| `cli/experiment0.py` † | `cli/experiment_operator.py` |
| 测试 `test_wp*` / `test_m*` / `test_vs0*` / `test_phase*` / `test_p[1-3]_*` / `test_r0_l1_*` / `test_wave2*` / `test_c0[678]_*` / `test_l[012]_*` 等 157 个 | 按被测对象命名（例：`test_vs01b_d7_to_intent` → `test_authorized_decision_to_intent`） |
| `scripts/p0_{start,status,init}.ps1` | `scripts/testnet_stack_{start,status,init}.ps1` |
| `scripts/p0_serve.ps1`、`p0_daily_check.ps1`、`p0_weekly_check.{ps1,sh}` | `scripts/serve_api.ps1`、`daily_gate_check.ps1`、`weekly_sanity_check.{ps1,sh}` |
| `scripts/p0_daily_alpha.{ps1,sh}`、`p0_cron_fill_ingest.{ps1,sh}`、`p0_cron_etf_farside.ps1` | `scripts/daily_alpha_job.{ps1,sh}`、`fill_ingest_job.{ps1,sh}`、`etf_farside_sync.ps1` |
| `scripts/p0_register_cron_{daily_alpha,fill_ingest}.ps1`（任务 `SigForge-P0-DailyAlpha` / `-FillIngest`） | `scripts/register_{daily_alpha,fill_ingest}_task.ps1`（任务 `SigForge-DailyAlpha` / `SigForge-FillIngest`） |
| `scripts/p0_ft_trade.py`、`p0_ensure_single_ft.ps1`、`p0_fix_ft_network.ps1`、`p0_sync_ft_keys.py`、`p0_copy_leverage_tiers.py` | `scripts/freqtrade_testnet_trade.py`、`freqtrade_ensure_single.ps1`、`freqtrade_fix_network.ps1`、`freqtrade_sync_keys.py`、`freqtrade_copy_leverage_tiers.py` |
| `scripts/p0_validate_testnet.py`、`p0_demo_e2e.py`、`p0_cleanup_wrong_bridge.ps1` | `scripts/validate_testnet.py`、`demo_e2e.py`、`cleanup_wrong_signal_db_path.ps1` |
| `scripts/b1_exit_gate.py` … `b5_exit_gate.py`（ADR-0501 … 0505 验收） | `scripts/{research_generator,knowledge_graph,automated_experimentation,continuous_learning,outcome_wiring}_exit_gate.py` |
| `scripts/b1_p0_baseline.py`、`ep1_production_wiring_exit_gate.py`、`phase11_claim_exit_gate.py` | `scripts/validation_zero_change_baseline.py`、`production_wiring_exit_gate.py`、`claim_gate_exit_gate.py` |
| `docs/ops/p0-live-alpha-runbook.md`、`p0-daily-gate-checklist.md` | `docs/ops/live-alpha-runbook.md`、`daily-gate-checklist.md` |

保留原名的脚本：`a2_exit_gate.py`（`docs/audit/parity_baseline/b1_validation_baseline.json` 把它记为 harness）、`ep1_capture_baseline.py` / `ep1_validate_migration.py`（parity 证据按路径记录为生成者）、`r2_*`（R2 认证窗口名）、`r3_*` / `r4_*`（研究轮次 ID）、`p5_*`、`phase13_*`（见 §8）。exit gate 的报告文件名 `docs/audit/B<n>_exit_gate_report.md` 中的 `B<n>` 是 ADR 章节 ID，保持不变。

持久化取值不随模块改名：记录 kind（如 `"l1_dataset_state"`）、存储文件名（`l1_dataset_state.jsonl`）、证据中的 `provider_adapter` / `PRODUCER_REF` 字符串、实验 ID `exp-0` 与 `data/experiment0`、`config/research/experiment0/`。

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

**移除条件**：`origin/master` 前端不再调用旧路径后，在同一提交中删除别名装饰器、本表和对应测试行。2026-11-03 核对：`origin/master`（`82826a72`）仍有 50 余处调用旧路径，读取 `c07_passed` / `c08_passed`，尚无语义字段的读取，条件未满足。

**响应字段别名**：语义字段与 master 契约字段同值并存，前端优先读语义字段。

| 语义字段 | master 契约别名 |
|---|---|
| `intent_gate_passed` | `c07_passed` |
| `execution_authority_passed` | `c08_passed` |
| `production_eligibility_status` | `d8_status` |

`gates_evaluated` 不属于 master 契约，键名已直接改为 `production_authorization` / `intent_gate` / `execution_authority`。

**模块别名**：旧模块路径用 `sys.modules` 指向新模块，导入旧路径得到的是同一个模块对象，常量和状态不会分叉。

| 旧路径 | 保留原因 | 移除条件 |
|---|---|---|
| `layer7_evolution/research/wave2a.py`、`wave2b.py`、`layer2_factor/v2_panels.py` | §5.2 中被哈希锁定的预注册代码按旧路径导入 | 对应预注册锁被新的 Human Gate 记录替换后 |
| `cli/experiment0.py` | Human Gate 记录、runbook、confirm 提示语引用 `python -m sigforge.cli.experiment0` | exp-0 实验关闭且治理记录不再要求该命令 |

研究 CLI `python -m sigforge.layer7_evolution.research` 的 `--wave2a`…`--wave2d` 开关仍可用，规范写法为 `--regime-mean-reversion` / `--cost-sensitivity` / `--funding-rank-carry` / `--threshold-calibration`。

## 7. 新增命名检查清单

提交前自查：

- [ ] 名称里没有 Phase / Wave / Stage / Task / P0–P5 / EP1 / Bn-In / Ln 等过程标签或层号。
- [ ] 概念已在 §3 中有名字的，用那个名字；没有的，先在 §3 补一行再用。
- [ ] ADR / HG 等 ID 只作为括注引用出现。
- [ ] 改了对外标识（路由、CLI、GET 响应结构）的，已同步 `tests/characterization/golden/`、`frontend/openapi.json`、`frontend/src/generated/`，必要时加兼容别名。

## 8. 遗留命名冲突与待决事项

已处理（2026-10-27 至 2026-11-03）：测试文件改名、数据层 / 研究模块改名、`v2_panels` 改名、master 契约字段双写、注释与知识库清理、`experiment0` 按职责改名、运维脚本与 exit gate 改名（本机在用的 16 个 SigForge 计划任务都不调用这些脚本）。仍未处理的事项如下。

| # | 现状 | 结论 / 依据 | 建议 |
|---|---|---|---|
| 1 | 研究轮次 `R2`–`R4`（`r2_window`、`r3_*`、`r4_*` 脚本）与晋级阶梯 `R4`–`R7`（`promotion/contract.py`、`small_live_readiness.py`）共用 R 编号 | 两套编号都已写入证据与治理记录，`R4` 同时指"第 4 轮研究"和"晋级阶梯第 4 级" | 新写内容时写全称："R2 认证窗口"、"R4 研究轮次"、"晋级 R4 级"；不改既有 ID |
| 2 | `scripts/p5_continuity_{supervisor,verify}.py`、`post_p5_readiness_audit.py`、`p5_*` 测试 | P5 是治理实体名：`config/governance.yaml` 的 `inputs.p5_state_path`、状态值 `P5_FAIL_CLOSED`、`docs/governance/2026-10-26-oi02-annualized-gate-and-p5-decision.md` 与 CLAUDE.md 都按字面量引用 `p5_continuity_supervisor.py init`；链已终止，已归档任务 `SigForge-P5-DailyVerify` 调用该脚本 | 保留（B 类）。开新链时由 Human Gate 记录决定是否改名 |
| 3 | `scripts/phase13_*`、`phase13_*` 测试、`data/*_phase13.db` | phase13 积累已由 HG-AUDIT-1025-10（CHG-2026-10-014）退役，任务 `SigForge-Phase13-Accumulate` 已归档；`phase13` 是退役 v1 面板数据集的标识，数据库文件名、证据和 `campaign_readiness.py` 都绑定这个名字 | 保留（数据集 ID）。退役脚本可在单独的 Human Gate 下删除 |
| 4 | `layer2_forecast/regime_engine_v2.py` 与 `regime_engine_v3.py` 并存 | 删除 v2 的前提（regime 收敛）未满足：`layer4_decision/orchestrator.py`、`regime_router.py`、`strategy_decision_coordinator.py` 仍调用 v2，`regime_label` 库默认 `source='regime_engine_v2'` | 按 ADR-0302 / ADR-0308 完成收敛后删除 v2；不能作为命名整理处理 |
| 5 | master 契约别名 `c07_passed` / `c08_passed` / `d8_status`，前端类型 `d8_result` / `d8_evaluations_count` | 语义字段已并存输出（§6） | `origin/master` 前端切换后删除别名 |
| 6 | 拒绝码 `C06_*` / `C08_*`，授权 ID 前缀 `AUTH-D7-` | 已写入 append-only 账本与证据 | 不改 |
| 7 | `application/h03_*.py` | `H03` 是登记的假设 ID；`h03_statistical_inference.PRODUCER_REF` 已写入锁定的 H03 证据（`data/foundation_runs/vs02b-h03/.../inference/*.json`），挪动模块会让该引用悬空；且 CLAUDE.md 禁止重跑 H03 | 保留。若将来重新封存 H03 证据，可整体移入 `application/hypotheses/h03/` 命名空间 |
| 8 | 注释正文中的句中过程叙述（`src` 约 480 处、`tests` 约 460 处、`scripts` 约 120 处） | 括注、行首标签、层号与授权链代号已清理；剩余为句中叙述（"added in Phase 4"）及合法用法（P5 链、通知优先级 P0–P3、`M5` 合同编号、ADR 内条目） | 修改相关代码时顺手改写；不宜批量替换 |
| 9 | `cli/alpha.py`、`regime_label.py` 中的 `D7` / `L6` | 指 ADR-0510 内部条目，不是生产执行授权或记忆层 | 改写时写成 "ADR-0510 D7" 以消除歧义 |
| 10 | `docs/governance/*`、`docs/adr/*`、`docs/hardening/*` 等以代号行文 | 历史记录 / 证据，按规定不改 | 不改 |
| 11 | `/api/data-layers`、hash 路由 `#data-layers` | 显示名已改为"市场数据总览" | 收益低，暂不改 |
| 12 | `scripts/research/rg05_v2_execute.py` 无法编译 | 不是编码问题（文件是合法 UTF-8；`docs/ops/*.md` 也都是 UTF-8，之前看到的乱码来自控制台）。第 162 行有语法错误并引用未定义的 `close_index`。`docs/research/rg-05/2026-09-18-rg05-v2-sequential-research-results.md` §9.1 把它记录为授权前遗留、从未执行、违反冻结成本 / 采样合同的废弃脚本，已由 `rg05_v2_research.py` 取代；OI-05 决定不改动它，只列入 ruff `extend-exclude` | 不修。修好语法会让违约脚本变得可运行，也会改动证据所描述的原始产物 |

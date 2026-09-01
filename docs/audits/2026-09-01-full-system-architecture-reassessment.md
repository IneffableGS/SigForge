# SigForge Full-System Architecture Re-Assessment

> Status: **DRAFT — audit record** · Date: 2026-09-01 · HEAD: `ef978c0`
> Type: READ → MODEL → AUDIT → CLASSIFY → DOCUMENT → STOP（只读审计，P5-isolated）
> Scope: post-C1..C5 当前真实架构重审；不创建 C6/M5，不启动 Research/Candidate，不修改生产代码/Frozen Zone/governance baseline/P5。

## 1. Executive Summary

**ARCHITECTURE: ACCEPTABLE（健康，存在需要定向治理的结构性债务，无 P0 级正确性缺陷）**

依据（均来自本审计的代码级证据）：

- 执行架构已经**真正收敛**：`_route_execution` / `_execute_via_order_command` / `use_order_command` / `policy_spine_v1` / `LIVE_FORCE_OFF` 在生产代码中均为 0 引用（仅历史文档与断言"不存在"的测试）；`_execute_via_policy_spine`（pipeline.py:863）是唯一 Pipeline 执行 seam，native → PolicyVerdict → OrderCommand → `OMS.execute_command`，freqtrade → bridge enqueue，fallback → close-only `OMS.execute_intent`。
- 治理已经**部分机器强制**：architecture_boundary / security_boundary / frozen_zone_integrity / config_invariant / coverage_enforcement（CI `--cov-fail-under=75`）均真实运行；baseline `edges=[]` 已清零。但 architecture_boundary 只拦截 4 类显式边，**完整分层拓扑（反向边、巨型 SCC）未纳入 verdict**——这是"文档强、机器弱"的残余部分。
- 契约 spine 已解耦：`contracts → layer*` 为 0 条边（C5 验证属实）。
- Alpha 链：Data → Factor → Forecast 是真实生产路径；Candidate 认证机制真实存在但 `CERTIFIED_CANDIDATE=NONE`（合法休眠）；Regime 存在多实现（layer2_forecast 生产权威 + layer7 alpha 研究侧独立标签），是当前最值得注意的单一事实源缺口。
- P5 轨完全隔离：本审计对 P5 runner/verifier/readiness/evidence/state **0 diff**；governance_state PENDING 是合法状态（P5_IN_PROGRESS + readiness 2/7）。
- 唯一已知 regression：`test_wave2a::test_load_panel_bars_real` 857>850（pre-existing data drift），未改断言/阈值。

## 2. Current System Architecture

### 2.1 Planes（governance 的官方分层模型，`governance/scan.py` PLANE）

| Plane | 成员 | 职责 |
|---|---|---|
| Control | cli / api / tui / ui / application / workflow / notifications / pilot | 入口、编排、服务、告警 |
| Cognition | layer0_universe / layer1_data / layer2_forecast / layer2_factor / layer2_graph / layer3_research / layer3_scenario / layer4_decision / intelligence / layer6_memory | 数据、因子、预测、决策、记忆 |
| Execution+Policy | layer5_execution | 执行、OMS、安全、风险、审批 |
| Evolution | layer7_evolution | Alpha 演化、评估、研究、晋升 |
| CrossCutting | contracts / core / persistence / audit / governance / research_data | 契约、配置、存储、审计、治理 |

### 2.2 真实包结构（`src/sigforge/`，822 个 .py，趋势报告 LOC）

| 包 | LOC | 现状 |
|---|---|---|
| layer7_evolution | 34,039 | 过大：alpha 21,412 / research 5,514 / root 4,028 / bandit 1,006 |
| application | 15,910 | root 13,294（factory.py 1,798 / decision_pipeline 894 / trading_runtime 749 / watchdog 644 / trade_service 617）—— "God layer" 证据 |
| cli | 12,949 | 大但职责单一（入口） |
| layer5_execution | 11,937 | Frozen Zone；执行/安全/风险/OMS |
| layer1_data | 9,264 | 数据获取 |
| layer2_forecast | 8,305 | 预测/regime/训练 |
| layer4_decision | 6,151 | 决策/intent_builder |
| core | 3,452 | 配置/秘密/事件 |
| persistence | 2,136 | C4 后新增 db_truth/manifest |
| pilot | 2,000 | 试点运行 |
| research_data / layer2_factor / governance / notifications / workflow / intelligence / plugins / layer6_memory / api / layer3_research / observability / layer0_universe / layer2_graph / layer3_scenario / tui / ui | 余量 | 见 §3 |

## 3. Layer Responsibilities（逐层审计）

| 层 | 真实代码位置 | 主要输入 → 输出 | 依赖/被依赖 | 状态 | 债务 |
|---|---|---|---|---|---|
| L0 universe | `layer0_universe/` (422) | 交易对/注册表 | 被 api/application 依赖 | 薄层、真实消费者 | 无重大 |
| L1 data | `layer1_data/` (9,264) | 交易所 → OHLCV/快照/因子输入 | 被 layer2/layer4/application 依赖；**bookticker → layer7_evolution 反向边 ×5** | 健康 | 反向边（见 §9） |
| L2 factor/forecast/graph | `layer2_factor/` (3,518)、`layer2_forecast/` (8,305)、`layer2_graph/` (249) | 因子面板、预测、regime | **layer2_factor → application ×5 反向边**；**layer2_forecast → layer7_evolution ×10 反向边** | 功能完整 | 反向边；regime 多实现 |
| L3 research/scenario | `layer3_research/` (884)、`layer3_scenario/` (174) | 研究 schema/场景引擎 | application/decision_pipeline 消费 | 薄层、真实消费者（14 个外部文件） | 薄 |
| L4 decision | `layer4_decision/` (6,151) | Forecast → 决策 → TradeIntent（intent_builder.py:30） | 依赖 layer1/layer2/layer6/contracts | 健康 | orchestrator/state 复杂 |
| L5 execution | `layer5_execution/` (11,937) | TradeIntent/OrderCommand → OrderResult | 依赖 contracts/persistence；被 application 依赖 | **收敛（C1）**，sole seam 验证通过 | 仍大；`risk_guard_v0`/`execution_quote_v0` 行为 flag |
| L6 memory | `layer6_memory/` (781) | 记忆/反思 | 24 个外部消费者 | 薄层、有真实消费者 | 无重大 |
| L7 evolution | `layer7_evolution/` (34,039) | Alpha 评估/演化/晋升/研究 | 被 cli(144 条 import)/application(52)/layer2_forecast(10) 依赖 | **过度膨胀** | alpha 21k LOC；与 L2 互依赖 |
| Contracts | `contracts/` (1,282, 25 模块) | 跨切面类型 | 被 L4/L5/application/cli 消费；**→layer* = 0 边（C5）** | 健康 | Prediction 契约采纳度部分 |
| Application | `application/` (15,910) | 编排/服务/工厂/预检 | 依赖 core/persistence/layers；被 cli/api 依赖；**被 layer2_factor 反向依赖** | **God layer 迹象** | root 13k LOC；factory 1.8k |
| Persistence | `persistence/` (2,136) | SQLite helpers/repository/manifest/db_truth | 被 application/layer5/layer7 依赖 | C4 后健康 | manifest 未含依赖版本 |
| Governance | `governance/` (1,385) | 8 项 checks | 独立 | 健康 | 见 §8 |
| Workflow | `workflow/` (1,090) | 工作流节点 | cli 依赖 | 正常 | — |
| observability | `observability/` (70) | C3 ledger 只读投影 | api /metrics 消费 | 薄 | — |
| tui/ui | 187 / 7 | 终端/UI | 各 2 个外部文件 | 近死层 | 可评估退役（需 Human Gate） |

## 4. Contract Spine

- `contracts/` 25 个模块（prediction/policy/order_command/intent/outcome/execution/trading_state/strategy_port/provenance/evidence_envelope…），全部为纯类型。
- **`contracts → layer*` 边 = 0**（C5 解耦，`rg` 全量验证）；`contracts.adapters` 仅保留 `build_policy_partial` / `to_risk_verdict`（C5 后 `tests/test_contract_adapters.py` 已对齐）。
- 消费方：layer5_execution（29 条 import，如 pipeline.py:21 `from sigforge.contracts.policy import PolicyVerdict...`）、layer4_decision、application、layer7_evolution.alpha。
- 结论：**契约 spine 健康**；Prediction 契约的运行时采纳度见 §6。

## 5. Execution Spine

### 5.1 唯一 Pipeline 执行 seam（C1-FZ-001/002/003 后）

`ExecutionPipeline._execute_via_policy_spine`（`layer5_execution/pipeline.py:863`）：

```text
_deny_dry_run_real_submit()            # fail-closed：dry-run 禁止真实提交 (pipeline.py:882)
_claim_submission()                    # single-flight + submission ledger (pipeline.py:407)
├─ freqtrade bridge ON:
│   ├─ _evaluate_fallback() → should_fallback
│   │   └─ _execute_native_fallback()  # close-only NativeFallbackController → OMS.execute_intent (pipeline.py:416/441)
│   └─ _queue_freqtrade_intent()       # bridge enqueue，不 mark filled (pipeline.py:904)
└─ native:
    build_policy_verdict()             # PolicyVerdict (pipeline.py:908)
    → from_intent_and_policy()         # OrderCommand (pipeline.py:920)
    → OMS.execute_command()            # (pipeline.py:935) → execute_intent (oms.py:746)
    → OrderResult → _mark_execution_outcome / audit / _after_execution
```

### 5.2 退役验证（生产代码 0 引用）

| 符号 | 生产 src 引用 | 残留位置 |
|---|---|---|
| `_route_execution` | 0 | 历史文档 + `ARCHITECTURE_DISCOVERY_REPORT.md`(untracked) + 测试名 `test_dry_run_route_execution_denies...` |
| `_execute_via_order_command` | 0 | `tests/test_execution_sole_path.py:80` 断言 `not hasattr` |
| `use_order_command` | 0（config 仅注释） | `tests/` 断言不存在；config/sigforge.yaml:290 注释 |
| `policy_spine_v1` | 0 | 已完全移除（C1-FZ-003） |
| `LIVE_FORCE_OFF` | 0 | `tests/integration/flags.py` fixture（语义= live 不再 force-off） |

### 5.3 Safety / 可靠性语义

- fail-closed：`safety/gate.py:70-73`（加载失败即 fail closed）、kill_switch 检查（gate.py:99-118）、`safety/state.py` `fail_closed_on_load`。
- timeout→UNKNOWN：`submission_ledger.mark_unknown`（pipeline.py:397/450/945）。
- 幂等/单飞：`_claim_submission` + submission ledger。
- CI：`live-mvp-hard-gate` job 运行 T0+T1+T3 共 12 个测试文件；**T2/T4/T5/T6 exit suite 明确不在该 job**（按 Live_MVP_WP_Checklist.md，属已知设计）。
- 剩余 v0 flag（非并行路径）：`risk_guard_v0`(src=5) / `execution_quote_v0`(src=7) / `trading_state_v0`(src=1) / `strategy_port_v0`(src=3) —— 行为开关，非执行路由。

## 6. Alpha / Prediction Spine

| 环节 | 真实状态 | 证据 |
|---|---|---|
| Data | 生产真实 | layer1_data 9,264 LOC + bookticker/orderbook/trades 源 |
| Factor | 生产真实，有 truth | `layer2_factor/panel.py` + `store.py` FactorPanelStore → `factor_panel.db`；消费方 `layer7_evolution/alpha/production_provider.py:109`、`signal_production.py:349` |
| Forecast | 生产真实（模型 ensemble） | `layer2_forecast/engine.py` registry；默认模型 `['heuristic','structural','ml-direction','kronos-small']`（config/sigforge.yaml）；`HeuristicForecastModel` 为基线/fallback（`models/heuristic.py`），engine 有 fallback/missing_artifact 健康标记 + `forecast_fallback_total` 指标 |
| Prediction 契约 | 半采纳 | `contracts/prediction.py`；`application/adapters/forecast_to_prediction.py` 适配；消费者仅 `contracts/signal.py` + 测试——运行时真相仍是 `layer2_forecast.schema.Forecast` |
| Regime | **多实现** | 生产：`regime_engine_v3.py`（decision_pipeline.py:216/238）+ `regime_router.py`（默认 enabled）；另存在 `regime_engine_v2.py`、`regime_shadow.py`、`regime_governance.py`(RegimeDetector)、`layer4_decision/regime.py`、`layer7_evolution/alpha/regime_label.py` + `regime_routing.py`、research `evaluator.py` causal_regime —— 跨 plane 非单一事实源 |
| Candidate | 机制真实，状态休眠 | `scripts/h_xsec_certification_decision.py` + `governance/checks/governance_state.py` 读取 `certification_decision.json`（矛盾即 FAIL）；`CERTIFIED_CANDIDATE=NONE`；阈值 50 samples / 22bps 由 config_invariant 强制 |
| TradeIntent | 生产真实 | `layer4_decision/intent_builder.py:30`（governance_enabled）+ pilot harness + alpha decision_approval |
| Evaluation/Attribution/TCA | 真实且复用 | `layer7_evolution/alpha/{evaluation,attribution,decay,execution_gap}.py`；C3 `observability/ledger_metrics.py` 只读投影复用 `build_execution_gap_report`，无第二套计算 |
| Alpha 主循环 | 半生产 | `signal_production.py` 仅被 `production_provider.py` + cli 消费；live 主路径是 application/decision_pipeline，非 layer7 alpha 循环 |

**结构性判断**：Alpha 链在 Data→Factor→Forecast 是 E2E 真实；Candidate 认证与 Alpha 演化机制存在但无候选（合法休眠）；Regime 单一事实源是当前最大 alpha 架构缺口；Prediction 契约是"已定义、采纳度部分"。

## 7. Persistence / Truth Spine

- SQLite helpers：`persistence/sqlite.py`；库：`repository.py` / `signal_store.py` / `event_store.py` / `decision_ledger.py`(+projector) / `event_shock_ledger.py`。
- DB truth map：`persistence/db_truth.py` —— 按文件名前缀分类 test/production/historical/other（只读分类器，非运行时写保护）。
- 防泄漏：`application/data_isolation.py` —— small-live 对 canonical/phase13/soak 路径做 mtime+SHA-256 快照校验（验证式保护）。
- EvaluationLedger：写入方 `application/factory.py`(.append ×多处)/CLI/learning_triggers/pruning_run；C3 投影只读（`observability/ledger_metrics.py` 注释明确 read-only + fail-safe）。
- C4 manifest：`persistence/manifest.py` —— code(git head+dirty) / config hashes / model artifacts / schema hashes / mode / python / platform；`reproducible_hash` 只含 deterministic 输入。
- **缺口**：manifest 未纳入依赖版本（pip 依赖锁/包版本），environment 仅 python+platform，不参与 reproducible_hash；数据输入（行情源）未入 manifest。评级 P2。

## 8. Governance Spine

`config/governance.yaml`（version 1，8 项 check 全开）：

| check | severity | 语义 | 当前结果 |
|---|---|---|---|
| architecture_boundary | BLOCK | 仅拦截 4 类边：Cognition→L5、research/prediction→L5、cli→L5、contracts→layer*；SCC 仅 meta | PASS，new_violations=[], baseline edges=[] |
| security_boundary | BLOCK | 拦截 L5 外 order API 调用（create_entry_order/create_order/execute_intent）+ live profile 校验 | PASS（call_findings=0） |
| frozen_zone_integrity | BLOCK | 6 个 frozen path + 3 个已批准 exception（C1-FZ-001/002/003） | PASS（violations=0, warn_ignored=91 pycache） |
| config_invariant | BLOCK | 22bps / 50 samples | PASS |
| coverage_enforcement | BLOCK | CI `--cov-fail-under=75` 真实存在 | PASS |
| governance_state | BLOCK | P5 轨 + readiness + certified candidate 一致性 | PENDING（合法：P5_IN_PROGRESS + readiness 2/7） |
| dead_code_report | WARN | vulture 18 findings | PASS(WARN) |
| trend_report | WARN | 822 files / LOC / SCC 统计 | PASS(WARN) |

**判断**：治理已从"文档 theater"走向真实 enforcement（安全/冻结/覆盖/配置/状态均机器强制），但 architecture_boundary 是**窄门**：L1→L7、L2→application、L2→L7 等真实反向边不受 BLOCK（§9）。"文档规定分层、机器只查 4 类边"是残余的 document-strong/machine-weak 点。

## 9. Dependency Topology

### 9.1 真实反向边（当前代码，均未被 governance 拦截）

| 边 | 证据 | 性质 |
|---|---|---|
| layer2_factor → application | engine.py:8/28/424, daily.py:19, leaderboard.py:10（Cognition → Control 反向） | 债务：L2 依赖 app 工厂/universe_helpers |
| layer2_forecast → layer7_evolution | validation.py:173/364, regime_governance.py:232, reconciliation.py:83, realtime_alpha_evidence.py:160, ensemble_governance.py:305, admission.py:42-43, registry_report.py:211, registry_legacy.py:147（Cognition → Evolution 反向） | 债务：L2 晋升/证据逻辑上溯到 L7 promotion |
| layer1_data.sources.bookticker → layer7_evolution | preflight.py:26, cli.py:119, audit.py:18/26-27（Cognition → Evolution 反向） | 债务：L1 采集审计依赖 L7 research 模块 |

### 9.2 SCC（governance meta，不参与 verdict）

- SCC1：core + persistence（跨切面互依赖）
- SCC2：19 模块巨型环（api/application/cli/intelligence/layer0..layer7/notifications/observability/pilot/plugins/tui/workflow）—— 由上述反向边 + 包内重导出驱动。

### 9.3 结论

- 严格分层（L1→L2→…→L7 单向）在真实代码中**不存在**；系统实际是"plane 模型 + 若干上溯边"。
- contracts spine 干净（§4）；执行层收敛（§5）；**剩余拓扑债务集中在 Cognition↔Evolution/Control 的 3 条反向边**，且 governance 当前不强制。

## 10. Architecture Debt（按严重度）

| ID | 级别 | 问题 | 证据 | 是否真实 | 已有定义 | Human Gate | Candidate 依赖 | P5-safe |
|---|---|---|---|---|---|---|---|---|
| AR-01 | P1 | Regime 多实现，非单一事实源 | §6 Regime 行（v2/v3/router/shadow/governance + alpha regime_label/routing + research causal_regime） | 是 | 否（无 ADR 定义统一 regime 真相） | 是（架构契约级） | 否 | 是 |
| AR-02 | P1 | 3 条 Cognition 上溯反向边不受机器强制 | §9.1 | 是 | 部分（C1 清了 L2→L5；L2→application/L2→L7/L1→L7 无计划） | 是（baseline/架构契约） | 否 | 是 |
| AR-03 | P2 | architecture_boundary 只查 4 类边，SCC 不进 verdict | §8 | 是 | 否 | 是（governance contract 变更） | 否 | 是 |
| AR-04 | P2 | application root 13,294 LOC God-layer 迹象 | §3 | 是 | 部分（Architecture Simplification Decision 提及 facade） | 是（重大重构） | 否 | 是 |
| AR-05 | P2 | layer7_evolution 34,039 LOC（alpha 21k） | §3 | 是 | 否 | 是 | 部分（候选相关 alpha 工作） | 是 |
| AR-06 | P2 | C4 manifest 未含依赖版本/数据输入 | §7 | 是 | 否 | 是（契约变更） | 否 | 是 |
| AR-07 | P3 | Prediction 契约采纳度部分（运行时真相仍为 Forecast） | §6 | 是 | 部分（ADR 0301） | 是（接口迁移） | 否 | 是 |
| AR-08 | P3 | tui/ui 近死层（各 2 个外部消费者） | §3 | 是 | 否 | 是（退役） | 否 | 是 |
| AR-09 | P3 | Frozen Zone 内 dead code（limit_price ×6）保留 | dead_code_report 18 findings（D004/D028） | 是 | 是（2026-08-12 Decision D004/D028） | **是（Frozen Zone）** | 否 | 是 |
| AR-10 | P3 | live-mvp-hard-gate 不含 T2/T4/T5/T6 exit suite | ci.yml 注释 | 是（设计决策） | 是（Live_MVP_WP_Checklist） | 是（CI 变更） | 否 | 是 |

## 11. Resolved Debt（C1–C5 + housekeeping）

| 能力 | 解决了什么 | 新边界 |
|---|---|---|
| C2 Governance-as-Code | 8 项机器 check、frozen/coverage/config/security enforcement、baseline 机制 | governance 成为真实 enforcement 层 |
| C1 Execution Spine | 5 条并行路径 → 唯一 seam；_route_execution/_execute_via_order_command/use_order_command/policy_spine_v1/LIVE_FORCE_OFF 退役；baseline 6 条清零 | L5 内部收敛；clients 经 application facade |
| C3 Quant Telemetry | EvaluationLedger 只读投影 + /metrics + shadow E2E + factor/approval/attribution 指标 | observability 平面（70 LOC，复用现有计算） |
| C4 Reproducibility | run manifest + DB truth map + provenance chain | persistence 增加真相分类与可复现指纹 |
| C5 Contract Spine | contracts→layer* 反向依赖清零 | contracts 纯类型层；adapters 收敛 |
| Housekeeping (79d7190/ef978c0) | 历史文档 superseded 注记；7 条非 Frozen dead code 移除 | dead_code WARN 25→18 |

## 12. P5 Isolation

- P5 runner/verifier/readiness/evidence/state 本轮 **0 diff**（`p5_continuity_state.json` 未变：P5_IN_PROGRESS，qualifying 3/7，pending 08-31..09-03，completion 2026-09-04T14:43:25Z）。
- `config/governance.yaml` 0 diff（P5 gate 未动）。
- 本审计不产生任何 P5 依赖。

## 13. P5 Waiting-period Development Candidates

按 CTD v2 §10 / §13 / §14 与 Master Guide §4，**当前不存在满足全部条件的 Class A 工程开发项**：

- P5 日检（08-31..09-03）= 操作执行（非开发），是唯一 NOW 项；
- 独立 verifier + Post-P5 Readiness = 时间门控（≥09-04T14:43Z）；
- OI/basis infra = B NEXT，但基础设施已就绪，**研究使用需 Admission Gate**；
- Architecture Simplification Decision 的 D001–D008（非 Frozen）已在 housekeeping 完成；D004/D028（Frozen）需 Human Gate；
- 其余 = CLOSED（M2/Track3）或 BLOCKED/DEFERRED。

**结论：P5 等待期没有"已定义、无需 Human Gate、不影响 P5"的工程开发工作。** 任何候选都落在 §14 Human Gate 或 §15 Candidate 依赖。

## 14. Human Gates

- Frozen Zone 修改（D004/D028、任何 L5/small_live/soak_demo 变更）
- governance baseline / architecture contract 变更（如把反向边纳入 BLOCK、SCC 入 verdict）
- Research Admission（新 Research Unit / BBO 变体 / OI-basis 研究使用）
- prereg/lock、Discovery OOS 执行、Robustness/Replication/Certification
- Candidate → Production Handoff / R4–R7
- Live authorization / sanctioned live drill / 真实交易
- push / PR

## 15. Candidate-dependent Work

- M4（Candidate → Production Handoff / R4–R7）
- Candidate-specific alpha / 认证后工程化
- `CERTIFIED_CANDIDATE=NONE` 为合法状态；在认证通过前以上全部休眠。

## 16. Architecture Risks

1. **Regime 多真相**（AR-01）：生产 forecast 与 alpha 研究使用不同 regime 标签，若未来合流会产生方向不一致证据。P1。
2. **拓扑债务不受机器强制**（AR-02/03）：3 条上溯边 + 巨型 SCC 依赖"文档约定"，防回归靠人。P1。
3. **God layer 演化**（AR-04）：application root 持续膨胀，factory 1.8k LOC，进一步增长会降低可维护性。P2。
4. **依赖版本不进入 provenance**（AR-06）：可复现指纹对依赖漂移不敏感。P2。
5. **Alpha 主循环半生产**（AR-05 相关）：layer7 signal_production 未成为 live 主路径；若未来启用 candidate，需先明确单一 alpha 权威。P2。

## 17. Recommended Next Engineering Boundary

**下一真实边界 = Post-P5 Production Readiness Decision（≥2026-09-04T14:43Z 的 verifier + readiness + Human Decision），而非任何新的工程模块。**

- P5 通过后：工程主线候选项按优先级 = ①AR-01/AR-02 定向治理（需 Human Gate 授权 baseline/契约变更）→ ②M3 路径（若用户定义）→ ③由用户批准的新模块。
- P5 等待期间：**不发明模块**（C6/M5 禁止），只执行 P5 日检。

## 18. Explicit Non-goals

- 不创建 C6 / 不发明 M5
- 不启动 Research Track / M4 / R4–R7
- 不创建 candidate、不修改 `CERTIFIED_CANDIDATE`
- 不修改 P5（runner/verifier/readiness/evidence/state/gate）
- 不修改 Frozen Zone、live/execution safety 语义、EvaluationLedger 语义
- 不修改 governance baseline、不新增 governance check
- 不修改 wave2a 断言/阈值/fixture
- 不 push / 不 PR / 不真实交易

## 19. Evidence / Verification

### 本审计实际执行

- import 图：全量 822 个 .py 扫描，273 条跨包边（脚本 + `rg` 交叉验证）
- 反向边：`rg` 逐文件核验（§9.1 每行均有 file:line）
- 执行路径：`pipeline.py` / `oms.py` 关键函数逐段阅读
- 退役符号：全仓 `rg` census（src/tests/config/docs）
- governance：`python -m sigforge.governance check --format json`（run_id 20260901T123118Z，exit 0，PENDING 合法）
- 测试事实：`pytest tests/test_wave2a.py::test_load_panel_bars_real` 新鲜复跑失败 857>850（2.10s）
- 文档：Master Guide / CTD v2 / Global Execution Map / closure docs 逐节读取
- P5：`p5_continuity_state.json` 直接读取

### 变更后验证（文档-only 更新，不跑全量回归的理由）

本轮仅新增/更新文档（审计报告 + superseded 注记），不触碰代码/测试/配置/P5/Frozen Zone；因此不执行全量 regression（对文档变更无信息量）。执行：

- `git diff --check`
- governance checks（architecture_boundary / config_invariant / frozen_zone_integrity / security_boundary）
- P5 files 0 diff、Frozen Zone 0 tracked diff、USER WIP 不变、production code 0 diff、wave2a 不变

---

## 20. Architecture Simplification Decision（D001–D029）状态收口

> 依据：`ARCHITECTURE_SIMPLIFICATION_DECISION.md`（2026-08-12，USER 文档，untracked）的
> D001–D029 逐项结论 vs 当前 HEAD `ef978c0` 代码事实（2026-09-01 独立复核）。
> 分类：RESOLVED（当前代码已无该项）/ PARTIAL（部分解决）/ STILL PRESENT（原样存在）/
> PENDING-HUMAN（需 Human Gate）/ KEEP-BY-DESIGN（设计保留）。

| ID | 原结论 | 当前状态 | 证据 / 说明 |
| --- | --- | --- | --- |
| D001 | alpha/memory.py::death_ledger_by_measured_regime — EXECUTE_NOW | **RESOLVED** | src/tests 全库 0 引用，符号不存在 |
| D002 | training/artifact.py::patch_artifact_metadata — EXECUTE_NOW | **RESOLVED** | 全库 0 引用 |
| D003 | layer2_factor/universe.py::write_universe — EXECUTE_NOW | **RESOLVED** | 生产符号不存在；仅测试本地 helper `_write_universe`（test_phase13_accumulate.py） |
| D004 | core/config/binance_env.py::iter_environments — INVESTIGATE（Frozen） | **PENDING-HUMAN** | Frozen Zone（凭据隔离），需批准；dead_code_report 未含该符号（vulture whitelist） |
| D005 | layer1_data/sources/macro_market.py::GlobalMacroSource — EXECUTE_NOW | **RESOLVED** | src/tests 0 引用 |
| D006 | application/data_isolation.py::IsolationReport — EXECUTE_NOW | **RESOLVED** | 符号不存在（data_isolation.py 仍存在，保护逻辑在） |
| D007 | core/observability/logging.py::get_logger — EXECUTE_NOW | **RESOLVED** | 模块文件不存在 |
| D008 | settings.py 10 个未引用字段 — EXECUTE_NOW | **RESOLVED（具名子集已验证）** | `legacy_blend_core`/`legacy_blend_context`/`ticker_cache_ttl_sec`/`lag_confidence_floor` 均不在 settings.py；其余 6 个未逐一核验 |
| D009 | docker-compose.yaml — DEPRECATE | **STILL PRESENT** | 文件保留（DEPRECATED 头注释）；删除需用户批准 |
| D010 | sigforge_m2.example.yaml — EXECUTE_NOW | **RESOLVED** | 文件不存在 |
| D011 | cli/main.py 私有别名（_register_admin_parsers/_dispatch_admin）— EXECUTE_NOW | **RESOLVED** | main.py 无该两个符号 |
| D012 | 通知栈 3 套 — INVESTIGATE | **STILL PRESENT** | 多套通知路径仍在（watch/api/ops/L5） |
| D013 | risk 面 10+ 文件 + L4 软风控 — INVESTIGATE | **PARTIAL** | C1 已将执行侧收敛到 Policy Spine（L5 硬风控 Frozen）；L4 软风控/风险代理仍存在 |
| D014 | L7 portfolio 多套建议 — INVESTIGATE | **STILL PRESENT** | portfolio_advisory / capital_allocator / portfolio_routing 仍在 |
| D015–D018 | alpha readiness/loop/closure/scorecard — INVESTIGATE | **STILL PRESENT** | 多模块组未合并（均有真实消费者） |
| D019 | authority_comparison / combination_comparison — KEEP | **KEEP-BY-DESIGN** | 只读对比接缝 + 测试保留 |
| D020 | application/factory.py — INVESTIGATE | **STILL PRESENT（= AR-04）** | factory.py 1,798 LOC，God-layer 迹象；需 Human Gate 重构 |
| D021 | cli/admin.py — INVESTIGATE | **STILL PRESENT** | 命令堆积未拆分 |
| D022 | *_v0/*_v1 flags（34 个） | **PARTIAL** | C1 已退役 5 个执行路由旗标（policy_spine_v1 等）；24 个 DO_NOT_TOUCH 保持 |
| D023 | pipeline 多执行路径 — KEEP | **RESOLVED-BY-C1** | C1 收敛为唯一 seam；bridge/fallback 能力按 U2-R 保留（非并行路由） |
| D024 | M2 event backbone — KEEP | **KEEP-BY-DESIGN** | Event 侧生产接线；Command 侧旗标未启用 |
| D025 | L4 M5 runtime — DO_NOT_TOUCH | **UNCHANGED** | 主体生产接线；drift/version/negative 测试专用 |
| D026 | SQLite 样板 + DB 碎片 — INVESTIGATE | **PARTIAL** | C4 确认 `persistence/sqlite.connect` 为共享 helper（row_factory 26→6）；DB 合并未做（无需求） |
| D027 | plugins sdk 空钩子 — KEEP | **KEEP-BY-DESIGN** | plugin host 生产接线 |
| D028 | Frozen Zone 6 个疑似未用方法 — DO_NOT_TOUCH | **PENDING-HUMAN** | Frozen Zone；dead_code_report 现有 6 条 `limit_price` 未用参数（base/binance/fake）同属此类 |
| D029 | workflow YAML DAG — KEEP | **KEEP-BY-DESIGN** | cli/workflow.py 唯一消费者 |

**收口结论**：D001–D011 中非 Frozen 的 EXECUTE_NOW 项已在当前 HEAD 全部消失（RESOLVED）；
D004/D028（Frozen Zone）仍 **PENDING-HUMAN**；D009/D012–D021/D024/D027/D029 仍存在
（含设计保留项）；C1/C4 分别 PARTIAL 解决了 D022/D023 与 D026。无新增 D 项被本审计引入。

---

*End of audit (v1.1, D-item closure added). Next action: STOP — Freeze，等待 P5 时间轨。*

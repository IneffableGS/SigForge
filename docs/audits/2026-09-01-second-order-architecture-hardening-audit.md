# SigForge Second-Order Architecture Hardening Audit

> Status: **DRAFT — audit record** · Date: 2026-09-01 · HEAD: `495b0bd`
> Type: READ → MODEL → AUDIT → VERIFY → CLASSIFY → DOCUMENT → STOP（只读，P5-isolated）
> Baseline: [2026-09-01-full-system-architecture-reassessment.md](2026-09-01-full-system-architecture-reassessment.md)（第一轮）+ Master Guide / CTD v2 / Global Execution Map / ADR / C1–C5 closures
> 本审计不重复第一轮结论，向下寻找“债务背后的更高阶风险”；不修改任何代码/测试/配置；不 commit/push。

## 1. Executive Verdict

**ARCHITECTURE: ACCEPTABLE — hardening-ready（无新 P0；无新 P1；新增 4 项 P2 结构性债务）**

第一轮确认的执行收敛 / 契约干净 / 治理机器化在本轮全部复核成立，且**未发现可绕过 Candidate/Certification/Governance 进入 live decision path 的隐式 bypass**（代码级验证，见 §14）。本轮新增发现集中在：Truth 表示重复（trading state / position / ledger mirror）、readiness 契约未接线、SCC 扫描器假象（缓解 AR-02/03 严重度）、时间字段缺口。全部为**定向治理级**，不阻塞当前生产边界。

## 2. What C1–C5 Changed（简表，详见第一轮 §11）

C1：5 条并行执行路径 → 唯一 Policy Spine seam；5 个退役符号生产 0 引用；baseline 6 条清零。C3：EvaluationLedger 只读投影 + /metrics + shadow E2E（复用计算）。C4：run manifest + DB truth map + provenance chain。C5：contracts→layer 反向依赖清零。Housekeeping：7 条非 Frozen dead code 移除 + 历史文档 superseded 注记。

## 3. Current Architecture（真实快照，与第一轮一致）

- plane 模型（Control / Cognition / Execution+Policy / Evolution / CrossCutting）；822 个 .py。
- 执行唯一 seam：`layer5_execution/pipeline.py:863 _execute_via_policy_spine`（native → PolicyVerdict → OrderCommand → `OMS.execute_command`；freqtrade → bridge enqueue；fallback → close-only `OMS.execute_intent`）。
- contracts→layer* = 0；governance 8 项 check 真实运行；baseline `edges=[]`。
- 两大庞杂层：application（15,910 LOC）、layer7_evolution（34,039 LOC）。

## 4. Truth Architecture

### 4.1 Truth 所有权表（真实代码证据）

| Truth | 拥有者 | 持久化 | 可变方 | 规范表示 | 双写风险 |
| --- | --- | --- | --- | --- | --- |
| Market Data | layer1_data（bookticker/ohlcv/orderbook） | parquet/DB（phase13/canonical） | 采集器 | 文件+sha256 | 低（有 fingerprint） |
| Feature | layer2_factor FactorPanelStore | `factor_panel.db` | factor engine | panel rows | 低 |
| Forecast | layer2_forecast ForecastStore | forecast DB | forecast engine | `Forecast` schema | 中（与 EvaluationLedger mirror，见 N3） |
| Regime | **多实现**（AR-01） | 各自 | 各自 | 无单一 | **高** |
| Decision | DecisionLedger（append-only 投影，event_id/stage 幂等） | `sigforge_decision_ledger.db` | factory/CLI/事件链 | stage 记录 | 低 |
| TradeIntent | contracts/intent.py + pipeline | 内存/ledger | decision chain | `TradeIntent`（valid_until 有） | 低 |
| Policy | contracts/policy.py + pipeline | 内存 | policy spine | `PolicyVerdict` | 低 |
| Order | SubmissionLedger（intent_id PK，单飞） | `intent_submissions` | OMS | state: reserved/submitting/submitted/unknown/failed | 低（retry 仅 FAILED） |
| Execution Outcome | OrderResult（contracts/execution.py:38）+ reconciliation | oms_orders / truth | OMS | `OrderResult` | 中（无 ExecutionOutcome 一级契约，见 N2） |
| Position | OMS.recompute_position / position_service / exchange | oms/repository | OMS/truth sync | 多表示（见 N2） | **中** |
| PnL | EvaluationLedger（paper/live alpha） | `sigforge_evaluation.db` | CLI/factory/learning triggers | ledger kinds | 中（ForecastStore mirror） |
| Evaluation | EvaluationLedger + alpha evaluation（window_days=30 by created_at） | ledger | 只读投影（C3） | ledger records | 低 |
| Candidate | certification_decision.json + governance_state check | file | 认证脚本 | JSON | 低 |
| Evidence | evidence_envelope / manifest | files | 写入方 | sha256 | 低 |
| Config | settings.py + profile yaml（410 fields） | yaml | 用户 | pydantic settings | 中（默认值 vs profile） |
| Run/Provenance | manifest.py | JSON | 构建方 | reproducible_hash（确定性字段） | 中（缺依赖版本，AR-06） |

### 4.2 新发现

- **N1（P2）Trading State 双表示**：`ModeRuntime._trading_state`（内存）与 `Repository` 持久化 safety snapshot（emergency_gate.py:35-118，KillSwitch/SafetyStateMachine/save_safety_snapshot/hydrate_trading_context_from_safety）是两个权威表示，靠 hydrate 桥接。restart 后由 hydrate 重建，非崩溃安全漏洞，但属于“两个看起来都像 authoritative”的状态对象。
- **N2（P2）Position Truth 分裂**：`OMS.recompute_position`（oms.py:160，由 execution 推导）、`position_service.build_position_from_execution`、exchange 报告仓位、portfolio engine（layer5 portfolio/engine.py）多表示并存；`truth/reconciliation` + `position_sync` 提供收敛，但**无单一规范表示文档/契约**。
- **N3（P3）ForecastStore ↔ EvaluationLedger mirror**：`layer7_evolution/ledger_sync.py` 把 ForecastStore outcome 镜像进 EvaluationLedger——双写点，若任一写入路径漏写会漂移。

## 5. Event / State / Command Architecture

- Event：`persistence/event_store.py` SQLiteEventStore + `persistence/replay/engine.py`（只读 replay，不产生域事件/不 mutate）；event backbone 经 factory 接线。
- State：DecisionLedger = **append-only 投影链**（correlation_id + stage + payload + event_id；has_event_id/has_stage 幂等），非可变状态库。✓
- Command：SubmissionLedger 单飞（INSERT OR IGNORE，retry 仅 confirmed FAILED）✓；OrderCommand 经 OMS.execute_command → execute_intent。
- Projection：DecisionLedgerProjector（工厂接线，`factory_events.py:50-55`）。
- **判定**：Event/State/Command 三分法基本成立；未发现 Event 被当 State、Projection 反向成为 source of truth、Command 可重复执行（单飞 + FAILED-only retry）的问题。UNKNOWN 收敛依赖 recovery/reconciliation（见 §6）。

## 6. Failure / Recovery

| Failure | 当前行为 | fail-closed | 可恢复 | 留 Truth | 可重复执行 |
| --- | --- | --- | --- | --- | --- |
| exchange timeout | OMS 捕获 → 状态 unknown（submission ledger） | 是 | 是（recovery/reconciliation） | 是 | 否（单飞） |
| network partition | 同上 + recovery opens_blocked | 是 | 是 | 是 | 否 |
| process crash | heartbeat（observability-only）+ watchdog PID-reuse guard；safety snapshot 持久化 | 是 | 是（restart hydrate） | 是 | 否 |
| DB unavailable | sqlite timeout=5s/busy_timeout=5000/WAL；失败走 fail-closed | 是 | 是 | 是 | 否 |
| duplicate callback | intent_id PK + state 机 | 是 | — | 是 | 否 |
| partial fill | OrderResult.close_execution_verified / reconciliation | 是 | 是 | 是 | 否 |
| stale order | execution_quote_v0 stale gate（test_execution_quote_stale_gate.py） | 是 | 是 | 是 | 否 |
| unknown execution | submission ledger UNKNOWN → recovery/reconciliation 收敛 | 是 | 是 | 是 | 否（FAILED-only retry） |
| restart after submit | 启动 recovery + safety hydrate | 是 | 是 | 是 | 否 |
| kill switch during execution | KillSwitch（repository 持久化）fail-closed | 是 | 是 | 是 | 否 |
| reconciliation mismatch | truth/reconciliation + position_sync（opens_blocked） | 是 | 是 | 是 | 否 |

**判定**：Crash Consistency + Restart Safety + Reconciliation Convergence 真实存在（提交台账 + 安全快照 + 恢复门）。缺项：跨进程写锁（见 N7）。

## 7. Temporal Architecture

- 已区分：intent `valid_until`（intent.py:61）、OrderCommand `valid_until`（order_command.py:29）、PendingApproval `created_at`、evaluation window_days=30 按 created_at 过滤（evaluation.py:154-155）。
- **N6（P3）**：`OrderResult` 无 fill timestamp（contracts/execution.py:38-70 无 filled_at/ts 字段）——fill 时间/延迟/TCA 依赖外部时间，latency/execution-quality 度量缺标准时间锚。
- 未发现 time-travel / look-ahead（评估按 created_at 预过滤窗口；方向一致性检查防 live 方向翻转）。时钟源统一 UTC isoformat；bookticker u 序列有专门 gap tracker。

## 8. Determinism

- 决策路径：`layer2_forecast`/`layer4_decision`/`decision_pipeline` 无 random（rg 0 命中）→ **Decision determinism 成立**。
- 训练：LGBM/HistGB `random_state=42`（trainer.py:246/251、tuning.py:35）→ 可复现。
- Research：bootstrap/claim 统计用 `np.random.default_rng(derive_window_seed(...))`（claim_stats.py:36-57）→ 种子流隔离。
- 判定：intentional determinism 已建立；无需全局 seed 强制。**Research/Backtest determinism 与 Decision determinism 已区分**（research 有种子，decision 无随机）。

## 9. Data Lineage / Provenance

- C4 manifest：code(git+dirty)/config hashes/model/schema/mode/python/platform（manifest.py）。reproducible_hash 仅确定性字段。
- **缺口（AR-06，P2）**：依赖版本、随机种子（research）、时区、数据输入标识/行情快照 identity、input hashes 未入 manifest。
- **判定**：当前是 **run-level reproducibility**，未达 **decision-level reproducibility**（给定历史 TradeIntent，无法完整回答“为什么当时产生该决定”的全部输入版本）。AR-06 成立。

## 10. Concurrency

- SQLite：WAL + busy_timeout=5000 + timeout=5s（submission/ledger.py:97-99、persistence/sqlite.py:14）→ 并发写有序列化保护。
- 无进程级文件锁（FileLock/flock/msvcrt 0 命中）；api/pilot/cli 共享 data_dir 的跨进程并发依赖“单写者约定 + WAL”。**N7（P3）**：无显式跨进程单写者锁；ops gate（factory._ops_gate_soft_block）与 live_preflight 隔离部分缓解。
- 未发现 asyncio/threading 显式锁需求缺失（单线程事件循环 + SQLite 序列化）。未发现锁反转/死锁证据（无锁可反）。

## 11. Configuration

- settings.py 410 字段；v0/v1 行为旗标 ~19+（C1 flag census 确认：24 启用 DO_NOT_TOUCH、C1 退役 5 个执行路由旗标）；env getenv 11 处。
- `risk_guard_v0` / `execution_quote_v0` / `trading_state_v0` / `strategy_port_v0`：均为**行为开关非执行路由**（src 消费者分别 5/7/1/3），启用态有真实语义（risk guard / stale quote gate / trading state / strategy port），不以名字判罪。
- **N8（P3）配置熵**：410 字段无自动化 census/消费者对照；默认 False + profile 启用模式使“哪个开关生效”需人工核对。建议配置 census 工具（NOW 候选 H-03）。

## 12. Dependency Topology

### 12.1 SCC 定性（回答“真环还是假象”）

- 最小有向环：**api → application → cli → api**。
  - api→application：`api/app.py:13-16`（顶层 import）——真实边。
  - application→cli：`application/alerts/watch_service.py:99`、`application/forecast_api.py:152`、`application/watch_progress.py:42` —— **全部函数级 lazy import**（display helper / CLI 工具复用）。
  - cli→api：`cli/analysis.py:228/403` —— **lazy import**（CLI 内嵌 API server）。
- 扫描器把 **function-level lazy import 视为编译期边**（governance/scan.py collect_import_edges 不区分 import 位置），19 模块 SCC 主要是该假象 + Control plane 便利环的组合；**不是 Cognition/Execution 领域数据环**。
- **结论**：AR-02/03 严重度下调——真实反向边（layer2→application/layer7、bookticker→layer7）确实存在且不受机器强制（AR-02 维持），但“19 模块巨型环”本身**主要是扫描器 artifact**（D 类），修复方向是扫描器增强而非重构。
- **N5（P2→实际为缓解项）**：governance scanner 应区分 top-level vs lazy import、报告环路径、SCC 仅 WARN meta。

## 13. Operational Architecture

- heartbeat：`runtime_health.py`（observability-only，PID+started_at，watchdog PID-reuse 30s 容差）；watchdog 探测。✓
- 恢复：`recovery/position_sync.py`（opens_blocked fail-closed）+ reconciliation。
- 关联：trace_id 贯通 pipeline/protector/oms/cli；correlation_id 贯通 DecisionLedger；run_id（manifest）；incident_id（ops/escalation）。✓
- 通知栈（D012）：≥3 套——`layer5_execution/ops/notifier.py`（severity 升级）、`notifications/feishu.py`+`feishu_app.py`（双通道报告）、`application/strategy_engine/position_lifecycle.py`（生命周期通知）。**判定：不同 reliability domain / audience / escalation 语义，不可机械合并**（ACCEPT-BY-DESIGN + 文档化债务）。
- **N9（P3）**：未验证 alert dedup、metrics cardinality/retention/disk growth 控制（无明确证据 → 记为“未发现证据”而非缺陷）。

## 14. Quant Architecture

### 14.1 隐式 bypass 检查（P0/P1 候选，代码级验证）

- `decision_pipeline.run_alpha_gate`：`mode=="live"` 且无 alpha_gate → fail-closed（decision_pipeline.py:574-580）；live 且无 authority measured edge → `allowed=False, reason="production live requires ENHANCE_ACTIVE measured edge"`（:576-588）；live 方向一致性强制（:602-617）。**forecast-derived edge 仅非 live 使用**。
- Order API 调用点：全部位于 layer5_execution（oms/protector/flatten/pipeline fallback）；`security_boundary` check 拦截 L5 外 `create_entry_order/create_order/execute_intent`（security_boundary.py:14-16，regex 扫描）。
- 模式晋升：`ModeRuntime.check_readiness` 要求 environment/keys/kill_switch/capital/state；`live_preflight.run_live_preflight` fail-closed + `confirm_live` Human 确认。
- **结论：未发现任何 alpha/forecast/strategy 可绕过 Candidate/Certification/Governance 进入 live decision path。** 该项为“已验证无 bypass”，非债务。

### 14.2 其他

- signal identity：`contracts/signal.py` signal_id + alpha_ref；authority/authority_comparison 贯通 alpha_ref。✓
- alpha contamination / decay：C3 shadow E2E + authority fail-closed（health/decay/evidence 检查）。
- portfolio：layer5 portfolio engine + risk exposure/leverage/limits（risk/ 面）。capacity/transaction-cost 属 research 侧，candidate-dependent。

## 15. Security / Safety Second Opinion

- attack path：CLI/API/application/workflow/pilot → order API：**无直达**（安全边界 + 唯一 seam）；pilot/paper 路径不触真实提交（`_deny_dry_run_real_submit`）。
- privilege：kill switch / flatten 均在 L5 safety 面，repository 持久化；admin 操作经 ops gate。
- secrets：binance_env.py（Frozen，凭据隔离）；spike 文档确认 API key transport 走环境变量。
- **N4（P2）readiness 契约未接线**：`SmallLiveReadinessState`/`current_readiness_verdict`（R7，33 项能力）**仅测试消费**（test_production_safety_matrix/test_reality_semantics/test_small_live_readiness），无生产调用方——live 由 live_preflight + mode_runtime + authority 多门兜底，但“单一 readiness verdict”未机器化。属 governance/doc-vs-machine 残余（AR-03 邻接）。

## 16. Test Architecture

- 771 个测试文件；crash/restart/recovery/reconcile 相关 91；kill/flatten/watchdog/fail-closed 相关 183；integration 15；replay 测试存在（bandit_replay、analysis_trace replay、algo_protection 等）。
- **缺口**：无 property-based（hypothesis 未入 dev deps）；无 decision 链（forecast→intent）确定性/重放验证测试；live hard gate 仅 T0+T1+T3（AR-10，已知设计）。
- **判定**：4,000+ tests 已覆盖大量**重要不变量**（fail-closed、幂等、恢复、对账、flag 语义），非纯函数行为测试；缺口集中在确定性/性质测试与 decision 级 replay。

## 17. Hidden Architecture Debt（6–12 个月失控风险）

1. **Second-order coupling**：application↔cli↔api lazy 便利环若持续增长 → Control plane 纠缠（现为 P3，扫描器增强可监测）。
2. **Truth duplication**：N1/N2/N3（trading state、position、ledger mirror）——若 reconciliation 未覆盖新写入路径则漂移。
3. **Temporal ambiguity**：N6（OrderResult 无 fill ts）——execution quality 度量随时间失去可比性。
4. **Provenance gaps**：AR-06——依赖版本/数据输入缺失，未来“为什么产生该决定”无法完整回答。
5. **Configuration entropy**：N8——410 字段无 census，开关语义靠人。
6. **Quant research/production divergence**：regime 多真相（AR-01）若不收敛，研究结论与生产 regime 标签不一致。
7. 未发现证据：reconciliation gaps（已覆盖）、notification 双送/漏送、DB 泄漏（C4 truth map）、资源泄漏。

## 18. New Architecture Debt Register

| ID | 级别 | 问题 | 证据 | 分类 |
| --- | --- | --- | --- | --- |
| N1 | P2 | Trading State 双表示（ModeRuntime 内存 vs Repository safety snapshot） | emergency_gate.py:35-118；mode_runtime.py:245 | SHOULD-FIX |
| N2 | P2 | Position Truth 分裂（OMS 推导 / position_service / exchange / portfolio engine） | oms.py:160；position_service.py:15 | SHOULD-FIX |
| N3 | P3 | ForecastStore ↔ EvaluationLedger mirror 双写点 | ledger_sync.py:8-10 | SHOULD-FIX |
| N4 | P2 | R7 readiness 契约未接线（仅测试消费） | small_live_readiness.py:60-74；tests 引用 | SHOULD-FIX |
| N5 | P2↓ | 19-module SCC 主要是 scanner artifact（lazy import 计为编译期边） | scan.py:42-60；cycle api→application→cli→api（lazy 边） | D（假象）+ 扫描器增强 |
| N6 | P3 | OrderResult 无 fill timestamp | contracts/execution.py:38-70 | SHOULD-FIX |
| N7 | P3 | 无跨进程单写者锁（依赖 WAL + 约定） | submission/ledger.py:97-99；无 flock | SHOULD-FIX（低优先） |
| N8 | P3 | 配置熵（410 字段无 census） | settings.py 字段计数；C1 flag census | SHOULD-FIX |
| N9 | P3 | alert dedup / metrics cardinality / retention 无证据 | 未发现控制点 | 未发现证据（记录） |

## 19. Architecture Hardening Backlog

### H-01 Governance scanner 增强（NOW）
- Problem：scan.py 把 lazy import 当编译期边 → SCC 假象；无环路径报告。
- Scope：`governance/scan.py`（区分 top-level/function-level import；SCC 环路径输出为 WARN meta）+ 测试。不改变 verdict/baseline/`config/governance.yaml`。
- Risk：低（reporting-only）。P5-safe / Frozen-safe / Governance-safe（不改 config/baseline）✓。Human Gate：否。复杂度：S。验证：scanner 测试 + governance 全 PASS + 新 meta 只增不改。

### H-02 Dependency graph 可视化脚本（NOW）
- Problem：跨包边/SCC 无可见图。
- Scope：新增 `scripts/` 只读工具（mermaid/DOT 输出，复用 collect_import_edges）。
- Risk：低。P5-safe ✓。Human Gate：否。复杂度：S。

### H-03 Configuration census 工具（NOW）
- Problem：410 settings 字段/flag/env/profile 无自动对照。
- Scope：新增 scripts 只读 census（字段→消费者→profile 启用态→死字段），不改 settings。
- Risk：低。P5-safe ✓。Human Gate：否。复杂度：M。

### H-04 Property-based 不变量测试（NOW，test-only）
- Problem：决策链无性质测试。
- Scope：新增 hypothesis 测试（decision→intent 不变量：方向/规模/valid_until/幂等），仅加 dev dep + tests。
- Risk：低。P5-safe ✓。Human Gate：否。复杂度：M。

### H-05 Failure-injection / restart 测试（NOW，test-only）
- Problem：failure matrix 部分依赖人工推理。
- Scope：新增 exchange timeout / duplicate callback / restart-after-submit / kill-during-execution 定向测试（复用既有 harness）。
- Risk：低。P5-safe ✓。Human Gate：否。复杂度：M。

### H-06 Decision-chain determinism / replay 验证（NOW，test-only）
- Problem：forecast→intent 确定性未锁定。
- Scope：复用 `persistence/replay/engine.py`，新增 forecast→decision→intent 重放一致性测试。
- Risk：低。P5-safe ✓。Human Gate：否。复杂度：M。

## 20. NOW / POST-P5 / HUMAN-GATED / CANDIDATE

- **NOW（可立即做，本审计不实施）**：H-01..H-06（全部 test/scripts/scan-reporting，无生产语义变更）。
- **POST-P5**：P5 verifier/readiness 之后的既有轨（时间门控）；H 系列如选择延后亦可。
- **HUMAN-GATED**：AR-01（regime 真相）、AR-02（反向边入 BLOCK）、AR-04（application 分解）、AR-06（manifest 契约）、AR-07（Prediction 契约迁移）、AR-08（tui/ui 退役）、AR-09（Frozen dead code D004/D028）、AR-10（CI hard gate 范围）、N1/N2/N4（truth 契约统一）、N6（契约时间字段扩展）。
- **CANDIDATE-DEPENDENT**：M4/R4–R7、AR-05 的 alpha 工程化部分。

## 21. Explicit Non-goals

不创建 C6/M5；不启动 Research/M4/R4–R7；不改 P5/Frozen Zone/`config/governance.yaml`/baseline；不改 live safety/EvaluationLedger 语义；不改 wave2a；不 push/PR；不 speculative refactor；不机械拆 LOC。

## 22. Evidence / Verification

- 代码级复核：run_alpha_gate live fail-closed（decision_pipeline.py:574-617）；order API call sites 全仓 census（仅 L5）；SCC 环提取（api→application→cli→api，lazy 边证实）；submission ledger 单飞/WAL；emergency_gate 持久化+hydrate；readiness 契约调用方（仅 tests）；settings 410 字段/flag census；771 测试文件分类；notifier 栈枚举；seed/random census。
- governance 新鲜运行：8 项 check 全 PASS（`new_violations=[]`、baseline `edges=[]`、frozen violations=0），governance_state PENDING（合法）。
- P5 文件 / Frozen Zone / `config/governance.yaml` / production / tests vs origin（`495b0bd`）：**0 diff**；USER WIP 未 stage 未修改；wave2a 未触碰。
- 本审计为纯文档（新增本文件），未跑全量 regression（无代码变更，无信息量）；`git diff --check` 已执行。

## 23. Final Recommendation

**B. 等 P5（工程侧）+ C. 若需启动 H-01..H-06 请授权（NOW 候选已列出，本审计不实施）。**

### Q1：当前架构是否足以支撑 P5 之后继续演进？
**是。** 执行/契约/治理三线收敛 + fail-closed 安全网完整；P5 后可直接进入定向治理（AR-01/AR-02 需 Human Gate）或 H 系列低风险硬化。

### Q2：最高架构收益/风险比的工作？
H-01（scanner 增强，揭穿 SCC 假象并持续监测拓扑）与 H-04/H-05（不变量 + failure-injection 测试）收益最高且零生产风险；AR-01/AR-02 收益最高但需 Human Gate。

### Q3：AR-01~10 之外是否有更重要的 P1/P2？
**新增 4 项 P2（N1/N2/N4/N5-缓解项），无新 P1、无 P0。** N5 实际**下调** AR-02/03 的“19 模块巨型环”严重度（扫描器假象）；N1/N2/N4 为 Truth/契约接线类，属定向治理。除上述外：`No additional material P1/P2 architecture debt found.`

---

*End of audit. Next action: STOP — 本审计不实施任何工程；NOW backlog 待用户授权。*

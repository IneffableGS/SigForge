# SigForge Architecture Simplification Decision (Phase 2: Decision / Evidence Gate)

> **阶段:** Phase 2 — Architecture Simplification Decision / Evidence Gate (只读)  
> **日期:** 2026-08-12  
> **基线:** `master` @ `8f93593` (与 ARCHITECTURE_DISCOVERY_REPORT.md 一致)  
> **前置:** ARCHITECTURE_DISCOVERY_REPORT.md (Phase 1)  
> **范围:** 对 D001–D032 逐项证据复核与最终分类; 产出第一批可实施 Major Module 边界  
> **合规:** 未修改源码/配置/数据库/Frozen Zone; 未删除任何候选; 未 commit/push; 未跑全量 pytest  

---

## 1. 复核方法

对每个 D 项执行以下证据检查 (静态 + 引用链 + CodeGraph + Git history):

1. 真实生产消费者 (rg 全库: src/tests/scripts/tools/config)
2. 动态/注册式引用 (import_module/entry_points/plugin registry/decorator 注册)
3. Frozen Zone 归属 (layer5_execution 全部 + core/config/binance_env.py + core/secrets + live_preflight + small_live/soak_demo 配置)
4. 外部 CLI/API/脚本/运维消费者
5. 明确未来激活计划 (P0 roadmap / Wave K/M/N 文档 / M2/M5 设计)
6. 删除/合并后的行为风险

结论分类: **EXECUTE_NOW / INVESTIGATE / KEEP / DEPRECATE / DO_NOT_TOUCH**。

---

## 2. 与 Phase 1 报告不一致的结论 (Discrepancies)

以下以当前代码事实为准, 修正 Phase 1 报告:

| # | Phase 1 结论 | 当前代码事实 (Phase 2 复核) | 修正后结论 |
|---|---|---|---|
| D1 | D022: "约 20 个 *_v0 旗标, 默认 OFF" | 实测 settings.py 共 **34 个 v0/v1 字段**; 交易 profile 启用 18 + 仅根配置启用 6 (交集 2) = **24 个启用**; **10 个全库未启用** (见 §3.2 数量对账) | D022 主体 = DO_NOT_TOUCH (24 个启用即当前加固态语义); 10 个未启用子集 INVESTIGATE |
| D2 | D025: "drift/version/tool_gateway/negative/trace 外部引用仅测试" | facade (生产接线) 内部依赖 agent_sm/resilience/session/**trace_sink**/**tool_gateway**; orchestrator 依赖 cognitive_events/output_level_gate; 仅 **drift_controls/version_pinning/negative_paths** 为测试专用 | D025 主体 = DO_NOT_TOUCH (生产接线); 3 个子模块 INVESTIGATE |
| D3 | D026: "factor/ohlcv 阶段变体可合并" | phase13 DB 由运行中 soak 战役 (phase13_accumulate.py, Day14=2026-08-22) **活跃写入**; phase10 DB 仅历史 exit-gate 脚本引用 | 阶段变体合并**推迟**; D026 收敛为"共享 SQLite helper + 真相地图文档" |
| D4 | D019: "影子接缝无消费者 → 删或挂 runtime" | authority_comparison (Wave K) / combination_comparison (Wave M P4) 均为显式只读对比设计, 有专门测试; P0-B 激活计划包含 Wave K authority 包 | D019 = KEEP (设计接缝, 激活决策点设在 P0-B) |
| D5 | D010: "sigforge.example.yaml 漂移 → DELETE/重生成" | config/README.md 将其登记为配置示例 (有文档消费者) | example 需**重生成**而非删除; m2 example 仅被过期设计文档引用 → 删除候选 |
| D6 | D009: "docker-compose.yaml DELETE" | 已有专门维护性设计文档 (2026-08-07-wp06) 明确 "deprecate, no deletion without approval" | D009 = DEPRECATE (头注释已存在, 删除需用户批准) |
| D7 | D024: "M2 event backbone 休眠" | Event 侧 (InProcessEventBus/EventEnvelope/EventType/spine 事件) **生产接线**; 仅 Command 侧 (InProcessCommandBus/CommandEnvelope/projector/strict registry) 旗标关闭 | D024 = KEEP (Event 侧生产) + 3 个命令侧旗标 INVESTIGATE |
| D8 | D004: iter_environments 在 binance_env.py | binance_env.py 属于 **Frozen Zone** (凭据隔离) | D004 降级: 触碰 Frozen 文件, 需单独批准; 移出第一批 EXECUTE_NOW |
| D9 | D028: "Frozen Zone 6 个疑似未用方法" | client_order_id_for 确认无调用 (幂等路径直连 stable_client_order_id); SAFETY_STATE_KEY/SEV3/should_escalate/ensure_confirmable/get_fill_correction 均无调用点 | 维持 DO_NOT_TOUCH, 但证据已完备, 可作为"待批准删除清单"提交用户 |

---

## 3. 深审计: 六个指定项

### 3.1 D019 — authority_comparison / combination_comparison

证据:

- authority_comparison.py: "Wave K Phase 4 - shadow vs enhance decision comparison (read-only)"; combination_comparison.py: "Wave M Phase 4 - Shadow vs Combined read-only comparison"; 两者自述 pure/read-only, 不产生 expected_edge_bps, 不改 L5/OMS/Safety/HITL。
- 引用: 仅 tests/test_alpha_authority_comparison.py 与 tests/test_alpha_combination_comparison.py; src/scripts/tools 零引用。
- Git: cd98e47 (Wave K closure) / e2cf8a8 (Wave M Phase 4 seam)。
- 未来计划: P0-B 激活 authority 包 (roadmap: "先独立 commit 未提交 Wave K (authority 三文件 + runtime_factory/decision_pipeline diff + 5 测试)"); Wave M 文档将其设计为治理报告用的 shadow 对比接缝。

判定: **KEEP**。理由: 有显式设计意图 + 测试覆盖 + P0-B 激活计划; 删除它们不能证明"无生产/扩展/安全意义" (属于 §十 类 B/C)。决策点: P0-B 激活时若仍未接线, 再评估删除。

### 3.2 D022 — 全部 *_v0 / *_v1 flags (数量对账修正版)

口径: 仅统计 settings.py 中以 `_v0`/`_v1` 结尾的字段定义, 共 **34 个**; 另列 2 个相关非 v0/v1 旗标 (`use_order_command`, `schema_registry_strict`), 不计入 34。

互斥分类 (按配置启用状态; root / small_live / soak_demo / cloud / 其他 yaml 均已扫描, 两交易 profile 清单完全一致):

| 桶 | 数量 | 旗标 |
|---|---|---|
| T1 交易 profile 启用 | 18 | mode_runtime_v0, oms_lifecycle_v0, execution_quote_v0, risk_guard_v0, fill_immutable_v0, outcome_lifecycle_v0, approval_expired_v0, kill_switch_v0, adapter_idempotency_v0, recovery_v0, submission_ledger_v0, native_alpha_projection_v0, emergency_gate_v0, ops_gate_phases_v0, capital_thin_limits_v0, risk_rules_v0, risk_halting_v0, protector_stops_v0 |
| T2 交易+根均启用 (T1 ∩ 根, 计入 T1) | 2 | fill_immutable_v0, emergency_gate_v0 |
| R 仅根配置启用 | 6 | ops_alerts_v0, ops_stops_v0, ops_block_open_v0, research_trust_v0, walk_forward_spine_v0, live_comparison_v0 |
| U 全库未启用 | 10 | portfolio_engine_v0, policy_spine_v1, risk_split_v0, trading_state_v0, strategy_port_v0, decision_fusion_v0, universe_to_candidate_v0, command_bus_v1, ledger_projector_v1, production_event_wiring_v1 |
| 合计 | 34 | 18 + 6 + 10 (T2 已计入 T1, 交集不重复计数) |

- 根配置启用全集 (推导值, 非独立分类) = 8 = T2(2) + R(6), 不参与互斥计数。
- 任一配置启用全集 (推导值, 非独立分类) = 24 = T1(18) + R(6), 不参与互斥计数。
- U 桶中仅 strategy_port_v0 在交易 profile 有显式 `false` 行; 其余 9 个无任何显式行; 无 v0/v1 旗标出现在 sigforge.cloud.yaml 或其他 yaml。

**U 桶逐项 (10 个):**

| 旗标 | 代码消费者 | 测试 | 未来计划 | 建议 |
|---|---|---|---|---|
| portfolio_engine_v0 | 无 src 消费者 | test_portfolio_engine | 未知 | INVESTIGATE (疑似死配置字段) |
| policy_spine_v1 | pipeline (live 强制 off) | 有 | M3 S2 全 Policy 脊柱 (目标态) | INVESTIGATE |
| risk_split_v0 | pipeline guard 构造 | 有 | 未知 | INVESTIGATE |
| trading_state_v0 | pipeline (kill_switch_v0 开启时间接激活语义) | 有 | 未知 | INVESTIGATE |
| strategy_port_v0 | backtest_spine | 有 | 实验轨道 (交易 profile 显式 false) | INVESTIGATE |
| decision_fusion_v0 | factory (PM 启发式默认不变) | test_fusion_intent_integration 等 | **P0-D 激活计划** | KEEP (P0-D) |
| universe_to_candidate_v0 | opportunity_service (默认关) | test_universe_candidate_wiring | **P0-C 激活计划** | KEEP (P0-C) |
| command_bus_v1 | factory (条件装配) | 集成测试 | M2/M5 目标态 | KEEP (见 D024) |
| ledger_projector_v1 | factory (条件装配) | 集成测试 | M2/M5 目标态 | KEEP (见 D024) |
| production_event_wiring_v1 | trade_service/execution_handler/backtest_spine/confirm_outcome/factory | 大量集成测试 | M2/M5 目标态 | KEEP (见 D024) |

相关非 v0/v1 旗标 (不计入 34): `use_order_command` (settings.py:246, 全库未启用, pipeline live 强制 off, WP-05 目标态) = INVESTIGATE; `schema_registry_strict` (settings.py:853, 全库未启用, M2 目标态) = KEEP (见 D024)。

判定: **D022 主体 DO_NOT_TOUCH** — 24 个已启用旗标 (T1 18 + R 6) 即当前生产加固语义。U 桶 10 个 INVESTIGATE: 其中 5 个无明确激活计划 (portfolio_engine_v0 / policy_spine_v1 / risk_split_v0 / trading_state_v0 / strategy_port_v0), 加相关非 v0/v1 的 use_order_command 共 6 个, 由用户给出时间表后决定收敛或删除; 其余 5 个有明确计划 (decision_fusion_v0 / universe_to_candidate_v0 → P0-C/D; command_bus_v1 / ledger_projector_v1 / production_event_wiring_v1 → M2/M5), 默认 KEEP。

### 3.3 D024 — M2 Event Backbone

证据:

- Event 侧生产接线: pipeline `_spine_emit` + InProcessEventBus + EventEnvelope + EventType; event_store 持久化; decision_ledger_projector (旗标 off 时跳过); replay/assembler 消费事件。
- Command 侧: InProcessCommandBus + CommandEnvelope + AggregateTransitionCatalog (WP6/WP7) — 由 `command_bus_v1` 门控, 默认 off; schema_registry_strict 默认 off; production_event_wiring_v1 默认 off。
- Git: WP1-WP7 完整落地 (6d395d5..4079e91) + M5.9 drift (e8b3357)。
- ADR-0203 (Accepted): "保留并演进 InProcessEventBus; 补充 Policy/Outcome 事件, 而非推倒重来" — Command/Event 分离是目标态。

判定: **KEEP**。Event 侧已是生产路径, 不可删; Command 侧是目标架构实现, 旗标关闭不构成死代码 (有完整测试 + Accepted ADR)。U 桶中 3 个 v1 旗标 (command_bus_v1 / ledger_projector_v1 / production_event_wiring_v1) + 非 v0/v1 的 schema_registry_strict = INVESTIGATE: 决策点设在 M2/M5 收敛阶段, 2026Q4 前无激活计划再评估删除 Command 侧。

### 3.4 D025 — L4 M5 Runtime

证据 (生产接线链):

- orchestrator.py → facade (AgentRuntime) → agent_sm + resilience + session + trace_sink + tool_gateway (facade 内条件导入)
- orchestrator.py → cognitive_events + output_level_gate + flags (resolve_m5_flags) + session (current_session_id)
- factory.py → runtime.flags; cli/decision_replay_cmd.py → runtime.flags
- 测试专用 (无 src 消费者): **drift_controls** (M5.9 WP 产物, 提交 e8b3357), **version_pinning**, **negative_paths**

判定: **DO_NOT_TOUCH (生产接线部分)**: facade/agent_sm/session/flags/resilience/trace_sink/tool_gateway/cognitive_events/output_level_gate。  
**INVESTIGATE (3 个子模块)**: drift_controls/version_pinning/negative_paths — 有专门测试 (test_m5_drift_controls 等), 属 M5 设计产物; 若 M5 收敛确认无接线计划, 再评估删除。

### 3.5 D026 — SQLite / DB Fragmentation

证据:

- 26 个模块手写 `row_factory` 样板 (重复, 可提取共享 helper, 行为中性)。
- 活跃 DB 集合: sigforge.db (orders/fills/positions/risk state), sigforge_events.db, sigforge_decision_ledger.db, sigforge_evaluation.db, sigforge_forecasts.db, sigforge_market_cache.db, factor_panel.db, ohlcv_history.db, alpha_lifecycle.db, sigforge_signals.db, submission_ledger.db, liquidation_rollup.db, news_archive.db, orderbook_timeseries.db, outcome_compensation.db。
- 阶段变体: factor_panel_phase10.db (历史, 仅 exit-gate 脚本), factor_panel_phase13.db + ohlcv_history_phase13.db (**活跃**: phase13_accumulate.py 战役, Day14=2026-08-22)。
- 另见 scripts/ops 与 exit-gate 脚本引用的临时 DB (eval_x.db/parity_replay_seed.db 等, 一次性)。

判定: **INVESTIGATE**。可立即做: 共享 SQLite helper 提取 (行为中性, 低风险); 真相地图文档 (谁拥有哪个 DB)。**不可做**: phase13/phase10 变体合并 (活跃战役 + 历史审计引用); 生产 DB 合并需数据迁移授权。

### 3.6 D031 — Alpha Runtime Authority Seam

证据:

- `alpha_runtime_enabled` 默认 False; 唯一生产消费点 factory.py:1757 (resolved_profile.alpha_runtime_enabled); p0_demo_e2e 显式保持 False ("P0-B NOT activated")。
- runtime_factory.py 消费者: orchestrator.py + factory.py + learning_loop.py (已接线, 旗标门控)。
- evaluate_authority_from_resolved: 仅 factory 调用, 无覆盖测试 (接管审计确认); authority.py/readiness_authority.py/authority_comparison.py 已随 PR #13 合并。
- 数据侧: 无 alpha_registry.db (仅 alpha_lifecycle.db + alpha_drafts.json) — 与接管审计一致 (small_live 未激活)。
- 未来计划: P0-B (激活 provider→registry→resolver→authority→gate, 先 shadow; authority approve 人工批准唯一入口)。

判定: **DO_NOT_TOUCH**。这是 P0-B 生产能力, 休眠 ≠ 死; 删除会破坏已验收的 Wave K/M/N 管线。缺口记录: evaluate_authority_from_resolved 缺覆盖测试 — 属 P0-B 前置工作, 不是精简项。

---

## 4. Phase 2 Decision Matrix (D001–D032)

| ID | 模块 | 复核后分类 | 关键证据 (Phase 2) | 理由 |
|---|---|---|---|---|
| D001 | alpha/memory.py::death_ledger_by_measured_regime | **EXECUTE_NOW** | 全库仅自身定义; 非 Frozen | 真死代码, 可并入 death_ledger_by_regime |
| D002 | training/artifact.py::patch_artifact_metadata | **EXECUTE_NOW** | 仅自身定义; joblib 读改写往返 | 真死代码 + 数据损坏风险面 |
| D003 | layer2_factor/universe.py::write_universe | **EXECUTE_NOW** | 仅自身 + 1 测试 | 真死代码 |
| D004 | core/config/binance_env.py::iter_environments | **INVESTIGATE** | 无引用, 但文件属 Frozen (凭据隔离) | 触碰 Frozen 文件需用户批准; 列入待批准清单 |
| D005 | layer1_data/sources/macro_market.py::GlobalMacroSource | **EXECUTE_NOW** | 仅自身定义; whitelist 屏蔽 | 真死代码 |
| D006 | application/data_isolation.py::IsolationReport | **EXECUTE_NOW** | 仅自身定义 | 真死代码 |
| D007 | core/observability/logging.py::get_logger | **EXECUTE_NOW** | 仅自身 + 1 测试 | 真死代码 (无生产消费者) |
| D008 | settings.py 10 个代码未引用字段 | **EXECUTE_NOW** | 全部 0 非-settings 引用; 其中 4 个 (legacy_blend_core/legacy_blend_context/ticker_cache_ttl_sec/lag_confidence_floor) 仍写在 3 份 yaml (死配置键); 6 个完全无写入; SettingsConfigDict extra="ignore" 保证删除后加载安全 | 死配置; 删除字段 + 同步清理 3 份 yaml 中的 4 个键 |
| D009 | docker-compose.yaml | **DEPRECATE** | 头注释已声明; wp06 设计文档要求批准后删 | 删除需用户批准 |
| D010 | sigforge_m2.example.yaml + sigforge.example.yaml | **EXECUTE_NOW (m2) / INVESTIGATE (example)** | m2 仅过期设计文档引用; example 被 config/README 登记 | m2 删除; example 重生成 |
| D011 | cli/main.py 兼容 re-export | **EXECUTE_NOW (私有别名) / INVESTIGATE (legacy=True)** | _register_admin_parsers/_dispatch_admin 零外部消费者; legacy=True 有测试 | 删私有别名; legacy 通道单独审计 |
| D012 | 通知栈 3 套 | **INVESTIGATE** | 每套都有真实消费者 (watch_service/api/ops scripts/L5 ops) | 合并需跨平面适配器, 行为保持优先 |
| D013 | risk 面 10+ 文件 + L4 软风控 | **INVESTIGATE** | L4 RiskAgent/PortfolioManagerAgent 生产接线; L5 硬风控 Frozen | 逻辑收敛到 Policy; 物理不动 |
| D014 | L7 portfolio 多套建议 | **INVESTIGATE** | portfolio_advisory/capital_allocator/portfolio_routing 均有消费者 (cli/admin + alpha decision_service) | 语义收敛, 非删除 |
| D015 | alpha readiness 6 模块 | **INVESTIGATE** | 全部经 cli/admin + cli/alpha 运维命令接入 | 合并语义需治理验收, 不在第一批 |
| D016 | alpha loop 4-5 模块 | **INVESTIGATE** | loop/learning_loop/learning_driver/triggers 均有消费者 | 收敛到 learning_driver, 后续批次 |
| D017 | alpha closure 3 模块 | **INVESTIGATE** | closure 广泛接线 (backtest/walk_forward/admin) | 合并需回归大 |
| D018 | scorecard 3 模块 | **INVESTIGATE** | scorecard 内部接线; bandit/scorecard 接 factory+cli; runtime_score src 零引用 | runtime_score 单独复核 |
| D019 | authority_comparison / combination_comparison | **KEEP** | 设计接缝 + 测试 + P0-B/Wave K/M 计划 | 激活决策点设在 P0-B |
| D020 | application/factory.py (1,993 行) | **INVESTIGATE** | God assembly; 行为零变更拆分可行 | 第二批 (需要大回归) |
| D021 | cli/admin.py (4,460 行) | **INVESTIGATE** | 命令堆积; 纯拆分 | 第二批 |
| D022 | *_v0/*_v1 execution flags (34 个) | **DO_NOT_TOUCH (24 个启用) + INVESTIGATE (10 个未启用)** | 34 字段 = 18 交易 profile + 6 仅根 (交集 2 计入交易) + 10 全库未启用; 另有 use_order_command/schema_registry_strict 非 v0/v1 | 详见 §3.2 数量对账 |
| D023 | pipeline 多执行路径 | **KEEP** | 5 条路径均为能力 (policy spine/order command/bridge/native fallback) | 保留能力; 收敛路由文档 |
| D024 | M2 event backbone | **KEEP** | Event 侧生产; Command 侧 Accepted ADR 目标态 | 三个旗标决策点设在 M2/M5 收敛 |
| D025 | L4 M5 runtime | **DO_NOT_TOUCH (主体) + INVESTIGATE (3 子模块)** | facade 链生产接线; drift/version/negative 测试专用 | 详见 §3.4 |
| D026 | SQLite 样板 + DB 碎片 | **INVESTIGATE** | 共享 helper 可做; phase13/10 变体不可合并 (活跃战役) | 详见 §3.5 |
| D027 | plugins sdk 空钩子 | **KEEP** | plugin host 生产接线 (research/forecast/tool_gateway/factory) | 待插件生态; 空钩子无行为风险 |
| D028 | Frozen Zone 6 个疑似未用方法 | **DO_NOT_TOUCH** | 证据已完备 (无调用点) | 待用户批准清单 (见附录) |
| D029 | workflow YAML DAG | **KEEP** | cli/workflow.py 唯一消费者; ADR-0009 实验轨道 | 实验轨道能力 |
| D030 | bandit/rl/shadow_* | **KEEP** | ADR-0303 observe-only; factory 接线 bandit recorder | 未来扩展能力 |
| D031 | alpha runtime authority seam | **DO_NOT_TOUCH** | P0-B 激活计划; 已随 PR #13 合并 | 休眠 ≠ 死; 删除破坏 P0 管线 |
| D032 | live_preflight / soak / recovery / truth / reconciliation | **DO_NOT_TOUCH** | 生产安全能力 | Frozen |

---

## 5. 第一批可实施 Major Module (Phase 3 实施边界)

选择标准: 低风险 / 独立可验证 / 不触碰 Frozen Zone / 行为零变更 / 单 commit 可回滚。

### MM-01 — 死代码与死配置清理 (D001, D002, D003, D005, D006, D007, D008)

- **目标**: 删除 6 个已证明无引用的函数/类 + 10 个代码未引用 settings 字段 (其中 4 个同时清理 3 份 yaml 中的死键: legacy_blend_core/legacy_blend_context/ticker_cache_ttl_sec/lag_confidence_floor)。
- **边界**: 不含 D004 (binance_env.py, Frozen); 不含任何 layer5/truth/recovery 文件; 不含 D028。
- **风险**: low。全部为引用核验过的死符号; settings 模型 extra="ignore" (settings.py:948) 保证删除字段后 yaml 残留键不会导致加载失败; 验证步骤包含三份 profile 配置加载 smoke。
- **验证**: 全量 pytest (.venv, 3,947) + coverage 基线 (fail_under 75); `vulture src/ tests/ freqtrade/ vulture_whitelist.py --min-confidence 80` 无新增; 定向测试: test_alpha_memory_view / test_artifact_* / test_universe_* / test_settings。
- **建议 commit 边界**: 单 commit `refactor(cleanup): remove proven-dead code and unused settings fields (Phase 2 D001-D008)`; 每个删除项在 commit message 附引用核验证据路径。

### MM-02 — 配置与文档遗留收敛 (D010 only; D009 明确排除)

- **目标**: 删除 config/sigforge_m2.example.yaml; 从 canonical sigforge.yaml 重生成 sigforge.example.yaml; 同步 config/README.md。
- **范围排除**: **docker-compose.yaml (D009) 不在本模块实施范围内** — 其 DEPRECATED 头注释已存在 (2026-08-07), 本模块不读取、不修改、不删除该文件; 删除仅在用户另行批准后单独执行。
- **边界**: 不触碰 sigforge.yaml / small_live / soak_demo / integrations.yaml; 不改 settings。
- **风险**: low。m2 example 无活跃消费者; example 重生成需与 config/README 登记保持一致。
- **验证**: `config` 目录 diff 评审 (docker-compose.yaml 应为零 diff); 启动 `sigforge.cli.main --help` 与 `load_sigforge_settings` smoke (不写数据); 全量 pytest。
- **建议 commit 边界**: 单 commit `chore(config): remove stale M2 example, regenerate example from canonical (D010)`。

### MM-03 — CLI 私有兼容别名清理 (D011-partial)

- **目标**: 删除 `cli/main.py` 中 `_register_admin_parsers` / `_dispatch_admin` 两个私有别名 (零外部消费者, rg 已核验); 保留 `register_admin_parsers` / `dispatch_admin` 公共别名。
- **边界**: 不碰 admin.py 本体; 不碰 `legacy=True` 注册路径 (单独 INVESTIGATE)。
- **风险**: low。别名仅 main.py 内部引用; 测试直接 import admin.register_admin_parsers。
- **验证**: `sig-forge admin <sub> --help` smoke 若干; 全量 pytest (重点 test_sf_cli / test_ops_gate_cli / test_cli_testnet_retirement)。
- **建议 commit 边界**: 单 commit `refactor(cli): drop unused private admin re-export aliases (D011)`。

### MM-04 — Vulture Whitelist 卫生 (支撑 D001-D008)

- **目标**: 将 vulture_whitelist.py 拆为 `framework-ok` (FastAPI/Textual/freqtrade/pydantic/sqlite row_factory/pytest fixtures) 与 `suspect` (GlobalMacroSource 等真死候选); suspect 类并入 MM-01 处置。
- **边界**: 不改任何 src 文件; 仅改 whitelist 文件 + 注释。
- **风险**: low。whitelist 是分析辅助文件, 不进入运行时。
- **验证**: 严格模式 vulture 零新增; 全量 pytest 不受影响。
- **建议 commit 边界**: 随 MM-01 同 commit 或紧随其后独立 commit `chore(tooling): split vulture whitelist into framework-ok vs suspect`。

---

## 6. 第二批候选 (INVESTIGATE 落地顺序)

| 顺序 | Major Module | 前置条件 |
|---|---|---|
| 1 | D020 factory.py 拆分 | 现有 3,947 测试绿 + 行为零变更契约 |
| 2 | D021 cli/admin.py 按域拆分 | 同上 |
| 3 | D012 通知栈统一 | 跨平面适配器 + 告警格式回归测试 |
| 4 | D015-D018 alpha 语义收敛 | 治理验收 + 测试合并先行 |
| 5 | D026 共享 SQLite helper | 抽取行为中性 helper; DB 合并待 phase13 战役结束 (2026-08-22 后) |
| 6 | D022 U 桶 (10 个全库未启用) 旗标收敛 | 用户给出激活时间表 (其中 5 个无计划 + 非 v0/v1 的 use_order_command 共 6 个) |
| 7 | D004 / D028 Frozen 待批清单 | 用户批准 + 定向测试 |

---

## 7. 待用户决策项 (Blocking 仅在此)

1. D004 (binance_env.py::iter_environments) 与 D028 六项 Frozen 删除: 是否批准? (均有完整无引用证据, 但触碰 Frozen Zone)
2. D009 docker-compose.yaml: 是否批准删除?
3. D022 U 桶中 5 个无明确计划旗标 (portfolio_engine_v0/policy_spine_v1/risk_split_v0/trading_state_v0/strategy_port_v0) 及非 v0/v1 的 use_order_command, 共 6 个: 是否有激活时间表?
4. D019 authority/combination comparison: 确认 P0-B 激活计划保留 (默认 KEEP)。

---

## 8. 合规声明

本阶段未修改任何源码、配置、数据库或 Frozen Zone 文件; 未删除任何候选; 未 commit/push/merge; 未运行全量 pytest。全部证据来自静态引用核验、CodeGraph (impact/callers)、Git history 与配置文件盘点; 临时产物位于 gitignored `.scratch/`。

完成后 STOP, 等待用户审阅 Phase 2 Decision 后进入 Phase 3 实施。

---

## 附录 A: D028 待批准删除清单 (Frozen Zone, 证据完备)

| 方法/常量 | 位置 | 证据 | 说明 |
|---|---|---|---|
| ensure_confirmable | layer5_execution/approval.py:103 | 全库无调用点 | Approval 语义方法 |
| client_order_id_for | layer5_execution/exchange/binance.py:206 | 无调用; 幂等路径直连 stable_client_order_id (binance.py:253/255/278) | 包装方法冗余 |
| should_escalate | layer5_execution/risk/circuit_breaker.py:31 | 无调用点 | 熔断升级判断 |
| SAFETY_STATE_KEY | layer5_execution/safety/store.py:13 | 无调用; store 直连 repository.save_safety_state | 常量冗余 |
| SEV3 | layer5_execution/truth/reconciliation.py:22 | 无调用 | 对账严重级常量 |
| get_fill_correction | persistence/repository.py:492 | 无调用 | 修复关联查询 (reconciliation 域) |

## 附录 B: D022 数量 Reconciliation (修正版)

settings.py v0/v1 字段总数: **34**

- 交易 profile 启用 (small_live + soak_demo, 两 profile 一致): **18**
- 其中交易+根均启用 (交集): **2** (fill_immutable_v0, emergency_gate_v0, 计入交易桶)
- 仅根配置启用: **6** (ops_alerts_v0, ops_stops_v0, ops_block_open_v0, research_trust_v0, walk_forward_spine_v0, live_comparison_v0)
- 根配置启用全集: **8** (= 交集 2 + 仅根 6)
- 全库未启用: **10** (portfolio_engine_v0, policy_spine_v1, risk_split_v0, trading_state_v0, strategy_port_v0, decision_fusion_v0, universe_to_candidate_v0, command_bus_v1, ledger_projector_v1, production_event_wiring_v1)
- 校验: 18 + 6 + 10 = 34; 启用全集 = 18 + 6 = 24

相关非 v0/v1 旗标 (不计入 34): use_order_command (未启用, INVESTIGATE), schema_registry_strict (未启用, KEEP / D024)。

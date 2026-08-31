# C1 — Execution Spine Consolidation Design

* 日期：2026-08-31
* 版本：v0.1（DRAFT，等待 review / approval）
* 基线：`master` @ `9b7b690`（C2 已发布；origin/master 同步；GitHub CI 全绿）
* 上游：`docs/superpowers/specs/2026-08-30-c2-governance-as-code-design.md`（APPROVED v0.2）、
  `docs/superpowers/specs/2026-08-30-sigforge-global-execution-map.md`、
  `docs/superpowers/specs/2026-08-29-sigforge-master-execution-guide.md`（APPROVED）、
  `docs/superpowers/specs/2026-08-30-sigforge-current-technical-direction-v2.md`
* 方向批准（2026-08-31，用户）：采用 **A+C**；执行序 **C1.0 → C1.1 → C1.2 → C1.3**；
  纳入两条 baseline 整改边（`cli→layer5_execution`、`layer2_factor→layer5_execution`）；
  目标态 = **`policy_spine_v1`（PolicyVerdict→OrderCommand）唯一 live 执行路径**；
  **C1.2 所有 Frozen Zone 变更逐 commit 单独 Human Gate**。
* 合规：本阶段仅设计 + 实施计划；不写 production code；不修改 Frozen Zone；
  严格复用 C2 governance（不新增 check、不扩展 C2 scope）；不 push（除非用户明确授权）。

---

## 1. Problem

执行层存在**三条并行路径 + 34 个 v0/v1 旗标**的组合状态：

1. **legacy path**（无 `risk_guard_v0`/`policy_spine_v1` 时）：`risk_engine.pre_check → approval → _route_execution`；
2. **risk_guard path**（`risk_guard_v0` ON，当前两交易 profile 启用）：`RiskGuard.pre → Approval → PositionSizer → RiskGuard.post → _route_execution`；
3. **policy spine**（`policy_spine_v1` ON）：`Pre → Size → Post → PolicyVerdict → OrderCommand → OMS.execute_command`。

其中 `use_order_command` 与 `policy_spine_v1` 在 live 被强制关闭
（`pipeline.py:121-123`：`flag and not live_trading`）——**目标态脊柱在 live 反被禁用，
legacy/guard 路径才是当前 live 路径（方向倒挂）**。每条路径都必须由测试证明，
组合爆炸使"当前加固态"难以论证。

同时，C2 architecture baseline 记录了 2 条"非合法架构路径"：
`cli→layer5_execution`（11 处导入，8 文件）与 `layer2_factor→layer5_execution`
（`engine.py:428` 函数内导入 `bridge.whitelist`）。按 baseline 语义（"存量债清零即升级"），
这两条边必须在 C1 内整改移除，而非豁免。

## 2. Goals

1. **唯一 live 执行路径**：PolicyVerdict→OrderCommand 成为唯一 live 路径；
   legacy 与 use_order_command 路径删除；相关旗标退役。
2. **方向校正**：移除 live force-off（`and not live_trading`），使目标态即 live 态。
3. **架构边界整改**：`cli→L5`、`layer2_factor→L5` 两条 baseline 边清零（经 Human Gate
   从 config/governance.yaml 移除对应 baseline 条目）。
4. **旗标收敛**：34 个 v0/v1 旗标逐项审计；可证明死亡者退役；24 个加固旗标文档化；
   剩余按激活计划保留并记录。
5. **全程 C2 governance 护航**：architecture_boundary / frozen_zone_integrity /
   config_invariant / CI governance job 在每一步验证；Frozen 变更逐 commit Human Gate。

## 3. Non-goals

- 不新增 C2 checks / 不修改 C2 governance 框架（严格复用）。
- 不改变风险语义（RiskGuard pre/size/post 顺序与阈值不变，仅收敛路径载体）。
- 不引入新执行能力（不做新订单类型 / 新 venue / 新 fallback）。
- 不触碰 P5 时间轨；不复活 CLOSED research；不改变认证阈值（22bps/50）。
- 不在 C1.2 之外修改 Frozen Zone；C1.2 每个 Frozen commit 必须单独 Human Gate。
- 不改 `contracts→layer1/2/3/7` 四条 baseline 边（非 C1 范围，属后续模块）。

## 4. Target Architecture

```text
TradeIntent
  → ExecutionPipeline.propose
      → RiskGuard.pre → Approval(HITL) → PositionSizer → RiskGuard.post
  → confirm_and_execute
      → PolicyVerdict（allowed, approval_status）
      → OrderCommand（from_intent_and_policy）
      → OMS.execute_command → Exchange → Fill → Truth/Reconciliation → Ledger
```

唯一路径 = **RiskGuard 序列 + PolicyVerdict→OrderCommand**（即现行 `risk_guard_v0`
与 `policy_spine_v1` 的组合语义，二者合一为默认行为，不再受旗标控制）。
live 与 paper/test 走同一代码路径（环境差异仅由 profile/凭据表达）。

## 5. C1.0 — Baseline 整改（非 Frozen 为主）

### 5.1 `cli→layer5_execution` 门面化

新增 `src/sigforge/application/execution_admin.py`（Control 平面门面，application→L5
为既有合法边），从 L5 模块导入并再导出以下符号（行为零变更、纯 re-export；
实测唯一符号 **20 个**，覆盖 11 处导入 / 8 个 cli 文件，不删减导出）：

| cli 文件 | L5 符号 | 用途 |
| --- | --- | --- |
| `cli/admin_kill.py` | `safety.kill.KillSwitch`（及同模块其他导出） | kill switch |
| `cli/admin_flatten.py` | `safety.flatten.EmergencyFlatten`（等） | emergency flatten |
| `cli/admin_fill_correction.py` | `recovery.fill_correction.FillCorrectionService` | fill 修正 |
| `cli/admin_freqtrade_commands.py` | `bridge.fill_ingest.FillIngestService`、`bridge.store.SignalBridge` | freqtrade 运维 |
| `cli/admin_native_recovery.py` | `truth.skip_policy`、`truth.startup.ExecutionTruthStartup` | native recovery |
| `cli/admin_ops.py` | `ops.service/runner/incident` | ops 可靠性 |
| `cli/paper.py` | `bridge.schema.EngineTarget/FillEngine`、`bridge.store.SignalBridge` | paper 执行 |
| `cli/trade.py` | `approval_policy.should_auto_confirm` | HITL 预判 |

8 个 cli 文件改为 `from sigforge.application.execution_admin import ...`；
`cli→layer5_execution` import 边归零。验证：C2 `architecture_boundary` 报告该边
从"存量 WARN"变为"stale baseline"→ **Human Gate 批准后从 config/governance.yaml
移除该 baseline 条目**（approved_id `C1-REM-001`）。

### 5.2 `layer2_factor→layer5_execution` 依赖注入

`layer2_factor/engine.py:428` 在 `scan(sync_whitelist=True)` 时函数内导入
`bridge.whitelist.sync_whitelist_from_rows / sync_freqtrade_config_pairs`。

整改：`FactorEngine.scan` 增加 `whitelist_sync: Callable | None = None` 参数；
`sync_whitelist=True` 且未提供 callable 时 **fail-closed（RuntimeError）**；
调用方（`cli/factor.py`）通过 `application/whitelist_sync`（已存在，内部 import L5，
属合法 Control 边）取得绑定函数传入。layer2_factor 不再 import L5。

验证：C2 `architecture_boundary` 报告 `layer2_factor→layer5_execution` 变 stale →
**Human Gate 批准后移除 baseline 条目**（approved_id `C1-REM-002`）。

## 6. C1.1 — 旗标审计与收敛

口径（沿用 C2 审计）：settings.py 共 **34 个 v0/v1 字段**；交易 profile 启用 18、
仅根启用 6（交集 2）= **24 个启用加固态**；**10 个全库未启用**。

### 决策矩阵（C1.1 交付物）

| 旗标 | 现状 | C1.1 决策 |
| --- | --- | --- |
| `portfolio_engine_v0` | 无 src 消费者（待复验） | **退役**（settings 字段删除 + 清理引用） |
| `policy_spine_v1` | pipeline 消费；live 强制 off | **保留**（C1.2 激活后退役） |
| `use_order_command`（非 v0/v1） | pipeline；live 强制 off | **保留**（C1.2 legacy 删除后退役） |
| `risk_split_v0` / `trading_state_v0` | pipeline 消费 | **C1.2 决定**（随 spine 折叠或退役） |
| `strategy_port_v0` | backtest_spine 消费 | 暂保留（实验轨道），C1.3 复评 |
| `decision_fusion_v0` / `universe_to_candidate_v0` | P0-C/D 激活计划 | **保留**（记录计划） |
| `command_bus_v1` / `ledger_projector_v1` / `production_event_wiring_v1` | M2/M5 目标态 | **保留**（记录计划） |
| 其余 24 个启用旗标 | 加固态 | **DO_NOT_TOUCH**（文档化，不逐项动） |

C1.1 产出：机器可读旗标 census JSON（字段/默认/消费者/测试/profile/计划/决策）、
`portfolio_engine_v0` 退役 commit（非 Frozen）、加固态文档。

## 7. C1.2 — Spine 翻转（全部 Frozen 变更逐 commit Human Gate）

### 证据前置（每个 Gate 的入口条件）

- **Parity suite**：同一 TradeIntent 下，spine 路径与 legacy/guard 路径产出
  等价的 PolicyVerdict 语义（allowed/reason_codes/approval_status）与
  OrderResult（订单参数）——以 `tests/test_policy_sequence.py` 模式扩展；
- **Dual-profile**：small_live + soak_demo 配置加载 + pipeline 构造 smoke；
- **T0–T6**：现有 live-mvp-hard-gate 13 文件 + 退出套件（T2/T4/T5/T6）全绿；
- **Frozen 0-diff**（gate 前）与 **C2 例外闭环**（gate 时，approved_id 逐条）；
- **全量回归**：CI 等价 pytest（coverage ≥75）。

### Gate 序列（每 Gate = 1 commit + 1 Human Gate）

| Gate | 变更 | Frozen | Human Gate 例外 |
| --- | --- | --- | --- |
| **G1** | parity suite（spine vs guard 路径语义等价；tests 内 `PAPER_SPINE_ON` 已含 spine 组合），全绿 | 否 | — |
| **G2** | `config/small_live` + `config/soak_demo` 启用 `policy_spine_v1: true`（交易 profile 属 Frozen Zone） | **是** | `C1-FZ-001` |
| **G3** | 移除 `pipeline.py:123` 的 live force-off（spine 在 live 生效） | **是** | `C1-FZ-002` |
| **G4** | 删除 legacy 分支（`propose`/`confirm_and_execute` 中 non-spine 路径）与 `use_order_command` 路由 | **是** | `C1-FZ-003` |
| **G5** | 退役默认化旗标（`policy_spine_v1`/`use_order_command`；`risk_split_v0`/`trading_state_v0` 按 G4 后复评） | 视复评 | `C1-FZ-004` 如需 |

Rollback：任一 Gate 失败 → 回滚该 commit（flag 翻转即可恢复语义），
Frozen 变更永不自动继续。

## 8. C1.3 — 收尾

- legacy 兼容层 / 废弃别名清理（若有）；
- baseline stale 条目清理（Human Gate，approved_id `C1-REM-003` 起）；
- 执行路径文档收敛（README / architecture guide 更新）；
- C1 收口回归 + C2 全量 check + CI 全绿。

## 9. C2 Governance 复用（不扩展 scope）

| C2 能力 | C1 用法 |
| --- | --- |
| `architecture_boundary` | 每阶段验证 baseline 边消失；stale WARN 作为 Human Gate 输入 |
| `frozen_zone_integrity` | C1.2 每个 Frozen commit 前 0-diff 证明；commit 后以 `C1-FZ-*` approved_id 入 exceptions（Human Gate） |
| `config_invariant` | 认证阈值 22/50 全程不变 |
| `governance_state` / coverage / CI job | 每 commit 后全量 check PENDING/PASS + CI 全绿 |

**不新增 check、不修改 C2 框架。**

## 10. Human Gate 矩阵

| 动作 | Gate | 通过条件 |
| --- | --- | --- |
| C1.0 两条 baseline 条目移除 | 人工批准 | `C1-REM-001/002` + 架构守卫确认边消失 |
| C1.2 G2–G4（Frozen） | 人工批准（逐 commit） | parity + T0-T6 + 全量回归 + 0-diff 证明 |
| C1.2 G5 旗标退役（若触 Frozen） | 人工批准 | 复评矩阵 + 回归 |
| C1.3 stale 清理 | 人工批准 | 守卫确认 |
| push / PR | 人工批准 | 用户显式授权 |

## 11. 失败语义与阶段出口

- 任何 Gate 前置证据不满足 → **STOP**，不绕过、不降级、不自动继续；
- fail-closed：parity 不一致 / T0-T6 红 / coverage <75 / 架构新违规 / Frozen 意外 diff
  → 该 commit 不落地；
- 阶段出口：C1.0 = 两条 baseline 清零；C1.1 = census + 退役落地；C1.2 = 唯一 spine
  live 生效且 legacy 删除；C1.3 = 清理 + 全绿。

## 12. 测试策略

- TDD：每个任务先写失败测试（parity / 架构守卫 / profile 矩阵）；
- Parity：spine vs legacy 在同一输入下行为等价（PolicyVerdict/OrderResult 字段级断言）；
- 回归：CI 等价 pytest + live-mvp-hard-gate + governance 套件；
- 架构：C2 `architecture_boundary` 每 commit 断言（新增违规 BLOCK）；
- 确定性：双跑测试；无网络依赖。

## 13. CI 集成

- 复用现有 CI（test / test-windows / live-mvp-hard-gate / gitleaks / dependency-audit）
  与 governance.yml；**不改 C2 workflow**；
- 仅在 C1.2 需要时扩展测试清单（属 C1 测试，不属 C2 变更）。

## 14. 风险与缓解

| 风险 | 缓解 |
| --- | --- |
| spine/legacy 语义漂移 | parity suite 字段级断言 + 全量回归 |
| Frozen 变更回归 | 逐 commit Human Gate + approved_id 闭环 + 回滚优先 |
| cli 门面破坏 admin 命令行为 | 纯 re-export + 既有 admin 测试全绿 |
| whitelist 注入遗漏 | fail-closed（缺 callable 即报错）+ 调用点测试 |
| flag 退役误伤 | census 先于删除；每退役项引用核验 + 定向测试 |

## 15. Open Questions（供 review）

1. facade 命名与放置：`application/execution_admin.py`（推荐）还是
   `application/admin_facade.py`？
2. C1.2 G4 中 `risk_split_v0`/`trading_state_v0`：默认折叠进 spine（推荐）
   还是单独退役？
3. `strategy_port_v0` 在 C1.3 的复评标准（backtest parity 通过即退役）？
4. parity suite 的权威基线：以当前 `risk_guard_v0` 路径为 baseline（推荐）？
5. C1 是否需要独立 CI workflow（如 `c1-spine.yml`），还是仅扩展现有测试清单？
   （推荐仅扩展，避免新 workflow）

---

## 附录 A：cli→L5 导入地图（11 处 / 8 文件）

已核验：`admin_fill_correction.py:59`、`admin_kill.py:8`、
`admin_freqtrade_commands.py:20-21`、`admin_native_recovery.py:10,14`、
`admin_ops.py:11-13`、`admin_flatten.py:8`、`paper.py:11-12`、`trade.py:60`。

## 附录 B：flag census（34 字段）

启用加固态 24：`mode_runtime_v0, oms_lifecycle_v0, execution_quote_v0, risk_guard_v0,
fill_immutable_v0, outcome_lifecycle_v0, approval_expired_v0, kill_switch_v0,
adapter_idempotency_v0, recovery_v0, submission_ledger_v0, native_alpha_projection_v0,
emergency_gate_v0, ops_gate_phases_v0, capital_thin_limits_v0, risk_rules_v0,
risk_halting_v0, protector_stops_v0, ops_alerts_v0, ops_stops_v0, ops_block_open_v0,
research_trust_v0, walk_forward_spine_v0, live_comparison_v0`。

未启用 10：`portfolio_engine_v0, policy_spine_v1, risk_split_v0, trading_state_v0,
strategy_port_v0, decision_fusion_v0, universe_to_candidate_v0, command_bus_v1,
ledger_projector_v1, production_event_wiring_v1`。

---

* 本设计未修改任何 production code / Frozen Zone / CI 文件；未 commit / push。

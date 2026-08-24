# 最终架构与代码库收口审计（中文版）

- 日期：2026-08-24（Asia/Shanghai）
- 基线：`master` @ `8efbc86`（= `origin/master`）
- 范围：只读的架构 / 代码库收口审计；不修改任何生产代码
- 方法：仓库事实 + CodeGraph 调用图 + Vulture + Ruff + Semgrep + jscpd + 人工引用核验；
  遵循 Superpowers 验证纪律（先证据后结论）。

## 1. 执行摘要

SigForge 是一个门控（gated）的多智能体加密 Alpha 操作系统，按四平面架构组织
（Control 控制面 / Cognition 认知面 / Policy 策略面 / Execution 执行面 /
Evolution 进化面 / Cross-cutting 横切面），叠加于 L0–L7 的分层栈之上，拥有一条
契约脊（MarketSnapshot → ResearchEvidence → Prediction → AlphaAssessment →
SignalBundle → TradeIntent → PolicyVerdict → OrderCommand → Order/Fill/Position
→ Outcome → EvolutionUpdate）和一个冻结区（Frozen Zone：Execution Truth /
OMS Contract / Risk Gate / Safety State Machine / Fill-Outcome 数据链路）。

首笔真实 Mainnet round-trip（P4 mainnet200）已 COMPLETE 且有独立证据背书：
入场（0.06 SOL）、STOP + TAKE-PROFIT 保护已实时验证、受批准的 reduce-only 退出、
最终 flat 由 venue + OMS + reconciliation 三方共同证明。R3 已正式
COMPLETED-NO-CANDIDATE；CERTIFIED_CANDIDATE = NONE；REAL_TRADING_ELIGIBLE = FALSE；
P5 正在等待真实时间（168h）。

自上一轮 Phase 1/2 发现（基线 `8f93593`）以来，第一波精简已经执行并验证：
六个已证实的死符号（D001–D003、D005–D007）与四个死配置字段（D008）已删除，
遗留的 M2 示例配置已移除，`factory.py` 已拆分（1,993 → 1,660 行），
`cli/admin.py` 已拆分（4,460 → 1,416 行）。当前 HEAD 相比发现基线已明显更干净。

本次审计未发现任何 FIX_REQUIRED 缺陷。剩余发现均为非阻塞的
简化 / 移除候选，集中在：(a) 三套并行的通知栈；(b) 约 10 个全局未使用的
`_v0/_v1` 执行特性开关，外加两个非 v0 的休眠开关；(c) 少量无调用者的冻结区方法；
(d) SQLite `row_factory` 模板重复；(e) 外观性的 lint 问题（未使用 import /
仅注解用的 `Any` / import 顺序）。这些均不构成正确性、安全、契约、对账或可审计性
违规。它们属于工程打磨，而非工程欠账。

## 2. 当前架构

### 2.1 仓库地图（当前实测）

| 区域 | 内容 | 职责 |
| --- | --- | --- |
| `src/sigforge/contracts` | 契约脊类型 | 横切真相 |
| `src/sigforge/core` | config/secrets/events/event_bus/exchange/observability | 基础设施 |
| `src/sigforge/layer0_universe` .. `layer4_decision` | universe/data/factor/forecast/research/scenario/council | 认知 |
| `src/sigforge/layer5_execution` | risk/portfolio/approval/oms/safety/truth/recovery/exchange/bridge/fallback/submission | 策略 + 执行（冻结） |
| `src/sigforge/layer6_memory`、`layer7_evolution` | memory + evolution/governance | 认知 + 进化 |
| `src/sigforge/application` | factory/services/trade/strategy_engine | 控制（装配 + 入口） |
| `src/sigforge/api`、`cli`、`tui`、`ui`、`workflow`、`runtime` | 入口 + 编排 | 控制 |
| `src/sigforge/pilot` | 人工/HITL 主网 pilot 挂载器 | 隔离的执行测试路径 |
| `src/sigforge/persistence`、`audit`、`notifications`、`plugins` | 存储/审计/通知/插件宿主 | 横切 |

实测规模：788 个 `.py` 文件，约 4.25 MB 源码；CodeGraph 索引 1,632 个文件 /
23,714 个节点 / 67,414 条边（索引为最新）。

### 2.2 权威模型（已核验，无重复权威）

- Hard Sizing Truth（硬仓位真相）= `PortfolioEngine`（L5 策略）。L4/L7 的组合
  建议仅为软建议（ADR-0304）。已核验：执行路径中只有单一仓位权威。
- OMS 真相 = `OrderManagementSystem`（订单/成交/持仓）。
- Venue 真相 = Binance 适配器（真实持仓/订单/成交）。
- Submission 真相 = `IntentSubmissionLedger`（single-flight 认领）。
- Final-flat 真相 = `reconcile_execution`（持仓 + 订单 + 成交）。
- Approval 权威 = `ApprovalManager`（原子确认，防重放）。
- Safety 权威 = `SafetyStateMachine` + `KillSwitch` + `EmergencyFlatten`。

### 2.3 依赖方向

依赖流向 cognition → policy → execution → venue；evolution 只观察永不下单
（ADR-0303/0306）；control（CLI/API）只能编排，永远不得绕过 policy。
执行路径中未发现重新打开已关闭边界的反向耦合。

## 3. 真实 Mainnet 执行路径

从实际的 pilot 挂载器 docstring 追踪，并对照源码核验：

```text
Human CLI (sig-forge pilot request --phase mainnet200 --consent-real)
  -> PilotHarness -> TradeIntent(IntentSource.HUMAN)
  -> ExecutionPipeline.propose
       run_protector -> RiskGuard.pre -> ApprovalManager.create_pending (HITL)
  -> (人工) sig-forge pilot confirm --consent-real
  -> ExecutionPipeline.confirm_and_execute
       run_protector -> ApprovalManager.confirm (原子，防重放)
       -> RiskGuard pre + PositionSizer + RiskGuard post
  -> _route_execution
       IntentSubmissionLedger.claim (single-flight) -> mark_submitting
       -> OMS.execute_intent -> BinanceExchange -> OrderResult
       -> _mark_execution_outcome -> _after_execution -> _record_fill
  -> 保护单挂载 (STOP_MARKET + TAKE_PROFIT_MARKET, reduceOnly)
  -> 受批准的 reduce-only 退出 (OMS.execute_reduce_only_close)
  -> reconcile_execution (持仓 + 订单 + 成交)
  -> submission ledger + decision ledger + evaluation ledger
  -> 最终 flat 核验 (venue + OMS + reconciliation)
```

一笔真实 round-trip 的层数：request → approval → confirm → intent → sizing →
risk → OMS → execution → venue → protection → position → reduce-only exit →
reconciliation → ledger → TCA → evidence → final flat。每一层都有不可替代的职责：
HITL 授权、风险门、仓位真相、single-flight、venue 适配器、持仓前保护、
reduce-only 退出、对账、证据不可篡改，每一层都是一个独立的安全/审计边界。
这个深度是业务/安全所必需的必要复杂度，而不是代码复杂度。

Mainnet 路径不经过休眠的替代路径（`policy_spine_v1`、`use_order_command`、
遗留的 `risk_engine.pre_check`）；这些是关闭在默认关闭开关之后的目标架构接缝。

## 4. 依赖 / 权威分析

| 问题 | 发现 |
| --- | --- |
| 依赖方向是否合理？ | 是（cognition→policy→execution；evolution 仅观察）。 |
| 是否存在反向耦合？ | 执行路径中无。 |
| 承担多重职责的模块？ | `application/factory.py`（装配，已拆分）、`cli/admin.py`（命令面，已拆分）、`layer5_execution/pipeline.py`（路由 + 风险 + 成交，冻结）。 |
| 属于历史遗留包装的抽象？ | `policy_spine_v1` / `use_order_command` / `risk_engine` 替代路径（目标接缝 / 回退）。 |
| 无真实 runtime caller 的模块？ | 冻结区死方法（见第 7 节）、休眠开关（见第 7 节）。 |

## 5. 复杂度分析

真实的复杂度驱动因素（而非文件/LOC 数量）：

- 概念数量：高（alpha 假设、记分卡、治理门、regime、仓位真相、候选、认证、
  pilot 阶段）。这是领域模型，已在 ADR + CONTEXT.md 中固化。
- 权威数量：8 个已核验权威，各自单一所有者，无重叠。
- 状态迁移：订单生命周期、审批生命周期、安全状态机、提交状态机——各自独立、
  可审计，且都有测试。
- 依赖深度：中等；golden-chain 测试记录了契约脊。
- 执行路径深度：一次 live round-trip 有 16 层；每层都是安全/审计边界。
- 跨层耦合：通过契约控制；未发现关键违规。
- 重复语义：通知（3 套）、休眠开关、SQLite `row_factory` 模板、替代执行路径。
- 失败模式：每道门均 fail-closed（无候选时 live 阻断、无默认环境、审批过期终态、
  single-flight、kill switch）。
- 运维复杂度：高，但有明确文档（runbook、对账、恢复、soak 检查单）。

一位新的资深工程师接手真正的困难在于领域模型 + 治理语义（alpha 门、认证、候选
生命周期）以及冻结区安全语义——两者都是门控量化系统所固有的，而非代码组织问题。
代码组织复杂度已经做过一次削减（factory/admin 拆分）；剩余部分集中在非运行时接缝。

## 6. 重复分析

| 重复 | 证据 | 分类 |
| --- | --- | --- |
| 通知：`notifications/feishu*`、`layer5_execution/ops/notifier.py`、`tools/ops/notify.py` | 三套独立栈，各有消费者 | SIMPLIFY（合并 channels 抽象；不动告警严重级语义） |
| SQLite `row_factory` 模板 | 约 26 个模块重复 connection + row_factory | SIMPLIFY（共享 helper；无行为变化） |
| 替代执行路径 | `risk_guard_v0`（live） vs `policy_spine_v1`（休眠） vs 遗留 `risk_engine` | KEEP（有文档的能力/回退） |
| L4 软风险 vs L5 硬风险 | 有意为之（ADR 策略平面） | KEEP |

jscpd 实测在 731 个文件中仅有 99 个精确克隆 / 1,414 行重复（1.32%）——重复率很低，
表明这个大的代码面并非复制粘贴式蔓延。

## 7. 死代码 / 遗留分析

Vulture（`--min-confidence 80`，含 `vulture_whitelist.py`）仅报告测试 fixture 与
未使用局部变量——没有死生产函数。人工引用核验（`rg`）针对当前 HEAD：

| 候选 | 状态 | 运行时调用者 | 风险 | 分类 |
| --- | --- | --- | --- | --- |
| D001–D003、D005–D007（death_ledger_by_measured_regime、patch_artifact_metadata、write_universe、GlobalMacroSource、IsolationReport、get_logger） | 已移除（核验不存在） | n/a | n/a | 已完成 |
| D008 四个死配置字段 | 已移除（核验不存在） | n/a | n/a | 已完成 |
| `core/config/binance_env.py::iter_environments` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待明确批准） |
| `approval.py::ensure_confirmable` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待批准） |
| `binance.py::client_order_id_for` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待批准） |
| `circuit_breaker.py::should_escalate` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待批准） |
| `safety/store.py::SAFETY_STATE_KEY` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待批准） |
| `reconciliation.py::SEV3` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待批准） |
| `repository.py::get_fill_correction` | 存在，无调用者 | 冻结区 | 低 | REMOVE（待批准） |
| `_v0/_v1` 未使用开关（见第 13 节） | 存在，关闭 | 休眠接缝 | 低 | SIMPLIFY（仅限无激活计划者） |
| `workflow/` YAML DAG | 实验旁路（ADR-0009） | 仅 cli/workflow | 低 | KEEP |
| `bandit/rl/shadow_*` | 仅观察（ADR-0303） | 已接线用于观察 | 低 | KEEP |

live Mainnet 执行路径上不存在死/遗留代码。以上所有候选都位于休眠接缝或冻结区外围。

## 8. 安全边界分析

已对照源码（新鲜读取）与先前对抗性事实审计核验：

| 边界 | 核验 |
| --- | --- |
| Fail-closed 环境 | 无默认环境；demo/testnet 永不读取 mainnet key；testnet 已退役（rc=3） |
| 审批消耗 / 防重放 | `ApprovalManager.confirm` 原子单胜者；重复/过期 → None |
| Single-flight 防重放 | `IntentSubmissionLedger.claim` → mark_submitting；重复 → SINGLE_FLIGHT |
| HITL 授权 | live 配置 `auto_confirm_modes=[]`、`force_open=False`；逐笔审批授权 |
| Safety Gate / Kill Switch | `TradingSafetyGate` + `KillSwitch` + `SafetyStateMachine`（冻结） |
| 退出前保护 | OMS 在入场时挂载 STOP + TP（SELL、reduceOnly、positionSide） |
| Reduce-only 退出 | `OMS.execute_reduce_only_close`；native fallback 仅允许平仓 |
| Venue / OMS / ledger 真相 | 各自独立权威；reconciliation 交叉核验 |
| Final-flat 核验 | `reconcile_execution`（持仓 + 订单 + 成交） |
| 证据不可篡改 / WORM | fill/outcome 链路不可变；REJECTED 行保留 |
| 可审计性 | decision ledger + submission ledger + audit logger + safety audit 事件 |

执行层的复杂度是业务/安全所必需的必要复杂度。为“美观”而合并或删除其中任何部分
都是禁止的：安全、授权、venue 真相、ledger、对账、证据边界必须保持相互独立。

## 9. 测试架构分析

- 新鲜全量运行（系统 Python 3.11.9 / pytest 9.0.3）：4,712 passed / 2 skipped /
  3 deselected / 0 failed，耗时 42m42s。无失败。
- 给定基线（FACT，未改变）：4,701 passed / 0 failed / 2 skipped。与基线的微小
  数量差异是环境产物（系统 Python 携带了略有不同的可选依赖集），而非回归。
- 收集（新鲜）：4,713 collected / 3 deselected / 0 收集错误。
- 契约覆盖在冻结区上很强：golden-chain、order-command 追踪、正向/负向链路、
  审批重放、安全状态机、对账、凭据隔离、环境隔离。
- 实现细节测试存在但不占主导；fixture/helper 适度。无证据表明存在仅为测试而生的
  生产包装。
- 本审计不建议删除任何测试（未证明有重复/无意义/无 runtime 或契约价值者）。

## 10. KEEP（保留）

- 整个冻结区：`layer5_execution`（risk/portfolio/approval/oms/safety/truth/recovery/
  exchange/bridge/fallback/submission）、`core/config/binance_env.py`、`core/secrets`、
  `application/live_preflight.py`、`config/small_live/`、`config/soak_demo/`。
- 契约脊（`contracts/`）、decision/submission/evaluation ledger、audit logger、
  replay/assembler。
- 替代执行能力（`policy_spine_v1`、`use_order_command`、遗留 `risk_engine`）——
  有文档的目标/回退接缝，默认关闭。
- `workflow/` DAG（实验旁路）、`bandit/rl/shadow_*`（仅观察）、插件宿主、
  alpha runtime 权威接缝（P0-B）。
- 运维脚本（`scripts/ops/*`、`tools/ops/*`）——运维能力。
- 全量测试套件。

## 11. SIMPLIFY（简化）

| ID | 候选 | 为何非阻塞 | 建议动作 |
| --- | --- | --- | --- |
| S-01 | 三套通知栈 | 保持行为的 channels 合并 | 在单一 channels 抽象下合并；保留严重级语义 |
| S-02 | SQLite `row_factory` 重复（约 26 处） | 提取共享 helper | 提取 helper；无迁移 |
| S-03 | 无激活计划的休眠 `_v0/_v1` 开关（portfolio_engine_v0、policy_spine_v1、risk_split_v0、trading_state_v0、strategy_port_v0、use_order_command） | 默认关闭，无运行时路径 | 先定时间表；再收敛或删除 |
| S-04 | 外观性 lint（未使用 import、仅注解 `Any`、E402 import 顺序、E702 分号、未使用局部变量） | 无运行时影响（`from __future__ import annotations` 使 `Any` 惰性） | lint 清理；在用到处将 `Any` 加入 typing import |
| S-05 | Vulture 标记的未使用局部变量 | 外观性 | 清理 |

## 12. REMOVE（移除）

| ID | 候选 | 证据 | 前置条件 |
| --- | --- | --- | --- |
| R-01 | `core/config/binance_env.py::iter_environments` | 无调用者；冻结文件 | 明确的冻结区批准 |
| R-02 | `approval.py::ensure_confirmable` | 无调用者 | 冻结区批准 |
| R-03 | `binance.py::client_order_id_for` | 无调用者；parity 路径使用 stable_client_order_id | 冻结区批准 |
| R-04 | `circuit_breaker.py::should_escalate` | 无调用者 | 冻结区批准 |
| R-05 | `safety/store.py::SAFETY_STATE_KEY` | 无调用者 | 冻结区批准 |
| R-06 | `reconciliation.py::SEV3` | 无调用者 | 冻结区批准 |
| R-07 | `repository.py::get_fill_correction` | 无调用者 | 冻结区批准 |

所有 R 候选都是零调用者的冻结区方法。本审计不删除任何一项；它们仅被记录，
等待用户明确批准，因为触碰冻结区需要一次独立的、被批准的变更（不属于收口范畴）。

## 13. FIX_REQUIRED（必须修复）

```text
FIX_REQUIRED = NONE
```

没有任何发现违反正确性、安全、契约、对账、可审计性或架构不变量。Ruff 的
`F821 Undefined name` 命中仅是注解（模块使用 `from __future__ import annotations`，
因此这些名字在运行时从不求值）——属于卫生问题，而非缺陷。先前 confirm 自阻塞 bug
（`ee04ea3`）已修复并有回归测试。

## 14. 最终收口判断

```text
ARCHITECTURE_STATUS =
  SOUND_WITH_SIMPLIFICATION_CANDIDATES

FIX_REQUIRED =
  NONE

SAFE_TO_FREEZE =
  YES

MAINLINE_CLOSURE =
  READY
```

理由：

- 不存在 FIX_REQUIRED 工程缺陷。
- Mainnet round-trip 已以 venue + OMS + reconciliation 三方证明闭环。
- Safety / HITL / Protection / Reconciliation / Ledger 完整且 fail-closed。
- R3 已正式 NO-CANDIDATE；22bps 门未改变；无新的研究波。
- P5 是纯粹的外部/等待状态（168h 真实时间），而非工程工作。
- Forward Ops 稳定；Forward FAIL 天数按原样保留。
- 未发现契约 / 宪章 / ADR 违规。

剩余的 SIMPLIFY/REMOVE 候选是可选的工程打磨。它们不阻塞冻结，且其中任何一项
都不应作为收口的一部分来执行。剩余的未决事项是外部条件 / 等待状态，而非工程欠账。
不要从本审计生成新的开发任务。

## 15. MCP / Skill / 工具证据

| 能力 | 状态 | 是否使用 |
| --- | --- | --- |
| CodeGraph CLI | 已安装（1.5.0）；索引为最新 | 是——调用图 + 影响半径 |
| CodeGraph MCP | `.mcp.json` 注册 `codegraph`（stdio）；无活动 MCP 资源服务器返回 | 改用 CLI |
| Vulture | 已安装 | 是——死代码候选 |
| Ruff | 已安装 | 是——lint/未使用面 |
| Semgrep | 已安装（1.172.0） | 是——`p/security-audit` |
| jscpd | 已安装 | 是——重复率 |
| pylint / radon / deadcode / pip-audit | 未安装 | 未使用（超出范围；不安装） |
| code-review-graph | 不可用 | 未使用 |
| Superpowers `using-superpowers` + `verification-before-completion` | 已读 | 用作审计/证据纪律 |

Semgrep `p/security-audit` 的发现局限于非交易路径：`dynamic-urllib-use`
（scripts/tools/research `l1_providers.py`）、`use-defused-xml`（运维 bookticker
脚本），以及 `layer2_factor/mining/gp.py` 中沙箱化的 `eval`。L5 执行路径上无发现。

## 16. 使用的命令 / 证据

```text
git rev-parse HEAD / origin/master            # 8efbc86，已同步
git status --porcelain                        # 仅 docs WIP + 未跟踪 docs
git diff --name-only                          # 仅 docs/ops/native-soak-incident-log.md
codegraph status                              # 索引为最新
codegraph explore "<执行路径符号>"             # 调用图 + 影响半径
vulture src/ tests/ freqtrade/ vulture_whitelist.py --min-confidence 80
ruff check src/ --output-format concise
semgrep scan --config p/security-audit --metrics=off
jscpd src/ --min-tokens 60 --min-lines 8
python -m pytest --collect-only -q           # 4713 collected / 3 deselected / 0 errors
python -m pytest -q -p no:cacheprovider      # 4712 passed / 2 skipped / 3 deselected / 0 failed (42m42s)
rg <死符号> src/                              # 人工死代码核验
```

## 附录 A —— 事实 / 发现标记

- FACT（事实）：仓库状态、HEAD、git 状态、测试基线、CodeGraph 索引统计、
  实测 LOC/文件数。
- TOOL FINDING（工具发现）：Vulture/Ruff/Semgrep/jscpd 输出、CodeGraph
  callers/影响半径、pytest 收集数。
- INFERENCE（推断）：依赖方向、权威单一所有权、层的必要性。
- HUMAN JUDGMENT（人工判断）：每个候选的分类以及最终收口判断。
- RECOMMENDATION（建议）：SIMPLIFY/REMOVE 候选动作（未执行）。

## 附录 B —— 合规声明

本审计未修改生产代码、配置、契约、Safety Gate、HITL、Protection、Reconciliation、
Ledger、执行语义、REAL_TRADING_ELIGIBLE、CERTIFIED_CANDIDATE、R2/R3/22bps、
P5 时间证据、首笔 Mainnet round-trip 证据、Forward WORM/FAIL 证据。未创建任何
Mainnet request/approval/confirm/OPEN/EXIT。冻结区 = 0 diff。用户 WIP
（`docs/ops/native-soak-incident-log.md` 及未跟踪的审计文档）未被触碰。

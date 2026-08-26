# Reality Semantics / Evidence Semantics Audit

- 日期：2026-08-26（Asia/Shanghai）
- 基线：`origin/master` @ `71eff76`（本地 HEAD 含后续 docs/CI/测试变更）
- 性质：语义校准 + 收口。严格区分 IMPLEMENTED / EXECUTED / CONNECTED /
  ADVISORY_ONLY / DECISION_CAUSAL / MAINNET_VERIFIED / NOT_YET_TRIGGERED /
  BLOCKED_BY_CERTIFICATION。

## 0. Reality Matrix（L0–L7）

| 项 | 有真实实现 | 当前入口被调用 | 用真实数据 | 产生下游输出 | 进入最终决策 | Mainnet 因果验证 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TradeService.trade | 是 | 是（trade CLI/API） | 是 | 是（TradeResult） | 是（Pilot） | Pilot 路径 | EXECUTED |
| AnalyzeService.analyze | 是 | 是（trade/analyze） | 是 | 是（advisory intent） | 否（被替换） | 否 | ADVISORY_ONLY |
| L1 data | 是 | 是 | 是（Binance） | 是（snapshot） | 间接 | 是（Pilot 用真实价） | EXECUTED |
| L2 forecast/factor | 是 | 是 | 是 | 是（Forecast） | 否 | 否 | ADVISORY_ONLY |
| L3 research/scenario | 是 | 是 | 是 | 是（Research） | 否 | 否 | ADVISORY_ONLY |
| L4 decision/agents/memory | 是 | 是 | 是 | 是（L4 intent） | 否（advisory） | 否 | ADVISORY_ONLY |
| candidate selection/auth | 是 | 是（trade） | 是 | 是（FirstOrderCandidate） | 是（gate） | 否 | BLOCKED_BY_CERTIFICATION |
| StrategyEngine | 是 | 是（resolver） | 是 | 是（StrategyDecision） | 是（若 OPEN） | 否 | NOT_YET_TRIGGERED |
| strategy_decision_to_intent | 是 | 是（resolver） | 是 | 是（TradeIntent） | 是（若 OPEN） | 否 | TEST_VERIFIED（entry 已修复） |
| Pilot/HUMAN path | 是 | 是（pilot CLI） | 是 | 是（PilotEvidence） | 是 | **是** | MAINNET_VERIFIED |
| L5 execution | 是 | 是 | 是 | 是（Order/Fill/Position） | 是 | **是** | MAINNET_VERIFIED |
| Outcome/Attribution | 是 | 是（ledger/attribution） | 是 | 是 | 否（无真实 alpha） | 否 | WIRED_NOT_EXERCISED |
| L7 Evolution | 是 | 部分（driver/triggers） | 是 | 是（advisory） | 否 | 否 | IMPLEMENTED+CONNECTED |

禁止用一句话「L0-L7 都在工作」覆盖：执行下半身（L5/Pilot）是 MAINNET_VERIFIED；
L0-L4 是 ADVISORY_ONLY；L7 是 IMPLEMENTED+CONNECTED；Alpha 链是 BLOCKED_BY_CERTIFICATION。

## 1. What is actually Mainnet verified

仅以下（Pilot/HUMAN round-trip 2026-08-24，0.06 SOL）：

- HITL 审批（ApprovalManager 单胜者）
- OMS 下单（market + fixed notional）
- Binance venue 成交
- Protection（STOP_MARKET + TAKE_PROFIT_MARKET，reduceOnly）
- reduce-only exit
- reconciliation（三方 flat）
- ledger/evidence 持久化

未验证：Alpha 认知链（Research→Candidate→Certification→StrategyEngine）、
Alpha-driven TradeIntent、L7 Evolution 真实循环。

## 2. What is implemented but not Mainnet causal-verified

- L0–L4 全部认知/决策组件（真实运行，但产出 advisory）
- StrategyEngine（认证/方向/仓位，逻辑已实现，未被真实 alpha 触发）
- strategy_decision_to_intent（TEST_VERIFIED；entry 语义已修复）
- Outcome→Attribution→Evolution（机制接线，无真实 alpha 数据）

## 3. What is advisory only

- AnalyzeService.analyze 产出的 L2–L4 输出（Forecast/Research/L4 intent）
- L4 Council/PM intent：可执行意图必须来自 StrategyEngine（certified 候选），
  L4 输出被替换为 advisory。
- alpha runtime resolver（shadow/audit_only）

## 4. What is fail-closed

```text
CERTIFIED_CANDIDATE = NONE
  -> candidate_from_opportunity_and_evidence(evidence=None) -> certified=False
  -> candidate_authorization_checks.measured_edge_valid = False
  -> candidate_mainline_blocks_execution(verdict != READY) = True
  -> StrategyEngine 不被触发 / StrategyIntentResolver 返回 None
  -> 无 Alpha OrderCommand
```

阻断位置：`candidate_mainline_blocks_execution`（authorization != READY）。
这是研究条件导致的正确 fail-closed，不是工程断裂。

## 5. R3/R4 research status

- R3：固定窗口 2023-06-01..2024-03-29，19 symbols，4h，Wave 2A 均值回归
  9 假设 × 3 horizon = 27 cells，purged OOS + embargo。结果全部未过认证 →
  COMPLETED-NO-CANDIDATE。
- R4：SOL/USDT 1h 长历史（约 6 年），动量族（MOM/RGMOM/VOLB）× 3 horizon，
  全部负净边缘 → 未形成 certified candidate。
- 结论仅限：「在当前研究空间、数据窗口和验证协议下，没有发现 certified
  candidate。」不得升级为「市场没有 Alpha」。

## 6. Cost model（无双重计算）

18.1bps = 手续费 5bps/边 ×2（10）+ 假设点差 2bps/边 ×2（4）+ 假设滑点 2bps/边
×2（4）+ 精度 0.1 = 18.1bps（`base_round_trip_cost_bps()`）。funding 按持有期
另计（`funding_bps_per_bar`）。

venue-verified spread：`StoreSpreadProvider.spread_bps()` 只被
`venue_cost_verified_from_provider()` 用作布尔门（数据可用性检查），**不累加进
成本**。`run_wave2d_cell` 的 `cost_bps` 恒为 18.1。

结论：**不存在「18.1 已含 spread + venue spread」双重计算**。但 `venue_cost_verified`
标签语义需澄清：它表示「venue 点差数据对每个 probe 时间戳可用」，而非「真实点差
已计入成本」；认证成本仍是 18.1 的假设值（含 4bps 假设点差）。

## 7. CI / SNR semantics

- 生产认证路径（`validate_alpha_evidence` → `_edge_stats`）用**正态近似 CI**：
  `edge ± 1.96 × std/sqrt(n)`，门 = `CI_lower >= 22bps AND samples >= 50 AND
  net > 0`。
- R3/R4 研究用 **time-block bootstrap CI**（按时间戳聚类重采样 2.5/97.5 分位）。
- 二者都是 CI_lower 门，但**计算方法不同**，不得混为一谈。
- `per_trade_sharpe` = mean(net bps) / std(net bps)，是**单笔 Sharpe-like SNR**，
  不是 annualized Sharpe ratio。代码保持计算不变，文档统一表述为
  「per-trade Sharpe-like SNR / 单笔信噪比」。

## 8. Evolution status

L7 mechanism = IMPLEMENTED + CONNECTED + EXECUTABLE，但：

- 无真实 Alpha-driven Outcome（Pilot outcome 标记 `is_operational=True` →
  `is_strategy_alpha=False`，不进 alpha attribution）。
- 无由真实 Alpha Outcome 驱动的 Evolution cycle。
- 因此不得描述为「真实 Alpha Evolution 闭环已 Mainnet 验证」。

## 9. Final Reality Statement

> SigForge 已真实验证受治理的 Mainnet Execution OS；Alpha-driven production
> execution 当前因没有 certified candidate 而正确 fail-closed；L0-L4 与 L7 的
> 部分机制已实现并可运行，但尚不能将其描述为已经完成真实
> Alpha→Trade→Outcome→Evolution 的 Mainnet 因果闭环。

## 10. 审计发现与修改

### 原本正确的判断

- 执行面已 Mainnet 验证（Pilot）。
- CERTIFIED_CANDIDATE=NONE 是外部条件，不是工程 blocker。
- 成本模型无双重计算。

### 表述不准确、需澄清

- `venue_cost_verified` 标签：实为「venue 点差数据可用」，不是「真实点差已计入」。
- `per_trade_sharpe` 名称易被误读为 annualized Sharpe → 已加代码注释，文档统一
  用「per-trade Sharpe-like SNR」。
- 认证 CI（正态）与 R3/R4 研究 CI（bootstrap）曾可能被混为一谈 → 本审计明确区分。

### 实际修改

- `tests/test_reality_semantics.py`（新增 6 个回归测试，Test A–E）
- `layer7_evolution/research/evaluator.py`（仅加注释，不改计算）
- 本审计文档

未触及 Frozen Zone / gate / evidence；未放款任何认证标准；未制造 candidate。

## 11. 证据与约束

- 成本链：`evaluate_signal_array` → `run_wave2d_cell(cost_bps=18.1)` →
  `canonical_cost.expected_round_trip_cost`（fee/spread/slippage 单边×2）。
- `venue_cost_verified_from_provider` 返回 bool，不修改 cost。
- Reality Semantics 测试 6 个通过。

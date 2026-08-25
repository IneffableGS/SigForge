# Production Alpha Closure Readiness Report

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`master` @ `cc7889e`（= `origin/master`），生产代码 0 diff
- 性质：只读 readiness 审计。不修改 production code / config / contracts。
- 目标：判断距离产生第一个真实、可认证、可进入生产候选链的
  CERTIFIED_CANDIDATE 还差什么，以及 Alpha→Execution→Outcome→Attribution→
  Evolution 链是否已具备真实闭环条件。

## 0. 结论先行

**ALPHA_CLOSURE_STATUS = NOT_CLOSED**。根因是**研究/数据条件不足**，不是代码 bug：

- 真实 R3 evidence（`docs/audits/2026-08-22-r2-official-evidence/r3_evaluation_h24.json`）
  显示全部 9 个假设 `certified: false`，没有一个满足「≥50 OOS 样本 + 正净边缘 +
  net CI 下界 ≥ 22bps」。
- Alpha→Execution→Outcome→Attribution→Evolution 链**已经真实接线、可验证、
  有持久化**，但因无 certified candidate 从未闭合，且唯一一次真实 Mainnet
  round-trip 走的是 Pilot/HUMAN 路径（不进 alpha 归因）。

**不存在 BLOCKER（代码/correctness 缺陷）**。存在 READINESS GAP（外部研究/数据
条件）与少量 GOVERNANCE DEBT（不影响闭环）。

## 1. 为什么 CERTIFIED_CANDIDATE = NONE？（第 1 问）

### 1.1 真实研究/数据条件（根因，非代码问题）

- **SOURCE EVIDENCE**：`docs/audits/2026-08-22-r2-official-evidence/r3_evaluation_h24.json`
  （窗口 2023-06-01..2024-03-29，19 符号 4h 面板，1830 bars/symbol）。每条
  `results[i].certification_reasons` 与 `certified`：

| hypothesis | certified | 关键 reasons（真实数字） |
| --- | --- | --- |
| W2A-MR-RANG | false | CI_BELOW_THRESHOLD:-655.51；INSUFFICIENT_SAMPLE:10；NEGATIVE_NET_EDGE |
| W2A-MR-RANG-L | false | CI_BELOW_THRESHOLD:-781.17；INSUFFICIENT_SAMPLE:6；NEGATIVE_NET_EDGE |
| W2A-MR-RANG-S | false | INSUFFICIENT_SAMPLE:4（CI 32bps，但 n=4） |
| W2A-MR-TREND | false | CI_BELOW_THRESHOLD:-492.05；NEGATIVE_NET_EDGE（n=102） |
| W2A-MR-TREND-L | false | CI_BELOW_THRESHOLD:-66.57；INSUFFICIENT_SAMPLE:22 |
| W2A-MR-TREND-S | false | CI_BELOW_THRESHOLD:-683.46；NEGATIVE_NET_EDGE |
| W2A-MR-HVOL | false | CI_BELOW_THRESHOLD:-932.70；INSUFFICIENT_SAMPLE:4；NEGATIVE_NET_EDGE |
| W2A-MR-HVOL-L | false | INSUFFICIENT_SAMPLE:1 |
| W2A-MR-HVOL-S | false | CI_BELOW_THRESHOLD:-871.01；INSUFFICIENT_SAMPLE:3；NEGATIVE_NET_EDGE |

- **INFERENCE**：三类阻断全部是**真实统计事实**——(a) CI 下界远低于 22bps
  （最差 -932bps），(b) OOS 样本不足 50（最少 1，最多 102 但该组 CI 为负），
  (c) 净边缘为负。没有任何一个假设同时满足「CI 下界≥22bps + 样本≥50 + 正净边缘」。

### 1.2 认证 gate 的源码实现（确认非 bug）

- **SOURCE EVIDENCE**：`layer7_evolution/alpha/evidence_pipeline.py::_edge_stats`
  ```
  if len(returns_bps) < min_samples: return {..., "certified": False}
  edge = mean - cost_bps
  ci = {"low": edge - 1.96*se, "high": edge + 1.96*se}
  certified = ci["low"] >= min_edge_bps
  ```
- **SOURCE EVIDENCE**：`layer7_evolution/alpha/strategy_candidate.py::certify_candidate`
  （min_net_ci_low_bps=22 + min_samples=50 + positive net edge）。
- **HUMAN JUDGMENT**：gate 实现与 22bps/50 契约一致，无放宽、无绕过。CERTIFIED_
  CANDIDATE = NONE 是 gate 对真实数据的正确输出，不是缺陷。

## 2. 如果存在候选，卡在哪个 gate？（第 2 问）

生产路径有**两层 gate**，任一不满足即阻断：

1. **研究层**：`candidate_from_research`（min_samples=50）→ `certify_candidate`
   （22bps + 50 + 正净边缘）→ `AlphaEvidence.certified = ci_low >= 22bps`。
2. **生产层**：`candidate_authorization_checks`（`measured_edge_valid =
   candidate.certified`；`measured_edge_ge_min = certified and ci_low >= 22`）→
   `candidate_mainline_blocks_execution`（`authorization_verdict != "READY"` 即阻断）。

- **SOURCE EVIDENCE**：`application/candidate_lifecycle.py::candidate_mainline_
  blocks_execution`：「Execution is blocked whenever first-order authorization is
  not READY, in EVERY mode... NO-CANDIDATE -> NO-INTENT -> NO-ORDER -> NO-POSITION。」

**当前实际阻断点**：`FirstOrderCandidate.certified == False`（因 R3 无 certified
假设），导致 `measured_edge_valid=False` → authorization 非 READY → 阻断。这是一个
**真实的数据条件阻断**，位置明确、证据充分、无隐藏原因。

## 3. 还需要什么真实数据/研究证据？（第 3 问）

- **HUMAN JUDGMENT / RECOMMENDATION（不放宽任何 gate）**：需要一个假设，其在
  OOS 上满足：
  - `sample_count >= 50`（OOS 样本）
  - `net_edge_bps > 0`（扣除 venue-verified 成本后正净边缘）
  - `net CI lower >= 22bps`（22bps = 17 TCA + 5 统计缓冲，作用于净 CI 下界）
- 不要求更少样本、更低 CI、正向偏差估计，也不允许把 in-sample 边缘当 OOS 边缘。
  当前 19 符号 4h 面板（2023-06-01..2024-03-29）没有产生这样的假设，意味着需要
  新的数据、新的假设空间或更长/更宽的样本，属于研究问题，不是工程问题。

## 4. candidate_from_research → certify_candidate → StrategyEngine.decide → TradeIntent 真实调用链（第 4 问）

- **FACT（调用链已核验，无隐藏旁路）**：
  ```
  candidate_from_research(ResearchResult) -> StrategyCandidate (min 50 samples)
  certify_candidate(StrategyCandidate) -> (22bps + 50 + positive net)
  StrategyIntentResolver.resolve(FirstOrderCandidate certified) ->
      StrategyCandidate -> evaluate_strategy_authority -> StrategyEngine.decide
  StrategyEngine.decide -> certification_status=="certified" + CI>=22 + samples>=50
      + confidence>=0.5 + regime/horizon/evidence scope 匹配 + net edge>0 + sizing
  strategy_decision_to_intent(StrategyDecision) -> TradeIntent (alpha_ref/signal_ref/strategy_source)
  ```
- **INFERENCE（无隐藏旁路）**：`LegacyPortfolioDecisionAdapter` 是显式
  LEGACY_UNVALIDATED（certification_status=None → StrategyEngine 必拒），
  `pilot/harness.py` 明确不 import StrategyEngine。**没有一条隐藏路径能让未经
  认证的意图绕过认证门进入 OMS。**
- **GOVERNANCE DEBT（不影响闭环）**：`FirstOrderCandidate` 与 `StrategyCandidate`
  是重复 DTO，`StrategyIntentResolver` 逐字段手工转换。转换逻辑正确，仅长期维护
  有漂移风险，不阻塞 closure。

## 5. 真实 Alpha TradeIntent 能否进入 HITL→OMS→Reconciliation→Outcome→Attribution→Evolution？（第 5 问）

- **SOURCE EVIDENCE**：`application/trade_service.py::trade`（Skip 376 起）：
  `StrategyIntentResolver.resolve` → `evaluate_intent_venue_gate` → dry_run/risk →
  `proposal`（HITL approval）→ `confirm_and_execute` → OMS → `register_open_from_fill`
  → `_record_fill`（ledger）。
- **INFERENCE**：一旦 `resolved` 非 None（即有 certified candidate 且
  StrategyEngine 通过），TradeIntent 会沿既有 HITL→OMS→Reconciliation→Outcome 链
  前进；该链已被 Pilot round-trip 在「执行面」验证。**结论：执行链已就绪，缺的
  只是上游的 certified candidate。**

## 6. Pilot/HUMAN 不能作为 Alpha closure 证据（第 6 问）

- **SOURCE EVIDENCE**：`pilot/harness.py` 用 `TradeIntent(IntentSource.HUMAN)`，
  且「NEVER imports TradeService / StrategyEngine / candidate selection /
  certification」。
- **SOURCE EVIDENCE**：`layer7_evolution/alpha/trade_attribution.py::compute_
  trade_attribution` 的 `is_strategy_alpha = not is_operational`；pilot 记为
  operational，`is_strategy_alpha=False`，**不进 alpha 归因**。
- **HUMAN JUDGMENT**：确认 Pilot/HUMAN 意图在机制上被排除在 alpha evidence 之外，
  不能作为 Alpha closure 证据。这是正确的隔离。

## 7. 首个真实 Alpha Outcome 进入 Attribution/Evolution 后，是否有可执行治理路径？（第 7 问）

- **SOURCE EVIDENCE**：`layer7_evolution/alpha/attribution.py::build_alpha_
  attribution`（只读聚合 win-rate/pnl）→ `runtime_factory.py::_runtime_for`
  （读 live_alpha/paper_alpha + AlphaTraceResolver）→ `build_alpha_health`
  → `learning_driver.py::run_learning_loop_driver` → `run_learning_loop_triggers`
  → advisory「HUMAN ACTION REQUIRED」→ 人工 suspend/retire/revalidate/retrain。
- **INFERENCE**：后续治理路径**真实存在且可执行**（有真实调用者、真实 ledger、
  真实人工动作入口），但 Evolution→Candidate 是**人工门控**（符合 ADR-0303/0307），
  不是自动晋升。**结论：闭环机制已具备，只等真实输入。**

## 8. 问题分类（第 8 问）

| 分类 | 条目 | 是否阻塞 closure |
| --- | --- | --- |
| BLOCKER | 无 | — |
| READINESS GAP | R3 无 certified hypothesis（研究/数据条件）；production trade 路径的 `evidence_provider` 未被任何调用者注入（P0-B 未激活） | 是（外部条件） |
| GOVERNANCE DEBT | candidate 双 DTO（FirstOrderCandidate/StrategyCandidate）；strategy_source 松散 dict；幂等/并发规则散点 | 否 |
| KEEP | 整个 Frozen Zone、逐笔 HITL、22bps/50/confidence gate、Pilot 隔离 | 否 |
| REJECT | 放宽任何 gate；把 Pilot/HUMAN 当 alpha evidence；为闭环而合并安全边界 | 否 |

## 9. 关键 wiring 发现（重点，第 2/8 问补充）

- **SOURCE EVIDENCE**：`TradeService.trade` 的 `evidence_provider` 参数
  （`trade_service.py:244`），在全部生产调用者中**均未传入**：
  - `api/app.py:875` `service.trade(body.symbol, auto_confirm=..., dry_run=..., horizon=...)` —— 无 evidence_provider
  - `cli/trade.py:102` `service.trade(args.symbol, ..., profile=..., progress=...)` —— 无 evidence_provider
  - `p0_demo_e2e.py:159` / `native_soak_trade.py:94` —— 无 evidence_provider
- **SOURCE EVIDENCE**：`trade_service.py:299` `evidence_lookup = evidence_provider
  or (lambda _symbol: None)`；`candidate_lifecycle.py::candidate_from_opportunity_
  and_evidence(opportunity, None, ...)` 返回 `certified=False, ci_low_bps=-inf`。
- **INFERENCE**：因此 `FirstOrderCandidate.certified` 在当前生产 trade 路径中**恒为
  False**，即使 R3 出现 certified hypothesis，也必须先通过 P0-B 把真实 evidence
  provider 注入 trade 路径，否则认证门仍会阻断。**这是「接线未激活」的 READINESS
  GAP，不是 correctness bug**（缺失时正确 fail-closed）。当前因 R3 无 candidate，
  此点尚无实际影响。

## 10. 最终结论

```text
ALPHA_CLOSURE_STATUS =
  NOT_CLOSED

CERTIFIED_CANDIDATE_READINESS =
  NOT_READY

FIRST_ALPHA_MAINNET_READINESS =
  NOT_READY

BLOCKERS =
  NONE

EXTERNAL_CONDITIONS =
  1. 一个满足 >=50 OOS samples + positive net edge + net CI lower >= 22bps
     （venue-verified cost）的假设（当前 R3 全部不满足）
  2. P0-B：把真实 evidence provider 注入 production trade 路径
     （当前 TradeService.trade 的 evidence_provider 无调用者注入）

GOVERNANCE_DEBT =
  candidate 双 DTO（FirstOrderCandidate / StrategyCandidate）
  strategy_source 松散 dict
  evidence_provider 接线 seam 未激活（P0-B）

IMMEDIATE_CODE_CHANGE =
  NONE
```

## 11. 合规声明与结束条件

本审计未修改 production code / config / contracts；未降低 22bps、50 samples、
confidence 或任何 gate；未伪造/合成/回填 Alpha 证据；未把 HUMAN/Pilot intent 当作
Alpha evidence；未修改 Frozen Zone、HITL、OMS、Reconciliation、Ledger、Evidence、
REAL_TRADING_ELIGIBLE、CERTIFIED_CANDIDATE 或 R3 语义；未创建 Wave/Sprint/backlog/
issue/PR；未因架构债制造 refactor。

结论：距离首个 CERTIFIED_CANDIDATE 缺的是**真实研究/数据条件**（一个通过
22bps+50+正净边缘的假设）与**P0-B evidence-provider 激活**，不是代码。当前 Mainline
收口状态不变，`IMMEDIATE_CODE_CHANGE = NONE`。

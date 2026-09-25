# SigForge Production Alpha — P0 Implementation Roadmap

> **Status:** DRAFT — 等待审阅批准后进入 implementation。本文件不授权任何代码修改 / 配置修改 / 交易动作。
> **Date:** 2026-08-11
> **Base:** 接管审计 [2026-08-11-production-alpha-architecture-takeover.md](../audits/2026-08-11-production-alpha-architecture-takeover.md)
> **Scope:** 仅 P0-A → P0-H。P1/P2 一律不进入。

---

## 1. 执行原则

1. **Capability-first**：每个 Capability 独立完成 `Implement → Targeted Tests → Evidence → Diff/Frozen-Zone Review → Commit`，再进入下一个。
2. **Frozen Zone 零接触**：L5 / RiskGuard / SafetyGate / HITL / OMS / Submission Ledger / Truth / Recovery / Reconciliation / Binance adapter safety boundary 一律不改。必须改时 STOP 报告。
3. **Gate 只增不减**：不得关闭 safety flag、放宽 capital limit、开启 auto-confirm、绕过 HITL/authority、虚构 edge、把 force-open 接入 production、把 DEMO 样本当 alpha evidence。
4. **实测 edge 唯一来源**：`expected_edge_bps` 只能来自真实 OOS / S27 closure evidence；禁止 confidence/probability/IC/factor score 换算。
5. **证据优先**：每个 Capability 产出可复现 evidence（命令/结果/pass-fail/证据路径），失败先定位根因，不顺手改到绿。
6. **commit 粒度 = capability**：清晰语义前缀；每个 capability 独立 commit；最终 push 前核对全链。
7. **不自动进入 MAINNET**：最终停在 `READY FOR HUMAN AUTHORIZATION`，只有用户明确授权才执行首单。

---

## 2. P0 依赖 DAG（实施顺序）

```text
P0-A Measured Edge
   ↓
P0-B Alpha Runtime + Authority      （先落 Wave K 未提交代码，再激活）
   ↓                                （P0-E 契约与 B/C/D 并行设计，实施在后）
P0-C Universe → Ranking → Candidate
   ↓
P0-D Decision Fusion + Risk-based Sizing
   ↓
P0-E Provenance Contract（收口 B/C/D 的字段）
   ↓
P0-F DEMO Real-Decision E2E
   ↓
P0-G Attribution / Learning Evidence
   ↓
P0-H MAINNET Preflight
   ↓
Final Human Authorization → First MAINNET Order
```

---

## 3. Capability 明细

### P0-A Measured Edge

**Objective**：选择 1 个真实 hypothesis，产出可验证的实测 edge。

**选择标准（候选）**：

- 候选 1：`ob_alpha_v1`（orderbook 静态因子，已有 `factor_panel` 数据轨道：`data/orderbook_timeseries.db`、`factor_panel_phase13.db`、`layer2_factor/orderbook.py`）。
- 候选 2：技术/衍生品动量（`universe_momentum` profile 权重已存在，`return_7d/volatility_20d/volume_ratio/funding_zscore`）。
- 选择要求：数据充足（≥ 最小样本）、IC 与 walk-forward OOS 可跑、S27 closure 可闭合、edge 可解释。

**实施步骤（TDD）**：

1. RED：测试 `measured edge 只能来自 alpha_validation(measurement_source=measured)`；confidence/probability/IC/factor score 输入必须被拒。
2. 跑现有 `alpha validate` / `experiment` / `claim` 链，或补最小缺口（如 walk-forward OOS 输出标准化）。
3. GREEN：实现 edge 回填入口（`resolve_measured_edge`），`production_provider` 消费。
4. 证据：`alpha-produce` 输出带 edge 的 signal；S26/S27 记录；OOS 报告。
5. Commit：`feat(alpha): measured edge production`。

**Gate**：治理——H1 live + S27 closure + measured edge ≥ `min_edge_bps`；authority readiness `edge_provenance=real_validated`。

### P0-B Alpha Runtime + Authority

**Objective**：激活 provider→registry→resolver→authority→gate，先 SHADOW 后 ENHANCE（人工批准）。

**前置**：先独立 commit 未提交 Wave K（authority 三文件 + runtime_factory/decision_pipeline diff + 5 个测试），跑通 `test_alpha_authority*.py`。

**实施步骤**：

1. RED：`evaluate_authority_from_resolved` 覆盖测试（当前无）；fail-closed 矩阵测试。
2. 激活：small_live profile 开启 `alpha_runtime_enabled`（先 shadow）；确认 resolver fail-closed 语义不变。
3. 治理：人工批准 CLI（`alpha authority approve`）→ ENHANCE_ACTIVE → `bind_authority_to_intent`。
4. 证据：shadow 运行日志（eligible/rejected）；authority 状态报告。
5. Commit：`feat(alpha): activate production alpha runtime (shadow)` + `feat(alpha): authority enhance approval`（可分两个 commit）。

**Gate**：ENHANCE_ACTIVE 必须 registry=live + 实测 edge + 人工批准；默认 audit_only 不变。

### P0-C Universe → Ranking → Candidate

**Objective**：全市场扫描 → 过滤 → 排名 → 候选；首笔单标的也必须有全市场依据。

**实施步骤**：

1. 补齐 `apply_universe_filters`（`min_listing_days` 等）；过滤结果含 volume/liquidity/（可行时 funding/OI/spread/vol）。
2. `opportunity_selector.py`：复用 universe + factor panel + rank，输出 `CandidateOpportunity[]`。
3. 候选写入分析 state / intent 字段（candidate_rank/selection_reason/universe_provenance）。
4. 测试：`test_universe_filters_min_listing_days.py`、`test_opportunity_selection_e2e.py`。
5. 证据：一次全市场扫描 candidates 快照（BTC/USDT 在其中 rank + 入选/落选原因）。
6. Commit：`feat(alpha): universe-to-candidate selection`。

**Gate**：首笔 live 前置——`candidate_rank` 必填；universe 扫描新鲜度。

### P0-D Decision Fusion + Risk-based Sizing

**Objective**：方向 = alpha+forecast+regime+risk+rank；仓位 = edge+vol+risk budget+hard cap，经 PortfolioEngine。

**实施步骤**：

1. `fusion_decision(...)`：输出 direction/confidence/direction_reason（LONG/SHORT/FLAT）。
2. `sizing_rule(...)`：输出 size_pct/method/rationale（risk_budget/volatility/edge/hard_cap）。
3. PortfolioEngine 保持不变（FROZEN），仅在意图侧记录 rationale。
4. 测试：`test_decision_fusion.py`、`test_sizing_rationale_contract.py`；回归 `test_risk_guard*`/`test_pew*`。
5. 证据：一次 analyze 输出完整 fusion + sizing rationale；PortfolioEngine 一致。
6. Commit：`feat(alpha): decision fusion and risk-based sizing`。

**Gate**：preflight 校验 `direction_reason`/`sizing_rationale`；PortfolioEngine 唯一硬真相。

### P0-E Provenance Contract

**Objective**：TradeIntent 全字段可审计，缺关键 provenance → production gate BLOCK。

**实施步骤**：

1. 契约扩展（intent 或 `strategy_source` 子结构）：decision_id/strategy_id/hypothesis_id/alpha_ref/expected_edge_bps/regime/candidate_rank/selection_reason/direction_reason/sizing_rationale/data_provenance/model_version。
2. `build_provenance` + `validate_provenance`（缺失即 fail）。
3. ledger 投影保持：TRADE_INTENT payload 全字段；OUTCOME 携带 alpha_ref/decision_id。
4. 测试：`test_provenance_contract.py`、`test_alpha_traceability_hardening.py` 回归。
5. Commit：`feat(alpha): tradeintent provenance contract`。

**Gate**：validate_provenance 失败 → intent 不进 L5；preflight 全字段检查。

### P0-F DEMO Real-Decision E2E

**Objective**：与 MAINNET 完全相同的决策路径在 DEMO 跑通；禁 force-open/固定 LONG/固定 size/fake alpha。

**实施步骤**：

1. `scripts/p0_demo_e2e.py`：真实决策链驱动，`force_open=False` 强制，`--require-provenance`。
2. 与 soak 并行但**严格分层**：soak force-open 样本只证明 Execution Kernel；P0-F 样本证明 Alpha Decision Chain。
3. 测试：`test_p0_demo_e2e.py`；soak 日检增加 provenance 检查项。
4. 证据：N 笔 demo 订单 trace/ledger/attribution；与 MAINNET 路径 diff 仅 venue。
5. Commit：`feat(alpha): demo real-decision e2e`。

**Gate**：DEMO E2E——N 笔全 provenance、无 force-open、attribution 可解析。

### P0-G Attribution / Learning Evidence

**Objective**：fill→live_alpha(alpha_ref)→attribution→scorecard→learning recommendation 闭环可见；保持 advisory/observe-only/dry-run。

**实施步骤**：

1. attribution coverage 报告（coverage_ratio/unmatched）。
2. learning action items 展示（H4）。
3. 测试：`test_p0_g_attribution_coverage.py`；回归 `test_learning_loop.py`、`test_alpha_outcome_closure.py`。
4. Commit：`feat(alpha): attribution coverage gate`。

**Gate**：coverage > 治理阈值；unmatched=0 或在明确允许范围；不开自动 online learning。

### P0-H MAINNET Preflight

**Objective**：扩展 preflight（只增不减），新增 alpha 决策链检查。

**实施步骤**：

1. 新增检查项（见接管审计 §8 P0-H）。
2. `admin live-preflight --alpha` 全项 PASS 证据。
3. 测试：`test_alpha_preflight.py` 逐项矩阵。
4. Commit：`feat(alpha): mainnet alpha preflight`。

**Gate**：P0-A..H + 既有 safety gates + P0-E2 全 PASS。

---

## 4. 测试策略

- 每个 Capability：targeted tests → 受影响 integration tests → Gate tests。
- 只有重大 Gate / 最终 release candidate 才运行完整 `pytest`。
- 每次记录：`command / result / pass-fail / evidence path`。
- 失败时先定位根因；如暴露架构边界问题，STOP 重新分析，不碎片化 patch。

---

## 5. 证据捕获模板

每个 Capability 完成时在 `docs/superpowers/audits/` 追加 evidence 小节：

```text
## P0-X <name> Evidence
Date / Commit / Files changed
Targeted tests: <command> → <result>
Integration tests: <command> → <result>
Gate checks: <command> → <result>
Runtime evidence: <log/db/report paths>
Frozen Zone diff: <git diff 结果，应为空或仅新增>
```

---

## 6. 风险登记 & 回滚

| 风险 | 缓解 |
| --- | --- |
| 实测 edge 证据不足（无 hypothesis 通过 OOS） | 不虚构 edge；回到 P0-A 选择其他 hypothesis 或明确报告数据缺口 |
| 激活 shadow 后 resolver 误放信号 | resolver fail-closed 语义测试先行；mode 硬绑 shadow |
| authority 误入 enhance | 人工批准唯一入口；registry=live + edge + health 全绿才可 |
| provenance 契约破坏既有 intent 消费方 | 契约向后兼容（新字段可选 + validate 只作用于 production 路径） |
| DEMO 样本被误当 alpha evidence | 严格分层：P0-F 样本必须带 alpha_ref；soak force-open 样本单独标注 |
| Frozen Zone 意外接触 | 每个 capability 开始前固化清单；diff 检查；违规即 STOP |
| 回滚 | 每 capability 独立 commit → `git revert` 粒度到 capability；新字段默认关闭不影响旧路径 |

---

## 7. 最终 Gate 清单（首笔 MAINNET 前）

```text
[ ] P0-A measured edge PASS（H1 live + S27 closure + edge ≥ min）
[ ] P0-B alpha runtime + authority PASS（shadow 已验证；enhance 人工批准）
[ ] P0-C universe→candidate PASS（candidate_rank/selection_reason 全字段）
[ ] P0-D decision fusion + sizing PASS（direction_reason/sizing_rationale 全字段）
[ ] P0-E provenance contract PASS（validate_provenance 通过）
[ ] P0-F demo real-decision E2E PASS（N 笔，无 force-open）
[ ] P0-G attribution coverage PASS（coverage > 阈值，unmatched 合规）
[ ] P0-H mainnet preflight PASS（alpha 检查项全绿）
[ ] 既有 safety gates PASS（18 项 flags + risk_rule_limits + capital band + HITL）
[ ] P0-E2 PASS（重启/S3 钻完成）
[ ] 用户显式授权
```

## 8. FIRST LIVE ORDER CANDIDATE 输出模板（最终交付）

```text
FIRST LIVE ORDER CANDIDATE
symbol: <from universe candidate>
direction: <LONG/SHORT>
entry: <market/limit + price>
size: <size_pct_equity>
notional: <USDT>
stop: <SL%>
take_profit: <TP%>

alpha_ref: <...>
hypothesis_id: <...>
strategy_id: <...>
decision_id: <...>
measured_edge_bps: <...>
regime: <...>
candidate_rank: <...>

selection_reason: <...>
direction_reason: <...>
sizing_rationale: <...>

all gates: PASS / FAIL
MAINNET: READY / BLOCKED
```

---

## 9. Definition of Done（P0 全部完成）

1. P0-A..H 各独立 commit 且 evidence 齐全。
2. Frozen Zone diff 为零（仅新增，无语义修改）。
3. 最终 Gate tests + 必要完整回归通过。
4. 无凭据泄漏（gitleaks 本地检查）；无 DEMO→MAINNET 越界；无 force-open production path。
5. 最终架构/evidence/gate 报告落盘。
6. feature branch push +（如仓库策略允许）Draft PR；不自动 merge master。
7. 停在 `READY FOR HUMAN AUTHORIZATION`，等待用户明确授权。

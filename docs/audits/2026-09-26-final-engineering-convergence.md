# SigForge — Final Engineering Convergence

> **Type:** Engineering convergence record（本轮实现 + 定向验证；最终总审计）
> **Round:** 2026-09-26 · `FINAL ENGINEERING CONVERGENCE`
> **HEAD:** `696d69c`（本轮起点）→ `880ab87` → `e7126fd`（本轮结束）
> **branch:** `master` · **push:** NOT AUTHORIZED
> **Language:** 简体中文 · 标记 FACT / VERIFIED / FIXED / PRE-EXISTING / HUMAN GATE

## 1. Baseline（本轮只读实测，未假设）

```text
FACT HEAD = 696d69cbba856c574ba0b635d6b3ac327cbdf764（起点）· branch master · origin ahead 31 / behind 0
FACT staged = 空（起点）· 8 项既有 untracked（.codex/ · 5 份会话产出 audit/governance · r7 declaration · rcs-15a corpus）
FACT Frozen Zone（layer5_execution · core/secrets · core/config/binance_env.py · application/live_preflight.py ·
     config/small_live · config/soak_demo）= ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority =
     {"kind":"production_strategy_registry","version":1,"records":[]}
FACT R8 = measurement plane：Attempt #1–#7 COMPLETE · Attempt #8 NOT EXECUTED
FACT R8 snapshot-8 MeasurementQualificationResult 582eea6febbaea71f221ef81bc122b46ac7e08c68b23c5c9d2c6b497bc78f34f
     = NOT_QUALIFIED（sample_count 8 · provenance_binding PASS · measurement_completeness PASS ·
       sample_sufficiency FAIL 8/50 · economic_edge_threshold FAIL）
FACT Candidate / EvidencePackage / Certification / Authority / StrategyDecision / TradeIntent /
     C07 / C08 生产链 = NOT REACHED（无 Candidate，无 ACTIVE Authority）
```

## 2. 事实盘点（先只读，不立即改代码）

盘点手段：`rtk rg` repository-wide 检索（`TODO` / `FIXME` / `NotImplementedError` / `placeholder` /
`legacy`）、`src/sigforge/{application,contracts,persistence,governance}` 结构与调用链、既有
producer / store / verifier、既有 governance records（constitution / roadmap / anti-drift /
KNOWN-AMBIGUITIES / FORBIDDEN-SHORTCUTS / CHANGE-LEDGER）与既有测试。

```text
FACT src/sigforge 内 TODO / FIXME / NotImplementedError = 0（不存在未实现的 canonical 分支）
FACT 既有 canonical 链路组件齐全：ResearchRun / dataset identity / ResearchResult（内容寻址 +
     确定性反向查找）/ ResearchEvidence（find_by_id + find_by_result_id）/ claim QualificationResult
     （producer·store·verifier）/ MeasurementQualification（producer·store·verifier）/ Candidate
     （formation·registry·lifecycle·provenance）/ EvidencePackage / CertificationDecision /
     ProductionStrategyAuthority / StrategyDecisionStore / C06 StrategyDecision→TradeIntent adapter /
     C07 canonical gate / C07-R provenance assembly / C08 ingress / Execution Truth（truth/*）/
     EconomicSample（economic_lifecycle · lifecycle_consumption）/ Evaluation（EvaluationLedger ·
     evaluator）/ Evolution（service · shadow_feedback · alpha_feedback_loop）
FACT 因此本轮不重建任何已存在的能力（与 docs/audits/2026-09-26-research-to-production-engineering-convergence.md
     的五个 capability 结论一致）
```

## 3. 本轮发现并修复的真实缺口（canonical producer→store→verifier 未闭合）

### GAP-1 — canonical C08 ingress 不执行 post-trade closure（FIXED）

```text
EVIDENCE src/sigforge/application/execution_handler.py::ExecutionIntentHandler.handle
     在 ensure_outcome_published 之后即返回；只有 legacy seam trade_service 调用 record_post_trade_closure
EVIDENCE src/sigforge/persistence/decision_ledger_projector.py::_STAGE_BY_EVENT_TYPE 不含 RECONCILIATION
EVIDENCE src/sigforge/application/first_strategy_round_trip.py::validate_first_strategy_round_trip 要求
     DecisionLedger RECONCILIATION 行（trace/intent/order/fill 精确匹配）+ EvaluationLedger
     strategy_outcome 行（intent/candidate/strategy/order/fill 匹配）
CONSEQUENCE 生产链（StrategyDecision → TradeIntent → C07/C08 → venue fill）即使成功也无法产出闭合工件
     ⇒ FirstStrategyRoundTripEvidence 在 canonical runtime 上永远无法 PASS
FIX 880ab87：ExecutionIntentHandler 在成功执行后调用既有 canonical writer record_post_trade_closure
     （不新增第二套实现）；工厂四处 wiring 传入既有 evaluation_ledger 与 data_dir；未配置 ledger
     目的地时保持不写（不产生多余目录）
TEST tests/test_c08_execution_governance.py 新增 2 个用例
```

### GAP-2 — canonical human-confirm 入口不闭合 round trip，且 closure 非幂等（FIXED）

```text
EVIDENCE src/sigforge/application/confirm_outcome.py::confirm_and_ensure_outcome 是 sf trade-confirm
     与 API 的通用确认入口，成功后仅发布 OUTCOME，不写 RECONCILIATION / strategy_outcome
EVIDENCE live/testnet 的 OPEN 类 intent 属强制 HITL（production_auto_confirm_forbidden），
     canonical 真实 round trip 走 confirm 入口而非 ingress 的 auto 分支
CONSEQUENCE 人类确认的真实执行同样无法产出 Evaluation 侧闭合工件；两处入口若都写入会产生重复
     strategy_outcome 行，破坏 Evaluation ledger 的 exact-one 语义
FIX e7126fd：
     (a) record_post_trade_closure 按 (correlation_id, order_id) 幂等（与 ensure_outcome_published
         对 OUTCOME 的既有幂等语义同构；命中已存在 RECONCILIATION 行时返回 ALREADY_RECORDED）
     (b) confirm_and_ensure_outcome 在确认成功后调用同一 writer（PEW 开/关都记录；仅当调用方持有
         evaluation ledger 或 data_dir 时才写，避免凭空创建相对 data/ 目录）
     (c) canonical C06 intent 无 strategy_source，closure payload 的 candidate 身份回退到 canonical
         DecisionProvenance.candidate_id（legacy carrier 优先，既有 caller payload 不变）
TEST tests/test_pew1_outcome_wiring.py 新增用例（确认路径产生且仅产生 1 条 RECONCILIATION /
     1 条 strategy_outcome；重复调用 ALREADY_RECORDED 且不新增行）
```

## 4. 本轮确认“不需要新增工程”的枚举项（避免过度开发）

```text
VERIFIED Research → ResearchResult：ResearchRun store / dataset identity / validation trace /
     producer provenance / 内容寻址 identity / find_by_id + find_by_run_and_trace 反向查找 /
     BLOCKED 结果不可持久化
VERIFIED ResearchResult → ResearchEvidence：find_by_id + find_by_result_id 双向绑定；identity 由字节
     重算，无 filename / timestamp / heuristic 身份
VERIFIED Qualification 双平面严格分离：claim QualificationResult（CLAIMED + 四 criterion 全 PASS）
     与 MeasurementQualificationResult 是两种 contract；form_candidate 只接受前者
VERIFIED Candidate → EvidencePackage → Certification：既有 producer/校验（candidate exact-one、
     fingerprint、provenance）；Certification 只到 READY / NOT_CERTIFIED
VERIFIED Authority / StrategyDecision 基础设施：authority_id / certification+candidate+definition 绑定 /
     granted_by / valid_from / valid_until / status；StrategyDecisionStore append-only + 反向 provenance
     resolver + read-after-write 经 C06 adapter 复核；registry 仍为空
VERIFIED StrategyDecision → TradeIntent → C07 → C07-R → C08：唯一 canonical adapter + canonical gate +
     provenance assembly；Frozen Zone 未改动
VERIFIED Execution Truth / EconomicSample / Evaluation / Evolution 实现存在（truth/* 的 order·fill·
     position·flatness·reconciliation；economic_lifecycle 的 COMPLETE/FAIL/EXCLUDE/INVALID 语义与
     net_bps 1e-6 ROUND_HALF_EVEN；EvaluationLedger；EvolutionService + shadow/alpha feedback）
NOT ENGINEERED（保持现状，有明确理由）：
     · production 侧「fills → EconomicSample」批量物化入口不存在，但 measurement plane 已由 futures
       measurement / bootstrap measurement runtime 承担真实成交 → EconomicSample 物化；另建生产侧采样
       入口会构成第二套证据链（违反唯一 canonical chain），故不做
     · live 路径的 STRATEGY_DECISION / TRADE_INTENT 账本投影（legacy carrier 仅在 analyze 路径写入）
       当前无消费者，且 canonical 追溯由 intent.decision_provenance + strategy_decision_store 承担；
       不做推测性补写
     · AMB-002（CLOSED research line 无机器强制）与 AMB-003（TradeIntent 无 timeframe）在
       KNOWN-AMBIGUITIES 中已将 Owner 标为 Human Gate，本轮不越权
```

## 5. 定向验证（本轮实际执行）

```text
FIXED-GAP-1  tests/test_c08_execution_governance.py · test_post_trade_closure.py ·
             test_first_strategy_round_trip_e2e.py · test_first_strategy_round_trip_evidence.py ·
             test_experiment_closure.py · test_experiment0_e2e_and_isolation.py = 34 passed
FIXED-GAP-2  test_pew1_outcome_wiring.py · test_post_trade_closure.py · test_c08_execution_governance.py ·
             test_first_strategy_round_trip_e2e.py · test_first_strategy_round_trip_evidence.py ·
             test_experiment_closure.py · test_approval_expired.py · test_outcome_lifecycle.py ·
             test_wp08f_f5_soak_cleanup.py = 61 passed
REGRESSION   tests/integration + test_demo_factory + test_dry_run_factory + test_mainline_seam_failclosed
             + test_decision_integration + test_execution_m1_integration = 44 passed
REGRESSION   tests/governance = 133 passed
STATIC       每个 commit 前：compileall（改动文件）+ git diff --check（clean）+ Frozen Zone diff（0）
             （本仓库未安装 ruff、亦无 ruff 配置 ⇒ ruff = NOT AVAILABLE，未伪造结果）
GOVERNANCE   python -m sigforge.governance check：architecture_boundary / bootstrap_measurement /
             config_invariant / coverage_enforcement / dead_code_report / frozen_zone_integrity /
             futures_measurement / security_boundary / trend_report = PASS；governance_state = PENDING
             （p5 chain FAIL_CLOSED，missing days 2026-08-31..09-03 ⇒ Human Gate，非工程缺陷）
```

## 6. 最终 full pytest（诚实结论）

```text
RUN-1  7158 passed · 22 failed · 13 skipped · 3 deselected in 2187.34s（GAP-1 修复后）
RUN-2  7159 passed · 22 failed · 13 skipped · 3 deselected in 2064.33s（GAP-2 修复后）
FACT RUN-1 → RUN-2：passed +1（本轮新增用例）· 失败集合逐条完全相同（0 new failure，0 newly fixed）
```

22 个失败**全部为 pre-existing / 环境相关**，与本轮改动无关；判定证据：在 parent commit `696d69c`
建立只读 worktree 复跑同一批用例（该 worktree 用后即 remove，未改动主仓库）。

```text
PRE-EXISTING（19 项，在 696d69c 上同样失败）：
  tests/test_alpha_evaluation.py::test_window_filtering
  tests/test_alpha_validation_pipeline.py::test_outcome_records_feed_alpha_decision_and_bandit
  tests/test_decision_ledger.py::test_trade_decision_projection_links_prediction_intent_and_order
  tests/test_experiment0_cli.py（4 项）· tests/test_experiment0_generic_confirm_block.py（1 项）
  tests/test_hourly_research_cycle.py（6 项）· tests/test_live_startup_truth_risk.py（1 项）
  tests/test_p5_continuity.py::test_init_anchors_chain_on_real_evidence
  tests/test_production_evidence_wiring.py（3 项）
ENVIRONMENT-DEPENDENT（3 项，在干净 tree 上通过，仅因本机 gitignored 状态失败）：
  tests/test_binance_env.py::test_mainnet_provider_supports_legacy_source
      ← 主仓库 .env 定义 BINANCE_MAINNET_API_KEY，provider 按显式 mainnet 源解析
  tests/test_futures_preflight.py::test_offline_preflight_is_fail_closed_everywhere
      ← 主仓库 data/ 内 R8 期间累积的 arrival-BBO 覆盖使 coverage 不再 INSUFFICIENT
        （上一轮 audit 已记录为 known pre-existing）
  tests/test_wave2a.py::test_load_panel_bars_real
      ← 依赖 gitignored 本地 Phase-13 panel DB（1012 bars > 断言上界 850；干净 tree 直接 skip）
FACT 本轮未为这些失败修改任何无关代码
```

## 7. 终态

```text
FACT Frozen Zone = ZERO-DIFF · git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE（未修改任何 readiness 语义）
FACT Production Strategy Authority registry = {"records": []}（未授予 ACTIVE）
FACT R8：Attempt #8 = NOT EXECUTED（本轮无 reserve / 无 submit / 无 order 端点调用 / 无资金动作）
FACT measurement plane 历史事实未改动：EconomicSample 无 mutation · snapshot-8 仍 NOT_QUALIFIED
FACT 本轮未创建任何 Candidate / EvidencePackage / CertificationDecision / Authority /
     StrategyDecision / TradeIntent / C07 / C08 / 真实订单
FACT 本轮未修改任何治理语义、未新增 governance closure、未伪造 approval / decision_id / approved_at
```

## 8. Engineering readiness 与剩余 Human Gate

```text
ENGINEERING READY（本轮实测）
  Research · ResearchResult · ResearchEvidence · Qualification（双平面）· Candidate ·
  EvidencePackage · Certification · Production Authority · StrategyDecision · TradeIntent ·
  C07 · C07-R · C08 · Execution · Execution Truth · EconomicSample · Evaluation · Evolution

HUMAN GATE PENDING（只列真实存在的）
  1) MEASUREMENT → CANDIDATE boundary authorization（Q1–Q6 决策包已备：docs/governance/
     2026-09-26-measurement-to-candidate-boundary-decision-package.md）
  2) RESUME R8 FROM ATTEMPT #8（真实资金 measurement 授权；当前 NOT EXECUTED）
  3) CERTIFICATION APPROVAL（Certification 仅到 READY / NOT_CERTIFIED）
  4) PRODUCTION STRATEGY AUTHORITY GRANT（registry 保持空）
  5) 真实 Mainnet 资金 / 执行授权（REAL_TRADING_ELIGIBLE 的治理开启路径）
  6) P5 continuity 治理链（governance_state PENDING：需人类批准的 day-0 chain）

REMAINING KNOWN BLOCKERS（工程侧无阻塞；均为事实 / 治理）
  · R8 valid sample 8/50 · aggregate_net_bps −10.623172 < 0 ⇒ NOT_QUALIFIED（事实，不得修改）
  · measurement-only qualification 不能进入 Candidate（未授权，fail-closed 正确）
  · 22 项 full-pytest 失败全部 pre-existing / 环境相关（见 §6）
```

## 9. Commit sequence（本轮）

```text
880ab87  feat(execution): close the canonical round trip on the C08 ingress
e7126fd  feat(execution): close the round trip on the canonical confirm entry
（本记录文档随其自身 commit 追加；未 push）
```

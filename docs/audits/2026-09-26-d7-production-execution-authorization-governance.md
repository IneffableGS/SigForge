# D7 — Production Execution Authorization 治理核验

> **Type:** Governance fact-finding + Human Decision Worksheet（READ-ONLY）
> **Date (UTC):** 2026-09-26 · **HEAD:** `1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07` · branch `master`
> **Inputs:** `docs/audits/2026-09-26-production-human-decision-pack-v1.md`（D1–D16）·
> `docs/audits/2026-09-26-strategy-driven-production-human-gate.md`（E-1…E-14 / E-B1…E-B5）
> **Labels:** FACT / UNKNOWN / OPTION / CONSEQUENCE（anti-drift protocol）
> **本轮性质:** READ-ONLY；不实现 D7、不实现 E-7、不创建 Production Execution Authorization、
> 不修改 REAL_TRADING_ELIGIBLE、不创建 StrategyDecision / TradeIntent / Authority、
> 不下任何真实订单、不 commit、不 push。唯一写入 = 本文件。
> **D7 状态 = APPROVED — GOVERNANCE SEMANTICS CLOSED**
> （canonical decision artifact：`docs/governance/2026-09-26-production-execution-authorization-decision.md`，
> decision_id = `HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001`）
> **实现状态仍为：ProductionExecutionAuthorization = NOT IMPLEMENTED / NOT CREATED**

---

## 1. Baseline

```text
FACT HEAD = 1ea5e22cb5bcd813b79db26f0e76b7d6f82b2a07 · master · origin/master ahead 34 / behind 0
FACT staged = 空 · untracked = 12 项（含 .codex/ 与历次 audit / governance 文档；本轮新增 1 项 = 本文件）
FACT 本轮 git 变更（tracked）= 0
FACT Frozen Zone（src/sigforge/layer5_execution · src/sigforge/core/secrets ·
     src/sigforge/core/config/binance_env.py · src/sigforge/application/live_preflight.py ·
     config/small_live · config/soak_demo）= ZERO-DIFF
FACT git diff --check = clean
FACT REAL_TRADING_ELIGIBLE = FALSE
FACT Production Strategy Authority registry = config/production/strategy_registry.json
     = {"kind":"production_strategy_registry","version":1,"records":[]}
FACT Candidate = 0（registry 无 record）· Certification = 0 · StrategyDecision = 0 ·
     TradeIntent = 0（无生产 intent 产生）· C07 / C08 = 就绪但未进入 production 执行
FACT R8 #8 = NOT EXECUTED · Attempt #1–#7 = COMPLETE · valid EconomicSample = 8 / 50 ·
     aggregate_net_bps = −10.623172 · MeasurementQualificationResult = NOT_QUALIFIED
FACT Decision Record 现状（本文件 §1 核验）：
     D1–D6 = 已有事实与治理分析（见 production-human-decision-pack-v1）
     D8 = 人类已给出语义方向「Composite Derived Execution Eligibility」
          （来源：本轮 Human 指令；仓库内**尚无**对应 governance artifact 记录该批准
           ⇒ per anti-drift，本文件只记录「人类指令已给出语义方向」，不主张存在批准工件）
     D7 = APPROVED — GOVERNANCE SEMANTICS CLOSED
          （decision_id = HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001；
           实现 = NOT IMPLEMENTED；本文件 §14 记录终态）
     D9–D16 = PENDING
```

---

## 2. Existing authorization inventory（现有「authorization」类语义清点）

### 2.1 Source-of-truth 检索结果（repository-wide）

```text
FACT 检索 `ProductionExecutionAuthorization` / `execution_authorization` /
     `ExecutionAuthorization`（范围 src · tests · docs/governance · scripts）= **0 命中**
     ⇒ 代码与治理文档中不存在任何名为 Production Execution Authorization 的语义
FACT 检索 `authorization_id` = 命中 11 个文件，**全部属 measurement 平面**：
     application/bootstrap_fill_adapter.py · application/bootstrap_measurement.py ·
     application/bootstrap_measurement_service.py · application/bootstrap_measurement_store.py ·
     application/futures_declaration_measurement.py · application/futures_measurement_attempt_store.py ·
     application/futures_measurement_evidence.py · application/futures_measurement_lifecycle.py ·
     application/futures_preflight.py · cli/bootstrap_measurement.py ·
     contracts/bootstrap_measurement.py
FACT 检索 `authorization` 于 contracts/intent.py（TradeIntent）· production_canonical_gate.py（C07）·
     cross_state_invariant.py = **0 命中**
     ⇒ TradeIntent 不携带 authorization_id；C07 不校验 authorization；
       跨状态不变量不引用 authorization
```

### 2.2 四种「authorization 形状」的东西（必须分开）

| 对象 | 当前是否存在 | 作用 | scope | 是否允许真实订单 |
|---|---|---|---|---|
| Measurement Authorization | **EXISTS** | 授权一次/一段 bounded 的真实 measurement（round trip） | maximum_notional · maximum_capital · symbol_allowlist · direction · window · attempt_cap · concurrency · account scope | **是**（measurement 订单；非 production strategy 订单） |
| Production Strategy Authority | **EXISTS（contract/registry）；运行态 EMPTY** | 授权某个已 CERTIFIED 的 strategy version 成为「生产策略身份」 | strategy_identity + strategy_version + candidate_id + certification ref/fingerprint + evidence_fingerprint + effective_from/expires_at + granted_by；**无执行参数** | **否**（该 record 不授权任何订单） |
| Production Execution Authorization | **MISSING** | （未定义） | （未定义；见 §5 / §7） | **否**（不存在） |
| REAL_TRADING_ELIGIBLE | **EXISTS（结构性 FALSE）** | 表达「当前是否允许真实交易」的派生裁决 | 由 D8 语义决定（33 项 capability 当前全 False） | **否**（恒 FALSE，且 I4/I6 硬阻断） |

```text
FACT 另有两个「名字含 authorization 但性质不同」的对象，必须显式排除在 D7 之外：
  (a) application/production_execution_authority.py::ProductionExecutionAuthority
      = **运行时 C08 准入类**（dataclass：pipeline / mode / canonical_gate），
        propose 与 confirm_and_execute 时做 live/testnet revalidate + pending 身份不可变检查；
        **无 grant / 无 store / 无 registry / 无持久化**（已核验）
      ⇒ 它是 execution **admission** 机制，不是 execution **authorization** 工件
  (b) application/first_order_authorization.py::evaluate_first_order_authorization
      = **机器判定的派生谓词**：25 个 readiness key 必须全部 `is True`，否则 NOT_READY；
        **无 authorization_id / 无 approver / 无 store / 无 expiry / 无 scope**；
        由 candidate_authorization_adapter 合并 candidate 维度 checks 后调用，
        调用点位于 trade_service 的非 live（paper/legacy）分支（trade_service.py:555）
      ⇒ 它是 readiness 谓词，不是人类授权工件；
        其「全 key 必须为 True」形态是 D8 语义方向的一个既有先行物（事实陈述，不构成建议）
```

---

## 3. Measurement vs Production authorization 边界

```text
FACT Measurement Authorization 的两个既有载体：
  (a) Gate-1 授权工件：docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/authorization.json
      （BM-AUTH-2；被 src/sigforge/governance/checks/futures_measurement.py 登记；
       universe BTCUSDT/ETHUSDT；attempt_cap 60；unit 级）
  (b) declaration 派生授权：由 declaration payload 派生（authorization_id 形如 HG-1-SOLUSDT-N），
      指纹由 application/futures_measurement_lifecycle.py::authorization_fingerprint 计算；
      已批准 scope 以显式 record 形式存在（futures_measurement_lifecycle.py:89-107
      注明「an approved record, never a default」+「two independent locks」）
FACT declaration 的 scope 字段（contracts/bootstrap_measurement_dataset.py）：
      symbol_allowlist（并附 symbol_scope_source = "T3_MEASUREMENT_AUTHORIZATION" 与
      symbol_scope_rule = "authorized symbol_allowlist must be a subset of the universe"）·
      maximum_notional · maximum_capital · attempt_cap · valid_sample_target ·
      maximum_concurrent_open_measurement · window ...
FACT 结构隔离（本轮核验）：
  · application/bootstrap_measurement.py 只 import bootstrap_measurement_store 与
    contracts.bootstrap_measurement ⇒ 不 import production strategy registry / authority
  · application/futures_measurement_evidence.py · futures_preflight.py ·
    cli/futures_measurement.py 明示 real_trading_eligible = "NOT_TOUCHED_BY_FUTURES_MEASUREMENT"
  · c08_execution_classification 把 bootstrap_measurement 标为 measurement_scope（非 canonical_ingress）
FACT 历史授权：HG-1-SOLUSDT-1（r3 声明派生）attempt_cap = 1 已耗尽（consumed 1，不可重放）；
     Attempt #1 = ABORTED/CONSUMED · POSITION = FLAT · EconomicSample = NOT PRODUCED
⇒ CONFIRMED（事实层）：measurement authorization **不能**被当作 production execution authorization；
  两者在代码层无任何转换路径；也不存在 measurement authorization → REAL_TRADING_ELIGIBLE 的路径
UNKNOWN：未来是否允许「同一人类决定同时授予 measurement 与 production 两个平面」
  属治理选择（本文件不预设；见 §12 G-7）
```

---

## 4. Certification / Authority / StrategyDecision / TradeIntent 与 Authorization 的关系

```text
CertificationDecision
  FACT contract 字段：candidate_id · research_run_id · hypothesis_id ·
       decision ∈ {CERTIFIED, NOT_CERTIFIED, INVALID} · criteria_results ·
       evidence_fingerprint · decision_id / decision_fingerprint · decision_timestamp_utc
  FACT 不含任何执行授权语义（无 authorization / scope / notional / window / attempt）
  ⇒ CERTIFICATION DOES NOT IMPLY EXECUTION AUTHORIZATION（无代码路径，无字段）

ProductionStrategyAuthority
  FACT grant 的前置：decision == CERTIFIED（HARD，代码强制）
  FACT record 字段（ProductionStrategyRecord）：strategy_id（legacy carrier，当前恒空）·
       strategy_identity · strategy_version · candidate_id · certification_decision_ref /
       fingerprint · evidence_fingerprint · status · effective_from · expires_at ·
       superseded_by · created_at_utc / updated_at_utc · record_fingerprint ·
       authority_id · granted_by
  FACT **无** execution scope 字段（见 D4 的 §7 表：decision/symbol/capital/risk/execution/
       attempt scope 与 granted_at 均 ABSENT）
  ⇒ AUTHORITY DOES NOT CARRY EXECUTION AUTHORIZATION（当前 contract 不足以表达
    「允许多少资金、哪个 symbol、几次、多长时间、何种 HITL」）

StrategyDecision
  FACT contract：action ∈ {OPEN_LONG, OPEN_SHORT} · expiry · confidence · position_size ·
       risk_budget_pct · stop_distance_pct · take_profit_pct · authority_id · candidate_id ·
       certification_decision_ref / fingerprint · strategy_identity · strategy_version
  FACT 不携带 authorization_id / notional 上限 / attempt_cap / 账户范围
  ⇒ DECISION ≠ AUTHORIZATION（决策表达「做什么」，不表达「被允许以多大范围真实执行」）

TradeIntent
  FACT 不携带 authorization_id（检索 0 命中）；其 execution 相关字段仅为
       entry.notional_usdt / size_pct_equity / leverage / exit(止损止盈) / valid_until
  FACT 通过 DecisionProvenance v2 绑定 strategy_decision_id / authority_id / candidate_id /
       certification ref+fingerprint / strategy identity+version
  FACT C07 的准入校验只涉及 source + provenance + 反向解析，**不校验任何 execution authorization**
  ⇒ 当前不存在「TradeIntent 创建时必须存在 Production Execution Authorization」的机制
  ⇒ 也不存在 execution-time authorization 校验点（C08 只做 canonical admission + HITL）
UNKNOWN（需人类定义，见 §10）：
  · TradeIntent 创建时是否必须存在 Authorization（intent-creation authorization）
  · 执行时是否需要再次校验（execution-time authorization）
  · Authorization 在 intent 创建后失效时的处置（拒绝执行 / 作废 intent / 排队等待重新授权）
```

---

## 5. Scope analysis（逐维度：现有定义在哪、未定义什么）

| Scope 维度 | 现有载体 | production execution authorization 中的状态 |
|---|---|---|
| Strategy scope（strategy_identity / version / definition fingerprint） | ProductionStrategyRecord（identity + version）；CanonicalStrategyDefinition 提供 strategy_identity / strategy_version_ref | **UNKNOWN**（是否 exact-match definition fingerprint 未定义） |
| Decision scope（strategy_decision_id） | StrategyDecision / StrategyDecisionStore | **UNKNOWN**（是否绑定单个 decision 未定义） |
| Symbol scope | measurement：declaration symbol_allowlist + symbol_scope_rule（subset of universe）；production：Candidate.symbol + strategy_definition.parameters.symbol | **MISSING**（Authority record 无 symbol 维度） |
| Venue scope | ExecutionPipeline / exchange adapter（Frozen）；measurement：venue filter | **MISSING** |
| Account scope | measurement：FUT-ACCT-SCOPE-1（account_scope_binding.json）；production：无等价记录 | **MISSING**（production 侧无 account binding artifact） |
| Capital scope（max_notional / max_capital / max_margin） | measurement：maximum_notional / maximum_capital；production：无 | **MISSING** |
| Risk scope（max_loss / max_position / max_leverage / stop 约束） | layer5_execution/risk/*（Frozen 运行时限额）· strategy_decision.risk_budget_pct / stop_distance_pct | **MISSING**（无授权级 risk scope 记录） |
| Time scope（valid_from / valid_until） | ProductionStrategyRecord.effective_from / expires_at | 部分存在（Authority 级窗口）；是否等同 execution window = UNKNOWN |
| Execution scope（attempt_cap / order count / round-trip count） | measurement：attempt_cap；production：无 | **MISSING** |
| Window scope（measurement window vs production execution window） | measurement：declaration window（24h，runner 强制） | **MISSING**（production 侧无 window 概念） |

```text
FACT 结论：除 Time scope 有 Authority 级窗口外，production execution scope 的所有维度
     在当前代码/治理中均为 MISSING 或 UNKNOWN（见 D4 的 §7 表与 §20 的 E-4）
FACT 特别区分（不得混用）：
     single-symbol authority ≠ whole USDT-M authority —— 现有 contract 无法表达差异
     （既有 measurement 侧的 symbol_scope_rule 只服务于 measurement 平面）
UNKNOWN：Authorization 的 symbol scope 是否应 exact-match、allowlist、还是全集 —— 交人类（§14 第 6 项）
```

---

## 6. Attempt semantics（既有先例与 D7 的关系）

```text
FACT 既有 attempt ledger（measurement 平面）：
     application/futures_measurement_attempt_store.py 定义状态
       RESERVED    （已预留，未提交订单 → 不计入消耗）
       SUBMITTING
       SUBMITTED   （订单被受理 → 计入消耗）
       ABORTED     （未形成完整样本而结束 → 计入消耗）
       COMPLETE    （产生 canonical sample → 计入消耗）
     并定义 REASON_ALREADY_CONSUMED = "ATTEMPT_ALREADY_CONSUMED"（重放拒绝）
FACT 设计要点（该模块 docstring）：开销/消耗记录属于 **ledger**，授权本体只承载
     attempt_cap 这类**预算上限**；ledger 记录「该授权下已消耗多少」
FACT Attempt #1 事实：state ABORTED · consumed true · provenance.source =
     reconstructed_from_incident_record · POSITION = FLAT · EconomicSample = NOT PRODUCED
FACT production 侧不存在任何 attempt ledger / attempt_cap / consumption 记录

⇒ 事实层区分（与 D7 一致的方向，未作选择）：
     Authorization      = 「允许执行」（含预算上限，例如 attempt_cap 语义若被采纳）
     Attempt Ledger     = 「该授权下已经消耗了多少执行机会」（RESERVED/SUBMITTED/ABORTED/…）
     既有 measurement 实现把两者分开（授权存 cap，ledger 存消耗与状态）
UNKNOWN（需人类定义）：
     production execution authorization 是否引入 attempt_cap；
     若引入，consumption 记录归属哪个 ledger；
     RESERVED 是否不计消耗、SUBMITTED/ABORTED/COMPLETE 是否计消耗（既有 measurement 语义
     可被引用或改写，由人类决定）
注意：不得把 attempt consumption 直接写进 authorization 本体（除非人类明确如此定义）
```

---

## 7. Expiry / revocation analysis

### 7.1 既有生命周期先例（可引用，不得直接搬用）

```text
FACT ProductionStrategyRegistry（Authority 平面）已有**唯一 freshness 规则**：
     status ∈ {ACTIVE, SUPERSEDED, REVOKED}（存储状态）
     EXPIRED / NOT_YET_EFFECTIVE 为**派生**状态（evaluate_record_status）
     evaluate_record_status 对 naive 时间戳 / 缺失窗口 / 倒置窗口 / 指纹被篡改 / 未知状态
       一律 fail-closed 抛错（REGISTRY_WINDOW_MISSING / MALFORMED / INVERTED /
       REGISTRY_NOW_NAIVE / REGISTRY_RECORD_TAMPERED / REGISTRY_STATUS_UNKNOWN）
     并要求 effective_from 与 expires_at 均显式存在（无默认、无自动填充）
FACT supersede 语义：状态迁移以**追加新 record**表达（append-only；不修改旧行）
FACT measurement 平面：window 是 declaration 的组成部分（runner 强制 24h 且必须开窗）；
     过期即无法通过 declaration 校验 ⇒ 存在「时间窗口即授权边界」的先例
FACT 全仓库检索：`SUSPENDED` 仅出现在 layer2_forecast 的模型生命周期（与授权平面无关）；
     无 auto_renew / renewal / 自动续期机制（0 命中）
```

### 7.2 production execution authorization 的待决问题（UNKNOWN）

| 问题 | 现状 | 说明 |
|---|---|---|
| 是否必须有 valid_from / valid_until | UNKNOWN | Authority 平面已强制；execution authorization 是否沿用未定义 |
| 是否允许 REVOKED | UNKNOWN | Authority 平面有（存储状态）；execution authorization 未定义 |
| 是否允许 SUSPENDED（可恢复的暂停） | UNKNOWN | 授权平面**无先例**（仅 forecast 模型有 SUSPENDED） |
| 是否允许 EXPIRED（派生） | UNKNOWN | Authority 平面为派生；execution authorization 未定义 |
| 是否允许 SUPERSEDED | UNKNOWN | Authority 平面有；execution authorization 未定义 |
| 是否允许自动 expiry | UNKNOWN | Authority 平面靠窗口比较自动判定过期 ⇒ 存在先例 |
| 是否允许自动 renewal | UNKNOWN | 全仓库无先例（0 命中） |
| 是否允许自动 recovery | UNKNOWN | 与 D8 一致性要求见 §7.3 |

### 7.3 与 D8 既定语义的一致性（FACT 陈述，不含设计）

```text
FACT D8 既定语义（本轮人类指令）：REAL_TRADING_ELIGIBLE 是 derived verdict；
     · 可自动 TRUE → FALSE
     · 不允许自动 FALSE → TRUE
     · Human 通过 Authorization 间接影响
     · Authorization 必须有 scope / validity / binding
⇒ 对 D7 的**定义性要求**（不是实现，而是语义一致性）：
     引起 TRUE → FALSE 的路径可以来自：expiry / revocation / runtime failure / scope mismatch；
     引起 FALSE → TRUE 的路径必须来自新的 Human Authorization（不得由
       runtime recovered / network recovered / BBO recovered / account recovered 触发）
UNKNOWN：上述映射中哪些路径属 authorization 平面、哪些属 readiness 平面（见 §8）
```

---

## 8. Runtime readiness boundary

```text
FACT 现状（readiness 平面）：
  · application/readiness/small_live_readiness.py::current_readiness_verdict()
    由 SmallLiveReadinessState()（33 项全部默认 False）计算 ⇒ eligible 恒为 False
  · 无 producer / setter / registry / CLI / env 可提供真实 readiness state（E-8）
  · application/cross_state_invariant.py::snapshot_from_app → readiness_ready =
    current_readiness_verdict().eligible；不变量 I4「LIVE ⇒ readiness ready」；
    违反即由 I6（invariant_rejection_for）fail-closed 拒绝 intent 发布
  · 33 项 capability 明细（SmallLiveReadinessState 的全部必填项）包括：
    certified_candidate · certification_evidence_verified · positive_net_economics_verified ·
    ci_lower_ge_22bps_verified · sample_count_ok · multiplicity_accounted · no_leakage_verified ·
    paper_shadow_pass · demo_testnet_soak_pass · soak_duration_ok · venue_cost_verified ·
    immutable_dataset_verified · snapshot_fingerprint_verified · strategy_engine_sole_intent_producer ·
    risk_budget_sizing_sole_authority · leverage_constraint_enforced · position_limits_ok ·
    leverage_limits_ok · position_manager_sole_lifecycle_exit_authority · reduce_only_close_verified ·
    reconciliation_verified · watchdog_polling_verified · kill_switch_verified ·
    emergency_flatten_verified · hitl_verified · venue_gate_verified · tca_attribution_verified ·
    audit_evidence_verified · restart_recovery_verified · rollback_plan_ok ·
    credential_profile_isolated · operational_runbook_ready · operational_monitoring_ok

⇒ 事实层职责划分（与 D8 一致）：
     Authorization 回答「允许不允许？」（人类 / 治理来源）
     Runtime Readiness 回答「现在能不能安全执行？」（运行时事实）
     二者是 REAL_TRADING_ELIGIBLE 谓词中的**不同合取项**，任一为假即整体为假

FACT 语义不可逆性示例（与 D8 一致，属语义描述非实现）：
     Authorization = VALID 且 BBO = STALE            ⇒ REAL_TRADING_ELIGIBLE = FALSE
     Authorization = REVOKED 且 BBO = FRESH          ⇒ REAL_TRADING_ELIGIBLE 不得为 TRUE
UNKNOWN：readiness 的 33 项中哪些与 authorization 无关、哪些由 authorization 派生；
     以及 BBO freshness（1000 ms / local_receive_time）等运行时事实的具体归属 —— 交人类
```

---

## 9. E-7 engineering impact（仅分析，不实现）

```text
FACT E-7 当前表述（predecessor §20）：production 侧 execution authorization artifact 不存在；
     字段集仅有指令候选；measurement 侧为 contracts/bootstrap_measurement.py 等
本表把 E-7 拆成实现组件，逐项给出「当前状态」与「若 D7 被批准则需要什么」。
（"若 D7 approved" 一列只描述所需工作类型，不含设计选择，也不构成实现承诺。）
```

| Component | Current state | Required if D7 approved |
|---|---|---|
| Contract | **MISSING**（无 ProductionExecutionAuthorization contract；最近的同类为 measurement 的 bootstrap_measurement / declaration contract） | 需定义新 contract（字段集由人类裁定：见 §10 的 28 项） |
| Producer | **MISSING**（无任何代码可产生该类 artifact） | 需 producer（写入即授权动作；须与审批身份绑定） |
| Store | **MISSING**（`config/production/` 仅 strategy_registry.json；`data/canonical/` 无 authorization 目录） | 需 canonical store（根路径需人类裁定；append-only / 篡改检测沿用既有风格） |
| Verifier | **MISSING**（无 authorization 校验器；最近的同类为 evaluate_record_status / verify_binding） | 需 verifier（scope match / window / revocation / binding 校验，fail-closed） |
| Expiry | **MISSING**（授权平面无先例；Authority 平面有 effective_from/expires_at 先例） | 若采纳：需与 Authority 相同的唯一 freshness 规则形态（禁止第二套过期逻辑） |
| Revocation | **MISSING**（无撤销入口与记录） | 若采纳：需撤销入口 + 追加式状态迁移（不得原地改写） |
| Scope resolver | **MISSING**（无把 authorization scope 与 intent/decision 做 exact-match 的解析器） | 需 scope resolver（与 C07-R 的 provenance resolver 并列，不得混入同一解析器语义） |
| D8 consumer | **MISSING**（readiness 无 producer，无法消费 authorization） | 需把 authorization 结果接入 REAL_TRADING_ELIGIBLE 谓词（D8 语义） |
| Audit evidence | **MISSING**（无授权审计记录；measurement 侧有 evidence.jsonl 先例） | 需授权与被消费行为的可审计记录（追加式） |
| Operator entry | **MISSING**（无 CLI/API 可创建授权；`admin` 命令集中无相关命令） | 需 operator 入口（谁是执行者由 §10 第 2 项裁定） |
| Cross-state invariant | **EXISTS 但与 authorization 无关**（cross_state_invariant 只引用 readiness；检索 authorization = 0 命中） | 若采纳：需扩展不变量集（例如「C08 执行前 authorization 必须 VALID」） |
| Tests | **MISSING**（无 authorization 相关测试；measurement 侧有 attempt ledger / declaration 测试先例） | 需 tests：scope mismatch / expiry / revocation / 无授权执行 / 重放 / 篡改 |

```text
FACT 额外约束（来自指令 §17，属未来实现的禁止清单，本阶段不实现）：
  不得存在 set_real_trading_eligible(True) 之类的直写入口；
  不得通过 env / CLI / fixture / config / local JSON / debug flag 让 REAL_TRADING_ELIGIBLE=true；
  不得存在 --force-live / --enable-real-trading / --skip-readiness / --ignore-authorization 等路径
FACT 既有校验现状：全仓库不存在 `real_trading_eligible = True` 的赋值
  （出现处仅为 dict 字面量 False、readiness 默认状态与 governance_state 一致性检查）
```

### 9.1 Authorization 覆盖模型（Model A–E；只记录后果，不推荐）

```text
Model A  one Authorization → exactly one StrategyDecision
Model B  one Authorization → one StrategyDefinition version
Model C  one Authorization → strategy scope（策略级授权，不绑单个 decision）
Model D  one Authorization → multiple decisions within exact scope
Model E  其他，由 Human 定义
```

| 模型 | identity consequences | audit consequences | revocation consequences | scope consequences | runtime consequences |
|---|---|---|---|---|---|
| A（1 ↔ 1 decision） | authorization_id 与 strategy_decision_id 一一对应，可双向定位 | 每次决策都有独立授权记录，审计颗粒最细 | 撤销只影响单个 decision | 需要每个 decision 前产生新授权 ⇒ 授权频率高 | 执行前可精确校验「本次决策是否已授权」 |
| B（1 ↔ 1 definition version） | authorization_id 绑 strategy_identity+version（与 Authority 粒度相同） | 审计颗粒为版本级；单次决策需回指版本授权 | 撤销影响该版本下所有决策 | scope 需在版本级定义 symbol/capital/risk/window | 需要额外条件防止「版本授权被无限次使用」 |
| C（1 ↔ strategy scope） | authorization_id 绑 strategy 范围（可能跨版本） | 审计需同时引用 strategy 与 version 才能定位 | 撤销影响该 strategy 范围 | scope 是主要语义（策略级） | 执行期需额外校验 version / decision 是否落在范围内 |
| D（1 ↔ 多 decision，exact scope 内） | authorization_id 与多个 decision 是多对一 | 审计需按 scope 聚合；单次归属需要 decision 侧回指 | 撤销使范围内所有未执行决策失效 | scope 必须可精确判定（否则无法判断「是否在范围内」） | 需要 scope match 判定器 + 可能的 attempt/count 上限 |
| E（其他） | 由 Human 定义 | 由 Human 定义 | 由 Human 定义 | 由 Human 定义 | 由 Human 定义 |

```text
FACT 与既有形态的对照（供人类参考，不构成建议）：
  · measurement 侧现行为「declaration（含 scope/window/attempt_cap）→ 多次 attempt」
    ⇒ 形态接近 Model D（scope 内多次执行），但 attempt 消耗记录在 ledger 而非授权本体
  · Authority 侧现行为「strategy version 级授权（含窗口）＋ 无执行计数」
    ⇒ 形态接近 Model B，但不含执行参数
UNKNOWN：任一模型与 D8 谓词、C08 校验点、TradeIntent 语义的接口方式 —— 交人类（§10）
```

---

## 10. D7 Human Decision Worksheet — 28/28 RESOLVED

```text
SUPERSEDED（append-only 语义）：本节原为 PENDING worksheet；
28 项已由 Human 决策闭合，canonical 值记录在
docs/governance/2026-09-26-production-execution-authorization-decision.md §2（逐项 1–28）。
下方原空白表保留为历史记录，不再作为待填写项。

闭合结果摘要（28/28 resolved）：
 1  Authorization type          = 单次执行授权（one authorization → one StrategyDecision → at most one attempt）
 2  Approval authority          = governance-authorized human operator（记录 approved_by / approved_at_utc / provenance）
 3  Revocation authority        = 同等级或更高等级 governance-authorized human operator
 4  Binding target              = StrategyDecision（并经 provenance 间接锁定 Authority/Certification/Candidate）
 5  Strategy scope              = REQUIRED exact-match（identity + version + definition fingerprint）
 6  Symbol scope                = REQUIRED single-symbol exact-match
 7  Venue scope                 = REQUIRED（只允许 BINANCE_FUTURES，exact-match）
 8  Account scope               = REQUIRED canonical account scope artifact exact-match
 9  Capital scope               = REQUIRED（maximum_notional / maximum_capital 上界）
10  Risk scope                  = REQUIRED（position / leverage / loss / protection 上界，不重实现 risk engine）
11  Time scope                  = REQUIRED（valid_from / valid_until，UTC explicit non-null）
12  Execution window            = REQUIRED（valid_from <= execution_time < valid_until；不继承 measurement window）
13  Attempt semantics           = REQUIRED（独立 attempt ledger；authorization 只承载 attempt_cap）
14  Attempt cap                 = REQUIRED 默认 1（>1 需新的 governance decision）
15  Expiry                      = REQUIRED 派生状态（NOT_YET_EFFECTIVE / VALID / EXPIRED）
16  Revocation                  = REQUIRED（REVOKED，append-only superseding record）
17  Suspension                  = NOT REQUIRED（不引入 SUSPENDED）
18  Automatic renewal           = NOT REQUIRED（NO AUTO RENEWAL）
19  Automatic recovery          = NOT REQUIRED（与 D8 一致；FALSE→TRUE 只能经 Human Authorization）
20  Authorization → D8           = REQUIRED（作为 D8 合取项之一；方向 Human → verifier → verdict）
21  Authorization → TradeIntent  = REQUIRED（TradeIntent.authorization_id + exact binding）
22  Authorization → C08          = REQUIRED（T1 creation + T2 execution 双重校验，失败 FAIL CLOSED）
23  Measurement Authorization relation = REQUIRED 完全隔离（两个独立 artifact，不共享 authorization_id）
24  Independent Human Gate       = REQUIRED（Certification / Authority / Authorization 三个独立事件）
25  Canonical artifact           = REQUIRED（ProductionExecutionAuthorization；authorization_id + fingerprint）
26  Canonical store              = REQUIRED（data/canonical/production_execution_authorization/，append-only）
27  Producer                     = REQUIRED（仅 governance-authorized human operator，写入即 Human Authorization Event）
28  Verifier                     = REQUIRED（FAIL CLOSED；完整校验项见 decision artifact §2 第 28 项）

Model = Model A。
```

```text
HISTORICAL（原始 PENDING worksheet，保留不改；上方摘要为其闭合结果）

1. Authorization type:
   [ ] 单次执行授权 / 版本级授权 / 策略级授权 / scope 内多次授权 / 其他

2. Approval authority（谁可授予；参照 D3 的选项集：operator / strategy owner /
   governance role / multi-party / 其他）:
   [ ]

3. Revocation authority（谁可撤销）:
   [ ]

4. Binding target:
   [ ] Strategy
   [ ] StrategyDefinition version
   [ ] StrategyDecision
   [ ] TradeIntent
   [ ] Execution attempt
   [ ] Other

5. Strategy scope（strategy_identity / strategy_version / definition fingerprint 是否 exact-match）:
   [ ]

6. Symbol scope（单一 symbol / allowlist / 全部 USDT-M；是否 exact-match）:
   [ ]

7. Venue scope（BINANCE / BINANCE_FUTURES / 其他）:
   [ ]

8. Account scope（例如 FUT-ACCT-SCOPE-1；如何绑定）:
   [ ]

9. Capital scope（max_notional / max_capital / max_margin）:
   [ ]

10. Risk scope（max_loss / max_position / max_leverage / stop-protection 约束）:
    [ ]

11. Time scope（valid_from / valid_until 是否必须）:
    [ ]

12. Execution window（production execution window 的定义；与 measurement window 的关系）:
    [ ]

13. Attempt semantics（是否引入 attempt 概念；RESERVED / SUBMITTED / ABORTED / COMPLETE
    的归属：authorization 本体 还是 attempt ledger）:
    [ ]

14. Attempt cap（是否引入；上限如何表达与消耗）:
    [ ]

15. Expiry（是否自动 expiry；派生还是存储）:
    [ ]

16. Revocation（是否允许 REVOKED；记录方式：追加式？）:
    [ ]

17. Suspension（是否允许 SUSPENDED；当前授权平面无先例）:
    [ ]

18. Automatic renewal（是否允许自动续期；当前全仓库无先例）:
    [ ]

19. Automatic recovery（是否允许从失效自动恢复；须与 D8 的
    「FALSE → TRUE 不得自动」一致）:
    [ ]

20. Authorization → D8（authorization 结果如何进入 REAL_TRADING_ELIGIBLE 谓词）:
    [ ]

21. Authorization → TradeIntent（intent 创建时是否必须存在 authorization；
    若授权在 intent 创建后失效如何处理）:
    [ ]

22. Authorization → C08（执行时是否再次校验；校验点位置）:
    [ ]

23. Measurement Authorization relation（两者是否允许由同一人类决定授予；
    是否允许任何形式的转换）:
    [ ]

24. Independent Human Gate（Authorization 是否需要独立于 D16 的单独 Human Gate）:
    [ ]

25. Canonical artifact（artifact 名称与身份规则）:
    [ ]

26. Canonical store（存放根与 append-only 语义）:
    [ ]

27. Producer（谁/什么产生该 artifact）:
    [ ]

28. Verifier（谁校验 scope / window / revocation / binding；fail-closed 规则）:
    [ ]
```

---

## 11. D7 → D8 dependency（事实关系）

```text
D7 → D8 = SOFT / DEFINITIONAL DEPENDENCY
  依据（FACT）：D8 的既定谓词显式包含「Execution Authorization Valid」这一合取项，
  因此 D8 的**结构**引用 D7；但 D7 的具体语义（绑定目标 / scope / 有效期 / 撤销）
  尚未决定 ⇒ D7 未定则 D8 只能以占位形式存在（当前即占位状态：无 producer、无校验器）

D7 ↔ D9 = SOFT / INDIRECT
  依据（FACT）：D9 处理 EconomicSample 的 strategy 归属，与 execution authorization
  无代码耦合；但若 D7 引入 scope / window，则 D9 的归属表达可能需要引用同一 scope 语义

D7 ↔ D10 = SOFT / INDIRECT
  依据（FACT）：D10 决定 production EconomicSample 的 producer；该 producer 的**输入**是
  真实成交，而真实成交的前提是 D7 授权有效 ⇒ 依赖的是「存在真实执行」这一事实，
  不是 authorization contract 本身

D7 → D16 = SOFT / GOVERNANCE INPUT
  依据（FACT）：D16 是最终 live 谓词；其候选条件清单中的 C12（Execution Authorization）
  是否列为 REQUIRED 由人类在 D16 裁定 ⇒ D7 是 D16 的输入之一，但不决定 D16

不得人为制造 HARD dependency：当前代码中不存在 authorization → readiness → C08 的强制链
（cross_state_invariant 只引用 readiness；C07/C08 不引用 authorization）
```

---

## 12. Remaining governance gaps — 逐项处置状态

```text
G-1  授权对象与粒度              → CLOSED（decision §2 第 1/4 项：单次授权 + StrategyDecision 绑定；Model A）
G-2  授予人 / 撤销人身份与权限来源 → CLOSED（第 2/3 项：governance-authorized human operator，
     撤销需同等级或更高；具体身份模型留待实现阶段）
G-3  scope 维度                  → CLOSED（第 5–12 项：strategy / symbol / venue / account /
     capital / risk / time / window 全部 REQUIRED，规则为「exact-match 或明确上界」）
G-4  有效期与撤销语义            → CLOSED（第 15–18 项：派生 expiry、append-only REVOKED、
     不引入 SUSPENDED、无自动续期）
G-5  attempt 语义归属            → CLOSED（第 13/14 项：authorization 只承载 attempt_cap，
     consumption 记在独立 attempt ledger，默认 cap = 1）
G-6  TradeIntent ↔ authorization  → CLOSED（第 21/22 项：T1 creation + T2 C08 双重校验；
     失效后 TradeIntent = INVALID_FOR_EXECUTION）
G-7  measurement 与 production 平面 → CLOSED（第 23 项：完全隔离；可同一人类一次 process 决定，
     但必须两个独立 artifact、不共享 authorization_id）
G-8  与 D8 谓词的接口            → CLOSED（第 20 项：AuthorizationValid 为 D8 合取项之一；
     方向 Human → verifier → verdict）
G-9  artifact / store / producer / verifier / operator entry → **OPEN（E-7 实现，本轮不实现）**
G-10 与 D4 Authority scope 的关系 → CLOSED（本 decision 不修改 D4；Authorization scope 为独立一层，
     只声明上界与 exact-match，不代替 Authority 身份绑定）

⇒ D7 治理语义已闭合；未闭合项仅剩 G-9（实现），属 FUTURE IMPLEMENTATION CONTRACT。
```

---

## 13. Verification

### 13.1 第一轮（事实核验；READ-ONLY）

```text
FACT git status：tracked 变更 = 0；本轮新增 = 本文件（untracked）
FACT git diff --check = clean
FACT Frozen Zone = ZERO-DIFF（layer5_execution · core/secrets · core/config/binance_env.py ·
     application/live_preflight.py · config/small_live · config/soak_demo）
FACT REAL_TRADING_ELIGIBLE = FALSE（未修改）
FACT Production Strategy Authority = EMPTY（{"kind":"production_strategy_registry",
     "version":1,"records":[]}）
FACT Production Execution Authorization = DOES NOT EXIST
     （`ProductionExecutionAuthorization` / `execution_authorization` / `ExecutionAuthorization`
       在 src · tests · docs/governance · scripts 中 = 0 命中）
FACT C07 / C08 / TradeIntent 均不引用 authorization（检索 0 命中）
FACT 未运行 full pytest（本轮 READ-ONLY，未修改代码）
FACT 未执行：任何 preview / execute / Binance order / 资金动作 / authorization 创建 /
     readiness 修改 / Candidate / Certification / Authority / StrategyDecision / TradeIntent 创建
FACT 未发现 STOP 条件（§23）中的任何一项：
     · 不存在既有的 Production Execution Authorization artifact（故无冲突语义）
     · measurement authorization 未被代码误用为 production authorization
     · Authority 未承担 execution authorization 语义（contract 无执行参数）
     · TradeIntent 未绕过任何 authorization 进入 live path（live 已被 I4/I6 阻断）
     · 不需要修改 Frozen Zone / REAL_TRADING_ELIGIBLE / 不需要真实执行
```

### 13.2 第二轮（D7 governance closure；governance-only）

```text
FACT 本轮新增文件：
     docs/governance/2026-09-26-production-execution-authorization-decision.md（canonical decision artifact）
     docs/audits/2026-09-26-d7-production-execution-authorization-governance.md（本节所在报告，更新）
FACT 本轮未新增/未修改任何 src/ · tests/ · config/ · contracts/ 文件
FACT 未创建（禁止项核验）：src/**/production_execution_authorization.py ·
     data/canonical/production_execution_authorization/* · config/production/execution_authorization*
FACT 未创建：任何真实 Authorization · StrategyDecision · TradeIntent ·
     Production Strategy Authority · Candidate · Certification
FACT 未修改：REAL_TRADING_ELIGIBLE（仍 FALSE）· C07 · C08 · Frozen Zone（ZERO-DIFF）·
     TradeIntent contract · CertificationDecision contract · D4 Authority semantics
FACT governance consistency validation（本轮执行）：
     D7 worksheet 28/28 resolved                                    PASS
     D7 artifact internally consistent（decision_id / status / 28 项 / Model A 齐备） PASS
     D7 does not modify D4 semantics                                 PASS（未改 Authority record/scope）
     D7 does not imply D8 implementation                             PASS（仅固定接口边界）
     D7 does not imply REAL_TRADING_ELIGIBLE                          PASS（仍 FALSE）
     D7 does not authorize any existing TradeIntent                   PASS（无 intent；无授权运行时）
     D7 does not create Production Strategy Authority                 PASS（registry 仍 {"records":[]}）
     Measurement Authorization remains separate                       PASS（平面隔离事实未变）
FACT governance checks（python -m sigforge.governance check，run_id=20260926T145302Z，
     head=1ea5e22cb5bc）：architecture_boundary · bootstrap_measurement · config_invariant ·
     coverage_enforcement · dead_code_report · frozen_zone_integrity · futures_measurement ·
     security_boundary · trend_report = PASS；governance_state = PENDING
     （p5 chain FAIL_CLOSED，missing days 2026-08-31…09-03；与 D7 无关，未变）
FACT 未发现与既有审计结论冲突的新事实（无 CONFLICT WITH PREVIOUS AUDIT）
FACT 未运行 full pytest（本轮只看治理一致性，未修改代码）
```

---

## 14. STOP state（本轮终态）

```text
D7 = APPROVED — GOVERNANCE SEMANTICS CLOSED

Authorization model = Model A

Authorization:
    one authorization
    → exactly one StrategyDecision
    → exactly one canonical TradeIntent
    → at most one execution attempt

Measurement Authorization:   completely separate
Production Strategy Authority: separate
Certification:               separate
Runtime Readiness:           separate
REAL_TRADING_ELIGIBLE:       derived · remains FALSE

ProductionExecutionAuthorization implementation        = NOT IMPLEMENTED
ProductionExecutionAuthorization runtime artifact     = NOT CREATED
StrategyDecision                                      = NOT CREATED
TradeIntent                                           = NOT CREATED
Production Strategy Authority                         = EMPTY
REAL_TRADING_ELIGIBLE                                 = FALSE
C07                                                   = unchanged
C08                                                   = unchanged
Frozen Zone                                           = ZERO-DIFF
No Binance order · No real-money action · No commit · No push

D8: APPROVED SEMANTIC DIRECTION = COMPOSITE DERIVED EXECUTION ELIGIBILITY
    （来源：Human 指令；仓库内尚无对应 governance artifact，
      按 anti-drift 仅记录「人类已给出语义方向」；D8 实现 = NOT STARTED）

下一步：Human 复核 canonical decision artifact
（docs/governance/2026-09-26-production-execution-authorization-decision.md）；
若治理要求确认，则 STOP AT D7 GOVERNANCE GATE。
不得由本 decision 推导出：D8 approved / REAL_TRADING_ELIGIBLE = TRUE /
ProductionExecutionAuthorization exists。
```

# BM-EDGE-FUTURES-ROUNDTRIP-1 — ORIGINAL DATASET DESIGN RECOVERY

> **Type:** READ-ONLY historical provenance recovery audit（ZERO-WRITE，未创建任何 canonical artifact）
> **Date (UTC):** 2026-09-26 · **HEAD:** `3339c10bba856c574ba0b635d6b3ac327cbdf764`
> **Language:** 简体中文 · 标记 FACT / INFERENCE / UNKNOWN / CONFLICT
> **Terminal state:** `STATE B — PARTIAL DATASET DEFINITION RECOVERED`
> （数据源 / 市场 / venue / universe / 粒度 / event schema 可确定；**数据窗口历史从未定义 ⇒ 无法确定**）

## 1. Baseline

```text
FACT HEAD = 3339c10bba856c574ba0b635d6b3ac327cbdf764
     ("docs(research): record dataset-identity binding blocked on contract extension")
FACT branch master · origin divergence = ahead 28 / behind 0 · staged 0 · unstaged 0
FACT untracked（既有，未触碰）= .codex/ ·
     docs/audits/2026-09-25-hg1-fresh-preview-blocker.md ·
     docs/audits/2026-09-25-hg1-real-measurement.md ·
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-7.json ·
     docs/research/rcs-15a/docs_corpus.json
FACT git diff --check = clean · Frozen Zone = ZERO-DIFF
FACT REAL_TRADING_ELIGIBLE = FALSE · Production Strategy Authority = EMPTY（{"records": []}）
FACT 本轮零写入：未改代码 / 未改 artifact / 未创建 DatasetIdentity·ResearchRun·ResearchResult /
     未 commit / 未 push / 未 reset·restore·clean·stash / 未删除或覆盖任何文件
```

## 2. Research Unit Identity

```text
FACT research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1
FACT lock_sha256       = 186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035
FACT identity_sha256   = 7385dcc3c3d6e3df02d7d845232396151f038ed2d49f9b4b08cbe5a48a9308df
FACT 批准门 = approving_gate "GATE-1-FUTURES-MEASUREMENT-IDENTITY-SCOPE"（identity.json）
FACT admission.human_decision = APPROVED（approver human-operator，decided_at/admitted_at 2026-09-23T00:00:00Z）
FACT classification = R2（lock.json）· research_line = ECONOMIC_EDGE
FACT 三条搜索锚点（只作检索入口，不是答案）：
     lock 186baa8b… · measurement-side declaration fingerprint 6387afe9… · mapping 186f2cde…
```

## 3. Historical Timeline（含 commit 与状态）

| 阶段 | 时间（UTC） | artifact | commit | 状态 |
|---|---|---|---|---|
| T0/T1 Spot 前身 `BM-EDGE-ROUNDTRIP-1` 治理工件 | 2026-09-20T18:23 | `docs/research/BM-EDGE-ROUNDTRIP-1/*` | `c770352` | FACT（HG-BM-07A governance artifacts） |
| T4/T5 Spot 的 Dataset 物化 + ResearchRun | 2026-09-20T19:03 | Spot `dataset_identity.json` | `52cc68d` | FACT（HG-BM-04 T4/T5 materialization） |
| Futures Gate-1 决策包（批准） | 2026-09-23（基线 `e458222`） | `docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md` | 文档日期 2026-09-23 | FACT（APPROVED / MATERIALIZED，批准值见 §6） |
| Futures admission / identity / lock / dataset_declaration / identity_binding / bbo_policy / t4_final_declaration | 工件内时间 2026-09-23T00:00:00Z | `docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/*` | **首次进入 git：`2e0bae4`（2026-09-25T22:54）** | FACT（artifact 时间与 commit 时间不同） |
| SOLUSDT 纳入 governed symbol set | 2026-09-26T00:33 | `src/sigforge/contracts/futures_measurement.py`（`GOVERNED_MIN_NOTIONAL["SOLUSDT"]=5`）+ `docs/governance/2026-09-25-sol-governed-venue-floor.md` | `0c76e0b` | FACT（原设计 universe 仍为 BTC/ETH；`DEFAULT_RESEARCH_UNIVERSE` 注释明写 "Gate 1: BTC/ETH"） |
| HG-1 measurement declarations r3–r7（SOLUSDT 24h） | 2026-09-25 → 09-26 | `docs/research/.../declarations/hg1-solusdt-roundtrip-3..7.json` | `d45cfbe`/`5628a1e`/`9026448` 等 | FACT（属 measurement authorization，**不是** research dataset window） |
| HG-1 Attempt #5 真实测量成功 | 2026-09-26T05:50 | evidence.jsonl（attempt HG-1-SOLUSDT-5#1） | 无（运行状态，gitignored） | FACT |

```text
FACT 检索"是否曾删除过 futures unit 文件"：git log --all --diff-filter=D 对
     docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/* → 无任何命中 ⇒ 没有历史文件被删除
FACT 检索 "BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET"（Spot 的 dataset_ref 命名式）
     在全部 ref → 0 命中 ⇒ futures 的 T4 DatasetIdentity 记录**从未存在过**
FACT 检索 "PENDING_GATE_2" 历史 → 最早出现在 2e0bae4（即 futures 工件首次进入 git 时）
```

## 4. Original Dataset Evidence（逐字段，原始设计）

### 4.1 直接来源（Gate-1 决策包 §2 A1，标注"已由指令明确的部分（不再猜测）"）

```text
FACT venue        = Binance
FACT market       = USDT-M Futures
FACT instrument   = linear perpetual
FACT settlement   = USDT
FACT symbols      = BTCUSDT / ETHUSDT
FACT 不得复用 Spot unit BM-EDGE-ROUNDTRIP-1（Gate-1 §1、§2 A1）
```

### 4.2 admission.json（T0–T3 原始 admission）

```text
FACT data_universe = {venue: binance, market: "USDT-M_FUTURES", instrument: linear_perpetual,
                      settlement_asset: USDT, symbols: [BTCUSDT, ETHUSDT],
                      symbol_source: T3_MEASUREMENT_AUTHORIZATION_BM-AUTH-2,
                      symbol_rule: "authorized symbol_allowlist 必须是本 unit market class 的子集"}
FACT expected_evidence = "REAL_EXCHANGE_FILL -> ROUND_TRIP -> NET ECONOMIC RETURN / BPS -> DIRECTIONAL_TRADE_EDGE
                          (evidence_type DIRECTIONAL_TRADE_EDGE, measurement_source measured)"
FACT measurement_window = {start_utc: "PENDING_GATE_2", end_utc: "PENDING_GATE_2",
                           rule: "bounded Human-Gate-authorized window; the real window is fixed by
                                  read-only preflight + Gate 2 before REAL_MEASUREMENT_AUTHORIZED can be considered"}
FACT claim_boundary = "measurement-only: 本 unit 产出实测 Economic Edge evidence，永不复述或继承 IC Claim Plane 语义"
FACT budget = {automatic_loop: false, maximum_capital_usdt: 50, maximum_open_measurement: 1,
               measurement_attempt_cap: 60, valid_sample_target: 50,
               tests_conducted_max: 0, rationale: "本测量线不做 hypothesis 检验"}
FACT parent_unit_id = null · predecessor_ids = []
FACT prereg_spec_path = docs/governance/2026-09-23-futures-measurement-gate1-decision-package.md
```

### 4.3 identity.json（原始研究身份）

```text
FACT dataset_declaration.declaration_ref = docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json
FACT identity_payload = {research_line: ECONOMIC_EDGE, evidence_domain: REAL_EXCHANGE_FILL,
                         evidence_type: DIRECTIONAL_TRADE_EDGE, measurement_semantics: ROUND_TRIP,
                         research_timeframe: EVENT_DRIVEN, strategy_timeframe: EVENT_DRIVEN,
                         strategy_logic_fingerprint: NOT_APPLICABLE,
                         hypothesis_family_id: EXECUTION_ECONOMIC_EDGE, factor_family_ids: []}
FACT notional_policy = {BTCUSDT: "50", ETHUSDT: "50"}
FACT protocol_metadata = {leverage: 20, margin_mode: CROSS, position_mode: HEDGE}
FACT measurement_procedure_identity = bm-economic-edge-roundtrip-v1
```

### 4.4 lock.json（T0 LOCK）

```text
FACT dataset_fingerprint = 22fb7115dc97107f250765030d7042275f817affdf91b2a8a9a7efc8033d3a42
FACT dataset_fingerprint_basis 原文 = "fingerprint of the Gate 1 futures dataset declaration contract
                                        (metadata only); the T4 final declaration with the real measurement
                                        window is produced after preflight / Gate 2 and is deliberately NOT
                                        pre-committed here (no fabrication)"
FACT dataset_refs = [{ref: "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json",
                      evidence_role: DIRECTIONAL_TRADE_EDGE,
                      binding: "the declared measurement dataset; its canonical payload fingerprint is the
                                dataset_identity_fingerprint in identity_binding.json"}]
FACT research_timeframe = strategy_timeframe = EVENT_DRIVEN
FACT timeframe_basis 原文 = "the measurement is driven by human-authorized entry/exit lifecycle events,
                             not by bar sampling (Economic Edge procedure semantics)"
FACT strategy_logic_fingerprint = NOT_APPLICABLE（不伪造交易策略）
FACT classification = R2（independent USDT-M Futures measurement unit approved by Gate 1）
```

### 4.5 dataset_declaration.json / identity_binding.json / bbo_policy.json

```text
FACT dataset_declaration.json：canonical_scope.window_start = window_end = "PENDING_GATE_2"；
     symbol_allowlist = [BTCUSDT, ETHUSDT]；maximum_notional {BTCUSDT:50, ETHUSDT:50}；maximum_capital "50"；
     dataset_identity_fingerprint = 6387afe9…（= Gate-1 声明身份，被 r3–r7 的
     dataset_provenance.gate1_dataset_declaration_fingerprint 引用）
FACT identity_binding.json：kind futures_measurement_identity_binding ·
     dataset_identity_fingerprint 6387afe9… · hypothesis_identity_fingerprint 186f2cde… ·
     lock_sha256 186baa8b… · measurement_identity_sha256 633b5603…
FACT bbo_policy.json（approved 2026-09-23）：authority_clock = local_receive_time ·
     required_legs = [entry, exit] · freshness = "fresh arrival-BBO evidence required for both legs" ·
     continuous_capture = "BOUNDED_MEASUREMENT_WINDOW" · missing_or_stale_rule =
       "UNKNOWN -> EconomicSample != COMPLETE -> not counted toward valid_sample_target" ·
     forbidden_backfill = [zero, current_quote, estimated_quote, synthetic_quote, fallback_quote]
```

### 4.6 Gate-1 工件契约测试（设计意图的直接证据）

```text
FACT tests/test_futures_gate1_artifacts.py:
     · test_dataset_declaration_fingerprint_is_the_dataset_identity —— futures 的
       "dataset identity" 被定义为 **dataset_declaration 的 payload 指纹**（声明身份）；
     · test_identity_binding_matches_the_lifecycle_identity_contract —— identity_binding 的
       dataset_identity_fingerprint 与 lifecycle identity 契约一致；
     · t4.dataset_provenance.gate1_dataset_declaration_fingerprint == gate1.dataset_identity_fingerprint
     ⇒ 在 futures Gate-1 的设计里，声明身份**就是** dataset identity；从未设计一个字节级 DatasetIdentity。
```

## 5. Source Recovery

```text
FACT 原始数据源 = Binance USDT-M Futures 的**真实成交事实**（REAL_EXCHANGE_FILL），
     以 round-trip lifecycle 为单位，配 arrival-BBO 证据与 realized funding income。
     证据：Gate-1 §2 A1（venue/market/instrument/settlement）、admission.expected_evidence、
           identity.identity_payload.evidence_domain=REAL_EXCHANGE_FILL、
           dataset_declaration.evidence_domain/measurement_semantics、
           lock.economic_edge_semantics.{evidence_domain, measurement_source, measurement_semantics}
FACT 原始设计**不是** file-based 市场数据（无 OHLCV / 无 CSV / 无 parquet / 无 S3 / 无 CryptoHFTData 引用）
FACT 原始设计的 dataset 表示 = **声明工件本身**：identity.json.dataset_declaration.declaration_ref
     指向 docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json
     （同构先例见 §9：Spot unit 的 T4 记录以声明文件为 identity-bearing file）
```

## 6. Universe Recovery

```text
FACT 原始设计 universe = BTCUSDT, ETHUSDT（Gate-1 §2 A1 + admission.data_universe.symbols +
     identity.notional_policy + dataset_declaration.canonical_scope.symbol_allowlist，四处一致）
FACT Gate-1 默认研究 universe 常量 = ("BTCUSDT","ETHUSDT")，且注释明写
     "The historical Gate-1 universe is never widened by adding a governed floor."
FACT SOLUSDT 是**后来的**新增（0c76e0b，2026-09-26T00:33）：
     "HG-1 Human Decision 2026-09-25: SOLUSDT floor = 5 USDT, approved for inclusion under the same
      Gate-1 governed-venue-floor semantics as BTC/ETH" —— 属 governed symbol support 的扩展，
      **不是**原始 research dataset universe 的定义。
FACT Attempt #1–#5 实际测量 symbol = SOLUSDT（measurement declaration scope），
     与原始设计 universe（BTC/ETH）不同 —— 见 §13 对照。
```

## 7. Window Recovery

```text
FACT 原始设计**明确拒绝**在 Gate-1 固定数据集窗口：
     admission.measurement_window.start_utc = end_utc = "PENDING_GATE_2"
     rule 原文 = "the real window is fixed by read-only preflight + Gate 2 before
                  REAL_MEASUREMENT_AUTHORIZED can be considered"
     Gate-1 §6 批准记录：measurement window = PENDING_GATE_2（真实窗口由 preflight / Gate 2 确定）
     lock.json.dataset_fingerprint_basis 原文 = "the T4 final declaration with the real measurement window is
                                                produced after preflight / Gate 2 and is deliberately NOT
                                                pre-committed here (no fabrication)"
FACT 因此：原始设计**没有** dataset window 值 —— 它不是"丢失"，而是"从未定义"。
FACT 后来的窗口都不是 research dataset window：
     · Attempt #1 r3：2026-09-25T14:50:29Z → 2026-09-26T14:50:29Z
     · r4：2026-09-26T02:00:00Z → 2026-09-27T02:00:00Z
     · r5：2026-09-26T02:00:00Z → 2026-09-27T02:00:00Z
     · r6：2026-09-26T05:00:00Z → 2026-09-27T05:00:00Z
     · r7（Attempt #5 成功）：2026-09-26T05:50:00Z → 2026-09-27T05:50:00Z
     这些是 **measurement authorization window**（每次 24h），依本轮 §9/§18
     **绝对不能**倒灌为 research dataset window。
FACT Spot unit 的对照：其 dataset window 是真实固定的
     2026-09-22T00:00:00Z → 2026-11-06T00:00:00Z（在其 T4 声明里）。
```

## 8. Granularity Recovery

```text
FACT granularity = EVENT_DRIVEN，观测单位 = 一次 human-authorized entry→exit round-trip lifecycle
     证据：identity.identity_payload.research_timeframe = strategy_timeframe = "EVENT_DRIVEN"；
           lock.timeframe_basis 原文 = "driven by human-authorized entry/exit lifecycle events,
           not by bar sampling"；admission.expected_evidence = REAL_EXCHANGE_FILL → ROUND_TRIP；
           dataset_declaration.measurement_semantics = "ROUND_TRIP"；
           bbo_policy.required_legs = [entry, exit]（两腿各自要求 fresh arrival-BBO）
FACT 明确**不是**固定 bar 采样（无 1m/5m/15m/1h 定义，无 bar_size/interval/sampling_frequency 字段）
FACT 报价证据的粒度是 venue 事件流级别：bbo_policy.authority_clock = local_receive_time、
     freshness（两腿 fresh）、capture = BOUNDED_MEASUREMENT_WINDOW；
     实际执行中用 REAL_VENUE_MARKET_STREAM@binance_usdm:bookTicker（ACTUAL MEASUREMENT FACT，见 §13）
FACT 无任何历史 artifact 定义 tick / L2 depth / order book depth 级 dataset
```

## 9. Schema / Representation Recovery

```text
FACT event schema（原始设计）= EconomicSample 契约：
     evidence: REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN / BPS → DIRECTIONAL_TRADE_EDGE
     measurement_source = measured；evidence_type = DIRECTIONAL_TRADE_EDGE
FACT 数据集表示（原始设计）= 声明工件（identity.json.dataset_declaration.declaration_ref →
     dataset_declaration.json），非外部数据文件
同构先例（同一仓库、同一 procedure、更早的 unit）：
FACT Spot unit BM-EDGE-ROUNDTRIP-1 的 T4 记录 docs/research/BM-EDGE-ROUNDTRIP-1/dataset_identity.json：
     kind = bootstrap_measurement_dataset_identity_record
     dataset_ref = "BM-EDGE-ROUNDTRIP-1-MEASUREMENT-DATASET"
     identity_bearing_files = ["docs/research/BM-EDGE-ROUNDTRIP-1/measurement_dataset_declaration.json"]
     dataset_window = {first: 2026-09-22T00:00:00Z, last: 2026-11-06T00:00:00Z}
     dataset_sha256 = 2cf86abf7559eae8b84b9c911f757703781c2c209fc96a1d9de37d8029dd5446
     dataset_identity_fingerprint = 14031bc889f071bf26f4c2dbdd12cd85b9970945adfcdc7669fde8c7e3febec7
     declaration_fingerprint = c50fd44733d1c8edbf428cc0b604082d8f863c7a675b892695f6be61e41f9ab2
FACT 本轮只读重算（该 unit 三个值全部 MATCH）：
     DatasetIdentity(dataset_ref, files=[该声明文件], lock_sha256, dataset_window).dataset_sha256
       == 2cf86abf…5446 ✔
     其 dataset_identity_fingerprint == 14031bc8…bec7 ✔
     dataset_declaration_payload(该声明内容) 的指纹 == c50fd447…9ab2 ✔
     ⇒ T4 模板**可执行且可复现**：dataset = 声明工件本身，window = 声明中的窗口
FACT futures unit **没有** dataset_identity.json；且全 ref 检索
     "BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET" = 0 命中 ⇒ futures 的 T4 步骤从未执行
```

## 10. File / Row Recovery

```text
FACT futures unit 目录内容（无任何外加数据文件、无 manifest、无 rows 记录）：
     admission.json · authorization.json · bbo_policy.json · dataset_declaration.json · identity.json ·
     identity_binding.json · lock.json · t4_final_declaration.json · account_scope*.json ·
     declarations/（r1–r5 已提交 + r7 untracked）· evidence/sample1.json（旧链历史样本）
FACT rows = 从未记录（不可确定）：valid_sample_target = 50 是**目标**，不是 dataset 行数；
     dataset_declaration 中无 rows 字段值；T4 未执行故无字节级/行级记录
FACT 可确定属于"目标/预算"而非 dataset 规模：valid_sample_target 50 · attempt_cap 60 ·
     maximum_open_measurement 1 · maximum_capital 50 USDT
CONFLICT（命名冲突，须按 provenance 分辨，不得合并）：
     · Gate-1/admission 的 valid_sample_target = 50、measurement_attempt_cap = 60（unit 级测量战役目标）
     · HG-1 declarations 的 valid_sample_target = 1、attempt_cap = 1（每次 declaration 的 attempt 上限）
     二者是不同平面的字段，同名但语义不同（FACT: 两处 artifact 各自明确）。
```

## 11. Fingerprint Namespace Analysis（§13 要求逐一回答）

| # | fingerprint | 生成函数 / payload | 出现位置 | 能否重算 | 性质 |
|---|---|---|---|---|---|
| A | `d150967b…b9688a` | `dataset_declaration_contract_fingerprint()` = fingerprint(frozen contract payload) | 也是 Spot unit 的 `lock.dataset_fingerprint` | ✔（常量函数） | 合约常量，**非**任何单元的数据身份 |
| B | `22fb7115…3d3a42` | lock.json `dataset_fingerprint`；basis 原文为 "Gate 1 futures dataset declaration contract (metadata only)" | futures `lock.json` | ✘ 无法由当前 artifact 内容重算（payload 形态不同） | **metadata declaration identity**、per-unit |
| C | `b2fbbe5a…e0199a` | `DatasetIdentity.dataset_identity_fingerprint`（payload = dataset_ref + dataset_sha256 + fingerprint_target + lock_sha256 + version） | 本轮只读探针（非持久化） | ✔ 可重算（同输入同身份） | **字节级 identity**（manifest hash 派生） |
| D | `6387afe9…346a3d` | `dataset_declaration_fingerprint(payload)`（Gate-1 声明，target `bootstrap_measurement_dataset_declaration_v1`） | `dataset_declaration.json`、`identity_binding.json`、r3–r7 declarations | ✘ 当前无法由其自身内容重算（重算得 `0c93e771…`；去掉 5 个 economic-edge 扩展字段得 `f191a0e6…`，均不等） | **measurement-plane Gate-1 declaration identity** |
| E | `2cf86abf…5446` / `14031bc8…bec7`（Spot） | `DatasetIdentity`（files = Spot 声明文件） | Spot `dataset_identity.json` | ✔ 两者皆 MATCH | 字节级 dataset identity（T4 模板实证） |
| F | `c50fd447…9ab2`（Spot） | Spot 声明的 canonical payload 指纹 | Spot `dataset_identity.json.declaration_fingerprint` | ✔ MATCH | 声明身份（与字节身份分开记录，二者都被保存） |

```text
FACT dataset_manifest.lock_dataset_fingerprint_is_not_byte_identity() 明确定义：
     若 lock.dataset_fingerprint == DatasetIdentity.dataset_sha256 → 返回
     "LOCK_FINGERPRINT_CONFLATED_WITH_DATASET_BYTES"（即契约**禁止**把 B 与字节身份混为一谈）
FACT 结论：A/B/D 全是 metadata/声明身份，C/E 才是字节身份；四者不可互相冒充。
```

## 12. Spot → Futures Transition（§15 四选一）

```text
FACT 判据：
     · futures admission.parent_unit_id = null · predecessor_ids = []
     · futures 工件中**不存在** supersedes / derived_from / forked_from / replacement / migration 字段
     · Gate-1 §1 与 §2 A1 明写"不得复用 BM-EDGE-ROUNDTRIP-1"，且 identity builder 拒绝复用 Spot/RG-05 引用
     · Spot 与 Futures 是两个独立 LOCK（3718e08f… vs 186baa8b…），identity/声明/lock/window 各自独立
结论 = **B. 独立新 Research Unit**（不是 supersede，不是复制，也不是无法判断）
     —— 但两者共享同一 procedure（bm-economic-edge-roundtrip-v1）与同一 Economic Edge 证据语义，
        并且 Spot 是 Futures 的**同构先例模板**（T4 记录形态），不是其父节点。
     Spot 的 dataset window（2026-09-22 → 2026-11-06）不得被当作 futures 的窗口。
```

## 13. Original Design vs Actual Measurement

| 维度 | Original Design（2026-09-23，Gate-1 批准） | Actual Measurement（2026-09-25/26，Attempt #1–#5） |
|---|---|---|
| venue / market | Binance / USDT-M Futures / linear perpetual / USDT | 同（Binance USDT-M Futures，MAINNET，HEDGE/CROSS/20x） |
| symbol | **BTCUSDT, ETHUSDT** | **SOLUSDT**（r3–r7 declaration scope） |
| window | **PENDING_GATE_2（设计上未定义）** | 每次 24h 授权窗口（r7：2026-09-26T05:50Z → 09-27T05:50Z） |
| granularity | EVENT_DRIVEN，一次 entry→exit round-trip | 同（一次真实 round-trip；两腿 arrival-BBO） |
| 数据源事实 | REAL_EXCHANGE_FILL（venue truth） | 真实 order/fill/commission + WebSocket bookTicker arrival-BBO + realized income；store `data/orderbook_timeseries.db` |
| dataset 表示 | 声明工件（dataset_declaration.json） | 无字节级 dataset 工件；T4 从未执行 |
| 样本规模目标 | valid_sample_target 50 / attempt_cap 60 | 每次 declaration target 1 / cap 1（HG-1-SOLUSDT-5 已消耗） |
| 状态 | APPROVED / MATERIALIZED（identity/lock/declaration 已落地） | Attempt #5 = COMPLETE（EconomicSample 3613f721…6ed7；CanonicalSequence 15a5e87b…df17；net_bps -10.828361） |

```text
FACT 上述右列属 ACTUAL MEASUREMENT FACT，**不得**倒灌覆盖左列原始设计（本轮 §18）。
```

## 14. FACT / INFERENCE / UNKNOWN / CONFLICT 汇总

```text
FACT：venue=Binance · market=USDT-M Futures · instrument=linear perpetual · settlement=USDT
FACT：原始 universe = BTCUSDT/ETHUSDT · 原始 granularity = EVENT_DRIVEN（round-trip lifecycle）
FACT：原始 event schema = REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN → DIRECTIONAL_TRADE_EDGE
FACT：原始 dataset 表示 = 声明工件（identity.json.dataset_declaration.declaration_ref）
FACT：原始设计**未定义** dataset window（PENDING_GATE_2），且明文说明"不预先提交（no fabrication）"
FACT：Spot unit 的 T4 记录可完全重算 ✔（模板可用）
FACT：futures 的 T4 记录从未存在过（全 ref 0 命中；亦无任何历史文件被删除）
UNKNOWN：futures dataset window（start/end）· dataset rows
CONFLICT-1：unit 工件声明 hypothesis_mapping_fingerprint = 186f2cde…（旧链），
            而 registry ACTIVE 行与 r6/r7 实测绑定 1399e22d…（新链）
CONFLICT-2：原始 design universe（BTC/ETH）与实际测量 symbol（SOLUSDT）
CONFLICT-3：`dataset_declaration.json.dataset_identity_fingerprint`（6387afe9）无法由其自身内容重算
CONFLICT-4（命名）：valid_sample_target/attempt_cap 在两个平面上同名不同义（50/60 vs 1/1）
INFERENCE（仅辅助，不得进入 canonicalization）：
     futures 的 T4 记录若按 Spot 模板生成，其 identity_bearing_files 可能是
     ["docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json"]；
     但该文件当前 window 为 PENDING_GATE_2 ⇒ 字节身份取决于窗口，故当前**结构性未定**
```

## 15. DatasetIdentity Reconstructability

```text
FACT T4 ladder（normative，docs/governance/2026-09-20-hg-bm-07-research-binding-decision.md §6）：
     T0 Research Unit LOCK → T1 Hypothesis identity fixed → T2 Procedure/Inclusion frozen →
     T3 Measurement Authorization → **T4 Final Measurement Dataset materialized + fingerprint frozen** →
     T5 ResearchRun → T6 Measurement → T7 Real Exchange Fill → T8 EconomicSample → T9 DIRECTIONAL_TRADE_EDGE
     Invariant 原文："T4 MUST precede any real Measurement / Real Fill. No later real outcome may
     retroactively change the Research Binding, Hypothesis Identity, Measurement Procedure,
     Inclusion Contract or Dataset Identity."
FACT futures unit 的实际时序：T6/T7/T8 已发生（Attempt #1–#5，含真实成交），**T4 从未执行**
     ⇒ 与上述 invariant 冲突（本审计只记录，不修复）
FACT 因此 futures 的字节级 DatasetIdentity **不可无损重建**，理由不是"历史值丢失"，而是：
     (i) T4 从未执行；
     (ii) 其 identity-bearing 输入（声明工件）包含 canonical_scope.window_start/end，
          而该窗口在设计上被推迟（PENDING_GATE_2）⇒ 字节身份在当前状态下**结构性地未定**；
     (iii) 用 Attempt #5 的 24h 授权窗口填充属 §18 明令禁止的倒灌。
```

## 16. Remaining Provenance Blockers

```text
B-1 [Human input] futures 的 measurement dataset window（start/end）—— 历史从未定义；
    在它被定义前，声明工件字节（进而 dataset_sha256 / DatasetIdentity 指纹）无法确定
B-2 [Human input] 是否承认"measurement unit 的 dataset = 声明工件"这一 T4 形态（Spot 先例）适用于
    futures；以及该 T4 物化应由谁/在何时执行（T4 必须早于真实测量的 invariant 已被打破，需裁定补救方式）
B-3 [record] unit 工件 mapping 指纹（186f2cde，旧链）与 ACTIVE 注册映射（1399e22d，新链）不一致
B-4 [record] original design universe（BTC/ETH）与实测 symbol（SOLUSDT）不一致
B-5 [record] dataset_declaration.json 的 6387afe9 不能由其自身内容重算
B-6 [record] valid_sample_target / attempt_cap 跨平面同名不同义（50/60 vs 1/1）
```

## 17. Conclusion（§19 十问 + §20 表 + §31 三问）

### 17.1 十问直答

```text
1. 最初何时出现：工件时间 2026-09-23T00:00:00Z（Gate-1 批准/materialized，基线 e458222）；
   首次进入 git 于 2026-09-25T22:54（commit 2e0bae4）。
2. 最初研究目的：measurement-only 的 Economic Edge 测量单元——产出真实的
   REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN 证据（DIRECTIONAL_TRADE_EDGE）；
   无 strategy logic（NOT_APPLICABLE）、不做 hypothesis 检验、不复述 IC Claim Plane 语义。
3. 最初数据源：Binance USDT-M Futures 的真实成交事实（venue truth）+ 两腿 arrival-BBO + realized funding income。
4. 最初市场/venue：Binance · USDT-M Futures · linear perpetual · USDT 结算。
5. 最初 symbol universe：BTCUSDT, ETHUSDT。
6. 最初数据时间窗口：**设计上未定义**（PENDING_GATE_2，明文"deliberately NOT pre-committed"）。
7. 最初数据粒度：EVENT_DRIVEN——一次 human-authorized entry→exit round-trip lifecycle；
   非 bar 采样。
8. 最初数据结构/schema：EconomicSample（entry/exit REAL_EXCHANGE_FILL 事件 + fee + funding + net bps），
   evidence_type DIRECTIONAL_TRADE_EDGE、measurement_source measured；
   dataset 表示 = 声明工件 dataset_declaration.json。
9. 当初是否保存了可重建 DatasetIdentity 的 Dataset Definition：
   **否**（无 dataset_identity.json；T4 从未执行；且窗口被有意推迟 ⇒ 字节身份结构性未定）。
   对照：Spot unit 保存了完整 T4 记录且本轮重算全部 MATCH。
10. 不能猜的缺失字段：dataset window（start/end）· rows · 由此决定的 dataset 工件字节与
    dataset_sha256 / DatasetIdentity 指纹 · T4 物化的执行归属与补救方式。
```

### 17.2 核心表（原始设计）

| 字段 | 原始设计值 | 证据 artifact | commit | 状态 |
|---|---|---|---|---|
| source | Binance USDT-M Futures venue truth（REAL_EXCHANGE_FILL，round-trip 为观测单位） | `2026-09-23-futures-measurement-gate1-decision-package.md` §2 A1；`admission.json`；`identity.json`；`lock.json` | 文档 2026-09-23 / 入库 `2e0bae4` | FACT |
| market | USDT-M_FUTURES | `admission.json.data_universe`；Gate-1 §2 A1 | 同上 | FACT |
| venue | binance | `admission.json.data_universe.venue`；Gate-1 §2 A1 | 同上 | FACT |
| symbols | BTCUSDT, ETHUSDT | `admission.json.data_universe.symbols`；`identity.json.notional_policy`；`dataset_declaration.json.canonical_scope.symbol_allowlist`；Gate-1 §6 | 同上 | FACT |
| window | **PENDING_GATE_2（设计上未定义）** | `admission.json.measurement_window`；`dataset_declaration.json.canonical_scope`；`lock.json.dataset_fingerprint_basis`；Gate-1 §6 | 同上 | **UNKNOWN（从未定义）** |
| granularity | EVENT_DRIVEN（一次 round-trip lifecycle；两腿 fresh arrival-BBO） | `identity.json.identity_payload`；`lock.json.timeframe_basis`；`bbo_policy.json` | 同上 | FACT |
| event schema | REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN/BPS → DIRECTIONAL_TRADE_EDGE | `admission.json.expected_evidence`；`dataset_declaration.json`；`lock.json.economic_edge_semantics` | 同上 | FACT |
| files | 无外部数据文件；dataset 表示 = 声明工件 `dataset_declaration.json` | `identity.json.dataset_declaration.declaration_ref`；`lock.json.dataset_refs`；Spot T4 先例 | Spot：`52cc68d` | FACT（futures 的 T4 记录缺失） |
| rows | 未记录；valid_sample_target 50 是目标而非行数 | `admission.json.budget` | 同上 | **UNKNOWN** |
| construction | human-authorized entry→exit 真实 round-trip，逐腿 arrival-BBO + 真实 fee + realized funding income 归因；procedure `bm-economic-edge-roundtrip-v1` | Gate-1 §2 A5；`bbo_policy.json`；`lock.json.evaluation_contract` | 同上 | FACT |

### 17.3 Original Design vs Actual Measurement —— 见 §13 表（此处不重复）

### 17.4 §31 三问直答

```text
数据源：    可以确定
            artifact = 2026-09-23-futures-measurement-gate1-decision-package.md（§2 A1）、
                       docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/{admission,identity,lock,dataset_declaration}.json
            commit   = 文档 2026-09-23（基线 e458222）/ 入库 2e0bae4
            字段     = data_universe / expected_evidence / identity_payload.evidence_domain /
                       economic_edge_semantics.evidence_domain+measurement_source

时间窗口：  无法确定（历史从未定义）
            artifact = admission.measurement_window / dataset_declaration.canonical_scope.window_* /
                       lock.dataset_fingerprint_basis / Gate-1 §6 批准记录
            commit   = 文档 2026-09-23 / 入库 2e0bae4
            字段     = start_utc = end_utc = "PENDING_GATE_2"（明文"deliberately NOT pre-committed"）
            说明     = 这不是"丢失"，而是初始设计**有意推迟**；r3–r7 的 24h 窗口属 measurement authorization，
                       依 §18 不得倒灌为 research dataset window

数据粒度：  可以确定
            artifact = identity.json.identity_payload（research_timeframe/strategy_timeframe）、
                       lock.json.timeframe_basis、bbo_policy.json、dataset_declaration.measurement_semantics
            commit   = 入库 2e0bae4
            字段     = "EVENT_DRIVEN" ×2 + "ROUND_TRIP" + required_legs [entry, exit]
```

## 18. Final State

```text
STATE B — PARTIAL DATASET DEFINITION RECOVERED

Recovered（FACT）：source · market · venue · instrument · settlement · universe(BTC/ETH) ·
                   granularity(EVENT_DRIVEN) · event schema(EconomicSample/DIRECTIONAL_TRADE_EDGE) ·
                   dataset 表示（声明工件，含 Spot T4 模板且已实证可重算） · construction/procedure
UNKNOWN（并非丢失，而是从未定义）：dataset window · rows · 由窗口决定的字节身份
CONFLICT：mapping 指纹新旧链不一致 / design universe vs 实测 symbol / 6387afe9 不可重算 /
          valid_sample_target·attempt_cap 跨平面同名不同义
Human input still required：是否以 §16 B-1/B-2 的方式补齐 futures 的 dataset window 与 T4 物化，
          （并裁定 T4 必须早于真实测量的 invariant 已被打破后的补救方式）

DatasetIdentity reconstruction: POSSIBLE ONLY AFTER the dataset window is defined ——
          当前不可无损重建（无猜测、无倒灌）。
```

```text
本轮零写入 / 零修复 / 零 commit / 零 push。发现的所有问题（含 T4 invariant 冲突、
fingerprint namespace 冲突、mapping 新旧链不一致）仅记录，未修改任何文件或 artifact。
```

# Research → Authority Convergence — NEW FUTURES CANONICAL IDENTITY (OPTION A)

> **Date (UTC):** 2026-09-25T13:40Z · **HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`（未变，无 commit/push）
> **Language:** 简体中文 · HISTORICAL FACT / NEW HUMAN-APPROVED DECLARATION / INFERENCE / HUMAN DECISION

## Historical Fact

```text
FACT 旧 Futures identity chain fingerprint = 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb
     其三个 identity 字段在仓内不存在（见 2026-09-25-drc01-identity-provenance-trace.md）
FACT 四个历史 human-approved 工件保持原样（未改写/未重算）：t4_final_declaration.json ·
     identity_binding.json · dataset_declaration.json · evidence/sample1.json（sha256 753571454BE6151B…）
FACT sample1 仍属旧链；未迁移、未复制、未改 economic_sample_id / hypothesis_identity_fingerprint
HUMAN DECISION 该链判定为 HISTORICAL / SUPERSEDED（仅在报告中记录，不新增 lifecycle 状态、不改 registry 旧行）
```

## New Human-approved Canonical Declaration

```text
research_hypothesis_ref  = EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP
production_hypothesis_id = EXECUTION_ECONOMIC_EDGE_FUTURES
effective_version        = v1
research_unit_ref        = BM-EDGE-FUTURES-ROUNDTRIP-1
lock_sha256              = 186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035
mapping_fingerprint      = 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234（既有算法重算 MATCH）
```

## 新主线实际状态

| 环节 | 真实状态 |
|---|---|
| Mapping | **REGISTERED**：`docs/registries/hypothesis_mappings.jsonl` 2 行（原 1 行未动）；futures unit 恰好 1 行 ACTIVE，`mapping_fingerprint=1399e22d…`；`validate(new identity)=True`；二次 register 幂等（行数不变） |
| Research authorization | **NOT COVERING THE NEW CHAIN**：`authorization.json`（BM-AUTH-2）只绑定 research_unit_ref + procedure_identity + scope/caps/symbols/window（**无 hypothesis identity 字段**；window 字段为 `PENDING_GATE_2`）；绑定身份的声明是 `t4_final_declaration.json`，其 `hypothesis_mapping_fingerprint` = **186f2cde…（旧链）** |
| ResearchUnit | RESOLVED（BM-EDGE-FUTURES-ROUNDTRIP-1，LOCKED，cost_model_ref=economic-measurement-contract:9c596df4…） |
| ResearchRun | **NOT FORMED**（新链下无 measurement；历史 run id `c3c8060a…` 属旧链） |
| CanonicalSequence | 新链下不存在（历史 sequence 属旧链） |
| ResearchResult | MISSING（producer/materialization seam 已实现，无新链输入） |
| ResearchEvidence | MISSING | 
| DecisionArtifact | BUILT（`ea813785…cfed`，未重建、未附着——缺 evidence 载体） |
| Qualification / Candidate / EvidencePackage / Certification | NOT RUN / NONE / MISSING / NOT RUN |
| Production Strategy Authority / StrategyDecision / TradeIntent / C07 / C08 / Mainnet | EMPTY / MISSING / MISSING / NOT REACHED / NOT REACHED / NOT REACHED |
| REAL_MEASUREMENT_AUTHORIZED | 历史授权（BM-AUTH-2）为 TRUE，但**不覆盖新 identity chain**（见上）；真实新测量 = 未授权、未执行 |
| REAL_TRADING_ELIGIBLE | FALSE（未修改）· Frozen Zone = ZERO-DIFF |

```text
FACT 全仓扫描：**没有任何工件绑定新 fingerprint 1399e22d…**（registry 行除外）
⇒ NEW CANONICAL IDENTITY = READY · MAPPING = REGISTERED · REAL MEASUREMENT = MISSING
```

## Verification

```text
FACT targeted：test_research_result_economic_adapter（含新注册断言）+ test_bootstrap_measurement_dataset +
     test_m2_research_unit + test_hg13_dataset_hypothesis = 70 passed · ruff F821/F401 clean ·
     architecture_boundary PASS · frozen_zone_integrity PASS（run_id 20260925T133624Z）
FACT 唯一代码改动：tests/test_research_result_economic_adapter.py（旧「registry 无 futures 行」断言更新为
     「恰好 1 行 ACTIVE + 新 fingerprint + validate=True + 不再报 HYPOTHESIS_MAPPING_INVALID」）
FACT 未修改：任何 contract / 生产逻辑 / Frozen Zone / REAL_TRADING_ELIGIBLE / 历史工件 / sample1
FACT 未创建：ResearchRun / ResearchResult / ResearchEvidence / Candidate / EvidencePackage /
     Certification / Authority / StrategyDecision / TradeIntent · 未发送任何订单
```

## Human Gate / Remaining blockers

```text
HG-1（当前 STOP）NEW REAL MEASUREMENT AUTHORIZATION：需要用**新 identity chain**执行一次真实 Futures
     round-trip measurement（新测量声明须绑定 mapping_fingerprint=1399e22d…，并给出有效测量窗口；
     历史 t4 窗口 2026-09-23T12:40Z–09-24T12:40Z 已关闭且绑定旧链）
     需要批准：research_unit_ref · new mapping fingerprint · authorization scope · procedure · required real sample
HG-2 n>1 economic edge metrics 聚合规则未定义（当前 fail closed）
HG-3 Certification approval（若未来出现 READY）· HG-4 Production Strategy Authority grant ·
HG-5 REAL MAINNET HUMAN GATE
```

## Final state

```text
STATE B — HUMAN GATE: NEW REAL MEASUREMENT AUTHORIZATION REQUIRED

新 canonical identity 已建立并注册（mapping_fingerprint = 1399e22d…）；历史 identity chain（186f2cde…）
与其四个工件、sample1 全部原样保留。未授权、未执行任何真实新测量；未创建任何 downstream artifact。
```

---

## HG-1 NEW REAL MEASUREMENT AUTHORIZATION — 执行记录（2026-09-25）

``text
HUMAN DECISION 批准：一次真实 SOLUSDT Futures round-trip（max_notional 50 / max_capital 50 / concurrent 1 /
required_real_sample 1 / attempt_cap 1 / 新 24h 未来窗口；必须绑定新链 mapping_fingerprint = 1399e22d…）

FACT 只读前置核验结果：
  - registry：futures mapping = exactly-one ACTIVE（1399e22d…）· validate(new identity) = True
  - BM-AUTH-2 authorization.json：symbol_allowlist = [BTCUSDT, ETHUSDT] ⇒ **不覆盖 SOLUSDT**；window 仍为 PENDING_GATE_2
  - 既有 canonical futures 声明 producer：draft_futures_identity / materialize_futures_identity
    （无 hypothesis-mapping 参数 ⇒ **无法在该声明中绑定 1399e22d…**）
  - 单位身份工件不可重制：identity.json 的 identity_sha256 已被 lock.json 引用（重制 = 身份冲突）
  - 环境：experiment0 profile = mainnet（testnet: false）；measurement order client 走 /fapi/v1/order

STATE C — BLOCKED（MEASUREMENT DECLARATION PRODUCER CANNOT BIND THE NEW CANONICAL IDENTITY）
需要在「既有 producer 可绑定 mapping_fingerprint」或「授权一个新声明 producer/schema 扩展」之间由 Human 裁定；
BM-AUTH-2 亦不覆盖 SOLUSDT。**未下单、未开启 live_confirmation、未改 Frozen Zone / REAL_TRADING_ELIGIBLE，未创建任何工件。**
``

---

## HG-1 BLOCKER ADJUDICATION = OPTION (1) — 执行记录（2026-09-25）

``text
HUMAN DECISION = OPTION (1)：批准最小 additive schema/producer 扩展，使 measurement declaration 可绑定 mapping_fingerprint
FACT 结论：现有 canonical 合约 **已具备** 该绑定（bootstrap_measurement_dataset.dataset_declaration_payload 的 hypothesis_mapping_fingerprint 参数，hex64 强校验）
     ⇒ 无需修改任何 schema/代码；本轮零代码改动（historical t4 即该字段的既有实例 EOF carry 旧链 186f2cde…）

NEW MEASUREMENT DECLARATION（既有 producer 生成，新路径，未覆盖历史）
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-1.json
  declaration fingerprint = 5fcc579f7c8f7ace4fcf3766bd6cffab1bcb6d1a591fa5ee85a03f32666f0798（verify_dataset_declaration = True）
  mapping_fingerprint = 1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234（registry ACTIVE 行 validate = True）
  research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1 · lock 186baa8b… · identity 7385dcc3…（均未变）
  scope: SOLUSDT · maximum_notional 50 · maximum_capital 50 · attempt_cap 1 · valid_sample_target 1 · concurrent 1
  window = 2026-09-25T14:50:29Z → 2026-09-26T14:50:29Z（24h；start > 决策时刻）
  supersedes_identity_chain = 186f2cde…（旧链仅记录，未改）

FACT 历史保护：t4 3E3F8744… · identity 409F1560… · lock 4C205B24… · sample1 753571454BE6151B… · authorization(BM-AUTH-2) 5B8D5034… 全部逐字节未变
FACT targeted：test_bootstrap_measurement_dataset + test_futures_gate1_artifacts + test_bootstrap_measurement_materialization = 48 passed
FACT 未下单 · 未改 live_confirmation · 未改 Frozen Zone / REAL_TRADING_ELIGIBLE · 未创建 EconomicSample/ResearchRun
STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED
``

---

## HG-1 SOLUSDT FUTURES — REAL ORDER PREVIEW（PREVIEW ONLY，2026-09-25）

``text
FACT canonical identity 复核：declaration 5fcc579f7c8f7ace4fcf3766bd6cffab1bcb6d1a591fa5ee85a03f32666f0798（valid=True）·
     mapping_fingerprint 1399e22d…（registry exactly-one ACTIVE，validate=True）· unit BM-EDGE-FUTURES-ROUNDTRIP-1 ·
     lock 186baa8b… · identity 7385dcc3… · authorization HG-1-SOLUSDT-1 · SOLUSDT · notional/capital 50/50 · attempt 1 · target 1
FACT runtime venue/environment：BinanceFuturesMeasurementOrderClient(credentials=...) 未覆盖 base_url ⇒ 默认
     https://fapi.binance.com（USDT-M MAINNET）；testnet=false；历史真实 sample 即经该 client 成交
FACT 实时参考行情（只读公开端点 /fapi/v1/*，2026-09-25T~14:57Z UTC）：last 119.5700 · mark 119.54155125 ·
     index 119.60599595 · bid 119.5400 · ask 119.5500；reference_price_source = /fapi/v1/ticker/price（既有
     fetch_reference_price 路径，未自创规则）
FACT SOLUSDT filters：status TRADING · PERPETUAL · quote USDT · stepSize 0.01 · minQty 0.01 ·
     MIN_NOTIONAL 5 USDT · tickSize 0.01
FACT 数量计算：raw = 50/119.57 = 0.41816… → 按 stepSize 0.01 向下取整 = 0.41 SOL
     estimated_notional = 0.41 × 119.57 = 49.0237 USDT ≤ 50 ✔ 且 ≥ 5 ✔
FACT direction = DETERMINED AT EXECUTION（procedure 于入场时决定 LONG/SHORT，preview 不猜测）；
     entry/exit order type = MARKET（既有 submit_entry / reduce-only 平仓路径；HEDGE 模式）
FACT 未调用任何 order endpoint · 未改 live_confirmation · 未改 Frozen Zone（ZERO-DIFF）·
     REAL_TRADING_ELIGIBLE = FALSE · 未创建 EconomicSample/ResearchRun/ResearchResult/ResearchEvidence
STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED
``

---

## HG-1 REAL ORDER — 授权后执行路径核验（2026-09-25，未下单）

``text
HUMAN DECISION 已收到：APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER
FACT 唯一可下单 runner = scripts/bm_edge_futures_sample1_execute.py，且其常量与工件读取均为**历史运行硬编码**：
     AUTH_ID = BM-AUTH-2（symbol_allowlist BTCUSDT/ETHUSDT，无 SOLUSDT；window 仍 PENDING_GATE_2）
     SYMBOL  = ETHUSDT（非本轮批准的 SOLUSDT）
     identity_binding.json / t4_final_declaration.json ⇒ hypothesis_identity_fingerprint = 186f2cde…（旧链）
     research_run_id 与每个 EconomicSample 的 hypothesis_identity_fingerprint 皆取自该旧链值
⇒ 该 runner 只能产出（a）ETHUSDT + BM-AUTH-2 的越权样本，或（b）绑定旧链 186f2cde… 的样本
   两者均被本轮明文禁止（symbol 必须 SOLUSDT；不得绑定旧链；不得污染历史）
FACT 不存在任何以 hg1-solusdt-roundtrip-1.json（1399e22d…）为输入的可执行 live 路径
FACT 凭据存在（BINANCE_API_KEY / BINANCE_API_SECRET = SET；integrations.yaml/.env 存在）⇒ 阻塞不在凭据
FACT 未调用任何 order endpoint · 未提交订单 · 未改 live_confirmation · 未改 Frozen Zone / REAL_TRADING_ELIGIBLE
STATE C — BLOCKED: EXECUTION PATH FOR THE NEW DECLARATION DOES NOT EXIST（需 Human 授权新增最小 live runner）
``

---

## HG-1 DECLARATION-DRIVEN RUNNER — 执行记录（2026-09-25）

`	ext
HUMAN DECISION = (1) APPROVE：实现并验证声明驱动测量执行路径（不延续旧订单授权）
NEW  src/sigforge/application/futures_declaration_measurement.py（声明校验 + preview + 确认门）
NEW  scripts/bm_edge_futures_declaration_execute.py（CLI：默认 preview-only；--execute 须精确确认串）
NEW  tests/test_futures_declaration_runner.py（8 passed）
FACT 校验链：declaration fingerprint → verify_dataset_declaration → registry mapping(exactly-one ACTIVE, 1399e22d…) →
     resolver(unit/lock/identity) → procedure/inclusion/exclusion/economic contract → scope(SOLUSDT,50/50,attempt1,target1,24h window) →
     venue TRADING → quantity(≤50USDT, ≥minNotional)
FACT fail-closed 已测：fingerprint/旧链/程序/符号/cap/attempt/authorization_id/window/venue/quantity/确认串
FACT ruff F821,F401 = clean · architecture_boundary = PASS · frozen_zone_integrity = PASS
FACT 本轮实际 preview 尝试：WINDOW_INVALID:not_open —— 声明窗口 2026-09-25T14:50:29Z 尚未开始（当前 UTC 2026-09-25T14:06:14Z）
     ⇒ runner 按设计 fail-closed，未生成订单参数、未下单
FACT live 分支（entry/close/flat/evidence 顺序）本轮**未实现**（脚本内显式 raise「LIVE_BRANCH_NOT_EXERCISED」）
     ⇒ 即使给出确认串也不可能下单（双重 fail-closed）
FACT 未调用任何 order endpoint · 未改 live_confirmation / Frozen Zone / REAL_TRADING_ELIGIBLE / 历史工件
STATE C — BLOCKED（window not yet open ＋ live sequencing seam 未实现）
`

---

## HG-1 LIVE EXECUTION BRANCH — 进展与缺口（2026-09-25）

`	ext
HUMAN DECISION = (A) APPROVE 完成 declaration-driven live execution branch（不授权下单）
NEW  futures_declaration_measurement.entry_plan(...)：PRECHECK —— direction 声明门（LONG/SHORT → BUY/SELL + HEDGE positionSide）
     + 实时 re-price sizing（caps/minNotional 校验）+ client_order_id 必填；tests 新增 1 项（共 9 passed）
FACT ruff F821/F401 = clean · architecture_boundary = PASS · frozen_zone_integrity = PASS

FACT 完成 live 分支仍需四项既有组件的现场接线（本轮未实现，均需真实基础设施或声明）：
  1) direction：仓内**不存在**方向决策代码（历史 runner 硬编码 BUY/LONG）⇒ 需 Human 声明本次 LONG/SHORT
     或授权一条方向规则；agent 不发明 → 现由 entry_plan 以 DIRECTION_REQUIRED fail-closed
  2) arrival-BBO：build_complete_sample 要求两腿均含 arrival_bbo_observation_id + arrival_slippage_usdt
     ⇒ 需既有 run_bounded_capture + ArrivalBboStore + bind_trade_fill_arrival（需实时 BBO 采集基础设施）
  3) funding/fee：build_complete_sample 调用 reconcile_fee 且要求 funding provenance ≠ UNKNOWN
     ⇒ 需既有 futures_funding_provenance + 真实 venue income 读取
  4) flat：需 FuturesPositionReader 接 futures_hedge_flat_verification（真实持仓读取）
FACT window：声明窗口 2026-09-25T14:50:29Z 尚未开启（当前 2026-09-25T14:09:12Z）⇒ preview 仍 fail-closed
FACT 未调用 order endpoint · 未下单 · 未创建任何下游工件 · 未改 Frozen Zone / REAL_TRADING_ELIGIBLE / 历史工件
STATE C — BLOCKED（live 接线未完成 + direction 未声明 + window 未开启）
`

---

# ADDENDUM — 2026-09-26 · HG-1 ATTEMPT #5 (r7) → RESEARCH PROVENANCE CONVERGENCE

> **Type:** Convergence record of one completed real measurement into the canonical research mainline
> **Date (UTC):** 2026-09-26（执行 05:50:38Z → 05:50:55Z）· **HEAD:** `293a127c73a948af06f6a9d4444f7b1e6b25820c`（未变）
> **Language:** 简体中文 · FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER
> **Terminal state:** `STATE C — BLOCKED AT RESEARCH PROVENANCE`（上游 canonical provenance 不足，未猜测、未合成）
> 上文 2026-09-25 记录保持原样、未被改写（append-only）。

## 1. Baseline

```text
FACT HEAD 293a127 · branch master · ahead 26 / behind 0 · git diff --check clean
FACT Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE（33 blockers，未修改）
FACT Production Strategy Authority registry = {"records": []} · strategy definitions catalog = 不存在
FACT **canonical root 完全不存在**：data/canonical · data/research_runs · research_results ·
     research_evidences · qualification · candidates.jsonl · certification_decisions ·
     evidence_identities.jsonl · strategy_decisions.jsonl 全部 absent
FACT measurement plane：attempts.jsonl 17 行 · evidence.jsonl 3 行
FACT M2 = CLOSED · C06 = CLOSED/IMPLEMENTED · C07-R = CLOSED/VERIFIED · C08 = AUTHORIZED/IMPLEMENTED
```

## 2. HG-1 completed measurement provenance（measurement facts only）

```text
FACT HG-1 ATTEMPT #5 = COMPLETE（authorization HG-1-SOLUSDT-5 · r7 · 84e4e57e…f045）
FACT EconomicSample = COMPLETE
     economic_sample_id = 3613f721f54c614dfc4719e0e77cd2665f0f72c682b0d871e398438b5f526ed7
     entry 0.41 SOL @120.6600 · exit 0.41 SOL @120.6500 · fee 0.04946855 · funding 0 ·
     realized_pnl -0.00410000 · net_pnl -0.05356855 · **net_bps = -10.828361** · final position FLAT
FACT CanonicalSequence = is_canonical True
     sequence_id = sequence_fingerprint = 15a5e87ba6488473f09dd78676c8b90a19d500e9e5e883e8f05db5d2b38fdf17
     event_partition total 2 / consumed 2 / orphan 0
FACT research_run_id = b1936d1628b1b1511dab48e87728f258ba826592c65e6d11d1d9e29470f36677
FACT net_bps = -10.828361 ⇒ measurement fact only · not an alpha conclusion ·
     not a qualification rejection · not a certification decision
```

## 3. ResearchResult materialization = BLOCKED（fail-closed）

```text
FACT 唯一 canonical producer：application/research_result_adapter.research_result_from_economic_measurement
     （另一个 producer research_result_from_validation_run 属 IC 面，同样要求 ResearchRun）
     两者都需要一个已存在的 canonical ResearchRun；本仓没有任何 persisted ResearchRun。

FACT 决定性实测（纯内存探针，未落盘、未声称 canonical）：
     unit            = resolve_research_unit(BM-EDGE-FUTURES-ROUNDTRIP-1) → LOCKED
     unit.lock_sha256                       = 186baa8b…ec035（== sample.lock_sha256 ✔）
     registered mapping_fingerprint（新链）  = 1399e22d…3234（== sample.hypothesis_identity_fingerprint ✔）
     unit.dataset_declaration_fingerprint   = 22fb7115dc97107f250765030d7042275f817affdf91b2a8a9a7efc8033d3a42
     sample.dataset_identity_fingerprint    = 6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d
     probe DatasetIdentity.dataset_identity_fingerprint（用唯一被记录的 dataset_ref 构造）
                                            = b2fbbe5aa04793c7e1320bce181b513760480c678dd7d2ea952432e805e0199a
     ⇒ probe fp ≠ sample fp（False）· probe fp ≠ unit fp（False）
     调用 research_result_from_economic_measurement(...) 的结果：
         FAIL-CLOSED -> DATASET_BINDING_MISMATCH: run dataset identity does not match the
                        resolved unit dataset declaration

FACT 三个 dataset 值是三个不同命名空间/来源，互不相等：
     6387afe9 = Gate-1 `futures_measurement_dataset_declaration_v1` 声明指纹（measurement plane 用它当
                scope.dataset_identity_fingerprint 并盖到 sample 上）
     22fb7115 = lock.json.dataset_fingerprint，其 basis 原文为
                "fingerprint of the Gate 1 futures dataset declaration contract (metadata only)"
     b2fbbe5a = 真实 `DatasetIdentity`（`dataset_identity_v1`）字节级指纹
FACT 契约自身即规定了分层：contracts/bootstrap_measurement_dataset.dataset_declaration_contract_payload()
     文档明示 —— RUAC 的 LOCK.dataset_fingerprint 只是 window/declaration identity（metadata only），
     字节级 dataset_sha256 由 T4 步骤 dataset_manifest.build_dataset_identity 产生。
FACT **T4 字节级 DatasetIdentity 从未为这个 unit 产生过**，且其输入（dataset 文件清单 / dataset_window /
     rows）在仓内**没有任何记录**：
       · dataset_declaration.json：canonical_scope.window_start/window_end = "PENDING_GATE_2"，无文件清单
       · lock.json：dataset_fingerprint_basis 明示 T4 最终声明"deliberately NOT pre-committed here"
       · 全仓无任何 T4 DatasetIdentity 工件（no data/research_runs · no data/canonical）
FACT 不存在任何 legacy→canonical 桥接：build_dataset_identity 的唯一 caller 是 hg13 run builder，
     adapter 的检查就是 `dataset_fingerprint != unit.dataset_declaration_fingerprint`（adapter:99）。
     ⇒ 任何 DatasetIdentity 都无法同时满足 sample 与 unit 的 dataset 绑定；这是结构性不可满足，
       而不是"数据看起来像"的判断。
```

## 4. 下游各环节状态

```text
FACT ResearchEvidence     = NOT REACHED（上游 ResearchResult 不存在；producer 要求一个持久化 ResearchResult）
FACT QualificationResult  = NOT REACHED（无 ResearchEvidence；且既有 producer 需要 claim plane 的
                            claim_verdict_fingerprint + OOS/robustness/replication/multiplicity 工件，
                            其 canonical 来源在本仓仍未定义）
FACT Candidate            = NOT CREATED（form_candidate 要求已持久化且 QUALIFIED 的 QualificationResult）
FACT EvidencePackage      = NOT CREATED（producer 需要 candidate_id；research-only 直通在设计上被拒绝）
FACT CertificationDecision= NOT CREATED（需 sealed EvidencePackage；仓内唯一 certification_decision.json
                            是 legacy 私有报告，非 canonical schema）
FACT CanonicalStrategyDefinition = NOT CREATED（无 register caller 之外的输入值；values 属 Human Gate）
FACT Production Strategy Authority = EMPTY（registry {"records": []} 保持为空）
FACT StrategyDecision     = NOT CREATED · TradeIntent = NOT CREATED · C07 = NOT REACHED · C08 = NOT REACHED
FACT 未创建任何 synthetic artifact / 未做任何 identity 猜测 / 未使用 filename、timestamp、run id、
     sample id 或 heuristic 推导任何 canonical identity
```

## 5. 五个对抗式 Gate 的结果

```text
Gate A（EconomicSample/CanonicalSequence → ResearchResult）：BLOCKED
      证据 = 上面的 DATASET_BINDING_MISMATCH 实测 + T4 DatasetIdentity 缺失
      （no legacy identity guessing ✔ · no heuristic promotion ✔ · no synthetic provenance ✔）
Gate B（ResearchEvidence → Qualification → Candidate）：NOT REACHED（上游阻断）
Gate C（Candidate → EvidencePackage → Certification）：NOT REACHED
Gate D（Certification → Authority → StrategyDecision → TradeIntent）：NOT REACHED
Gate E（TradeIntent → C07 → C08 → Mainnet）：NOT REACHED · 未发送任何订单 · Frozen Zone ZERO-DIFF
```

## 6. Mainnet readiness

```text
FACT NOT REACHED（无 canonical TradeIntent，且 Authority 为空）
FACT 本轮未产生任何 real order / capital movement；Attempt #5 已消耗（1/1），未重测、未追加 sample
```

## 7. Human Gate / 需要的决定

```text
BLOCKED AT RESEARCH PROVENANCE。
要形成 canonical ResearchResult，必须先由 Human 裁定 dataset identity 层的对齐方式，二选一或另行裁定：

 (A) 授权为该 unit 产生字节级 T4 DatasetIdentity（dataset_manifest.build_dataset_identity），
     并由 Human 明确给出 dataset 文件清单 / dataset_window / rows（这些值当前没有任何记录），
     然后才能建立 canonical ResearchRun 并让 ResearchResult 绑定它；或
 (B) 授权一次明确的、append-only 的语义桥接：规定 measurement plane 的
     `gate1_dataset_declaration_fingerprint`（6387afe9…）与 research plane 的
     `unit.dataset_declaration_fingerprint`（22fb7115…）之间的 canonical 关系
     （这是新的治理语义，须 Human Gate，agent 不得自行建立）。

注意：无论哪种，都不得由 agent 猜测文件清单、window、rows，也不得把声明指纹冒充字节级身份。
```

## 8. Verification

```text
FACT 定向测试 389 passed / 1 failed
     （失败 = tests/test_c06_strategy_decision_to_trade_intent.py::test_c06_offline_foundation_chain_stops_at_trade_intent，
       既有、时钟漂移导致：FIXED_NOW = 2026-09-22 的 authority 窗口已过期 → AUTHORITY_NOT_ACTIVE；与本轮无关）
FACT 覆盖：research_result(ex. economic adapter) · m2 result/store/evidence/provenance/qualification ·
     hg13 run builder/store/contracts · qualification(result/runtime chain) · candidate lifecycle ·
     evidence package/binding · certification decision/provenance · strategy decision producer ·
     C06/C07-R · tests/governance 全量
FACT 本轮无代码改动 ⇒ Frozen Zone ZERO-DIFF · git diff --check clean · 未修改任何阈值/契约/测试语义
FULL pytest = NOT RUN
```

## 9. Commit

```text
本轮只产生本审计报告（append-only addendum），无代码、无 canonical artifact、无 governance closure row。
提交信息见本轮 commit `docs(research): record hg1 attempt 5 research-provenance convergence (blocked)`。
```

---

# ADDENDUM 2 — 2026-09-26 · DATASET IDENTITY → RESEARCHRUN → RESEARCHRESULT（方案 (i) 判定）

> **Type:** Implementation-readiness record for the Human-approved dataset-identity binding
> **Date (UTC):** 2026-09-26 · **HEAD:** `24d957a2e42e7e22a4bdd8b28ef13b9b2d7d1ade`（本轮未变）
> **Language:** 简体中文 · FACT / INFERENCE / PROPOSAL / UNKNOWN / BLOCKER
> **Terminal state:** `STATE C — CANONICAL PROVENANCE BLOCKED` + **STOP AT HUMAN GATE**
> （现有 contract 无法表达已批准的 binding ⇒ 按本轮 §1 只提出最小 additive extension，不写实现）
> 上文两份记录均保持原样、未被改写（append-only）。
> 注意：本轮 §1 明确方案 (i) 已由 Human 批准，故**不再提出 Option A / Option B 的二选一**。

## 1. Real Git Baseline（重新实测，不引用历史报告）

```text
FACT HEAD = 24d957a2e42e7e22a4bdd8b28ef13b9b2d7d1ade
FACT 24d957a = "docs(research): record hg1 attempt 5 research-provenance convergence (blocked)"（存在）
FACT e458222  = "feat(notifications): migrate watch service and watchdog"（存在，为更早的 lineage）
FACT 两者关系：e458222 是 2026-09-22 CORE-CONVERGENCE 系列的历史 baseline；
     24d957a 在本轮 HEAD 的直系历史中（本记录之前的 lineage 顶部）
FACT branch master · origin divergence = ahead 27 / behind 0 · staged 0 · unstaged 0
FACT untracked = .codex/ · docs/audits/2026-09-25-hg1-fresh-preview-blocker.md ·
                 docs/audits/2026-09-25-hg1-real-measurement.md ·
                 docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-7.json ·
                 docs/research/rcs-15a/docs_corpus.json
FACT git diff --check = clean · Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE ·
     Production Strategy Authority = EMPTY（registry {"records": []}）· canonical root 仍不存在
FACT HG-1 Attempt #5 = COMPLETE（authorization HG-1-SOLUSDT-5）
     EconomicSample   = 3613f721f54c614dfc4719e0e77cd2665f0f72c682b0d871e398438b5f526ed7
     CanonicalSequence= 15a5e87ba6488473f09dd78676c8b90a19d500e9e5e883e8f05db5d2b38fdf17
     research_run_id  = b1936d1628b1b1511dab48e87728f258ba826592c65e6d11d1d9e29470f36677
     net_bps = -10.828361 ⇒ measurement fact only · not an alpha conclusion ·
               not a qualification rejection · not a certification decision
```

## 2. 三个 fingerprint 的真实身份（本轮逐一实测）

```text
FACT d150967b9c1ceda5c6303920f94a64ed8a6ef846bfa05e6f077b54d5dfb9688a
     = dataset_declaration_contract_fingerprint()（frozen 合约常量）
     = SPOT unit BM-EDGE-ROUNDTRIP-1 的 lock.dataset_fingerprint ← 同一个常量
FACT 22fb7115dc97107f250765030d7042275f817affdf91b2a8a9a7efc8033d3a42
     = FUTURES unit 的 lock.json.dataset_fingerprint
     = research_unit_resolver 读 `document.get("dataset_fingerprint")` → ResearchUnit.dataset_declaration_fingerprint
     = 契约定义的 **window/declaration identity（metadata only）**，与字节级 dataset_sha256 明确不同：
       dataset_manifest.lock_dataset_fingerprint_is_not_byte_identity() 在两者相等时
       **主动报错**（LOCK_FINGERPRINT_CONFLATED_WITH_DATASET_BYTES）
FACT 6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d
     = measurement plane 的 Gate-1 dataset declaration identity：
       出现在 dataset_declaration.json.dataset_identity_fingerprint、identity_binding.json、
       r3–r7 全部 declaration 的 dataset_provenance.gate1_dataset_declaration_fingerprint
FACT b2fbbe5aa04793c7e1320bce181b513760480c678dd7d2ea952432e805e0199a
     = 真实字节级 DatasetIdentity.dataset_identity_fingerprint（dataset_identity_v1 命名空间，
       payload = {dataset_ref, dataset_sha256, fingerprint_target, lock_sha256, version}）
FACT 可复现性实测（只读）：
     · t4_final_declaration.json：dataset_declaration_payload(...) 重算 = d4efeea9347f12ac8d15119cd60a194b
       == 该文件存储的 t4_fingerprint ✔（该 artifact 自洽可复现）
     · dataset_declaration.json：canonical payload 重算 = 0c93e7710f99565a9f6e32c6c8f80ede017404e14cf99c33
       ≠ 其存储的 dataset_identity_fingerprint（6387afe9）；去掉 5 个 economic-edge 扩展字段后仍 = f191a0e6…
       ⇒ 该 artifact 存储的 6387afe9 **在当前仓状态下无法由其自身内容复现**（该文件缺少
         dataset_declaration_payload 现版本一定包含的 research_line/evidence_domain/evidence_type/
         evaluation_target/measurement_semantics 五个字段）
     · 22fb7115 同样无法由 dataset_declaration.json 的内容复现（不同 payload 形态）
```

## 3. 已批准 binding 的落点判定：**现有 contract 无法表达**

```text
FACT 现有全部相关 contract 都没有"measurement 声明指纹 ↔ research DatasetIdentity"的字段：
     · DatasetIdentity       {dataset_ref, files(path/sha256/bytes), lock_sha256, dataset_window, rows}
                             派生 dataset_sha256 / dataset_identity_fingerprint（dataset_identity_v1）
     · ResearchRun           {run_kind, research_unit_ref, lock_sha256, dataset_identity, hypothesis_identity,
                              economic_unit_version, execution_model_ref, sequence_ref, produced_at_utc,
                              producer_identity} —— 无声明指纹槽位
     · ResearchUnit.dataset_declaration_fingerprint = lock.dataset_fingerprint（metadata-only）
     · ResearchUnit.dataset_refs = (path…)（字符串路径元组，非指纹对）
     · identity_binding.json（kind futures_measurement_identity_binding）只有 measurement 侧
       dataset_identity_fingerprint(6387afe9) + lock + hypothesis + measurement_identity_sha256，
       **没有** research 侧字节级 DatasetIdentity 指纹字段

FACT adapter 的输入要求与契约另一侧明确冲突：
     research_result_adapter.py:99
         if run.dataset_identity.dataset_identity_fingerprint != unit.dataset_declaration_fingerprint:
             raise DATASET_BINDING_MISMATCH
     ⇒ 它要求【字节级 DatasetIdentity 指纹】等于【metadata-only 的 lock.dataset_fingerprint(22fb7115)】，
       而 dataset_manifest.lock_dataset_fingerprint_is_not_byte_identity() 明确把二者的相等视为错误。
     ⇒ 该检查对**任何**合法输入都不可满足：这是 contract 层的冲突，不是缺失的输入值。

FACT §9/§10 的前置也不成立：本 unit **不存在任何 canonical dataset source**
     · 无 dataset 文件清单 / manifest / dataset_window / rows（lock.json 的 dataset_refs 只指向
       dataset_declaration.json 这个声明文件本身；dataset_declaration.json 的 window = PENDING_GATE_2）
     · 全仓检索 dataset manifest / dataset file list：无命中
     ⇒ 字节级 DatasetIdentity 不能由"声明的 dataset 定义"方向产生；
       而由 EconomicSample 反推 file list/window/rows 属本轮 §9 明令禁止的 reverse inference。
```

## 4. 本轮未做的事（严格按授权边界）

```text
FACT 未实现任何代码 / schema 变更（§1：contract 无法表达 ⇒ 只提提案，不自行写入新治理语义）
FACT 未产生 DatasetIdentity / ResearchRun / ResearchResult 等任何 artifact
FACT 未从 EconomicSample / CanonicalSequence / run_id / 成交时间 反推 dataset（file list / rows / window）
FACT 未把 6387afe9 / 22fb7115 / b2fbbe5a 三者中的任何一个当作另一个
FACT 未重新测量 HG-1 · 未下单 · 无资金动作
FACT attempts.jsonl 17 行 · evidence.jsonl 3 行（未追加）
```

## 5. 最小 additive extension（PROPOSAL ONLY — 须 Human Gate，本轮未实现）

```text
P1  新增一个 append-only binding artifact（不改既有 schema 语义）：
      kind            = research_dataset_identity_binding
      version         = 1（binding_semantics 版本）
      research_unit_ref
      lock_sha256                                   （186baa8b…ec035）
      hypothesis_mapping_fingerprint                （1399e22d…3234）
      measurement_dataset_declaration_fingerprint   （Gate-1 声明身份，6387afe9…）
      research_dataset_identity_fingerprint         （字节级 DatasetIdentity 指纹）
      dataset_ref / dataset_manifest(files+sha256+bytes) / dataset_window / rows
      supersedes / applies_to                       （仅作用于新的 canonical chain）
      created_at_utc / created_by / provenance
    要求：explicit · typed · persisted · verifiable · reproducible · append-only；
         不覆盖旧 chain，不修改 sample，不修改 lock/identity 历史工件。

P2  由 Human 决定该 binding 如何被消费（二者必须择一，agent 不得自行选择）：
      (α) 让 ResearchUnit 的 dataset 绑定改为消费该 binding（新链）——即在 resolver 层为
          "新 canonical chain" 解析到 research_dataset_identity_fingerprint；或
      (β) 明确 adapter 的 dataset 检查应针对 binding 记录的字节级指纹，而非 lock 的 metadata 指纹。
    （保留 dataset_manifest.lock_dataset_fingerprint_is_not_byte_identity() 的反混淆守卫不变。）

P3  同时必须由 Human 给出（当前无任何记录，且不得由 agent 反推）：
      · 本 unit 的 dataset 定义：文件清单 / dataset_window / rows（即 T4 到底对什么取字节身份）
      · 该值是否允许作为"measurement unit 的 dataset"语义（本 unit 为 EVENT_DRIVEN 测量单元，
        dataset_refs 目前只指向声明文件本身）
```

## 6. 各环节状态（本轮与上次一致：上游阻断）

```text
DatasetIdentity          = MISSING（无可由声明方向产生的 dataset source；三个指纹身份已查清）
ResearchRun              = MISSING（无 persisted 工件；T4 从未产生字节级身份）
ResearchResult           = BLOCKED（adapter:99 的 dataset 检查对任何合法输入都不可满足）
ResearchEvidence         = NOT REACHED
QualificationResult      = NOT REACHED（且 claim-plane 工件来源仍未定义）
Candidate                = NOT CREATED
EvidencePackage          = NOT CREATED
CertificationDecision    = NOT CREATED（未自动批准）
CanonicalStrategyDefinition = NOT CREATED
Production Strategy Authority = EMPTY（{"records": []}）
StrategyDecision         = NOT CREATED · TradeIntent = NOT CREATED · C07/C08 = NOT REACHED
Mainnet readiness        = NOT REACHED（未发送任何订单）
```

## 7. 对抗式 Gate（仅 5 个）

```text
Gate A（DatasetIdentity → ResearchRun → ResearchResult）: BLOCKED
       explicit binding ✘（无槽位）· identity guessing ✘ 未发生 · dataset reverse inference ✘ 未发生
       · synthetic provenance ✘ 未发生
Gate B（ResearchResult → ResearchEvidence → Qualification → Candidate）: NOT REACHED
Gate C（Candidate → EvidencePackage → Certification）: NOT REACHED（未自动认证）
Gate D（Certification → Authority → StrategyDecision → TradeIntent）: NOT REACHED（未合成/未隐式授权）
Gate E（TradeIntent → C07 → C08 → Mainnet）: NOT REACHED · Frozen Zone ZERO-DIFF · 未下单
```

## 8. Verification

```text
FACT 定向测试两批（均为只读验证）：
     · addendum 1 批次（research result / m2 / hg13 / qualification / candidate / evidence package+binding /
       certification / strategy decision / C06 / C07-R / tests governance）= 389 passed / 1 failed
     · 本轮 dataset-identity 批次（hg13 contracts / bootstrap measurement dataset / gate1 artifacts /
       hg13 run builder+store / research result economic adapter / m2 result+store+evidence+provenance+
       qualification / qualification result / candidate lifecycle / evidence binding / certification decision /
       production strategy decision / C06 / C07-R / governance frozen_zone + architecture_boundary）
       = 264 passed / 1 failed
     两个批次的唯一失败为同一个既有固定时间漂移测试
     test_c06_offline_foundation_chain_stops_at_trade_intent → AUTHORITY_NOT_ACTIVE，KNOWN / UNRELATED
FACT 本轮唯一改动 = 本审计文件的 append-only 追加；无代码 / 无 schema / 无 artifact
FACT git diff --check clean · Frozen Zone ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE
FULL pytest = NOT RUN
```

## 9. Human Gate / 需要的决定

```text
STOP AT HUMAN GATE —— 需要 Human 对第 5 节的 P1/P2/P3 作出裁定：
  · 是否批准新增 research_dataset_identity_binding（最小 additive，不改既有语义）；若批准，
    由谁、以何种 producer/路径写入（agent 不自行写入新治理语义）；
  · 该 binding 的消费方式选 (α) 还是 (β)（新链的 unit dataset 绑定 or adapter 检查目标）；
  · 本 unit 的 dataset 定义（文件清单 / window / rows）。
在此之前，ResearchResult 及以下全部环节保持 BLOCKED / NOT REACHED。
```

## 10. Commit

```text
本轮 commit：`docs(research): record dataset-identity binding blocked on contract extension`
只包含本文件的 append-only 追加；不含代码、不含 canonical artifact、不含 governance closure row。
```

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

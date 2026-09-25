# Research → ResearchResult Convergence Audit (P4)

> **Type:** Read-only convergence audit (TYPE B) — no producer was executed, no artifact created
> except this record
> **Date (UTC):** 2026-09-25T12:35Z (local 20:35)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文
> **Statements:** FACT / INFERENCE / PROPOSAL / UNKNOWN / HUMAN DECISION

## 0. 结论

```text
STATE C — BLOCKED AT REAL RESEARCH PROVENANCE

canonical ResearchResult on disk                          = 0
ResearchRun artifacts on disk                             = 0
hypothesis mapping registry rows                          = 1  (仅 spot unit)
唯一带真实 COMPLETE 测量样本的 unit                        = BM-EDGE-FUTURES-ROUNDTRIP-1
该 unit 的 hypothesis mapping                             = 未注册（且两个 id 在仓内不存在）
canonical resolver 可解析的 LOCKED unit 工件               = 0 / 4

⇒ 没有真实研究资产可以无损材料化为 canonical ResearchResult；
   也没有任何 unit 能同时满足“可解析 LOCKED + 已注册 mapping + 真实样本”。
本轮未创建任何 synthetic ResearchResult / LOCK / Evidence / Qualification，未改 resolver。
```

## 1. Baseline

```text
FACT HEAD e458222b53bb6f26913bd720153457ba437afb7e · master · 0 behind / +3 ahead
FACT staged 0 · unstaged 49（全部既有）· untracked 356（本轮 +1 = 本记录）
FACT Frozen Zone diff = 0 · REAL_TRADING_ELIGIBLE = FALSE
FACT D-JEV-09-P1/P2/P3 = COMPLETE（DecisionArtifact contract / offline builder / attachment seam）
FACT D-JEV-12 = NOT AUTHORIZED · RCS-16 = NOT AUTHORIZED
FACT 治理文件已重读：constitution · roadmap · anti-drift · research-audit · KNOWN-AMBIGUITIES ·
     FORBIDDEN-SHORTCUTS · C06/C07/C07-R/C08 · HG-M2 closure + readiness ·
     HG-BM-07 research binding decision · Gate-1 futures decision package ·
     RCS-15B 全链（final/recovery/closure/human-gate/P1/P2/P3）+ D-JEV-07~12 decision record
```

## 2. Research asset inventory（只读；`kind`/`schema_version` 判定，不看文件名）

判定规则：只有当 artifact 自身满足 canonical 契约（`kind == "research_result"` 且
`schema_version == "research_result_v1"`）才计为 canonical ResearchResult。

| candidate | research provenance | dataset | validation | measurements | producer | lock | resolver | canonical ResearchResult |
|---|---|---|---|---|---|---|---|---|
| **BM-EDGE-FUTURES-ROUNDTRIP-1** | 真实：identity/identity_binding/t4（human approved） | dataset_declaration + identity_binding（`6387afe9…`） | `canonical_sequence`（partition_hash `96946d54…`，sample_states `["COMPLETE"]`，blocked=false） | **REAL**：2 张真实订单、venue fills、flat 已验证、funding NONE_OBSERVED、sample COMPLETE（net_bps `-10.073453`） | `scripts/bm_edge_futures_sample1_execute.py` | LOCKED（`lock.json`，lock_sha256 `186baa8b…`） | ✗ 不可解析（见 §4） | ✗ **BLOCKED_PENDING_HYPOTHESIS_MAPPING_REGISTRATION** |
| BM-EDGE-ROUNDTRIP-1（spot） | 真实 binding（human approved） | measurement_dataset_declaration（`14031bc8…`） | ✗ 无 | ✗ 无（`sequence_status = NOT_PERSISTED_PENDING_REAL_SAMPLES`） | — | LOCKED（`lock.json`，`3718e08f…`） | ✗ 不可解析 | ✗（无样本） |
| RG-05 / RG-05v2 | 历史研究（Claim 线，18-cell 结果） | prereg fingerprint | legacy claim plane | legacy | legacy 脚本 | `research_unit_lock.json`（`0a3c18a6…`） | ✗ `RESEARCH_UNIT_NOT_ADMITTED` | ✗（线已 CLOSED；identity_sha256 不可复现 — HG-BM-07 F2） |
| RCS-11（H-OI-CASCADE-8H） | prereg + lock | — | ✗ | ✗ | — | `research_unit_lock.json`（`3378ff56…`） | ✗ `RESEARCH_UNIT_NOT_ADMITTED` | ✗ |
| H-BBO-CD-BTCUSDT-H6 | admission only | — | — | — | — | `lock_state = NOT_LOCKED` | ✗ | ✗ |
| experiment1 / 1b / basis_carry / rg05 / rg05v2 / rg06（`data/*_research/research_results.json`） | legacy 研究输出（`kind` 为 gate/grid 结果集，非 canonical 契约） | 部分 | 部分 | 部分 | 脚本 | 无 canonical lock | ✗ | ✗ |
| `data/bootstrap_measurement/` | 仅 `authorization.jsonl`（BM-AUTH-1，human-operator） | — | — | **✗ 无 measurement / fill / sample 记录** | — | — | — | ✗ |
| `data/research_runs`（ResearchRunStore default root） | — | — | — | — | — | — | — | ✗ `files() = []` |

## 3. Selected provenance candidate（最接近可材料化的一条）

```text
FACT selected  = BM-EDGE-FUTURES-ROUNDTRIP-1（唯一同时具备 LOCKED 声明 + 真实 COMPLETE 测量样本的 unit）
FACT research_run_id 独立复现 MATCH：
       compute_research_run_id(run_kind="RESEARCH_DECLARATION", research_unit_ref,
         lock_sha256=186baa8b…, dataset_identity_fingerprint=6387afe9…,
         hypothesis_identity_fingerprint=186f2cde…, economic_unit_version="hg09-economic-unit-v1")
       = c3c8060a73c19eaee7e42fa256e4496da465a04e1f0ca2912da1958220f49223
       == evidence/sample1.json#research_run_id                     （本地重算，无需 API/网络）
FACT run binding：identity_binding.json（lock_sha256 / dataset_identity_fingerprint /
       hypothesis_identity_fingerprint / measurement_identity_sha256）与 t4_final_declaration.json
       （research_unit_lock_sha256 / hypothesis_mapping_fingerprint / t4_fingerprint）逐项一致
FACT measurement：sample1.json = 真实往返（entry/exit submission+ack+fill+venue_trade_row）、
       flat = FLAT（quantity 0）、funding = NONE_OBSERVED、retries = 0、orders_created = 2
FACT 该样本自身的结论字段：research_result_status = BLOCKED_PENDING_HYPOTHESIS_MAPPING_REGISTRATION
       → 即：真实测量已完成，但 canonical 研究身份链缺一环
```

**唯一缺口（该条线的真正 blocker）**

```text
FACT HypothesisIdentity 需要 research_hypothesis_ref + production_hypothesis_id；
     二者共同决定 mapping_fingerprint = 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb，
     该值被 4 个（human approved）工件记录，但【两个 id 本身在仓内任何地方都不存在】。
FACT HypothesisMappingStore 只读时匹配规则（src/sigforge/contracts/hypothesis_identity.py:
     validate_hypothesis_mapping）：必须存在一行 record，满足
       research_unit_ref == unit ∧ research_hypothesis_ref == ref ∧ lock_sha256 == lock
       ∧ status == ACTIVE ∧ production_hypothesis_id 相符 ∧ mapping_fingerprint 相符
FACT 注册表实测：docs/registries/hypothesis_mappings.jsonl 只有 1 行，
      属于 BM-EDGE-ROUNDTRIP-1（BM-EDGE-RT-1 → BM-EDGE-ROUNDTRIP-V1，lock 3718e08f…，ACTIVE）。
      匹配 BM-EDGE-FUTURES-ROUNDTRIP-1 + 186baa8b… 的行数 = 0；
      注册表中任一 mapping_fingerprint == 186f2cde… 的行数 = 0。
INFERENCE 从 64-hex mapping_fingerprint 反推两个 identifier 属于无界暴力搜索
      = §5 明令禁止的 identity guessing ⇒ 只能由 Human 声明这两个 id 后登记。
      （对照：spot 行由 human-operator 创建，说明登记本身是人的治理动作。）
```

## 4. LOCK SCHEMA DRIFT REPORT（§6 要求）

四个真实 lock 工件与 canonical resolver（`sigforge.application.research_unit_resolver`）的关系实测：

| lock artifact | resolver 调用 | 结果 |
|---|---|---|
| `docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/lock.json` | 仅 lock | `RESEARCH_UNIVERSE_MISSING` |
| 同上 | + `admission_path=Path(...)` | `COST_MODEL_REF_MISSING` |
| 同上 | + `admission_path` 传 **str** | `ADMISSION_ARTIFACT_MALFORMED` |
| `docs/research/BM-EDGE-ROUNDTRIP-1/lock.json` | + `admission_path=Path(...)` | `COST_MODEL_REF_MISSING` |
| `docs/research/rg-05/research_unit_lock.json` | 仅 lock | `RESEARCH_UNIT_NOT_ADMITTED` |
| `docs/research/rcs-11/research_unit_lock.json` | 仅 lock / + admission | `RESEARCH_UNIT_NOT_ADMITTED` |

```text
D1  legacy lock schema（rg-05 / rcs-11）
    existing fields   : lock_state=LOCKED, status=LOCKED, lock_sha256, identity_sha256,
                        research_unit_id, schema_version=ru-lock-v1 …
    resolver requires : identity_state == "FROZEN" ∧ classification_state == "FINAL" ∧ lock_state == "LOCKED"
    missing           : identity_state, classification_state（两文件都没有这两个键）
    semantic source   : 这两个键由 gate 批准记录定义（tests/governance/test_research_unit_identity_timing.py
                        与 HG-M2 的 lock 片段要求 'identity_state: "FROZEN"' / 'classification_state: "FINAL"'）
    lossless recovery : 不可无损恢复——文件里没有对应事实，补写即等于替历史 unit 断言下游 gate 状态
    requires guessing : YES（若强行补写）⇒ 禁止
    classification    : A. historical artifact format drift（旧 schema 工件 vs 现 resolver 要求）

D2  resolver 的 path 类型缺陷
    FACT `_load_admission(path)` 直接调用 `path.read_text(...)`，而 `resolve_research_unit` 把
         `admission_path` 原样传入 ⇒ 传 str 时抛 AttributeError，被 `except Exception` 捕获后
         报成 `ADMISSION_ARTIFACT_MALFORMED`（把调用方类型错误伪装成“工件损坏”）。
    FACT 传 Path 时同一文件可正常读取并继续校验（后续才因 D3 失败）。
    classification : B. 当前 resolver 的 caller-typing defect（非工件问题）
    PROPOSAL（未实现，需授权）：`_load_admission(Path(path))`（或函数内 `Path(path)` 归一化）。
         这是 compatibility fix，但 P4 指令明确禁止直接修改 resolver ⇒ 交 Human。

D3  economic-edge lock 缺 cost model 声明
    existing fields   : evaluation_contract 为 dict（含 account_scope / economic_measurement_contract_id …）
    resolver requires : evaluation_contract 中有 cost_rt_bps / cost_composition，
                        或 lock 顶层 `cost_model_ref`
    missing           : cost_model_ref、cost_rt_bps、cost_composition
    semantic source   : cost 语义由 economic measurement contract（identity `9c596df4…`）声明，
                        不在 lock 内；lock 本身 `immutable: true`
    lossless recovery : 需要“把 economic measurement contract 的 cost 事实映射到 lock 字段”的规范裁决；
                        lock 不可改，只能在 resolver 侧兼容或新增声明工件
    requires guessing : 若由 agent 自行决定映射 = 语义裁决 ⇒ 禁止
    classification    : A + C 的混合（历史工件不含该字段；当前 resolver 的必填要求是后来收紧的契约）

⇒ 三者都必须在 Human 裁决后才能处理；本轮未修改 resolver、未修改任何 lock、未新建 lock 工件。
```

## 5. 主线各环节状态（本阶段实测）

```text
ResearchResult        = MISSING（disk scan: kind=="research_result" ∧ schema_version=="research_result_v1" ⇒ 0 个）
ResearchRun           = MISSING（ResearchRunStore.default().files() = []；data/research_runs 不存在实体）
ResearchEvidence      = NOT MATERIALIZED（无真实 ResearchResult 可投影；P3 seam 也就无从执行）
DecisionArtifact      = BUILT（P2，离线；decision_fingerprint ea813785…）
DecisionArtifact 附着 = BLOCKED（P3 seam 要求 canonical resolver 可解析的 LOCKED unit；该前置不成立 ⇒ 见 §4）
Qualification         = MISSING（未生成 QualificationResult）
Candidate             = NONE
Certification         = NOT RUN
Production Authority  = EMPTY（config/production/strategy_registry.json 无 ACTIVE 行，未修改）
StrategyDecision      = MISSING
TradeIntent           = MISSING
C07 / C08             = NOT REACHED
Mainnet               = NOT REACHED（未提交任何 Binance 订单；REAL_TRADING_ELIGIBLE = FALSE）
```

## 6. Gate B / 对抗性核验

```text
FACT Gate B 的触发条件是“ResearchResult → ResearchEvidence 已完成”；本轮未达到该条件
     ⇒ Gate B = NOT REACHED（不得声称 PASS）。
FACT 本轮在未达到 Gate B 的前提下仍做了同类对抗核验，结果：
       legacy identity guessing（filename/timestamp/hypothesis/window/report-name → id）…… 0
       synthetic ResearchResult ………………………………………………………………………… 0（未创建）
       synthetic LOCKED unit …………………………………………………………………………… 0（未创建）
       synthetic ResearchEvidence / Qualification / Candidate ………………………… 0（未创建）
       research provenance guessing（含 mapping id 反推）…………………………………… 0（识别为禁止项并停止）
       DecisionArtifact → Qualification / Candidate shortcut ………………………………… 0（未进入该路径）
FACT 未放宽/删除/修改任何既有测试；未修改 Frozen Zone；未 commit / push。
```

## 7. Human Gate（需要明确的人类输入）

```text
D-RC-01  Hypothesis mapping registration — BM-EDGE-FUTURES-ROUNDTRIP-1
   需要 Human 明确声明两个 identifier（不得由 agent 猜）：
       research_hypothesis_ref = ?
       production_hypothesis_id = ?
   并授权登记一行 HypothesisMappingRecord（research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1，
   lock_sha256 = 186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035，
   effective_version = ?，status = ACTIVE，created_by = <human>；created_at_utc = ?），
   且其 mapping_fingerprint 必须等于已记录的 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb
   —— 如果打算声明的两个 id 与本值不符，则该 unit 的身份声明链需要重新裁定。

D-RC-02  Lock ↔ canonical resolver compatibility ruling
   三条漂移（D1 legacy schema / D2 path-typing defect / D3 cost-model 必填）如何处理：
   处置选项（Human 决定，agent 不选）：
     (a) 授权最小兼容修复（例：D2 归一化 Path；D3 允许由 economic measurement contract 反查 cost）
     (b) 授权新增声明工件（不改 immutable lock / resolver）
     (c) 保持现状 ⇒ 任何真实 unit 都无法通过 canonical resolver，P3 附着永久 fail closed

D-RC-03  （条件性）真实 Research Run 的执行授权
   若 D-RC-01 + D-RC-02 解决，则现有 sample1 证据（1 个 COMPLETE 样本）已足以走
   build_research_run → research_result_adapter → ResearchResult（复用既有 producer，无需重跑测量）。
   INFERENCE（非事实）：1 个样本远低于认证阈值（config governance: certification_min_samples = 50；
   gate1 批准 valid_sample_target = 50，attempt_cap = 60），因此即使材料化成功，
   Qualification 预计为 INSUFFICIENT 而非 QUALIFIED；要达到 QUALIFIED 需要继续按既有授权采集真实样本。
   是否执行后续测量属于原 BM-AUTH-2 授权范围之外的新决定。
```

## 8. Verification evidence（本轮实际执行）

```text
FACT disk scan：data/ + docs/ + config/ 全量 JSON，按 kind/schema_version 判定
       → canonical ResearchResult = 0
FACT ResearchRunStore.default() → roots=['data/research_runs']，files() = []
FACT HypothesisMappingStore.from_root('docs/registries').records() → 1 行（spot），
       匹配 futures unit+lock 的行数 = 0，mapping_fingerprint 命中 = False
FACT research_run_id 独立重算 == sample1.json#research_run_id（MATCH）
FACT canonical_sequence：sample_states ['COMPLETE']，blocked False，partition_hash 96946d54…
FACT resolver 6 组调用结果见 §4 表（含 str/Path 差异复现）
FACT data/bootstrap_measurement 只含 authorization.jsonl；无 measurement/fill/sample
FACT 本轮未执行 Jev API、未访问网络、未跑 Research Run、未跑 full pytest（无代码改动）
FACT 本轮唯一新增文件 = 本记录；既有 dirty/untracked 内容未被覆盖或删除
```

## 9. Remaining blockers（按可解除顺序）

```text
B1  BM-EDGE-FUTURES-ROUNDTRIP-1 hypothesis mapping 未注册，且两个 id 不可从仓内无损恢复  → D-RC-01
B2  lock 工件与 canonical resolver 不可兼容（D1/D2/D3）                                  → D-RC-02
B3  spot unit 有 mapping 但零真实样本；其 sequence 被显式推迟到有真实样本时持久化        → 需真实测量
B4  真实样本量（1/50）不足以 QUALIFIED（INFERENCE）                                      → D-RC-03 / 采集计划
B5  （P3 遗留）oos_artifact_refs 用作 decision artifact 引用位的语义外延                → 单独授权
```

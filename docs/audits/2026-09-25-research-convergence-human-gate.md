# Research Convergence — Human Gate Decision Package (D-RC-01 / D-RC-02 / D-RC-03)

> **Type:** Human Gate preparation, read-only (TYPE B). 本轮未执行任何 producer、未注册任何
> identity、未修改任何代码/工件；唯一新增文件 = 本记录。
> **Date (UTC):** 2026-09-25T12:55Z (local 20:55)
> **Baseline HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` — unchanged, no commit, no push
> **Language:** 简体中文
> **Statements:** FACT / INFERENCE / PROPOSAL / UNKNOWN / HUMAN DECISION

---

## 1. Baseline

```text
FACT HEAD e458222b… · master · 0 behind / +3 ahead · staged 0 · unstaged 49（全部既有）
FACT untracked 357（本轮 +1 = 本记录）· Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE
FACT D-JEV-09-P1/P2/P3 = COMPLETE · D-JEV-12 = NOT AUTHORIZED · RCS-16 = NOT AUTHORIZED
FACT P4 = COMPLETE → STATE C（BLOCKED AT REAL RESEARCH PROVENANCE，见 2026-09-25-research-result-convergence.md）
FACT Gate B = NOT REACHED（ResearchResult → ResearchEvidence 尚未发生）
FACT 本轮只读复现：git baseline · lock/resolver 行为 · registry 内容 · 指纹重算 · 契约与阈值读取
     未执行：Research Run、producer、网络、Jev API、Binance、任何写入（除本记录）
```

## 2. BM-EDGE-FUTURES-ROUNDTRIP-1 provenance（真实资产，只读核验）

```text
FACT research_unit_ref              = BM-EDGE-FUTURES-ROUNDTRIP-1
FACT lock_sha256                    = 186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035
FACT lock 自身字段                   = lock_state=LOCKED · identity_state=FROZEN · classification_state=FINAL
                                      · immutable=true · classification=R2 · admission_sha256 存在
FACT dataset identity               = 6387afe9f8535c543edfe33531a39732e0b5d453e9e1e297db8f8db0a3346a3d
                                      （identity_binding.json 与 t4_final_declaration.json#dataset_provenance
                                        的 gate1_dataset_declaration_fingerprint 一致）
FACT hypothesis mapping fingerprint = 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb
                                      记录于 4 个工件：t4_final_declaration.json · identity_binding.json ·
                                      dataset_declaration.json · evidence/sample1.json（均为 human approved 链上）
FACT research_run_id                = c3c8060a73c19eaee7e42fa256e4496da465a04e1f0ca2912da1958220f49223
FACT run id 可独立复现（无 API/无网络）：
        compute_research_run_id(run_kind="RESEARCH_DECLARATION", research_unit_ref, lock_sha256, 
          dataset_identity_fingerprint, hypothesis_identity_fingerprint=186f2cde…, 
          economic_unit_version="hg09-economic-unit-v1") == sample1.json#research_run_id  → MATCH
FACT measurement（evidence/sample1.json）：2 张真实订单（entry/exit 各 submission+ack+fill+venue_trade_row）、
        final state = FLAT（quantity 0）、funding = NONE_OBSERVED、retries = 0、
        canonical_sequence.sample_states = ["COMPLETE"]、sequence.blocked = false、
        partition_hash = 96946d54a5edfc3768b5237c…、economic_sample.state = COMPLETE、
        net_bps = -10.073453（真实测量值；非 alpha 声明）
FACT 该样本自述状态 = research_result_status: "BLOCKED_PENDING_HYPOTHESIS_MAPPING_REGISTRATION"
```

## 3. D-RC-01 evidence（hypothesis mapping provenance recovery）

```text
FACT 注册表 docs/registries/hypothesis_mappings.jsonl 只有 1 行（spot unit）：
       BM-EDGE-ROUNDTRIP-1 | BM-EDGE-RT-1 → BM-EDGE-ROUNDTRIP-V1 | lock 3718e08f… | ACTIVE |
       created_by=human-operator | created_at_utc=2026-09-20T00:00:00.000000Z | effective_version=bm-edge-roundtrip-v1
FACT 匹配 BM-EDGE-FUTURES-ROUNDTRIP-1 + lock 186baa8b… 的行数 = 0
FACT 注册表中 mapping_fingerprint == 186f2cde… 的行数 = 0
FACT 字段搜寻：`research_hypothesis_ref` / `production_hypothesis_id` 这两个字段名只出现在该注册表与
       hypothesis_identity 契约/代码中；BM-EDGE-FUTURES 的任何一个工件都不含这两个字段
FACT 受控反证（falsification，非猜测）：以「已声明词汇」为候选集（BM-EDGE-FUTURES 与 BM-EDGE-ROUNDTRIP
       的全部 JSON 工件 + 注册表行 + Gate-1 / HG-BM-07 / futures convergence 三份治理记录的
       identifier token），去重后 1413 个候选字符串，穷举 1,996,569 个有序对，
       计算 mapping_fingerprint({version:"hypothesis-identity-v1", research_unit_ref, lock_sha256,
       research_hypothesis_ref, production_hypothesis_id})，命中 186f2cde… 的对数 = 0
FACT 正对照（证明公式与朝向正确）：用 spot 行的字段重算 →
       mapping_fingerprint = ae162f2661df685a… == spot 工件中声明的 hypothesis_mapping_fingerprint；MATCH
       record_fingerprint = a20ef66d121174a2… == 注册表行记录的 record_fingerprint；MATCH
UNKNOWN research_hypothesis_ref / production_hypothesis_id / effective_version 在仓内不存在任何
       EXPLICITLY DECLARED 来源（既不在 BM-EDGE-FUTURES 工件，也不在 Gate-1 批准块，也不在注册表）
```

**分类（只允许 EXPLICITLY DECLARED 作为真实 provenance）**

| 字段 | 状态 | 依据 |
|---|---|---|
| `research_hypothesis_ref` | **UNKNOWN** | 无显式声明；受控反证 0 命中 |
| `production_hypothesis_id` | **UNKNOWN** | 同上 |
| `effective_version` | **UNKNOWN** | 无显式声明（不在 mapping_fingerprint 内，仅在 record 内） |
| `mapping_fingerprint` | EXPLICITLY DECLARED | 4 个 human-approved 工件一致记录 `186f2cde…` |
| `lock_sha256` / `research_unit_ref` | EXPLICITLY DECLARED | lock.json / identity_binding.json |

```text
FACT 测试 fixture 与治理事实的区分：本轮唯一被当作事实使用的 register 行是 spot 行（human-operator 创建）；
      P3 用过的 lock 是 tmp_path 测试夹具，明确不是本决策的任何来源；本记录未提升任何 fixture。
```

## 4. D-RC-01 unresolved fields（需 Human 填写）

```text
D-RC-01 = HUMAN INPUT REQUIRED

research_hypothesis_ref  = UNKNOWN
production_hypothesis_id = UNKNOWN
effective_version        = UNKNOWN

No lossless recovery source found（1413 候选 × 1,996,569 对，0 命中）。
Human must explicitly declare these values.

约束（FACT/INFERENCE）：
  若 Human 声明的两个 id 不能使 mapping_fingerprint == 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb，
  则该 unit 已写入 4 个工件的 mapping 指纹链与声明不一致 → 需要一并裁定“指纹链 vs 声明值”哪一个为准
  （此类不一致属于身份链重裁定，不是 agent 可自行处理的事项）。
  登记动作本身是治理动作（现有唯一行由 human-operator 创建）；本轮未登记、不应由 agent 登记。
```

## 5. D-RC-02 evidence（D1 / D2 / D3）

### D1 — 历史 lock 缺 identity_state / classification_state

```text
FACT 语义来源（docs/governance/2026-09-research-unit-artifact-schema-v1.md）：
       admission 阶段 REQUIRED derived：identity_state = BOUNDARY_ONLY、classification_state = PENDING_IDENTITY；
       LOCK 阶段要求声明：identity_state = "FROZEN"、classification_state = "FINAL"（并含 R1–R5 结果与 rationale）
FACT rg-05/research_unit_lock.json：schema_version=ru-lock-v1、lock_state=LOCKED、gate_id、
       prereg_version；【不含】identity_state / classification_state，也无其它字段承载“身份已冻结/分类已终局”的等价事实
FACT rcs-11/research_unit_lock.json：同上，另有 admission_verdict=PASS_WITH_RECORDED_GAP、
       qualification.verdict=PASS、closed_revival_check.ok=true —— 这些是 admission/qualification/revival 事实，
       与 identity_state/classification_state 不是同一事实（schema 未声明任何等价映射规则）
FACT 复现：resolve_research_unit(rg-05 lock) → RESEARCH_UNIT_NOT_ADMITTED；
       resolve_research_unit(rcs-11 lock) → RESEARCH_UNIT_NOT_ADMITTED
UNKNOWN 是否存在“已批准、可验证、无损”的等价来源 —— 本轮的结论是 NO（文件内无该事实）
INFERENCE 若补写这两个字段 = 代替历史 unit 断言下游 gate 状态 = 新的治理声明 ⇒ 禁止 agent 补写
FACT 关键路径评估：BM-EDGE-FUTURES / BM-EDGE 的 lock 均已含 identity_state=FROZEN / classification_state=FINAL
       ⇒ D1 不影响当前收敛路径（只影响未来若要复用 RG-05 / RCS-11 的情形）
```

### D2 — admission_path 的 str / Path 行为差异

```text
FACT resolve_research_unit(lock, admission_path=<str>)     → ADMISSION_ARTIFACT_MALFORMED
FACT resolve_research_unit(lock, admission_path=<Path>)    → 继续进入后续校验（随后因 D3 失败）
FACT 原因：_load_admission(path) 直接调用 path.read_text(...)；str 触发 AttributeError，
       被 resolve_research_unit 的 `except Exception` 归并为 ADMISSION_ARTIFACT_MALFORMED
       —— 即把「调用方类型错误」伪装成「工件损坏」
FACT 因此该 admission.json 本身是合法 JSON（已单独解析成功），不是工件损坏
INFERENCE 这纯粹是 caller typing / path normalization defect（非工件、非治理语义）
FACT 本轮未修改 resolver；也未见任何声明要求 resolver 必须接受 str
```

### D3 — cost semantics（BM-EDGE lock 无 cost 字段）

```text
FACT resolver 当前要求：evaluation_contract 内 cost_rt_bps 或 cost_composition，或 lock 顶层 cost_model_ref
FACT BM-EDGE-FUTURES / BM-EDGE lock 的 evaluation_contract 实际字段：
       economic_measurement_contract_identity=9c596df4…、economic_unit_version=hg09-economic-unit-v1、
       evidence_type、inclusion/exclusion_contract_identity、measurement_source=measured、
       procedure_contract_version、procedure_identity、account_scope（UNPROVEN）、
       thresholds_referenced_not_modified{min_samples:50, net_ci_low_bps_min:22.0, net_edge_bps_min_exclusive:0}
       ⇒ 【不含】cost_rt_bps / cost_composition / cost_model_ref
FACT rg-05 系（legacy）确有 cost_rt_bps=14 与 cost_composition="fee 5 bps/side + slippage 2 bps/side +
       realized funding"（scripts/research/rg05_prereg_v2.py、rg05_v2_lock.py）——但那是 legacy 经济模型；
       把它抄到 BM-EDGE = 语义伪造 ⇒ 禁止
FACT 但 cost semantics 在仓内确有【canonical、可验证、身份绑定】的来源：
       src/sigforge/contracts/bootstrap_measurement_dataset.py::economic_measurement_contract_payload()
         = {fingerprint_target: bootstrap_measurement_economic_contract_v1, economic_unit_version,
            net_bps_formula: "(gross_pnl - fee - slippage - funding) / entry_notional * 10000",
            cost_components: ["fee","slippage","funding"], cost_missing_rule: "UNKNOWN (never zero-filled)",
            account_scope_required_for_certification_track: true, evidence_type, measurement_source,
            certification_thresholds_referenced_not_modified{...}}
       economic_measurement_contract_identity() = 9c596df4d705b89911571496cb097692c159de7df877b2889515febab4d62cb4
         == BM-EDGE lock 中已声明的 economic_measurement_contract_identity（重算 MATCH）
FACT 另有 cost 语义注册表：cost_semantics.lookup(name) / measured_cost_availability()
       = {execution_fee: AVAILABLE, realized_funding_cash_flow: NOT_AVAILABLE, execution_slippage: NOT_AVAILABLE}；
       economic_sample_cost_requirements() 给出 required/available/unavailable 结构

⇒ §7 的回答：
   能否"从现有事实无损形成 resolver 所需语义"？
     D3：YES（信息存在且身份绑定）——exact source = economic_measurement_contract_payload()；
          exact field = lock.evaluation_contract.economic_measurement_contract_identity；
          exact binding = 该 identity == fingerprint(payload)（重算 MATCH）；
          exact derivation（不含猜测）= resolve identity → cost_model_ref :=
          "economic-measurement-contract:" + <identity>，并把 cost_components / cost_missing_rule 作为
          cost semantics 读入。**但当前 resolver 没有任何分支读取它 ⇒ 需要代码变更（Option A），本轮未实施。**
     D1：NO（文件内不存在该事实；补写即新治理声明）
     D2：N/A（属缺陷，不是事实缺失）
```

## 6. Option A / B / C 事实矩阵（不替 Human 选择）

### Option A — 最小兼容修复（改 resolver）

```text
FACT 需要的代码改动（若 Human 选择 A）：
  A1（对应 D2）_load_admission 内做 Path 归一化（例如 _load_admission(Path(path))）。
  A2（对应 D3）在 cost_model_ref 解析处增加一个分支：当 evaluation_contract 只声明
     economic_measurement_contract_identity 时，重算 economic_measurement_contract_identity() 校验一致后，
     以该 identity 作为 cost_model_ref，并读取 cost_components / cost_missing_rule。
FACT 是否改变既有 canonical semantics：A1 否（纯类型归一化）；A2 否（不新增阈值、不改公式、
     不改变既有 RG-05 分支的判定），但它扩大“合法 cost 声明形态”的集合 ⇒ 属契约面变更，需授权。
FACT 是否改变 immutable lock：否（不触碰任何 lock / admission 文件）
FACT 是否改变 ResearchResult / ResearchEvidence identity：否（两者 payload 均不含 cost_model_ref）
FACT 是否影响历史 lock：否（RG-05 分支保持原样；rg-05/rcs-11 仍因 D1 不可解析，除非另行裁定）
FACT 是否需要新增测试：需要（str/Path 等价性、economic identity 分支、identity 不符必须 fail closed）
FACT 是否 fail closed 可保持：可以——identity 重算不符即 BLOCK；缺 cost 声明仍 BLOCK
FACT 是否需要治理授权：需要（生产代码 + 契约面变更）
```

### Option B — 新增声明工件（不改 resolver 的既有分支语义）

```text
FACT 目的：为 BM-EDGE unit 提供一个独立、可验证的 cost 声明工件，使 resolver 能以既有字段读取
PROPOSAL（未实现，形状仅供裁定）：
  绑定 immutable identity：research_unit_ref + lock_sha256（+ dataset_identity_fingerprint）
  绑定 economic measurement contract：economic_measurement_contract_identity（重算校验）
  内容：cost_model_ref + cost_components + cost_missing_rule（引用，不新造数值）
  防 synthetic provenance：工件自身带自排除指纹 + 必须与 lock 的 identity 配对；缺失/不匹配即 BLOCK
FACT 是否改变现有 lock：否（lock 仍 immutable）
FACT 是否改变 ResearchResult identity：否
FACT 是否需要 registry：需要（否则 resolver 无从发现该工件）⇒ 引入第二个 registry 面
FACT 进入 resolver 的方式：需 resolver 新增“读取该工件”的路径 ⇒ 仍需代码变更（与 A 有重叠）
INFERENCE：若 resolver 必须新增读取路径，则 B 相对 A 的净差异主要是“把 cost 声明外置”，
           而两者都需授权；B 会新增 registry 面与工件生命周期管理成本
```

### Option C — 保持现状（fail-closed）

```text
FACT 后果（全部保持现状）：
   - canonical resolver 永远无法解析 rg-05 / rcs-11 / BM-EDGE-* 的 lock 工件
   - DecisionArtifact → ResearchEvidence 附着永远 BLOCKED（P3 seam 要求可解析 LOCKED unit）
   - ResearchEvidence 无法 materialize；Qualification / Candidate / Certification / Authority /
     StrategyDecision / TradeIntent / C07 / C08 / Mainnet 全部无法开始
FACT 不影响：已有 DecisionArtifact（P2 产物）仍然有效；本轮未因此产生任何不一致
```

## 7. 现有 sample1 复用评估

```text
REUSE EXISTING MEASUREMENT = NOT POSSIBLE（今天的既有 producer 路径）

FACT 数据层面：sample1 是被保留的 canonical 真实测量（身份/字节/序列/partition_hash/run id 全部可复现）
     ⇒ 不需要重新测量即可复用其事实。任何“重跑测量”都不是本问题的必要条件。
FACT 但经由既有 producer：
   (a) build_research_run 需要 HypothesisIdentity + mapping_store.validate → 缺 D-RC-01 的映射行 ⇒ BLOCK
   (b) repo 内能构造 canonical ResearchResult 的地方只有两处：
        research_result_adapter.research_result_from_validation_run（ValidationRun/IC 平面；仅被测试调用）
        layer7_evolution/alpha/research_evaluation.ResearchResult（M2 设计明确要求隔离、不得冒充 canonical）
       —— 没有任何 producer 把 CanonicalSequence + EconomicSample 映射为 canonical ResearchResult
   (c) economic 平面确有 producer：evidence_binding.produce_bound_evidence_package(run, sequence, …)
       → 产出 EvidencePackage/Binding（不是 ResearchResult），且同样需要 mapping_store ⇒ 同样被 (a) 阻塞
   (d) economic_producer_gate.evaluate_producer_legality(...) 只返回合法性 verdict，不产出 ResearchResult
INFERENCE 因此“用既有 producer 把 sample1 变成 canonical ResearchResult”今天不可行；
     要在 D-RC-01/D-RC-02 之后继续，还需要明确“economic → ResearchResult”这条 producer 缝由谁提供
     （实现新 adapter = 需要单独授权，不得由 agent 自行决定）。
FACT 本轮未调用任何 producer、未写入任何 artifact。
```

## 8. Qualification 阈值事实（只读，不执行 producer）

```text
FACT sample1 有效样本数 = 1（canonical_sequence.sample_states = ["COMPLETE"]）
FACT config/governance.yaml: certification_min_samples = 50
FACT Gate-1 批准：valid_sample_target = 50 · attempt_cap = 60 · maximum_capital = 50 USDT ·
     maximum_notional = BTC 50 / ETH 50 USDT · concurrent open = 1
FACT lock.evaluation_contract.thresholds_referenced_not_modified:
     min_samples = 50 · net_ci_low_bps_min = 22.0 · net_edge_bps_min_exclusive = 0（仅引用，未修改）
FACT 语义区分（必须保持）：
     ResearchResult materialization  ≠  Qualification = QUALIFIED
     QualificationResult 的取值由既有 producer 依 criterion artifacts + claim_status + unit lock 决定
     （INSUFFICIENT / NOT_QUALIFIED / QUALIFIED 三种之一），不由“是否成功材料化”决定
INFERENCE（非事实）：以 n=1 相对 min_samples=50，预计 Qualification = INSUFFICIENT；
     要达到 QUALIFIED 需继续按既有 BM-AUTH-2 授权采集真实样本（属新的授权范围）。
FACT 本轮未运行 qualification producer、未创建 QualificationResult。
```

## 9. EXACT HUMAN DECISIONS REQUIRED

```text
D-RC-01  Hypothesis mapping registration — BM-EDGE-FUTURES-ROUNDTRIP-1
    research_hypothesis_ref :  ____________________   （当前 UNKNOWN）
    production_hypothesis_id:  ____________________   （当前 UNKNOWN）
    effective_version       :  ____________________   （当前 UNKNOWN）
    参考约束：声明的两个 id 必须使 mapping_fingerprint == 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb；
             若不符，请一并裁定“指纹链 vs 声明值”哪一个生效（这将改变 4 个已批准工件的映射链解释）。
    另需确认：由谁登记（created_by = human + created_at_utc）、是否允许 agent 在获批后执行机械登记。

D-RC-02  LOCK ↔ canonical resolver compatibility ruling
    decision: [A] Minimal compatibility fix（A1 Path 归一化 + A2 economic identity cost 分支）
              [B] New declaration artifact（新增 cost 声明工件 + resolver 读取路径）
              [C] Keep fail-closed（永久保持 BLOCK）
    附注：D1（rg-05/rcs-11 缺 identity_state/classification_state）不在当前收敛关键路径上，
          但若选择复用历史 unit，需要单独裁定（本轮确认无法无损恢复）。

D-RC-03  Real research run / existing measurement reuse —— CONDITIONAL
    仅当 D-RC-01 与 D-RC-02 均解决后才生效。
    decision: [AUTHORIZED] / [NOT AUTHORIZED]
    含义 A：授权复用现有 sample1（无需重跑测量），并授权确定“economic → canonical ResearchResult”的 producer 缝；
           明确不包含：Candidate / Certification / Authority / TradeIntent / Mainnet / 样本量提升。
    含义 B：不授权，主线停在 ResearchResult 之前。
```

## 10. Post-decision execution path（裁定后才会执行；本轮不执行）

```text
step 1（D-RC-01 解决后）登记一行 HypothesisMappingRecord（机械动作，严格使用 Human 给定值）
step 2（D-RC-02 解决后）使 BM-EDGE-FUTURES unit 可通过 canonical resolver：
       以 Path 传入 admission（universe 来自 admission.data_universe）+ cost 声明可被读取
step 3（D-RC-03 AUTHORIZED）用既有 hg13_research_run_builder.build_research_run 形成
       ResearchRun + CanonicalSequence（现有 sample1 证据，不重跑测量）
step 4 确定并（经授权后）实现 economic → canonical ResearchResult 的 producer 缝
step 5 ResearchResult → research_evidence_builder.build_research_evidence（既有 producer）
       → 再用 P3 已验证的 attach_decision_artifact 附着 DecisionArtifact（ea813785…cfed）
step 6 → Qualification（既有 producer）→ Candidate（form_candidate）→ CertificationDecision
       —— 每一步遇到 Human Gate 立即 STOP，不自动进入下游
step 7 Gate B（ResearchResult → ResearchEvidence 后的一次 adversarial audit）
       —— 当前仍 NOT REACHED，本轮未改变该事实
不变量：Jev ≠ Qualification Authority · DecisionArtifact ≠ ResearchEvidence ·
       ResearchResult materialization ≠ QUALIFIED · 不合成任何 synthetic identity/artifact
```

## 11. 本轮 verification 与不可变性

```text
FACT 本轮执行：git baseline 核验 · lock 工件字段/指纹重算 · resolver 6 组行为复现（含 str/Path）·
     registry 行读取与匹配 · mapping_fingerprint 正对照与受控反证 · economic measurement contract 重算 ·
     cost_semantics 读取 · qualification 阈值读取
FACT 未执行：Research Run · 任何 producer · 网络 · Jev API · Binance · full pytest · 任何 commit/push
FACT 未修改：resolver（sha 46C6036A33093FCA…）· registry（4883528CA98BC442）· 任何 lock/admission ·
     immutable observation · ResearchResult/ResearchEvidence/Qualification/Candidate/Authority 相关代码与工件
FACT 本轮唯一新增文件 = 本记录；既有 dirty/untracked 未被覆盖或删除
```

---

# 12. 执行记录（Human 回复了 D-RC-01 / D-RC-02 / D-RC-03）

## 12.1 D-RC-01 — BLOCKED ON HUMAN INPUT（值仍为占位符）

```text
FACT Human 回复中的 D-RC-01 三个字段值**字面上是占位符**：
       research_hypothesis_ref = "<在此填写真实值>"
       production_hypothesis_id = "<在此填写真实值>"
       effective_version = "<在此填写真实值>"
FACT 因此映射指纹一致性检验【无法执行】：没有可用的声明值可代入
        mapping_fingerprint(version="hypothesis-identity-v1", research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
        lock_sha256="186baa8b…", research_hypothesis_ref=<值>, production_hypothesis_id=<值>)
     与 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb 比较。
FACT 已按指令遵守禁止项：未从 fingerprint 反推、未从文件名/名称/历史 artifact/spot mapping/
       timestamp/run id/window 推断任何 identifier。
DECISION  D-RC-01 = HUMAN INPUT REQUIRED（未通过、未登记）
          registry 未新增行（docs/registries/hypothesis_mappings.jsonl 仍为 4883528CA98BC442，1 行）
          exactly-one ACTIVE mapping for BM-EDGE-FUTURES-ROUNDTRIP-1 = NOT SATISFIED
BLOCKER  在 Human 给出真实值（并使 mapping_fingerprint == 186f2cde…）之前，
          build_research_run / ResearchResult / ResearchEvidence / 附着 / Qualification 全部不可执行。
```

## 12.2 D-RC-02 = Option A — IMPLEMENTED & VERIFIED

```text
FACT A1（Path normalization）：
       src/sigforge/application/research_unit_resolver.py::_load_admission 增加 Path 归一化；
       admission_json 内容、admission schema、admission validation semantics 均未改变。
FACT A2（economic measurement contract cost resolution）：
       新增 _economic_measurement_cost_ref(evaluation_contract)：
         1) 读取 evaluation_contract.economic_measurement_contract_identity（缺失 → COST_MODEL_REF_MISSING）
         2) 非 hex64 → ECONOMIC_MEASUREMENT_CONTRACT_IDENTITY_MALFORMED
         3) 重算 economic_measurement_contract_identity() != 声明值 →
            ECONOMIC_MEASUREMENT_CONTRACT_IDENTITY_MISMATCH（fail closed，先验证后使用）
         4) payload 缺 cost_components / net_bps_formula / cost_missing_rule →
            ECONOMIC_MEASUREMENT_CONTRACT_SEMANTICS_MISSING
         5) 通过后 cost_model_ref = "economic-measurement-contract:" + <该 identity>
       canonical source 严格为 contracts/bootstrap_measurement_dataset.economic_measurement_contract_payload()
       （cost_components = ["fee","slippage","funding"]、net_bps_formula、
         cost_missing_rule = "UNKNOWN (never zero-filled)" 均未改动，本次也重算确认 identity == 9c596df4…）
FACT 未做：未移植 RG-05 的 cost_rt_bps=14、未猜任何 cost 数值、未把 funding/slippage 填 0、
       未改公式、未新增/修改任何生产阈值、未改 immutable lock、未重构 resolver 其它部分
FACT identity 影响：ResearchUnit.canonical_payload() = {fingerprint_target, identity_payload}
       ⇒ cost_model_ref 不参与任何 identity ⇒ ResearchResult / ResearchEvidence / EvidencePackage /
         Candidate identity 与 Certification semantics 均不受影响

§7 真实验证（resolver 实跑，无网络）：
  BM-EDGE-FUTURES-ROUNDTRIP-1  admission_path=str  -> RESOLVED（cost_model_ref=economic-measurement-contract:9c596df4…）
  BM-EDGE-FUTURES-ROUNDTRIP-1  admission_path=Path -> RESOLVED（与 str 结果逐字段一致）
  BM-EDGE-ROUNDTRIP-1（spot）   str / Path          -> RESOLVED（同一 canonical cost 入口）
  RG-05 research_unit_lock.json                     -> BLOCK RESEARCH_UNIT_NOT_ADMITTED（历史语义不变）
  RCS-11 research_unit_lock.json                    -> BLOCK RESEARCH_UNIT_NOT_ADMITTED（历史语义不变）
  不再出现：RESEARCH_UNIVERSE_MISSING / COST_MODEL_REF_MISSING / ADMISSION_ARTIFACT_MALFORMED

§6 测试（先写测试后实现，验收点即断言点）：
  NEW tests/test_research_unit_resolver_compatibility.py（sha256 DAD5FDCD…，8 tests）
     A1: str/Path 等价（tmp_path fixture） · A1: 缺失 admission 仍 fail closed 且两形态一致
     A2: economic contract payload 保持 canonical cost 语义 + identity 重算 == 9c596df4…
     A2: 真实 BM-EDGE-FUTURES 解析成功（cost_model_ref / economic_unit_version / LOCKED）
     A2 fail-closed: 篡改声明 identity（并重封 lock_sha256）→ ECONOMIC_MEASUREMENT_CONTRACT_IDENTITY_MISMATCH
     A2 fail-closed: 无 cost_model_ref 且无 economic identity → COST_MODEL_REF_MISSING
     regression: legacy cost_rt_bps/cost_composition 分支输出仍为 "cost-" + fingerprint(payload)
     regression: RG-05 / RCS-11 仍 RESEARCH_UNIT_NOT_ADMITTED
  直接相关既有测试：tests/test_m2_research_unit.py · tests/test_bootstrap_measurement_dataset.py ·
     tests/test_futures_gate1_artifacts.py · tests/governance/test_research_unit_identity_timing.py
     → 与新增 8 项合计 54 passed（未跑 full suite）
  ruff --select F821,F401（resolver + 新测试）→ clean
  governance: architecture_boundary = PASS · frozen_zone_integrity = PASS（run_id 20260925T124127Z）

FACT 文件（均为 untracked 路径，未触碰任何 tracked 文件）：
     MODIFIED src/sigforge/application/research_unit_resolver.py  sha256 2F3AC16A…（10470 B → 12295 B）
     NEW      tests/test_research_unit_resolver_compatibility.py   sha256 DAD5FDCD…（8098 B）
```

## 12.3 D-RC-03 = NOT STARTED（前置未满足）

```text
FACT 前置条件：D-RC-01 = VERIFIED ∧ D-RC-02 = VERIFIED ∧ canonical resolver = RESOLVED
     当前：D-RC-02 = VERIFIED、resolver for BM-EDGE-FUTURES = RESOLVED，但 D-RC-01 未通过（值缺失）
     ⇒ 按 §8「只有同时满足…之后才执行 D-RC-03」⇒ D-RC-03 = NOT STARTED
FACT 未执行：ReasearchRun 形成 · ResearchResult 形成 · ResearchEvidence · 附着 DecisionArtifact ·
     Gate B · Qualification · Candidate · Certification · Authority · StrategyDecision · TradeIntent ·
     C07/C08 · Mainnet · 任何 Binance 订单 · 第二份 sample
FACT sample1.json 未被修改（sha256 753571454BE6151B，9513 B），未被重算覆盖，未创建第二份 sample
```

## 12.4 各环节状态（本轮 end state）

```text
D-RC-01               = HUMAN INPUT REQUIRED（三个值仍为占位符；未登记）
D-RC-02               = COMPLETE / VERIFIED（Option A：A1 + A2）
D-RC-03               = NOT STARTED（CONDITIONAL 前置未满足）
mapping registration  = NONE（registry 未变）
resolver verification = BM-EDGE-FUTURES/BM-EDGE RESOLVED · RG-05/RCS-11 仍 fail closed
ResearchRun           = NOT FORMED（需 D-RC-01）
ResearchResult        = MISSING
ResearchEvidence      = NOT MATERIALIZED
DecisionArtifact      = BUILT（ea81378545be12324244816efabe0b83192282f8bb9f4c258231c465bf55cfed，未重新构造）
Gate B                = NOT REACHED
Qualification         = MISSING（未运行 producer，未预设 INSUFFICIENT/QUALIFIED）
Candidate             = NONE
Certification         = NOT RUN
Authority             = EMPTY（config/production/strategy_registry.json 未修改）
StrategyDecision      = MISSING
TradeIntent           = MISSING
C07 / C08             = NOT REACHED
Mainnet               = NOT REACHED（未提交任何订单）
REAL_TRADING_ELIGIBLE = FALSE · Frozen Zone = ZERO-DIFF · HEAD 未变 · NO COMMIT / NO PUSH

REMAINING BLOCKERS
B1  D-RC-01：Human 必须给出真实 research_hypothesis_ref / production_hypothesis_id / effective_version，
    且须使 mapping_fingerprint == 186f2cde25140a38cab26cbbbbf110341d1f3bdb27e5cc4299bde885e21beccb；
    不符则需一并裁定「已写入 4 个工件的指纹链 vs 声明值」谁生效。
B2  （仅 D-RC-01 通过后才可确认）economic → canonical ResearchResult 的 producer 缝是否存在；
    若不存在 → BLOCKED — CANONICAL RESEARCH RESULT PRODUCER SEAM MISSING（不得自行创造 adapter）。
B3  （已知，非本轮阻塞）D1：rg-05/rcs-11 缺 identity_state/classification_state，若未来要复用历史 unit
    需单独裁定；不影响 BM-EDGE 路径。
```

## 12.5 本轮 verify 与不可变性（补充）

```text
FACT 本轮执行：git baseline · resolver A1/A2 复现与实现 · 真实 lock/admission 解析验证 ·
     RG-05/RCS-11 回归 · 8 项新测试 + 46 项直接相关既有测试 · ruff · 两项 governance check
FACT 未执行：Research Run · 任何 ResearchResult/Evidence/Qualification producer · 网络 · Jev API ·
     Binance · full pytest · commit · push
FACT 未修改：任何 lock / admission / immutable observation / sample1 / registry / Frozen Zone /
     REAL_TRADING_ELIGIBLE / C07 / C08 / ExecutionPipeline
FACT HEAD e458222b53bb6f26913bd720153457ba437afb7e 未变 · staged 0 · unstaged 49（全部既有）·
     untracked 358 → 359（+1 = 新测试文件；本记录为既有文件更新）· Frozen Zone = ZERO-DIFF
```

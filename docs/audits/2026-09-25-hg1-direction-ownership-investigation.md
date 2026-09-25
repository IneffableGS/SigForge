# HG-1 Direction Ownership Investigation

> **Type:** Read-only investigation (no code, no order, no artifact mutation)
> **Date (UTC):** 2026-09-25 · **HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e`（未变）
> **结论：STATE C — BLOCKED: DIRECTION OWNERSHIP MISSING**

## Q1 — procedure（bm-economic-edge-roundtrip-v1）是否定义 direction / 方向规则？

```text
FACT procedure_payload() 字段 = fingerprint_target · procedure_contract_version · research_line ·
     evidence_domain · measurement_semantics(ROUND_TRIP) · evaluation_target(NET_ECONOMIC_RETURN) ·
     evidence_type(DIRECTIONAL_TRADE_EDGE) · measurement_source(measured) · economic_unit_version ·
     lifecycle_source · lifecycle_declaration · lifecycle_consumption · event_contract · sample_contract ·
     fee_semantics · slippage_semantics
     ⇒ 不含 direction / side / signal 字段
FACT inclusion_contract_payload() 只有 same_direction（生命周期一致性约束：两腿方向一致），不产生方向；
     exclusion_contract_payload() 亦无方向规则
ANSWER = procedure 未定义 direction，也无任何可确定方向的规则（仅约束两腿一致）
```

## Q2 — HG-1 属于独立 Economic Measurement 还是 Strategy-driven？

```text
FACT admission.claim_boundary = "measurement-only: this unit produces measured Economic Edge evidence and
     never restates or inherits IC Claim Plane semantics"
FACT admission.budget = {maximum_open_measurement: 1, measurement_attempt_cap: 60, valid_sample_target: 50,
     tests_conducted_max: 0, rationale: "this measurement line performs no hypothesis tests"}
FACT admission.expected_evidence = REAL_EXCHANGE_FILL → ROUND_TRIP → NET ECONOMIC RETURN / BPS → DIRECTIONAL_TRADE_EDGE
FACT identity.identity_payload.strategy_logic_fingerprint = NOT_APPLICABLE（无策略逻辑）
FACT 不存在 StrategyDecision / Production Authority / REAL_TRADING_ELIGIBLE=TRUE（production registry records=[]）
ANSWER = A. 独立 Economic Measurement Experiment（非 strategy-driven）；StrategyDecision 路线前置不存在
```

## Q3 / Q4 — direction 应来自何处？

```text
FACT 声明 hg1-solusdt-roundtrip-1.json / admission.json / t4_final_declaration.json / identity.json /
     canonical_scope 中均无 direction 字段
FACT 历史 runner（scripts/bm_edge_futures_sample1_execute.py）硬编码 side="BUY", position_side="LONG"
     ⇒ 旧链样本的方向没有任何 canonical 来源（本次要暴露的 provenance 缺口）
FACT 全仓检索：不存在 measurement direction decision 的 producer / rule / contract
ANSWER = 无可合法提供 direction 的既有 contract ⇒ DIRECTION SOURCE MISSING（fail closed）
```

## 结论与所需 Human Decision

```text
STATE C — BLOCKED: DIRECTION OWNERSHIP MISSING

缺什么：canonical 的「测量方向」来源（procedure 规则 / 声明字段 / 独立 direction 决策工件）
是否需要改既有治理契约：需要（现有 procedure 与 declaration 均未定义方向归属）

HUMAN DECISION 可选方向（本轮未选择、未实现；agent 不自行发明方向、不接受 Human 临时填值绕过）：
  (a) 扩展 measurement procedure 契约，定义确定性方向规则（新 contract 版本）
  (b) 在既有 declaration schema 做最小 additive 扩展：新增 measurement_direction + 其 provenance
      （先例：mapping_fingerprint 的 additive 扩展）——方向作为声明参数由 Human 批准的声明固定，
       仍不等同于替代 StrategyDecision
  (c) 改走 StrategyDecision 路线 ⇒ 当前前置（ResearchResult / Qualification / Candidate / Certification /
      Authority）全不存在，不可行

FACT 本轮未写任何代码（调查轮）· 未调用 order endpoint · 未下单 · 未修改任何工件 / registry /
     Frozen Zone / REAL_TRADING_ELIGIBLE / 历史身份链
FACT 四项 live 接线（arrival-BBO / funding+fee / position reader / 平仓顺序）本轮未开工：
     方向归属未决会决定 runner 的输入契约与 provenance 形状，故先收敛方向归属
FULL SUITE = INCONCLUSIVE（本轮未运行 full pytest；本轮无代码改动）
```

---

## 后续（2026-09-25，HUMAN DECISION = (b) 已落地）

```text
HUMAN DECISION = (b)：direction ownership = declaration-level controlled measurement parameter

FACT 已实现（最小 additive 扩展）：
  src/sigforge/contracts/bootstrap_measurement_dataset.py::dataset_declaration_payload(..., measurement_direction=None)
    - 缺省 None ⇒ 完全不写入 key（历史 declaration payload 形状与 fingerprint 逐字节不变，向后兼容）
    - 提供时强校验：direction ∈ {LONG, SHORT} · created_by 非空 · created_at_utc 走 canonical_timestamp
    - payload 新增 {direction, created_by, created_at_utc, ownership="declaration-level measurement parameter"}
    - 因 direction 进入 payload ⇒ declaration fingerprint 覆盖 direction（direction 变化 ⇒ fingerprint 变化）
  src/sigforge/application/futures_declaration_measurement.py
    - DeclarationScope 增加 measurement_direction / direction_created_by / direction_created_at_utc
    - validate_declaration：direction 块存在但值不合法或 provenance 缺失 ⇒ DIRECTION_INVALID；缺失 ⇒ 保持 None
    - entry_plan(...)：direction 只从 declaration 读取（删除 caller direction 参数）；
      缺失 ⇒ DIRECTION_REQUIRED:MEASUREMENT_DIRECTION；LONG→(BUY, LONG)、SHORT→(SELL, SHORT) 单一映射
  tests/test_futures_declaration_runner.py：新增 direction 缺失/非法/provenance 缺失/LONG·SHORT 绑定/
      direction 改变 ⇒ fingerprint 改变；与既有 dataset/gate1 向后兼容测试合并运行 = 50 passed
FACT ruff F821/F401 = clean · architecture_boundary = PASS · frozen_zone_integrity = PASS
FACT 真实 declaration hg1-solusdt-roundtrip-1.json 未修改（仍 5fcc579f…，无 direction 块 ⇒ direction = None）
FACT window 2026-09-25T14:50:29Z 尚未开启（当前 UTC 约 14:21）⇒ validate_declaration 仍以
     WINDOW_INVALID:not_open fail-closed；未生成 preview、未调用 order endpoint、未下单
FACT 四项 live 接线（arrival-BBO / funding+fee / position reader / exit sequencing）仍**未实现**
     ⇒ live branch 尚未 complete（方向值就绪后才可端到端 mock 验证）
STATE C — BLOCKED（DIRECTION OWNERSHIP = RESOLVED；DIRECTION VALUE = PENDING HUMAN DECLARATION；
     LIVE BRANCH 未完成；WINDOW 未开启）
FULL SUITE = INCONCLUSIVE
```

---

## 后续 2（2026-09-25，HUMAN DECISION：measurement_direction = LONG）

```text
HUMAN DECISION = measurement_direction = LONG（HG-1 measurement parameter，非策略信号）

FACT 已生成 superseding declaration（原 declaration 未覆盖）：
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-2.json
    · measurement_direction = {direction: LONG, created_by: human-operator,
      created_at_utc: 2026-09-25T14:25:00.000000Z, ownership: "declaration-level measurement parameter"}
    · supersedes = {path: …/hg1-solusdt-roundtrip-1.json, t4_fingerprint: 5fcc579f…,
      reason: "additive measurement_direction declaration"}
    · new declaration fingerprint = bfa85dd0e27088cf0b1c7805474c9c1186dcd290e663d9b5131d85770710a382
      （≠ 原 5fcc579f…，即 direction 已进入指纹覆盖范围）
    · verify_dataset_declaration = True；其余绑定（unit / lock / identity / mapping 1399e22d… / procedure /
      inclusion / exclusion / economic contract / canonical_scope / dataset_provenance / window）逐项与原件相同
FACT 运行时验证（runner，显式 in-window 时刻 2026-09-25T15:30Z）：
  hg1-solusdt-roundtrip-1.json → OK（direction = None）· hg1-solusdt-roundtrip-2.json → OK（direction = LONG）
  entry_plan 由 declaration 唯一定向：LONG → entry (BUY, LONG)；EXIT 由既有 runtime.build_normal_exit 取反
  （reduce-only SELL/LONG）；已无 caller direction 注入路径
FACT 记录修正：runner 的 document wrapper keys 增加 "supersedes"（document 级元数据，不属于 canonical payload）

FACT 四项 live 接线所需基础设施现状（实测）：
  · BBO store：data/orderbook_timeseries.db 存在，5,000 observations，但仅 ETHUSDT，
    时间范围 2026-09-23T12:42:19Z→12:43:07Z（历史那一次 bounded capture 的产物）
  · bbo_live_status：stream wss://fstream.binance.com/public/stream · suffix bookTicker ·
    arrival_semantics = local_receive_time · requires_api_secret = False ·
    execution_path_capture = "BLOCKED_BY_FROZEN_ZONE"（执行路径内采集未实现；连续采集源未部署）
  ⇒ 脚本级 bounded capture（run_bounded_capture）是历史已验证的 BBO 来源，可在测量窗口内为 SOLUSDT 采集；
    执行路径内的持续采集仍不可用且受 Frozen Zone 约束（不得修改）
FACT 四项 live 接线（arrival-BBO / funding+fee / position reader / exit sequencing）与 §8 mock 全矩阵
     **本轮仍未实现**（本轮预算用于 superseding declaration + direction 绑定 + 运行时验证）⇒
     LIVE BRANCH = NOT COMPLETE；未调用 order endpoint · 未下单 · 未生成 EconomicSample
STATE C — BLOCKED（DIRECTION OWNERSHIP = RESOLVED · DIRECTION = LONG · DECLARATION = SUPERSEDING + VALID；
     LIVE BRANCH 未完成；WINDOW 尚未开启）
FULL SUITE = INCONCLUSIVE
```

---

## 后续 3（2026-09-25，HG-1 live branch 实现落地）

```text
FACT 已实现（代码落地，复用既有组件）：
  src/sigforge/application/futures_declaration_measurement.py
    · LiveMeasurementResult（research_run_id / sample / sequence / entry_fill / exit_fill / flat / capture）
    · async run_measurement(scope, *, client, credentials, confirmation, account_scope,
        capture_seconds, poll_deadline_s, bbo_db_path, max_staleness_ms, now_fn,
        capture_runner, bbo_store, position_reader, funding_adapter)
      顺序 = assert_order_confirmation → DATASET_IDENTITY_MISSING 前置 →
             bounded BBO capture(run_bounded_capture) → entry_plan(declaration.direction) →
             runtime.submit_entry(MARKET) → 真实成交(trade_fill_from_execution_row + reconcile_fill + reconcile_fee)
             → capture 结束 → ArrivalBboStore + bind_trade_fill_arrival(ENTRY) →
             runtime.build_normal_exit → EXIT reduce-only → 真实成交(reconcile_fill + reconcile_fee)
             → bind_trade_fill_arrival(EXIT) → FuturesPositionReader + futures_hedge_flat_verification
             → futures_funding_provenance(adapter) → lifecycle.evaluate(identity=declaration 绑定)
             → compute_research_run_id(hypothesis_identity_fingerprint = mapping 1399e22d…)
             → runtime.build_sequence
      任一缺失即 fail-closed：ARRIVAL_BBO_MISSING:{ENTRY|EXIT} · POSITION_READER_UNAVAILABLE ·
             POSITION_NOT_FLAT · FUNDING_PROVENANCE_UNKNOWN · DATASET_IDENTITY_MISSING ·
             {ENTRY|EXIT}_FILL_AMBIGUOUS · SAMPLE_BLOCKED · ORDER_CONFIRMATION_MISSING
    · scope 新增 dataset_identity_fingerprint（取自 declaration.dataset_provenance
      .gate1_dataset_declaration_fingerprint）与 declaration_approved_at_utc
  scripts/bm_edge_futures_declaration_execute.py：--execute 分支仍显式 raise（本轮未接通真实下单调用）

FACT 已运行验证：tests/test_futures_declaration_runner.py + test_bootstrap_measurement_dataset.py +
     test_futures_gate1_artifacts.py = 50 passed · ruff F821/F401/F841 clean
FACT **未完成**：run_measurement 的 mock happy-path / fail-closed 全矩阵（24 项）尚未编写执行；
     即 live 顺序代码已落地但**尚未被端到端验证**（不得据此刻报告 STATE A / LIVE BRANCH READY）
STATE C — BLOCKED（LIVE BRANCH 代码已落地但 mock 矩阵未验证；WINDOW 尚未开启）
FULL SUITE = INCONCLUSIVE
```

---

## 后续 4（2026-09-25，HG-1 live branch mock 全矩阵）

```text
FACT 新增 tests/test_hg1_live_branch_mock_matrix.py（12 tests）：
  happy path（LONG）：capture → runtime → entry BUY/LONG → reconcile → fee → bind ENTRY →
    build_exit → exit SELL/LONG（reduce-only 由 runtime.build_normal_exit 决定）→ reconcile → fee →
    bind EXIT → funding → position reader → FLAT → lifecycle → sequence
    · 断言 entry.side=BUY · entry.position_side=LONG · exit.side=SELL · exit.position_side=LONG ·
      entry/exit arrival_bbo_observation_id 与 arrival_slippage_usdt 非空 · declaration.direction=LONG
    · 断言调用顺序 capture < entry < bind:ENTRY < build_exit < exit < bind:EXIT < funding < flat
      < lifecycle < sequence（exit 先于 entry 的任何顺序都不可能成立）
  fail-closed：ARRIVAL_BBO_MISSING:{ENTRY|EXIT} · POSITION_NOT_FLAT · FUNDING_PROVENANCE_UNKNOWN ·
    POSITION_READER_UNAVAILABLE · ORDER_CONFIRMATION_MISSING · {ENTRY|EXIT}_FILL_AMBIGUOUS ·
    DIRECTION_REQUIRED:MEASUREMENT_DIRECTION · DATASET_IDENTITY_MISSING
  身份隔离：旧 declaration（roundtrip-1）direction = None；新 declaration direction = LONG；
    mapping = 1399e22d…；authorization_id = HG-1-SOLUSDT-1；scope 内不含 186f2cde… / ETHUSDT / BM-AUTH-2
FACT 本轮修正了一个真实顺序缺陷：原实现先做 FLAT 再做 funding（与 procedure 顺序不符），
     测试暴露后已改为 funding → position → FLAT
FACT mock 明确标注 MOCK != REAL EVIDENCE：不写 canonical EconomicSample/ResearchRun/ResearchResult/
     ResearchEvidence/Candidate/Certification/Authority，不触碰真实 order endpoint
     （fake client + fake runtime；脚本 --execute 仍显式 raise = 双重 fail-closed）
FACT 验证：mock matrix + declaration runner + dataset + gate1 = 62 passed · ruff F821/F401/F841 clean ·
     git diff --check clean · architecture_boundary = PASS · frozen_zone_integrity = PASS

FACT **新发现的真实缺口（阻塞 live 执行）**：生产声明 hg1-solusdt-roundtrip-2.json 的
     dataset_provenance **缺少 gate1_dataset_declaration_fingerprint**（数据集身份绑定），
     因此 scope.dataset_identity_fingerprint = "" ⇒ run_measurement 以 DATASET_IDENTITY_MISSING
     fail-closed（mock 矩阵用 TEST FIXTURE 声明验证控制流；真实声明仍需补该绑定）
     两种解法（未执行，等你裁定，因为都会改变已冻结的 declaration fingerprint bfa85dd0…）：
       (i) 在 superseding declaration 的 dataset_provenance 中补上真实数据集身份
           （6387afe9…，取自单位工件）⇒ 产生新的 declaration fingerprint
       (ii) 授权一条「从单位数据集声明读取 dataset identity」的规则（不改 declaration）
FACT window 仍未开启（now 2026-09-25T14:36Z < 14:50:29Z）⇒ 未生成 fresh PREVIEW、未调用 order endpoint
STATE C — BLOCKED（live 分支已实现并通过 mock 矩阵；真实声明缺 dataset identity 绑定；WINDOW 未开启）
FULL SUITE = INCONCLUSIVE
```

---

## 后续 5（2026-09-25，HUMAN DECISION = (i)：在 declaration 显式绑定 Gate-1 数据集身份）

```text
FACT 6387afe9… 来源已只读验证（4 个真实工件一致、同一 unit，未从文件名/时间戳推断）：
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/dataset_declaration.json#dataset_identity_fingerprint
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/identity_binding.json#dataset_identity_fingerprint
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/t4_final_declaration.json#dataset_provenance
    .gate1_dataset_declaration_fingerprint
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/evidence/sample1.json#economic_sample.dataset_identity_fingerprint
  · dataset_declaration.json 自述 research_unit_ref = BM-EDGE-FUTURES-ROUNDTRIP-1（fingerprint_target =
    futures_measurement_dataset_declaration_v1）⇒ 确为该 unit 的 canonical 数据集身份

FACT 新建第三代 superseding declaration（r1 / r2 均保持不变）：
  docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json
    · dataset_provenance.gate1_dataset_declaration_fingerprint = 6387afe9…
    · supersedes = {path: …roundtrip-2.json · fingerprint: bfa85dd0… ·
      reason: "bind canonical Gate-1 dataset declaration fingerprint" · chain: roundtrip-2 的 supersedes（→ r1）}
    · fingerprint 链：r1 5fcc579f… → r2 bfa85dd0… → **r3 40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705**
    · 其余全部不变：unit / lock / identity / mapping 1399e22d… / procedure / inclusion / exclusion /
      economic contract / canonical_scope / window 2026-09-25T14:50:29Z→09-26T14:50:29Z / direction LONG /
      authorization HG-1-SOLUSDT-1
FACT runner 复验（in-window 时刻）：scope.direction = LONG · scope.dataset_identity_fingerprint = 6387afe9…
     · scope.declaration_fingerprint = 40a56014… ⇒ DATASET_IDENTITY_MISSING 不再触发
FACT mock 矩阵已切换到真实 roundtrip-3 声明：mock matrix（12）+ runner（9+）+ dataset + gate1 = **63 passed**
     其中保留 negative test：缺少 dataset binding 的声明 → DATASET_IDENTITY_MISSING（fail closed，未放宽 runner）
FACT ruff F821/F401/F841 clean · git diff --check clean · architecture_boundary = PASS ·
     frozen_zone_integrity = PASS（run_id 20260925T143853Z）
FACT 未改：r1 / r2 声明 · 历史链 186f2cde… / 5fcc579f… / sample1 753571454BE6151B… · BM-AUTH-2 ·
     Frozen Zone(ZERO-DIFF) · REAL_TRADING_ELIGIBLE(FALSE) · production registry([]) · C06/C07/C07-R/C08 · M2
FACT window 仍未开启（now 2026-09-25T14:38Z < 14:50:29Z）⇒ 未生成 fresh PREVIEW、未调用 order endpoint、未下单
STATE A — LIVE BRANCH READY（WINDOW = NOT OPEN；ORDER ENDPOINT = NOT CALLED）
FULL SUITE = INCONCLUSIVE
```

---

## 后续 6（2026-09-25，能力盘点 A–H；window 仍未开启）

```text
FACT A. EconomicSample：contract = src/sigforge/contracts/economic_sample.py；
     producer = application/futures_measurement_runtime.py::build_complete_sample +
     application/futures_measurement_lifecycle.py（lifecycle.evaluate）+ application/economic_lifecycle.py；
     persistence = application/bootstrap_measurement_store.py（append_sample_evaluation / fill_binding 等，
     append-only）+ 单位 evidence 工件；**不存在独立 EconomicSampleStore 类**（无需新造）
FACT B. ResearchRun：producer = application/hg13_research_run_builder.py::build_research_run；
     store = application/research_run_store.py::ResearchRunStore（append-only，verify_run_binding）
FACT C. ResearchResult：contract = contracts/research_result.py；store = application/research_result_store.py；
     producer = application/research_result_adapter.py（research_result_from_validation_run +
     research_result_from_economic_measurement + materialize_economic_research_result）
FACT D. ResearchEvidence：contract = contracts/research_evidence.py；
     producer = application/research_evidence_builder.py（build_research_evidence + attach_decision_artifact）；
     store = application/research_evidence_store.py::ResearchEvidenceStore
FACT E. QualificationResult：producer = application/qualification_result_producer.py::build_qualification_result +
     application/research_evidence_qualification.py::build_qualification_from_research_evidence；
     store = application/qualification_result_store.py::QualificationResultStore
FACT F. Candidate：producer = application/candidate_formation.py::form_candidate；
     registry = application/candidate_registry.py::CandidateRegistry（+ CandidateLifecycleStore）
FACT G. EvidencePackage：producer = application/evidence_binding.py::produce_bound_evidence_package
     （+ application/evidence_package_producer.py）；identity/persistence = 
     application/evidence_identity_store.py::EvidenceIdentityStore（无独立 EvidencePackageStore 类）
FACT H. Certification：application/research_certification.py::evaluate_evidence_package / evaluate_certification /
     write_decision / load_decision + application/certification_provenance.py::verify_certification_provenance；
     contract = contracts/certification_decision.py
INFERENCE 结论：A–H 全部已有 canonical producer/store，**本轮无需实现任何新组件**；缺的不是代码，
     而是（1）window 开启、（2）针对当前 runner 的 fresh order approval
FACT window：now UTC 2026-09-25T14:43:05Z < start 2026-09-25T14:50:29Z ⇒ 未生成 fresh realtime PREVIEW、
     未调用 order endpoint、未执行 measurement（按本轮 §14 只做代码/工件准备）
FACT HEAD e458222b… 未变 · unstaged 51（既有）· Frozen Zone = ZERO-DIFF · REAL_TRADING_ELIGIBLE = FALSE ·
     production registry = [] · NO COMMIT / NO PUSH
STATE A — LIVE BRANCH READY（WINDOW = NOT OPEN；ORDER ENDPOINT = NOT CALLED）
FULL SUITE = INCONCLUSIVE
```

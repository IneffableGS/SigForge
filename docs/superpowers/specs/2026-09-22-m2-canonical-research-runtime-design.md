# SigForge M2：Canonical Research Runtime Convergence 设计规格

状态：`M2 DESIGN READY`  
阶段：`HG-M2-DESIGN`  
语言：中文简体  
本规格是只读审计后的设计，不包含实现授权。

## 1. 范围与非目标

### 范围

将研究平面收敛为以下可验证数据流：

```text
ResearchUnit
  → ResearchRun
  → ValidationRun
  → ResearchResult
  → EvidencePackage
  → QualificationResult
  →（独立 Human Gate）Candidate formation
```

目标是明确 identity ownership、适配边界、失败语义、持久化规则和测试契约。

### 非目标

- 本轮不创建或修改 `ResearchUnit`、`ResearchResult`、store、orchestrator 的实现。
- 不修改 `run_validation()` 的统计语义。
- 不启动 Binance、collector、mainnet 或任何外部研究执行。
- 不创建 `Candidate`、Certification、Production Authority 或 `ProductionStrategyRegistry` 条目。
- 不修改 `src/sigforge/layer5_execution/`；Frozen Zone 当前 diff 为空。
- 不把旧 `layer7_evolution.alpha.research_evaluation.ResearchResult` 直接升级为新的 canonical contract。

## 2. Canonical contract audit

| Object | 当前 contract | producer | store | 主要 caller | canonical? | 结论 |
|---|---|---|---|---|---|---|
| `ResearchUnit` | 未发现 canonical class/store；仅有 `research_unit_id/ref` 和 JSON/lock artifacts | 治理/离线 artifact | 未证明存在 | ResearchRun builder、qualification/candidate provenance | 否 | `GAP-01`：M2 需定义最小 contract 与读取边界 |
| `ResearchRun` | `src/sigforge/contracts/research_run.py` | `build_research_run()` | `ResearchRunStore` | builder、evidence binding、provenance assembly、测试 | 是 | 复用；其 content identity 已冻结 |
| `ValidationRun` | `src/sigforge/layer7_evolution/alpha/validation_runner.py` | `run_validation()` / hook | Evaluation/Lifecycle ledger（按路径） | CLI、B3/B4/EP1 scripts、experiment hook、测试 | 是（验证结果） | 作为输入，不改统计语义 |
| 旧 `ResearchResult` | `layer7_evolution/alpha/research_evaluation.py` dataclass | `run_research_evaluation()` | 无 canonical store | strategy candidate、旧 research tests | 否（对 M2 而言） | 与 M2 contract 分离，后续迁移需显式适配 |
| M2 `ResearchResult` | 未发现 canonical contract/store | 无 | 无 | 无 | 否 | `GAP-02`：本轮只设计 |
| `EvidencePackage` | `src/sigforge/contracts/evidence_package.py` | `build_evidence_package_from_alpha_evidence()` | 文件 `save/load` | certification/evidence binding/admin CLI、测试 | 是 | 当前输入是 `AlphaEvidence` |
| `QualificationResult` | `src/sigforge/contracts/qualification_result.py` | `build_qualification_result()` | `QualificationResultStore` | verifier、certification、candidate formation、测试 | 是 | 只能由既有 qualification artifacts 组装 |
| `Candidate` | `src/sigforge/contracts/candidate.py` | `form_candidate()`（foundation/offline） | `CandidateRegistry` | foundation/candidate 测试 | 是 | 独立边界；不是 ResearchResult 的输出 |
| Certification | `evaluate_evidence_package()` 等 | certification authority | decision store | admin CLI、runtime chain、测试 | 是 | M2 不进入 authority |

审计术语按治理要求使用：

- `FACT`：源码、测试和现有 store 已证明的行为。
- `GAP`：目标能力不存在。
- `CONFLICT`：现有契约之间不能直接连线。
- `UNKNOWN`：需要后续 Human Gate 决策，不能在实现中猜测。
- `PROPOSAL`：本设计的最小收敛方案。

## 3. Current caller map

### `run_validation()`（生产验证入口）

- `src/sigforge/cli/alpha.py`：CLI 触发验证。
- `scripts/b3_exit_gate.py`、`scripts/b4_exit_gate.py`、`scripts/ep1_production_wiring_exit_gate.py`：退出门和回归路径。
- `src/sigforge/layer7_evolution/alpha/experiment.py`：round hook。
- `tests/test_validation_runner.py`、`test_round_validation_hook.py`、`test_experiment_*`、`test_regime_sliced_validation.py` 等：行为契约。
- 这些 caller 目前消费 `ValidationRun`，没有证明会生成 `ResearchRun` 或 M2 `ResearchResult`。

### `run_research_loop()`

- `scripts/a2_exit_gate.py`、`scripts/b5_exit_gate.py`、`tests/test_loop_wiring.py`。
- 当前链路是 memory view → strategy candidates → eligible pool；不是 canonical run/result pipeline。

### `build_research_run()`

- `tests/test_hg13_research_run_builder.py` 为直接调用方。
- builder 由 registry、dataset bytes、economic sequence 和 `ResearchRunStore` 组成；缺失或不一致时 fail-closed。

### Evidence / Qualification / Candidate

- `build_evidence_package_from_alpha_evidence()`：当前由测试和认证链间接使用，未证明由 Research runtime 自动调用。
- `evaluate_evidence_package()`：`src/sigforge/cli/admin_alpha_commands.py` 及 certification/qualification tests。
- `build_qualification_result()`：qualification/certification runtime chain 与测试；输入是 claim/OOS/robustness/replication/multiplicity artifacts。
- `form_candidate()`：只接受可验证且 `QUALIFIED` 的 `QualificationResult`、匹配的 `EvidenceIdentity` 和 strategy definition。
- `certified_candidate_from_decision()`、`StrategyIntentResolver`、hourly cycle、trade service：属于 certification/execution 边界，M2 不自动进入。

Caller 分类结论：

| 分类 | 现有代表 | M2 处理 |
|---|---|---|
| production runtime | `run_validation()`、hourly cycle、trade service | 只接入显式 adapter/独立 gate，不隐式改行为 |
| CLI | `cli/alpha.py`、`admin_alpha_commands.py` | 可作为调用壳，不承担 identity ownership |
| test | `tests/test_*` | 扩展为 M2 contract/adapter/store 测试 |
| fixture/artifact | research JSON、lock、ledger | 只能经 canonical resolver 验证 |
| governance/replay | exit gates、replay tests | 作为证据，不视为 runtime 编排 |
| legacy/dead | 旧 `research_evaluation.ResearchResult` | 保留隔离；不得冒充 M2 canonical result |

## 4. Identity ownership

1. **ResearchUnit identity（PROPOSAL）**
   - 由声明内容的 canonical fingerprint 拥有，不含运行时间。
   - 内容至少绑定：hypothesis identity、dataset identity、universe、timeframe、cost model、research contract、economic unit version。
   - `research_unit_ref` 是稳定上游引用；lock/preregistration fingerprint 是 provenance 和 `ResearchRun` identity input。
   - lifecycle（draft/locked/admitted/retired）是状态，不改变 content identity。
   - dataset 绑定 `DatasetIdentity` fingerprint，不绑定任意文件路径；路径只能是可验证 artifact ref。

2. **ResearchRun identity（FACT，复用）**
   - `run_kind`、`research_unit_ref`、`lock_sha256`、dataset identity fingerprint、hypothesis identity fingerprint、economic unit version、execution model ref 共同决定 `research_run_id`。
   - `produced_at_utc` 和 `producer_identity` 仅为 metadata。
   - sequence binding 由 `ResearchRunStore` 重算并验证；blocked sequence 不可 canonical save。

3. **ResearchResult identity（PROPOSAL）**
   - 由 `research_run_id`、result schema version、validation trace binding、measurement payload fingerprint 组成。
   - 运行时间、producer metadata 不进入 identity。
   - 同一 run 的不同合法 measurement（例如不同 validation contract）必须通过显式 contract/version 输入区分；禁止覆盖原结果。

4. **Evidence / Qualification / Candidate identity（FACT）**
   - `EvidencePackage.evidence_fingerprint`、`QualificationResult.result_id`、`Candidate` identity 各自独立。
   - ResearchResult 只能作为 provenance/measurement input，不能直接成为 evidence authority、qualification status 或 candidate identity。

## 5. ResearchUnit 设计（仅设计）

建议最小 immutable contract：

```text
research_unit_ref
research_unit_identity_sha256
research_unit_lock_sha256（未锁定时为空）
hypothesis_ref / hypothesis_identity_fingerprint
dataset_identity（ref + fingerprint）
universe
timeframe
cost_model_ref
evaluation_contract_ref
economic_unit_version
preregistration / lock metadata
lifecycle_state
producer_identity / produced_at_utc（metadata）
```

约束：

- identity payload 不含 timestamp、producer metadata 或路径可变字段。
- `lifecycle_state=LOCKED/ADMITTED` 才能作为 canonical `ResearchRun` 上游；未锁定只能产生 BLOCK/非 canonical diagnostic。
- 读取必须验证 lock、hypothesis、dataset、evaluation contract 的 fingerprint；不能信任 caller 传入字符串。
- 是否直接复用既有 governance JSON artifacts，由 `UNKNOWN-01` 决定；在决策前不得实现第二套事实源。

## 6. ResearchRun reuse

不创建 `ResearchRunV2` 或平行 run 类型。复用 `build_research_run()` 和 `ResearchRunStore`：

```text
ResearchUnit resolver
  → ResearchRunRequest
  → build_research_run()
  → ResearchRunStore.save_run()
```

若 ResearchUnit lock、dataset bytes、hypothesis mapping、execution model 或 sequence binding 任一失败：

- 不产生 canonical ResearchRun；
- 可选写入 non-canonical block record；
- 上层不得继续创建 ResearchResult、EvidencePackage 或 QualificationResult。

## 7. M2 ResearchResult 设计

### 7.1 语义边界

`ResearchResult` 是一个 `ResearchRun` 的 measurement projection：

- 它回答“该 run 测得了什么”；
- 不回答“证据是否可认证”；
- 不回答“研究单元是否 qualification”；
- 不回答“是否形成 Candidate/可执行”。

### 7.2 最小字段

```text
research_result_id
research_run_id
research_unit_ref
hypothesis_ref
dataset_identity_fingerprint
validation_trace_ids
validation_contract_ref
measurement_status: MEASURED | KILLED | BACKLOG | SKIPPED | BLOCKED
ic_mean
normalized_ic_mean
ir
sharpe
max_drawdown
calmar
sample_count
returns_ref / returns_fingerprint（不内嵌大序列）
edge_metrics（gross/net/cost/CI；可为空但必须有原因）
oos_artifact_refs
window_returns_source
injected_measurement: bool
skip_or_failure_reason
producer_identity / produced_at_utc（metadata）
```

### 7.3 来源映射

| ResearchResult 字段 | 来源 | 规则 |
|---|---|---|
| `research_run_id`、unit、hypothesis、dataset fingerprint | `ResearchRun` | 必须通过 store 解析并重算 binding |
| `validation_trace_ids` | `ValidationRun` ledger/evidence trace | 只能引用已存在 trace；缺失则 BLOCK |
| `measurement_status`、`ic_mean`、`normalized_ic_mean`、`sample_count`、`window_returns_source` | `ValidationRun` | 直接映射，不重算 gate |
| `ir`、`sharpe`、`max_drawdown`、`calmar` | 现有 scorecard/returns artifact（若存在） | 缺失时为 null + 明确 `MISSING_METRIC_*`，不得伪造 |
| gross/net/cost/CI edge metrics | validated measurement/economic artifact | 需保留来源 fingerprint；不能从 qualification 推导 |
| OOS refs | OOS artifact resolver | 只保存 refs/fingerprints，不把 artifact 状态改写为 PASS |
| `injected_measurement` | adapter 输入标志 | `True` 仅表示 caller 注入，不等于 measured truth |
| producer/time | adapter metadata | 不进入 identity |

`ResearchResult` 不包含：CertificationDecision、authority flags、Candidate ID、production registry state、Binance/live request、qualification status 的“通过”结论。

## 8. ValidationRun → ResearchResult adapter

### 8.1 形式

设计为纯 adapter：

```text
ValidationRun
  → ResearchResult.from_validation_run(
       research_run=verified_run,
       trace_resolver=...,
       scorecard/returns refs=...
     )
```

`run_validation()` 保持现有 measure → scorecard → hypothesis gate → evidence/ledger → lifecycle 语义；adapter 不写 ledger、不重复测量、不改变 status。

### 8.2 状态映射

| `ValidationRun.gate_status` | `measurement_status` | 允许生成结果 | 备注 |
|---|---|---|---|
| `passed` | `MEASURED` | 是 | 仍不等于 QUALIFIED |
| `killed` | `KILLED` | 是 | 保留 IC/样本/原因；不能进入 eligible evidence |
| `backlog` | `BACKLOG` | 是 | 明确未完成原因 |
| `skipped` | `SKIPPED` | 是（仅 canonical run 已验证） | `sample_count=0`、metrics 可为空、必须保留 `skipped_reason` |
| 任意状态但 run binding/trace 无法验证 | `BLOCKED` | 否（不落 canonical） | 只能返回 diagnostic |

### 8.3 注入与缺失

- `no IC points`、`no window returns`、`insufficient OOS`：生成 `SKIPPED` 或 `BACKLOG` 结果，取决于 `ValidationRun` 的既有 gate 状态；不得把空值变成零。
- `window_returns_source` 原样保留；空值必须导致 `MISSING_WINDOW_RETURNS_SOURCE`，不能生成可供 EvidencePackage 使用的 measured handoff。
- 注入 IC/returns 时设置 `injected_measurement=true`，并要求 caller 提供 source fingerprint/trace；注入不绕过 ResearchRun 或 evidence gate。
- 缺失 `research_run_id`、run 不在 canonical store、trace 不可解析、dataset/hypothesis 不匹配：`BLOCK`，不写 ResearchResultStore。

## 9. ResearchResultStore 设计（仅设计）

复用 `ResearchRunStore`、`QualificationResultStore` 和 `CandidateRegistry` 的 append-only/fail-closed 模式，不创建通用 storage framework。

规则：

1. 只加载 `kind=research_result` 且 schema/fingerprint/binding 全部通过的 artifact。
2. malformed、未知 kind、缺少 ResearchRun provenance 的文件对 canonical loader **不可见**。
3. 首次保存只允许 canonical result；BLOCK diagnostic 使用不同 kind，不能被查询。
4. 同一 `research_result_id` + 相同 canonical payload：幂等返回。
5. 同一 ID + 不同 payload：冲突并拒绝覆盖。
6. 同一 `research_run_id` 的多个结果只有在 validation/evaluation contract identity 不同且可解释时允许共存；否则报告 ambiguity。
7. metadata-only 差异（时间、producer）不改变 identity。

## 10. ResearchOrchestrator 设计（仅设计）

### 10.1 最小职责

```text
ResearchUnit resolver
 → build_research_run
 → injected validation runner
 → ValidationRun → ResearchResult adapter/store
 → EvidencePackage adapter/producer
 → existing QualificationResult producer/store
```

依赖通过参数注入：`ResearchUnit`、run builder、validation runner、result adapter/store、evidence producer、qualification producer/store。不得引入新的框架层或隐式全局注册表。

### 10.2 明确边界

Orchestrator 可以：

- 在本地、确定性、已绑定 Dataset 上协调上述 artifact；
- 返回 `ResearchResult`、`EvidencePackage`、`QualificationResult` 及 provenance；
- 在 qualification 不满足时返回 fail-closed outcome。

Orchestrator 不可以：

- 执行 Binance/collector/mainnet；
- 创建或激活 `ProductionStrategyRegistry`、Production Authority、Certification；
- 把 `ResearchResult` 直接转成 `QUALIFIED` 或 Candidate；
- 绕过 Human Gate、claim verdict、OOS/robustness/replication/multiplicity artifact。

### 10.3 Candidate 边界

`form_candidate()` 保持独立调用。M2 orchestrator 默认只返回已验证的 `QualificationResult` 和 formation inputs；是否在同一调用中自动触发 Candidate formation 由 `UNKNOWN-03` 决定。任何自动触发都必须保留显式 Human Gate，不能产生 production authority。

## 11. Evidence handoff 设计

### 11.1 目标绑定

```text
ResearchResult
  → AlphaEvidence adapter（如需要）
  → build_evidence_package_from_alpha_evidence()
```

EvidencePackage 至少必须可追溯：

```text
research_run_id
research_result_id（若 schema 被批准扩展）
hypothesis_id
dataset_fingerprint
alpha_validation_trace_ids
research_result fingerprint（若 schema 被批准扩展）
window_returns_source
```

### 11.2 当前冲突

- `CONFLICT-02`：当前 producer 输入 `AlphaEvidence`，`EvidencePackage` canonical payload 没有已证明的 `research_result_id` 字段。
- `UNKNOWN-04`：无法从当前审计证明 `research_result_id` 已隐藏在某个 evidence payload 中。

因此本轮不修改 `EvidencePackage` schema。实现 gate 前必须二选一并记录迁移：

1. 新增显式 `research_result_id` / result fingerprint 字段并更新 fingerprint target；或
2. 明确现有 `alpha_validation_trace_ids` + `research_run_id` 作为唯一间接绑定，并在 schema 文档中证明可逆解析。

在决策前，ResearchResult → EvidencePackage handoff 应返回 `BLOCK`，而不是丢失 provenance。

## 12. Qualification handoff 设计

### 12.1 目标路径

```text
EvidencePackage
  → artifact resolver（claim/OOS/robustness/replication/multiplicity）
  → build_qualification_result()
  → QualificationResultStore
```

保持既有语义：

- 缺失 criterion artifact → `NOT_RUN`，整体不能 `QUALIFIED`。
- artifact hash mismatch → criterion `FAIL`，整体 `NOT_QUALIFIED`。
- qualification ref/schema/fingerprint/unit/hypothesis/evaluation contract 无法验证 → authority `NOT_CERTIFIED`/BLOCK。
- ResearchResult 不可直接把任何 criterion 设为 PASS。
- `QUALIFIED` 仍要求 `CLAIMED`、locked unit、四项 criterion 全部 PASS。

`CONFLICT-03`：当前 qualification producer 并非简单的 `EvidencePackage → QualificationResult` 直通；M2 设计必须通过 artifact resolver 和既有 producer 接口，禁止另造“快速 qualification”。

## 13. Failure semantics

| 层 | 可观察失败 | 结果 |
|---|---|---|
| ResearchUnit admission | lock/hypothesis/dataset/contract mismatch | `BLOCK`；无 canonical ResearchRun |
| ResearchRun build | sequence blocked 或 run binding mismatch | `BLOCK`；只可写 non-canonical diagnostic |
| Validation | gate killed/backlog/skipped | 可生成相应 status 的 ResearchResult，但不得伪造 measured PASS |
| Result adapter | run/trace 不可验证、缺 provenance | `BLOCK`；不写 ResultStore |
| ResultStore | malformed/duplicate conflict | 不可见或拒绝覆盖；保留现有 artifact |
| Evidence handoff | AlphaEvidence gate/trace/source 不满足 | 不生成 EvidencePackage |
| Qualification | 缺 artifact/hash mismatch/unlocked unit | `NOT_RUN`/`FAIL`/`NOT_QUALIFIED`，按既有 producer |
| Candidate boundary | result missing/unverifiable/not qualified/mismatch | `CandidateFormationError`，不生成 Candidate |
| Certification/execution | 任何 authority/provenance 缺失 | 留在既有 fail-closed gate；M2 不接管 |

任何异常不能被空值、默认 PASS、隐式重试或 caller 字符串吞掉。

## 14. Test plan

实现阶段必须先写测试，再实现；本轮只定义测试契约。

### Contract / identity

- ResearchUnit identity 对 timestamp/producer metadata 不敏感。
- lock、hypothesis、dataset、evaluation contract 任一变化会改变正确的 identity 或阻止 admission。
- ResearchRun identity 与现有 `compute_research_run_id()` 一致。
- ResearchResult identity 对 metadata-only 变化幂等，对 payload 变化冲突。

### Adapter

- passed/killed/backlog/skipped 四种 `ValidationRun` 状态逐一映射。
- no IC/no returns/insufficient OOS 保留明确 reason，不把缺失变成零。
- injected measurement 必须有标志和 trace/source fingerprint。
- 缺 ResearchRun、trace、dataset/hypothesis binding 时 BLOCK 且不落 canonical。

### Store

- round-trip、append-only、same payload idempotency。
- same ID/different payload conflict。
- malformed/unknown kind/blocked diagnostic 对 canonical loader 不可见。
- duplicate identity 返回 ambiguity，而不是任意选择。

### Handoff

- EvidencePackage 缺 gate/trace/window source 时拒绝。
- result provenance 不能丢失；未解决 schema 冲突时明确 BLOCK。
- Qualification 缺 artifact → NOT_RUN；hash mismatch → FAIL；locked+四项 PASS 才 QUALIFIED。
- ResearchResult 永远不能单独产生 QUALIFIED/Candidate/Certification。

### Boundary / safety

- orchestrator 不触碰 Binance、collector、execution、authority registry。
- `form_candidate()` 仍验证 persisted qualification、evidence identity、hypothesis match。
- Frozen Zone `src/sigforge/layer5_execution/` 保持无 diff。

## 15. 文件变更计划（后续 HG-M2-IMPLEMENTATION 才执行）

最小文件集合：

1. 新增 ResearchUnit canonical contract/resolver（具体路径待 `UNKNOWN-01` 决策）。
2. 新增 M2 ResearchResult contract、adapter、store（不得复用旧 research evaluation dataclass 名义）。
3. 在 `application` 下新增最小 ResearchOrchestrator。
4. 必要时新增 EvidencePackage provenance 字段及 fingerprint migration（仅在 `CONFLICT-02/UNKNOWN-04` 决议后）。
5. 为既有 qualification producer 增加 resolver wiring；不复制其 qualification 规则。
6. 新增对应 contract/adapter/store/orchestrator/handoff tests。
7. 新增治理记录，声明 schema/fingerprint 版本和 Human Gate。

明确不变更：

- `src/sigforge/layer5_execution/`
- Binance/collector/live driver
- Production Authority / Strategy Registry
- Certification decision semantics
- `run_validation()` 统计和生命周期写入语义

## 16. Dirty-worktree safety assessment

当前工作树包含大量 tracked modifications 与 untracked artifacts，且 HEAD 与 `origin/master` 不同。它们均视为用户既有工作：

- 不执行 `reset`、`restore`、`checkout`、`clean`、`stash` 或删除/覆盖操作。
- 本轮仅新增本设计规格文件；不修改既有 dirty 文件。
- Frozen Zone 当前 `src/sigforge/layer5_execution/` diff 为空，设计不要求触碰该目录。
- 之前基线测试的 `67 passed` 与 `git diff --check PASS` 属于现有工作树验证，不归因于本轮新增实现。

## 17. Self-review

- [x] 无 `ResearchUnitV2` / `ResearchResultV2`。
- [x] 无新的 Candidate 类型。
- [x] 无新的 strategy registry。
- [x] 无 Execution 修改、Binance 请求、mainnet、collector 启动。
- [x] 无 Production Authority 激活、Certification 创建。
- [x] 明确区分 FACT / GAP / CONFLICT / UNKNOWN / PROPOSAL。
- [x] 明确 `ResearchResult ≠ Evidence ≠ Qualification ≠ Candidate`。
- [x] 明确 skipped/injected/missing/blocked 语义。
- [x] 明确 EvidencePackage schema 冲突未在本轮擅自解决。
- [x] 文件变更计划不等于本轮实现。

## 18. Open conflicts / unknowns

- `CONFLICT-01`：用户已批准 ResearchUnit/ResearchResult 语义，但源码没有对应 canonical contracts；本轮只提供最小补充设计。
- `CONFLICT-02`：EvidencePackage producer 以 AlphaEvidence 为输入，尚未证明可直接接收 ResearchResult。
- `CONFLICT-03`：QualificationResult producer 依赖四类 artifacts，不是 EvidencePackage 直通。
- `UNKNOWN-01`：ResearchUnit 是否直接复用既有 governance JSON artifacts，还是新增 canonical read-only resolver/store。
- `UNKNOWN-02`：ResearchResult 的 economic edge metrics 是否全部进入 canonical payload，还是仅保留 artifact refs/fingerprints。
- `UNKNOWN-03`：ResearchOrchestrator 是否自动调用 Candidate formation，或仅返回 qualification/formation inputs。
- `UNKNOWN-04`：`research_result_id` 是否已隐含于现有 evidence payload，或必须扩展 EvidencePackage schema。

这些项目不是模糊 TODO；它们是下一 Human Gate 的明确决策输入。未决前不得以默认值实现。

## 19. Human Gate checklist

进入 `HG-M2-IMPLEMENTATION` 前必须由负责人确认：

1. ResearchUnit 的 canonical artifact/store ownership。
2. ResearchResult fingerprint payload 以及 economic metrics 的边界。
3. EvidencePackage 的显式或间接 ResearchResult binding。
4. Qualification artifact resolver 的输入和 provenance 绑定。
5. Candidate formation 是否保持独立 Human Gate。
6. schema/fingerprint migration 与回滚策略。

本规格完成后停止，不进入实现或运行阶段。
